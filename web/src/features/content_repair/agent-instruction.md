# Update the file context after the code system change

## Task

- Bring every file that shapes your work in line with the new code system of the workbench: instructions, memory, skills, prompt templates, tool docs.
- Rewrite the wording along with codes and tool names — the codex is now the knowledge base: «база знаний» or «хэндбук» in Russian, `handbook` in English.
- Leave the data inside the MCP servers alone — the installation rewrites it itself (the «Исправление ошибок» page, module `content_repair`).
- Report what you changed and what you could not resolve.

## When to start

- Start only after the workbench you work with runs the release with the new codes — before it, the old words are still the live ones.
- Check it in one call: your tool list has `handbook_get` instead of `codex_get`, and `workspaces_list` answers with `WORKSPACE@…`, a task answers with `TASK_GROUP@…`.

## What changed

### Code words

The hash after `@` stays the same — only the word in front of it changes (`CODEX@8ABFF713BE` → `HANDBOOK@8ABFF713BE`). Hashes are 10 hex characters, upper case.

| Old word | New word | What it names |
| --- | --- | --- |
| `TASKGROUP@`, `GROUP@` | `TASK_GROUP@` | a task group — for `GROUP@` see «Ambiguous words» |
| `TASK@` | `TASK@` | a task (unchanged) |
| `STAGE@` | `TASK_STAGE@` | a stage of a task's plan |
| `JOURNAL@` | `TASK_JOURNAL@` | a journal entry of a task |
| `NOTE@` | `TASK_NOTE@` | a task note — see «Ambiguous words» |
| `CODEX@` | `HANDBOOK@` | a handbook or a page of one |
| `WORKSPACE@`, `FILE@`, `IMAGE@` | unchanged | a workspace, a file, a file shown as a picture |
| `SEARCH@` | `WEB_SEARCH@` | a web search run |
| `PAGE@` | `WEB_PAGE@` | a page found by web search |
| `RESEARCH@` | `RESEARCH@` | a research (unchanged) |
| `RESEARCHGROUP@` | `RESEARCH_GROUP@` | a group of researches |
| `AREA@` | `RESEARCH_AREA@` | an area of a research |
| `QUERY@` | `RESEARCH_QUERY@` | a search run of an area |
| `SOURCE@` | `RESEARCH_SOURCE@` | a reviewed source |
| `RESEARCHNOTE@` | `RESEARCH_NOTE@` | a note of a research |

- Shorten a 22-character hash from the old urb-research (`SEARCH@`, `PAGE@`, `RESEARCH@`) to its first 10 characters, upper case — the import gave the rows exactly these codes.
- Expect no backward compatibility: a code under an old word answers «… does not exist.», with no hint of the new word.

### Tools

| Old tool | New tool |
| --- | --- |
| `codex_index` | `handbook_index` |
| `codex_get` | `handbook_get` |
| `codex_tree` | `handbook_tree` |
| `codex_search` | `handbook_search` |
| `codex_add` | `handbook_add` |
| `codex_update` | `handbook_update` |

- Keep the arguments — they did not change.
- Keep every other tool name of both servers — workbench and research tool names are the same as before.

### Codex → knowledge base

The codex is renamed, not replaced: the same entity is `handbook` in code and tools, «База знаний» in the interface. Change every sentence that names it, not only its codes and tools.

| Old term | Russian text | English text |
| --- | --- | --- |
| кодекс, codex | база знаний or хэндбук | handbook |
| заметка кодекса, codex note | заметка базы знаний | handbook page |
| корень кодекса, codex root | корень базы знаний | handbook root page |

- Take Russian words from the interface, English words from the MCP texts — each is what its reader meets.
- Write «база знаний» or «хэндбук» — the person uses both; keep one through a file.
- Rewrite the sentence so it agrees with the new word — «база знаний» is feminine: «кодекс подключён» → «база знаний подключена», «в кодексе /python» → «в базе знаний /python».
- Keep «Codex» where it names the OpenAI product or client — the rename exists to stop that clash.

### Modules

- Describe task notes as part of the tasks module — the `notes` module is gone, a task note is a row of `tasks_note`.
- Name the web search module `web_search`, not `content_search`.
- Know that researches moved into the workbench: the research server is part of the workbench installation, not a separate urb-research.

### MCP server names

- `urb-workbench` — the workbench server; `urb-research` — its research server (`--mcp-stdio=research`), under the name the separate urb-research had.
- `urb-workbench-dev`, `urb-research-dev` — the same two servers of a development checkout.
- Replace `urb-workbench-research` and `urb-workbench-dev-research` — names suggested earlier, no longer used.

## Scope

- Read: the entry instructions (AGENTS.md, CLAUDE.md, GEMINI.md — edit the file a symlink points to, not the link), every file they reference, the memory folder with its index, skills (SKILL.md and sections), prompt templates, rule files, tool docs and scripts that hold codes or tool names.
- Read project documentation only where you maintain it yourself.
- Report MCP client configs (`.mcp.json`, `~/.claude.json`, settings files) — change them only when the person asks.
- Skip the project's code, git history, changelogs, dated history entries and verbatim quotes of the person — they record the past as it was.
- Skip MCP data — the installation repairs it.

## How to find

- Search code references: `\b(TASKGROUP|GROUP|STAGE|JOURNAL|NOTE|CODEX|SEARCH|PAGE|RESEARCHGROUP|AREA|QUERY|SOURCE|RESEARCHNOTE)@[0-9A-Fa-f]{10}(?![0-9A-Fa-f])`, case-insensitive.
- Search long codes: `@[0-9A-Fa-f]{22}(?![0-9A-Fa-f])`.
- Search bare words in prose: `\b(TASKGROUP|STAGE|JOURNAL|NOTE|GROUP|CODEX|SEARCH|PAGE|RESEARCHGROUP|AREA|QUERY|SOURCE|RESEARCHNOTE)@` without a hash — «codes like `NOTE@…`» describe the system and change too.
- Search tool names: `codex_(index|get|tree|search|add|update)`.
- Search terms: `codex`, `кодекс` (any case and inflection), `content_search`, `notes` module, `urb-workbench-research`.
- Skip matches of `TASK_GROUP@`, `WEB_SEARCH@` and other new words — the patterns above match only a bare old word, check the character before it.

## How to fix

- Edit each file by hand, one occurrence at a time — read the line, decide, change; no scripted mass replace.
- Change only the word in front of `@`; keep the hash, upper case.
- Rewrite the sentence around a renamed code or tool — «прочитай корень кодекса CODEX@8ABFF713BE» becomes «прочитай корень базы знаний HANDBOOK@8ABFF713BE», «read the codex root» becomes «read the handbook root page»; a new code inside an old phrase is a miss.
- Keep the meaning of every rule; fix words, not decisions.
- Keep a verbatim quote of the person as it is, even with an old code inside.
- Leave a code you cannot resolve as it is and list it in the report.

## Ambiguous words

- Resolve `NOTE@<hash>` by asking the servers: `task_note_get` with `TASK_NOTE@<hash>`; then the journal of the task the text is about (`journal_list`) for `TASK_JOURNAL@<hash>` — journal entries carried `NOTE@` before `JOURNAL@`; then `note_get` with `RESEARCH_NOTE@<hash>` on the research server — in urb-research `NOTE@` was a research note.
- Resolve `GROUP@<hash>`: `groups_list` in the workspace for `TASK_GROUP@<hash>`, then `group_get` with `RESEARCH_GROUP@<hash>` on the research server — in urb-research `GROUP@` was a research group.
- Take the context first: a text about researches quotes research codes, a text about tasks quotes task codes; ask the server when the context does not settle it.
- Treat a hash no server knows as a deleted entity — leave the code and list it.

## Verify

- Run the searches of «How to find» again — the only hits left are skipped history, quotes, listed codes and «Codex» as the OpenAI product.
- Call one get tool per kind of rewritten code (`task_get`, `task_note_get`, `handbook_get`, `research_get`, `area_get`, `note_get`, `group_get`, `source_get`, `file_get`) — each answers with the entity.
- Call every renamed tool once — `handbook_index`, then `handbook_get` on its first handbook.

## Report

- List the files changed, with the count of codes, tool names and terms rewritten in each.
- List the codes left unresolved, with file and line.
- List the MCP client config entries that need the person.
- List the places skipped as history or quotes, if any of them still reads as an instruction.
