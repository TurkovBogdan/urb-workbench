# llm_providers

The module calls language models and keeps everything about the calls: the journal of every call
with its blocks and cost, the registry of models with what they can do and what they cost, the
library of system prompts, and chats a person holds with a model — with pictures and with the
installation's own MCP servers as tools.

A provider holds no key. Its key is an access record of `core_connectors`, opened at the moment of
a call: a key changed on the «Integrations» page is used by the very next call, and an empty or
switched-off record refuses before the network.

## Responsibility

| Operation | Where | What it does |
| --- | --- | --- |
| call | `llm_client.complete(request, session_id=, provider_name=, system_prompt=)` | exactly one provider call under the process-wide semaphore; the success is written in one transaction (a `completion` row and the answer's blocks under the next `turn_index`), a refusal as a `completion` row with `status=error` and `error_type`, then raised |
| chat | `services/sessions.py`: `chat_open`, `chat_turn` | the person's message into the journal, then the model with the session's whole history, in a loop with the tools until a text answer or `agent_max_iterations` |
| registry | `services/registry.py::sync_models`, `crud/llm_model.py` | the provider's catalogue fills in only the empty cells; a manual edit survives every sync; nothing is deleted |
| cost | `services/cost.py` | the cost the provider billed (`usage.cost_usd`), else by the registry's prices per 1M tokens |
| prompts | `crud/system_prompt*.py` | groups and prompts with a unique `code`; a chat keeps the code and reads the text on every turn; renaming the code carries the chats and the journal records over |
| pictures | `storage.py`, `services/images.py` | the original into the `public` store, owned by `llm_providers_session` / the session id; the model gets a JPEG/PNG prepared by the current limits |
| tools | `tools/base.py`, `tools/source.py` | the contract of a tool and the registry of the source; `workbench` registers the installation's MCP servers (`workbench/chat_tools.py`) |
| HTTP | `/internal/llm-providers/…` | providers, models, MCP servers, sessions and turns, chat limits, prompt groups, prompts |
| job | `sync_models` | the registry sync, run by the person; no schedule |

Providers so far: xAI (`providers/xai.py`, the Responses API through `XaiConnector`).

Refusals a person fixes answer 409 or 422 with a code `llm_providers.<entity>.<reason>` and
`params` (`errors.py`); a refusal of the access record keeps the code of `core_connectors`. The
provider's own refusal is 502 with its status, and the call is already in the journal.

## Boundaries: what is not here

- No workspaces: chats, the registry and the prompts are shared by the installation.
- No entity codes `TYPE@hex`, no lookup previews, no change feed: the entities are addressed by
  numeric ids, and nothing here is on the MCP surface.
- No MCP code: the module imports no `fastmcp`. The tools reach a chat only through the source
  `workbench` registers; without it a chat has no tools.
- No admission checks of its own beyond decoding: a picture that does not decode never reaches the
  storage, and `core_storage_view` serves the store with `nosniff` and a sandbox.

## Which way the dependency points

**Level 1**: the core and the platform modules only — `core_connectors` (the keys), `core_storage`
and `core_storage_view` (the pictures). `tests/apps/test_python_layer_boundaries.py` holds it.

## Storage

| Table | What it holds | Revision |
| --- | --- | --- |
| `llm_providers_sessions` | a dialogue: type, title, status, `meta` (model, settings, prompt code, servers) | `lpm_001_sessions` |
| `llm_providers_completions` | one provider call, success or refusal, with `usage`, `turn_index`, `system_prompt` | `lpm_002_completions`, `lpm_008_completions_turn_index`, `lpm_009_completions_prompt` |
| `llm_providers_blocks` | the timeline: text, reasoning, tool_use, image | `lpm_003_blocks` |
| `llm_providers_models` | the registry, key `provider@model`; capabilities and prices nullable | `lpm_004_models` |
| `llm_providers_system_prompt_group` | the prompt groups: title, icon and colour by name, `sort` | `lpm_005_system_prompt_group` |
| `llm_providers_system_prompt` | the prompts: unique `code`, text, `sort`; group `RESTRICT` | `lpm_006_system_prompt` |
| `llm_providers_blocks_tool_results` | one result per `tool_use` block | `lpm_007_blocks_tool_results` |

The tables and the chain are the same as in urb-generation-master, where the module came from: the
databases of the two projects stay compatible. The chain waits for no other module's tables.

## Settings

`temperature` and `max_tokens` — the request defaults; `max_concurrent` — the process-wide call
limit; `agent_max_iterations` — model calls per chat message with tools; `image_max_per_message`,
`image_upload_max_mb`, `image_max_side`, `image_max_mb` — the chat pictures.
