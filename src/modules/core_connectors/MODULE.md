# core_connectors

Version: `2.0.0`

The module answers one question: with which key and parameters code goes to an external service,
and whether it may go there at all. It keeps access records with encrypted secrets, knows the
passport of every connector, checks an access and reads a balance. It chooses nothing for the
consumer and keeps no schedules and no history. In the interface it is called «Интеграции» /
«Integrations».

## Responsibility

| Operation | Where | What it does |
| --- | --- | --- |
| open | `open_connector(service, *, access=None)` | a connector bound to the service's default record, or to the record `access`; refuses before the network |
| ready | `access_available(service, *, access=None)` | whether the default record (or the record `access`) is usable, without the network |
| records | `create_access`, `update_access`, `delete_access`, `access_rows`, `access_detail`, `access_views` | the access records; secrets go out only as the fact «set» |
| check | `check_access(access_id)` | a live call → `ConnectorCheck(ok, latency_ms, error, error_code, error_params)`, never raises |
| state | `access_state(access_id)` | one record with its live balance under the per-call timeout and the status the poll gives — a failed balance is «error», an unknown one stays «ok»; a failure is a value in the DTO, not an exception; `None` without the record |
| registry | `connectors_registry.register(cls, owner=…)` | built-in connectors and those other modules register; a code is owned by one module |

A record named in `access=` must belong to the service asked for: a typo in an id does not send
one vendor's key to another. The refusals are typed — `UnknownConnector`, `AccessNotConfigured`,
`ConnectorDisabled`, `AccessUndecryptable`, all under `ConnectorsError` (`errors.py`), each with
its `code`.

## Codes

Codes `core_connectors.<entity>.<reason>` (`errors.py`) name two kinds of answers, and the
interface words both by its dictionary; `curl` and the agent read the English text next to them.

- **HTTP refusals** (`ApiError`): `access.not_found` (`id`), `access.undecryptable` (a write with
  a missing or another master key), `connector.unknown` (`connector`) — on create, and on an update
  that writes values of a record whose connector was taken off.
- **Diagnoses of live calls** — `error_code` and `error_params` of `ConnectorCheck` and
  `ConnectorBalance` next to the English `error`: `access.unconfigured`, `access.disabled`,
  `access.undecryptable`, `connector.unknown`, `poll.deadline`, `service.http_error` (`status`,
  `host`), `service.unreachable` (`error`), `balance.management_key_missing` (xAI),
  `check.unsupported` (`name`). An empty code is a failure nobody foresaw, shown by its text.
- **An unknown balance is not a failure.** A failed poll turns the record's status into `error`;
  the codes of `BALANCE_UNKNOWN_CODES` (now `balance.management_key_missing`: xAI with only its
  inference key) leave a working access `ok`, and the interface shows the reason in place of the
  balance.

## Connections and the default

A connector may have several records — two instances of the scraper, direct and through a VPN —
and every record has an optional `title` to tell them apart. The default is the connector's first
record: a new connection never takes it over, and only deleting the default passes the flag to the
oldest of the rest. There is no way to choose the default by hand.

## Secrets

- A secret goes out only as the sentinel `NOT_CHANGED` (set) or `""` (not set). A record whose
  connector was taken off has no passport to tell a secret from an address, so every filled value
  is masked.
- With `SECRETS_KEY` set, secrets are sealed with AES-256-GCM in an envelope: a data key per
  record, wrapped by the master key. Empty — encryption is off and values are written in plaintext;
  a record already sealed then refuses a new secret (409 `access.undecryptable`), while an address
  or a flag is still written.
- `on_startup` seals the secrets lying in plaintext; a record under another master key is skipped —
  its status says «not decryptable» — and the rest are sealed.

## Connecting

```python
CoreConnectorsModule()
```

- Put the module before its consumers: they open connectors in their services and register their
  own connectors in their `configure()`.
- The master key is the core's config: `Config.secrets_key`, the key `SECRETS_KEY`. Empty —
  encryption is off and the values are kept in plaintext.
- Dependencies — `httpx` (the service calls) and `cryptography` (AES-GCM).
- Migrations — its own chain `ccm_001_access` → `ccm_002_access_title` →
  `ccm_003_rename_web_scraper`, an independent root.
- Routes — the internal zone without a module prefix: `/internal/connectors…` and
  `/internal/accesses…`. The writing routes carry `@guard("allow_all")`.
- `on_startup` seals the secrets written while `SECRETS_KEY` was empty. Credentials come only from
  the access records: the module reads neither the old settings rows nor environment variables.

## Connectors

| Code | Group | Fields | Balance |
| --- | --- | --- | --- |
| `tavily` | `search` | `api_key` (secret, required) | credits used of the plan |
| `firecrawl` | `search` | `api_key` (secret, required) | credits used of the plan |
| `xai` | `models` | `api_key` (secret, required), `management_api_key` (secret) | the prepaid remainder, needs the management key; without it the balance is unknown and the check probes the inference key (`GET /v1/api-key`) |
| `openrouter` | `models` | `api_key` (secret, required) | the key's limit and the account's balance |
| `simple_web_scraper` | `scraping` | `base_url`, `api_key` (secret) | no limits (`unlimited`), answered without the network; the check is `GET /health` of the daemon |

A balance is a list of `BalanceMetric`: money (`amount` + `currency`) or «used of the total»
(`used`/`total`/`used_percent`/`unit`). `code` names the metric for the interface's dictionary
(`credits`, `balance`, `key_limit`); a metric without one is shown by its `label`. A service with no
limits at all answers `unlimited=True` with no metrics — neither a failure nor «unavailable», the
record stays `ok`. A connector that answers it without the network needs its own `check()`: such a
balance says nothing about the service being reachable.

## Settings

| Key | Default | Meaning |
| --- | --- | --- |
| `balance_timeout` | 15 (1–120) | seconds for one live call: the state of a record or a check |

No service keys in the schema: they live in the access records.

## Versions

- `2.0.0` — built on the line of urb-research: named connections (`title`,
  `ccm_002_access_title`), `access_available(service, access=…)`, the scraper under the code
  `simple_web_scraper` (`ccm_003_rename_web_scraper`); the default record is not chosen by hand;
  the `civitai` and `huggingface` connectors are not part of it. Added in this version and absent
  from the urb-research copy: the codes of HTTP refusals and of live-call diagnoses
  (`error_code`/`error_params`), `BalanceMetric.code`, `ConnectorBalance.unlimited` (the scraper
  answers «no limits»), a check that returns any failure as a value,
  an update without `values` that leaves the values alone, the polled state of one record
  (`access_state`, `GET /accesses/{id}/state`), English texts. Removed: the one-time import of
  credentials from the old settings rows and the environment; the list with balances
  (`access_views(with_balance=True)`, `GET /accesses?with_balance=true`), the balance of one record
  (`access_balance`, `GET /accesses/{id}/balance`) and the `poll_deadline` setting — the state of one
  record replaces them.
- `1.0.0` — the first recorded version: the facade, the registry, the access table
  `ccm_001_access` and the encryption; the default chosen explicitly (`is_default` on create and
  update), the connectors `civitai`, `huggingface` and the scraper under `web_scrapper`.
