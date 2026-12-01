# Changelog

English · [Русский](docs/changelog/ru.md)

## [1.0.3] — 2026-12-01

### Added

#### Integrations

- A new "Integrations" page under "Settings": connections to external services — Tavily, Firecrawl, SimpleWebScraper, OpenRouter and xAI — with their keys and balance.
- Services are grouped into search services, fetching page content and models. A card shows the service's state and balance; "Check" probes the access.
- A card describes its service in two lines and links to the service's site; SimpleWebScraper links its repository and says it has to be installed separately. The same description heads the connection dialog.
- A service can have several connections, say direct and through a VPN; the first one is the default. A new connection opens as its own tab, and the first one is named "Primary" at once.
- Keys are stored encrypted with the installation's master key (`SECRETS_KEY`) and never leave the server.
- The cards appear at once, and each loads its balance and state by itself: a slow service holds only its own card. A key limit and a balance read as one block; a service without limits says "No limits".
- The new `core_connectors` module holds the connections and the connectors.

#### Web search

- A new "Web search" section. "Searches" runs a search with Tavily, Firecrawl or Grok (xAI) and fetches the pages found as markdown; "Pages" lists every fetched page with its text and its fetch attempts.
- A new search takes as many links as "Pages per search" in "Modules" says, and the form shows the ceiling the server accepts.
- Pages are fetched by the primary engine, and what it could not fetch — a blocked, unavailable or empty page — goes to the fallback one. Domain zones keep a site to one of the two.
- The primary and the fallback engine are chosen in "Modules" among the connections of "Integrations": a service with two connections offers both.
- A failed attempt names its reason — "Access denied", "Bot protection", "No such page" and others — with the site's HTTP status.
- `WEB_SEARCH@` and `WEB_PAGE@` codes in a text become pills with a preview.
- A search or a page left unfinished by a stopped server is closed by a background job, with a reason, once its time is up.
- A page that failed for a temporary reason — a timeout, an unreachable site or engine, a rate limit — is fetched again on its own after a pause: five minutes, then twice as long, up to an hour. How many times is "Fetch retries" in "Modules", once by default. SimpleWebScraper loads a retried page more patiently, until the network goes quiet.
- "Fetch again" on a page and in the row menu of "Pages" fetches it by hand — by the module settings or through a route you pick; "Fetch the missing again" on a search fetches every page of it that has no text, piece by piece, with counters.
- A waiting page shows its reason and when it is retried; the attempt of a retry is marked "Retry N".
- The new `web_search` module holds the searches and the pages.

#### Research

- A new "Research" section. "Researches" lists the researches as a table or as tiles, with a search in their texts, their areas and notes, and the material of their sources; "Research groups" shows the groups researches are filed in as cards with an icon, a colour and a count.
- A research page shows the description, the text, the areas, the notes and every source; an area — its brief, its result, its searches and sources; a source — its status, relevance, the review note and the fetched material, with a link to the page in "Web search".
- The agent runs a research through its own MCP server `research`: it opens a research, splits the topic into areas, searches the web for each area, reviews every source found and writes the text citing the sources it kept. Searching and fetching go through "Web search".
- A search that failed reaches the agent with its reason and does not pass for an empty result; an empty query is refused before anything is sent.
- `RESEARCH@`, `RESEARCH_AREA@`, `RESEARCH_QUERY@`, `RESEARCH_SOURCE@`, `RESEARCH_NOTE@` and `RESEARCH_GROUP@` codes in a text become pills with a preview.
- Deleting moves a research, an area, a search, a note or a group to the trash together with what is under it. "Deleted" shows what is there; from there it is restored or deleted for good.
- Sources whose material did not come can be fetched again — one, or all of a research or an area, piece by piece.
- A source whose page did not come with the search is marked as failed, even if "Web search" will try the page again later. Fetching again takes the text "Web search" already has without downloading it, and a source without text cannot be reviewed.
- The agent sees why a source's page did not come and when "Web search" tries it again. A research, an area or a search that does not exist or lies in the trash is refused instead of answered with an empty list.
- A title, a description or a brief longer than its limit is refused with its length and the limit instead of being cut short. A text with a control character is refused too — a line break or a tab in a title, a NUL character anywhere.
- When the agent rewrites a section of a text, the blank lines before the next heading stay as they were: the same edit made twice leaves the same text.
- A research can be saved as PDF.
- Open pages update by themselves while the agent writes.
- The new `research` module holds the researches; the `research` MCP server sits in the `workbench` module next to the `workbench` one.

#### Error repair

- A new "Error repair" page under "Settings", right below "Migration", brings the entity codes quoted in the texts of every section — tasks, stages, journal entries, notes, handbooks, researches, searches and pages, the trash included — from the old code words to the current ones: `NOTE@` becomes `TASK_NOTE@` or `TASK_JOURNAL@`, `CODEX@` becomes `HANDBOOK@`, `AREA@` becomes `RESEARCH_AREA@`, and so on. Which entity an old word names is decided by where its code lies; a code the installation does not hold stays as it is.
- A 22-character code of urb-research is shortened to its first ten under any word, `RESEARCH@` included, when the installation holds them. Text stuck to a code is left as it is.
- The check starts only by the button and takes a backup of the installation first. The page walks the texts piece by piece with counters of rows and repaired references, and leaving the page stops it after the current piece. A repeated check changes nothing it has repaired.
- A text that would not fit its field after the repair is left as it is and listed on the page.
- The page is one card: a one-sentence description, the "Check and repair" button, the counters under it. It shows neither the content version nor the backup's path.
- "Agent instructions" in the page header copies a prompt for an agent: by it the agent brings its own files — instructions, memory, skills — to the new codes, tool names and wording; the check does not reach them.
- The new `content_repair` module keeps the installation's content version: 1, and 2 after a finished check.

#### Migration

- A new "Migration" page under "Settings", above "Server", imports a full Uroboros.Research export (`.urbk`): research groups, researches, areas, notes, area searches and sources, together with the web search runs, their results and pages.
- The file goes up with a progress bar into a temporary folder of the module, past the file storage, and is removed once the import is over.
- Before the first write the archive is checked whole — its type, format and version, the list of its entries, the size and checksum of each, every row — and a backup of the installation is taken. A foreign archive is refused as foreign, a damaged or incomplete one — a download or a copy that broke off — as damaged; neither writes anything.
- Texts land as they are; the codes of rows and the references to them land by their first ten characters, upper case. The old words and long codes quoted in the texts are left to "Error repair".
- What the installation holds stays: a row with the same code is skipped, a page with the same address is the existing one, and a repeated import changes nothing.
- A page without material lands as failed for good, with the reason of its last attempt, and an unfinished search lands closed: the background jobs of web search fetch nothing after the import.
- The page sends the tables piece by piece with counters of rows added and already there; leaving the page stops the import after the current piece, and starting it again finishes it.
- The page is one card: a one-sentence description and the drop zone; "Import" and "Choose another file" sit under the chosen file. The line about the export gives its date and the Uroboros.Research version; the backup's path is not shown.
- The new `data_migration` module does the import; it is called by no other module.

#### Tasks

- A deleted task note can be brought back. "Deleted (N)" in the notes section of the task page shows the notes in the trash in their places, and "Restore" in a note's menu returns it with its code, text, place and files. A note of a deleted task comes back only after the task; the agent does not restore notes.

### Changed

- The menu is regrouped. "Tasks", "Handbook", "Research" and "Web search" come first; then "Application", the former "About": "MCP servers", the settings pages gathered into a "Settings" group that opens like a spoiler, and "Version and update". The tasks' "Groups" is now "Task groups", with the same icon as "Research groups".
- The home page shows a card for every group of the product — tasks, handbooks, research, web search and the application — with a short description and links to its pages.
- The bridge `--mcp-stdio` without a server code still opens `workbench`, so existing client entries keep working; the research server takes `--mcp-stdio=research`. The "MCP servers" page suggests `urb-research` for it — the name the research registry had before it moved into the workbench — and pins the code in both entries.
- An agent connected through the bridge `--mcp-stdio` now receives the server's instructions — the research pipeline, the rules of reviewing and citing sources, the workspace binding — and the application's version instead of the MCP library's.
- Dependencies are updated to their latest versions: fastmcp 4 on the MCP Python SDK 2 (the `2026-07-28` protocol; clients of earlier versions keep working), FastAPI 0.165, Starlette 1.10, Uvicorn 0.54, websockets 17, SQLAlchemy 2.1, Alembic 1.20, pydantic 2.14, cryptography 50 and the rest. MCP clients connected before the update reconnect: their bridges keep running the old code.
- The codex module is now `handbook`, and its codes are `HANDBOOK@` instead of `CODEX@`: the tables, the addresses (`/handbook/…` in the interface), the settings and the change feed carry the new name. The update moves every handbook, page, mount and file binding into the new tables and drops the old ones. The interface calls the section "Handbook" instead of "Knowledge base".
- The agent's tools are `handbook_index`, `handbook_get`, `handbook_tree`, `handbook_search`, `handbook_add` and `handbook_update`; the `codex_*` tools and `CODEX@` codes are no longer accepted. MCP clients connected before the update reconnect, and agent instructions that name `codex_*` need updating.
- The agent edits the root page of a handbook where its mount allows writing: the title, the description and the path segment through `handbook_update`, the rules through `content_*`. Creating, deleting, mounting and ordering handbooks stay the person's.
- A handbook travels as a `.uhdb` archive; a `.ucdx` archive exported before the update is not imported.
- `CODEX@` codes already written in texts read as plain text.
- The codes of a task's parts start with the word of the tasks: `TASK_GROUP@`, `TASK_STAGE@`, `TASK_JOURNAL@` and `TASK_NOTE@`; a task stays `TASK@`. The old words — `TASKGROUP@`, `GROUP@`, `STAGE@`, `JOURNAL@`, `NOTE@`, and the web search's `SEARCH@` and `PAGE@` — are no longer read: in a text they stay plain text, and the agent's tools answer that no such entity exists. MCP clients reconnect to get the new tool descriptions.
- A task archive (`.utsk`) is of format version 2 now; an archive of version 1, exported before the update, is refused — export it again from an updated installation.

### Fixed

- `./run.sh stop` stops a `./run.sh dev` session whole — the backend, its `uv` wrapper and Vite — without `--stop-unregistered`.
- The range and the total under a list group their digits the way the interface language does: `1–100 of 58,348` instead of `1–100 of 58348`.
- Counters over a thousand group their digits the same way — the counters of page sections, such as the sources of a research or an area, the columns of the researches registry, the counts in the dialogs that delete a research or fetch its sources again, "Items found" of a search in a page, the total of the handbook filter and the counters of list rows: `2,614` instead of `2614`.
- A task, its note and a handbook page open from the lists under the address a pill leads to, with `@` in the code: a list used to open the same page under a second address, with `%40` (`/tasks/task/TASK%40…`).
- "Check" on the "Version and update" page reaches an origin recorded under a `~/.ssh/config` alias: when SSH refuses, the HTTPS retry asks the host the alias stands for (`ssh -G`), and GitHub's and GitLab's SSH-over-443 hosts are asked on their bare domain. It used to ask `https://<alias>/…` and answer "Could not ask the remote".

## [0.10.16] — 2026-10-28

### Added

#### PDF

- A task note and a knowledge base record — a note or the knowledge base itself — can be saved as PDF: "Export to PDF" in the "⋯" menu at the top of the page opens the print dialog, choose "Save as PDF".
- The sheet reads as a document, not as a page of the app: the title, the description under it and a line with the code, the path and the date of the last change, then the text. Pictures, galleries, diagrams, tables and code come out as on screen, without buttons and hints; long code lines and wide tables wrap instead of being cut off. Pages are numbered at the foot; the browser's date and address do not appear in the margins.
- The sheet is white under the dark theme too, and diagrams take the app's own colours on it whatever palette is chosen. The chosen theme and palette stay as they are.
- What was typed a moment ago is saved before printing.

## [0.10.15] — 2026-10-26

### Added

#### Moving tasks and knowledge bases

- A task can be exported to `.utsk` from its row menu (right click or "⋯") and from the "⋯" menu of its page. The archive holds the task, its subtasks, stages, journal, notes and files. The group and deleted items stay behind.
- A knowledge base can be exported whole to `.ucdx`: rules, every record including the bin, files. "Export" is in the row menu of "Available" and in the materials tree.
- Import is in the new "⋯" menu at the top of each section: drop the file into the window or pick it with a click. A task goes into the group you choose; a knowledge base can be mounted into the workspace at once.
- Codes are kept. For each taken code you choose "Update" or "Replace". A replacement comes in as a copy with a new code, and references in texts follow it. Both sides' change dates are shown alongside.
- A task of another workspace, a note of another task, a record of another knowledge base and a file with other content can only be replaced. "Update" never deletes what exists only here.
- A file with the same content is not a conflict: the one here is used.
- A taken knowledge base path gets a suffix: `-2`, `-3`…
- A damaged archive is refused before anything is written.

#### Storage

- An imported file keeps its `FILE@` code.
- The new `core_transfer` module holds what both transfers share.

## [0.10.13] — 2026-10-26

### Added

#### Files

- Files can now be attached to a task, a stage, a task note and a knowledge base note: screenshots, exports, diagrams, documents.
- A task's page and a knowledge base note have a new "Files" section. It shows everything attached — by people and by the agent alike.
- Files are uploaded with the "Upload files" button — several at once — or dragged from a folder on your computer straight onto the section.
- Uploads go in a queue: files are sent one at a time, each with a card showing its progress. If the server refuses one, the reason stays on its card until you dismiss it.
- A folder, or a file over the storage limit, is never sent: the app says why at once.
- You set the order of the files: drag a card by its handle. A file the agent attaches goes to the end of the list.
- A card's menu has "Open in a new tab", "Download" and "Delete". Deleting takes the file out of this place only: if the same file is attached elsewhere, it stays there.
- A task also shows the files of its notes and stages — the "Notes (N)" and "Stages (N)" switches bring them in. The task's own files are always shown.
- A file can be pasted or dropped straight into a text field. It is attached to the field's owner, and its code goes into the text: `IMAGE@` for a picture, `FILE@` for anything else.
- The same without dragging: "Picture or file…" in the "/" menu.
- Where a file from a field goes: from the task's fields and a journal entry — to the task, from a stage's field — to the stage, from a note's field — to the note.

#### Editor

- An `IMAGE@` code in a text shows as the picture itself — both when reading and when editing.
- Auto galleries: pictures written one after another in a paragraph form a gallery. Rows line up to one height and fill the width, and every picture keeps its proportions. On a narrow screen the gallery steps down to two and then one picture per row.
- A gallery ends at a blank line: put a paragraph break between pictures and a new one begins.
- A picture can be dragged to another place in its gallery, into another gallery or into a line of text. Alt+←/→ moves the selected picture along its gallery.
- A right click on a picture opens its menu: copy the code, copy the picture itself, open, download, remove from the text or delete the file.
- The button in a picture's corner copies its code in one click.
- A `FILE@` code shows as a link pill: a click opens the file in a new tab.
- The card that pops up over a file's pill has "Open" and "Download".
- A picture opens full screen, and the gallery pages: with the arrows, with ←/→ and A/D, and with a swipe on a phone.
- Under the picture in the viewer are its title and description. On the page of the file's owner they can be edited right there.
- A diagram has a right-click menu: "Edit" and "Delete".

#### Agent (MCP)

- The `attach_file` tool attaches a file to a task, a stage, a task note or a knowledge base note and returns the code to put into a text.
- The agent names the file by a path on the server or by the code of a file already stored. When the server cannot see the file, the agent gets a one-time address and uploads the file with `curl`.
- The `file_get` tool tells what a file is and where to get it. The `workbench://file/{code}` resource shows the file to the model itself.
- `task_get` and `codex_get` return the owner's files.
- `delete` and `interface_open` take a `FILE@` code.

#### Storage

- Files are kept by three new modules: `core_storage`, `core_storage_upload` and `core_storage_view`.
- The same content is stored once, however many times it is attached.
- A file attached nowhere any more is removed from disk after 48 hours.
- A file can be uploaded only from the app's own page or to a one-time address.
- SVG and HTML open in a sandbox: a script inside such a file gets none of the app's rights.

### Interface

- "Settings → Modules" is back in the menu. The modules' names and descriptions there are translated.
- It holds the storage and upload settings: how many hours before a file is removed, the size limit (128 MB by default), how long a one-time upload address stays open, and whether files are read by a path on the server.
- The ENV page has a new "File storage folder" field.
- While you drag files over the window, the places that take them get a dashed outline. The place under the pointer lights up and shows the size limit.
- A new file lights up in the list for 700 ms — wherever it came from: the section, a text or the agent.
- File cards are coloured by format: spreadsheet and CSV — green, document — blue, PDF — red, slides — orange, archive — yellow, picture — sky blue, video — violet, audio — rose, calendar — teal. Text, code and unknown formats are grey.
- A picture's card shows its thumbnail, any other card the glyph of its type.
- A file's pill in a text is green, to stand apart from the pills of tasks and notes. Its glyph shows the type: PDF, document, spreadsheet, slides, archive, audio, video, code.
- The code card no longer repeats the code as a line: the pill under it shows it.
- The code card has a copy button that names the type: "Task code", "Stage code", "File code".
- The code card's "Open in new tab" button is shorter now — "New tab".
- Diagram: a softer background, a fainter hint under it in the editor, a new icon on the zoom reset button.
- There is no longer an empty line under the last block that could not be deleted.
- To keep writing after the last block, press Enter, the down arrow or Ctrl+Enter — or click below the text. The design system stand "Document edges: empty lines" shows how this works for each block.
- On a phone the picture viewer takes the whole screen, and the arrows move to the bottom corners, clear of the picture.

### Changed

- The app starts the background worker by default (`MCP_STDIO_START_WORKER=true`).
- When a task, a stage, a note or a workspace is deleted for good, its files are released. After a soft delete the files stay for the restore.
- A task opened by a link from another workspace reads its codes in its own workspace. Before, every pill in it showed as foreign.

### Fixed

- Tooltips, dialogs, menus and editor toolbars close with their page and no longer stay on top of the next one.
- The arrow keys in a table no longer put the caret between cells.
- Pasting after a code at the end of a paragraph: text that starts with a blank line goes into a new paragraph. Before, it stuck to the code — `TASK@1a2b3c4d5eText`.
- A code followed directly by a letter or a digit gets a space on save. Glued, it stopped reading as a code.
- Bold and italic around a code stay one run. Before, every save split `**bold CODE text**` into `**bold** CODE **text**`.
- A file dropped outside an upload place no longer makes the browser open it instead of the app.
- A `file:///…` path from a drag is no longer typed into the text.
