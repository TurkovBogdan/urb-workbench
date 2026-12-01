# handbook

The module keeps handbooks — development rules that do not depend on a project — and mounts them
into the workspaces of the projects that follow them.

A handbook is a set of rules on one theme («Python backend», «Vue frontend»): a title, a line on
when to turn to it, the rules of working in it, and a tree of pages. The person creates handbooks
and mounts them; the agent reads the mounted ones as one canvas and, where the mount allows it,
writes the pages and edits the handbook's root page.

## Responsibility

Four entities:

| Entity | Table | Code | What it is |
| --- | --- | --- | --- |
| Handbook | `handbook` | `HANDBOOK@` | the root: `segment`, `title`, `description` («when to turn to it»), `body` (the rules of working in it) |
| Page | `handbook_page` | `HANDBOOK@` | a page of the tree: text and children, like a page in Notion; no folder/document flag |
| Mount | `handbook_mount` | — | a handbook's entry in a workspace: its place in the workspace's order, `enabled` (switched on), `agent_can_edit` |
| Page file | `handbook_file` | `FILE@` (the storage's code) | a file of `core_storage` a page holds: `title`, `description` (256 each, optional), `sort`; the holder is a page, never a handbook |

A handbook and a page share one prefix: the agent reaches both by one code, and a fresh code is
checked against both tables (`crud/code.py`). A path (`python/test/factories`) is the handbook
segment plus the pages' segments; it is never stored, so a rename or a move rewrites one row.

## The service

What both surfaces build on — the person's HTTP API and the agent's tools in `workbench`. A broken
rule is a `ValueError` naming the rule and the numbers, raised before anything is written; a
missing row is `None` / `False`.

| File | Operations |
| --- | --- |
| `crud/handbook.py` | `handbook_create` / `get` / `get_by_segment` / `list` / `update` / `delete` / `restore` — a segment unique among live handbooks; a restore is refused while the segment is taken |
| `crud/mount.py` | `mount_add` / `remove` (switch on / off — the row and its place stay) / `set_agent_can_edit` / `reorder` / `get` / `list` / `workspace_handbooks` — the workspace's order covers every handbook, switched on or not, and a switch never moves one; `mount_get` is the visibility check, `mount_list` the canvas |
| `crud/page.py` | `page_create` / `get` / `update` (fields, segment, `parent_code` move, `after_code` place) / `delete` (`with_branch`) / `restore` |
| `crud/read.py` | `resolve` (code or path in a workspace's canvas), `children_of` (with counts), `subtree`, `search` |
| `crud/file.py` | the binding rows: `handbook_file_check` / `create` / `get` / `list` / `list_by_file` / `pairs` / `update` / `reorder` / `delete`, `handbook_files_take` (inside a deletion's transaction) |
| `files.py` | a page's files: `handbook_file_attach_spooled` (a file `core_storage_upload` spooled) / `_existing`, `handbook_file_detach`, `handbook_file_retitle`, `handbook_file_views` — the storage step and the row step in two transactions, under the page's lock |
| `file_holders.py` | `HANDBOOK@` of a page as the holder an upload goes to (`core_storage_upload`: the check before the body, the attach, the list row as the answer) |
| `file_owner.py` | the page as a storage owner, `("HANDBOOK", <page code>, "")`, its file lock `page_files_lock`, and releasing it after a commit |
| `reconcile.py`, `tasks/file_owners_task.py` | the hourly reconciliation of the pages' storage owners with the binding rows |
| `rules.py` | the segment format, the depth limit, `agent_may_write` — one answer for both surfaces |

The tree rules the service holds: the parent is live and in the same handbook; a move into another
handbook carries the whole branch over, its deleted rows too, so their restore lands there (the
person's move — the agent's `handbook_update` stays within one handbook); a move never puts a page
under its own branch; four levels at most (`handbook / page / page / page`), a moved branch
counted whole; a segment free among live siblings. A page with live children is deleted only with
its branch, under one mark that its restore follows. Structural writes serialise: `BEGIN
IMMEDIATE` on SQLite, plus one `pg_advisory_xact_lock` on PostgreSQL.

Reads see a workspace's canvas only — the live handbooks mounted there. Search folds case in
Python: SQLite's `lower()` is ASCII-only. The person's pages also read one handbook whole, mounted
or not (`handbook_branch`, `page_node`).

A page's files go to the storage `public`, held by the page. The storage is never called from
inside a `write_scope` of ours — its own write transaction would wait on SQLite's lock — so a file
is attached in two steps: the checks, the storage, then the row; a refused row gives the owner
back. Every file operation of a page runs under the page's lock (`page_files_lock`), so an attach
and a detach of one page cannot interleave between those steps. The same bytes again: a page
holding the file refuses and nothing changes; a page whose binding stayed while the file manager
deleted the file gets it back, and the answer is that binding. A file of a store other than
`public` is refused (`handbook.file.foreign_store`), and so is a title edit of a file the list
hides. A soft deletion of a page or a handbook keeps the files for the restore: neither a deleted
page nor a page of a deleted handbook takes, re-titles, reorders or gives up a file
(`handbook.handbook.deleted`). The CRUD's hard deletions, which no surface reaches, take the
binding rows and release the owners after the commit.

A failure between such a commit and its release leaves a live owner with no row. The scheduled
task `handbook.file_owners` (hourly, `30 * * * *`, `reconcile.py`) releases those owners, under the
page's lock and after looking for the row again; a row whose file is live and whose owner is not
is logged as a warning and left as it is. A workspace's final deletion takes no page — pages
belong to a handbook, and the cascade from `workspaces` reaches only the mounts — so the module
registers no purge hook.

## HTTP API

`api.py`, zone `internal`, prefix `/handbook`:

| Route | What |
| --- | --- |
| `GET/POST /handbooks`, `GET/PUT/DELETE /handbooks/{code}`, `POST /handbooks/{code}/restore` | handbooks |
| `GET /handbooks/{code}/tree`, `GET /handbooks/{code}/trash` | a handbook and its whole tree; its bin |
| `POST /pages`, `GET/PUT/DELETE /pages/{code}` (`?branch=true`), `POST /pages/{code}/move`, `POST /pages/{code}/restore` | pages |
| `GET /pages/{code}/files`, `PATCH/DELETE /pages/{code}/files/{file}`, `PUT /pages/{code}/files/order` | a page's files: the list, title and description, detaching, the whole order |
| `GET /workspaces/{workspace}/tree`, `GET …/search`, `GET/POST …/mounts`, `PATCH/DELETE …/mounts/{code}`, `GET …/handbooks`, `POST …/handbooks/{code}/reorder` | the canvas of a workspace and its order |
| `GET /handbooks/{code}/export`, `POST /transfer/…` | the `.uhdb` archive — `transfer/api.py` |

A foreign code — 400; no row — 404 with a code; a deleted row asked to change — 409 with a code; a
broken tree rule — 409 with the service's text. A page with children asked to go alone answers
409 `handbook.page.has_children` with the children in `params`. The codes are translated in
`web/src/features/handbook/locales`.

The person's upload is not here: it is `POST /storage/upload?holder=HANDBOOK@<page>` of
`core_storage_upload`, which asks this module through `file_holders.py`. Its refusals keep this
module's codes — 400 `handbook.file.holder_is_handbook`, 404 `handbook.page.not_found`, 409
`handbook.page.deleted` / `handbook.handbook.deleted`, 409 `handbook.file.already_attached` with
`file`, `name`, `type` in `params` — and the answer is the row of the page's list.

## Boundaries: what is not here

No agent surface. The `handbook_*` tools, the `HANDBOOK@` handlers of `content_*` / `delete` /
`interface_open` and every refusal text an agent reads belong to `workbench`.

A handbook page is not a task note: it lives in a tree and is reached by path, a task note has
neither. Moving a handbook page into a task or into project documentation is a new record with a
new code.

Project documentation — the description of one project — is not a handbook either: it belongs to
one workspace and is designed separately.

## Which way the dependency points

**Level 2**: on `workspace` (a mount names a workspace), the core and the platform modules
`core_storage` (its `services/`, `dto.py`, `errors.py` only) and `core_storage_upload` (its
holder registry). `workbench` builds on it.
`tests/apps/test_python_layer_boundaries.py` holds the levels.

## Storage

| Table | Keys and indexes | Revision |
| --- | --- | --- |
| `handbook` | PK `code`; `ux_handbook_segment` — unique among live rows | `hbm_001_handbook` |
| `handbook_page` | PK `code`; FK `handbook_code`, `parent_code` (both `CASCADE`); `ck_handbook_page_not_own_parent`; `ux_handbook_page_parent_segment`, `ux_handbook_page_top_segment` — a segment unique among live siblings; `ix_handbook_page_parent_sort`, `ix_handbook_page_handbook_sort` | `hbm_002_handbook_page` |
| `handbook_mount` | PK (`handbook_code`, `workspace_code`), both FK `CASCADE`; `ix_handbook_mount_workspace_sort`; `enabled` | `hbm_003_handbook_mount` |
| `handbook_file` | PK (`page_code`, `file_code`); FK `page_code` → `handbook_page`, `file_code` → `core_storage_file`, both `CASCADE`; `ix_handbook_file_file_code` | `hbm_004_handbook_file` |

Segment uniqueness among siblings takes two partial indexes: a plain
`UNIQUE (parent_code, segment)` does not compare `NULL` with `NULL` on either provider, so the top
level gets its own index by handbook. A soft-deleted row frees its segment.

The chain opens with `cxm_001`–`cxm_005`, the revisions of the module's former name, moved here as
they were: their ids sit in `alembic_version` of every installation, and a fresh one still builds
their tables. `hbm_001`–`hbm_004` create the four tables, `hbm_005_handbook_data` moves the rows
over, `hbm_006_file_owner_type` retypes the storage owners of the pages' files,
`hbm_007_interface_keys` renames the navigation's keys in `core_interface_settings`, and
`hbm_008_drop_old_tables` drops the old tables. The two revisions outside the module do nothing on
a database without the other module's table yet: those tables come from the heads of their own
chains, and a `depends_on` may not point at a head.

`cxm_003` depends on `wkm_001_workspaces` and `cxm_005` on `csm_001_files` — the revisions
creating the FK targets, not the heads of their chains: a dependency on a head breaks the overlap
check. The `hbm_*` revisions come after them in the chain and need no `depends_on` of their own.

`sort` — higher is higher up, 500 by default, step 5, as in `tasks`.

Every write goes through the ORM, so the change feed sees it: `handbook.handbook`,
`handbook.page` (refs — the handbook and the parent), `handbook.mount` (ref — the workspace),
`handbook.file` (id — `FILE@`, ref — the page).

## Contents

| File | What it holds |
| --- | --- |
| `module.py` | The declaration: name, migrations, the `internal` router at `/handbook`, the feed entities |
| `api.py` | HTTP for the person's pages |
| `dto.py` | `HandbookRow`, `PageRow` (with its path), `TreeNode`, `MountRow`, `PageFileRow` |
| `errors.py` | Refusal codes, translated in `web/src/features/handbook/locales`; `HandbookRuleError` carries one |
| `models/` | The ORM rows: `Handbook`, `HandbookPage`, `HandbookMount`, `HandbookFile` |
| `crud/` | The service — see above; `crud/code.py` — a fresh code, free in both tables |
| `files.py`, `file_owner.py` | A page's files: attaching through the storage, detaching, the owner |
| `rules.py` | What a tree may hold |
| `text.py` | `fit` — the length limit, refusing with the numbers |
| `codes.py` | Code generation and the `HANDBOOK@` boundary prefix |
| `constants.py` | Code length, field sizes, list positions |
| `transfer/` | The `.uhdb` archive: export, the plan of an import and its apply |
