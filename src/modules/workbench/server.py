"""The ``workbench`` MCP server — one server per installation: workspaces and the work inside them.

The whole server is this module's: every tool (``tools/``, ``content/``), the instructions below,
the skills. It is assembled here, a level above every domain module it serves, so it can reach
all of them and none of them has to know it exists.

``mcp_server(ctx)`` is the builder (``McpServerBuilder``), placed in
``WorkbenchModule.mcp_servers["workbench"]``. The ``make_mcp_server`` import (→ ``fastmcp``) is
DEFERRED into the function body: the dict declaration in ``module.py`` references the function
without calling it, → ``build_modules()`` does not pull in the fork. Tool files hold ``FastMCP``
only under ``TYPE_CHECKING``.

**The token resolver** is declared by this module (``auth.py``, a stub until there is an auth
module): ``mount_mcp_servers._collect_resolver`` requires exactly one provider for the whole
application. Declare a second one anywhere and mounting fails for everyone.

**The active workspace.** The server tracks it per connection, not per process — how and why is
in ``session.py``. For the author of a new tool the rule is short: a tool must not take a
workspace argument; instead it calls ``require_active()``, or ``require_scope(prefix, bare)`` if
the tool accepts an entity code that could belong to another workspace (``scope.py``).

**The order of registration is the order of the tool list** a client sees — pinned with every
schema in ``tests/modules/workbench/workbench_surface.json``.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from src.modules.workbench.content import register as _register_content
from src.modules.workbench.resources import register as _register_resources
from src.modules.workbench.tools.delete import register as _register_delete
from src.modules.workbench.tools.file import register as _register_file
from src.modules.workbench.tools.group import register as _register_group
from src.modules.workbench.tools.handbook import register as _register_handbook
from src.modules.workbench.tools.interface import register as _register_interface
from src.modules.workbench.tools.journal import register as _register_journal
from src.modules.workbench.tools.skill import register as _register_skill
from src.modules.workbench.tools.stage import register as _register_stage
from src.modules.workbench.tools.task import register as _register_task
from src.modules.workbench.tools.task_note import register as _register_task_note
from src.modules.workbench.tools.workspace import register as _register_workspace

if TYPE_CHECKING:
    from fastmcp import FastMCP

    from src.core.mcp import McpServerContext

_INSTRUCTIONS = (
    "Workbench MCP server — the developer's own workspaces and the work inside them.\n\n"
    "WORKSPACE FIRST. Everything here lives inside a workspace, and nothing reads across "
    "workspaces: it is what keeps work apart from personal, one client apart from another. This "
    "session works in exactly one, and no tool takes it as an argument — you set it once. If a "
    "tool answers that nothing is bound yet, call workspaces_list() to see what exists and "
    "workspace_use(workspace_code) to pick one. Some connections are already configured with a "
    "workspace; workspaces_list() marks the active one either way.\n"
    "The binding is yours alone — a second agent working elsewhere does not move it, and it "
    "lasts as long as this connection.\n"
    "Once the workspace is set, read handbook_index before any work: it lists the development "
    "rules mounted here (HANDBOOKS below).\n\n"
    "CODES. Every entity has a code that says what it is — WORKSPACE@ (a workspace), TASK_GROUP@ "
    "(a standing theme inside one), TASK@, TASK_STAGE@ (a step of a task's plan), TASK_JOURNAL@ "
    "(a journal entry), TASK_NOTE@ (a task note — a document written at a task), HANDBOOK@ (a "
    "handbook or a page in one), FILE@ (a file attached to a task or a handbook page; IMAGE@ is "
    "the same code where a text shows it as a picture). Pass a code back whole, exactly as you "
    "received it; never invent one. A word no part of this installation uses names nothing: "
    "every tool answers such a code as one that does not exist. A code from "
    "another workspace is refused by name rather than acted on quietly — that refusal means you "
    "are in the wrong workspace, not that the entity is missing.\n\n"
    "ANSWERS ABOUT THE WORK NAME THEIR WORKSPACE. Read it. It is the only way to notice that "
    "you are working in the wrong one: a list of someone else's tasks looks exactly like a list "
    "of tasks. handbook_index, handbook_get and handbook_tree do not name it — they read what is "
    "mounted into the active one.\n\n"
    "HOW WORK IS SHAPED. Three depths, and each adds one way of working. `simple` — a title, "
    "a goal and the context, often a job for a person. `standard` — plus the rest of the brief "
    "(constraints, criteria of done), your work in three fields — the plan you write after "
    "reading the code, the progress diary you keep along the way, the result you write at "
    "hand-over — and a journal of decisions, findings and facts. `extended` — plus STAGES: the "
    "plan broken into "
    "steps, each with its own state and its own evidence. Stages are what separates extended from "
    "standard, and they earn their keep only when the work outlasts one sitting; a standard task "
    "refuses them and says so.\n"
    "The brief is yours to fill in and correct on any task, including one a person set — when you "
    "change theirs, say what and why in a decision entry. The verdict on whether the work is "
    "accepted is never yours: write what you did in `result`, then hand over at in_review.\n\n"
    "THE LAYOUT IS THEIRS, THE HANDS ARE YOURS. Groups are how the person sees their own work, "
    "and you can make and re-word them — on request. Make one when they ask for it, not because "
    "the backlog looks untidy to you: three themes they recognise beat seven you invented. "
    "Deleting a group stays theirs, because undoing it is theirs.\n\n"
    "HANDBOOKS. Development rules that do not depend on the project — «Python backend», «Vue "
    "frontend». A handbook's root page holds the rules of working in its area, a tree of pages "
    "below it the details, at most four levels deep. The person mounts handbooks into a "
    "workspace; together they are one canvas, and a path starts with a handbook segment: "
    "/python/test/fixtures. The way through it: handbook_index — each handbook says when to turn "
    "to it; before work a handbook covers, its root with handbook_get, and follow its rules; then "
    "the pages that bear on the work — handbook_tree to find your bearings, handbook_search by "
    "words, handbook_get for the text. You write pages and the root page, and only where "
    "handbook_index shows the handbook editable — when the work settles something that holds "
    "beyond this task. Creating, deleting and mounting a handbook stay the person's.\n\n"
    "SKILLS. This server carries its own reference material — how it expects a brief, a plan "
    "and a journal to be written, and what its interface actually renders. skills_list() names "
    "what is available; skill_get(name, section?) returns it. Read skill_get('task-brief') "
    "before writing a brief, skill_get('task-plan') before planning and skill_get('markdown') "
    "before putting a file or a diagram into a text: those are conventions of this app, not "
    "things to infer.\n\n"
    "TOOLS. Space: workspaces_list, workspace_use. Layout: groups_list, group_create, "
    "group_update, tasks_regroup. Work: tasks_list, task_get, "
    "task_create, task_update, task_status. Plan: stage_add, stage_update, stage_close. "
    "Journal: journal_add, journal_resolve, journal_list. Task notes — planning material: "
    "schemas, option breakdowns, concepts the plan rests on, shown under the plan, on a task of "
    "any type; substantial documents, never a few paragraphs (those go into the plan or the "
    "journal); written at any stage of the work, and always when the user asks for one: "
    "task_note_add, task_note_get, task_note_update; task_get lists them without text. "
    "Handbooks: handbook_index, handbook_get, handbook_tree, handbook_search, handbook_add, "
    "handbook_update. "
    "Files — a screenshot of the work, a diagram, a document: attach_file(holder code, path) "
    "puts one on a TASK@, TASK_NOTE@, TASK_STAGE@ or handbook page and gives the code to put into "
    "a text — IMAGE@ shows the picture, FILE@ a link. A file is in a task once; TASK_NOTE@ and "
    "TASK_STAGE@ mark where it came in. file_get reads what a file is and where to get it; the "
    "resource workbench://file/{code} shows it to you; task_get and handbook_get list a holder's "
    "files. CONTENT — the long markdown fields — is "
    "edited by content_set / content_replace / content_set_section / content_add, addressed by "
    "the entity code and the field: TASK@ context, and from `standard` up constraints, "
    "criteria, plan, progress, result; TASK_STAGE@ body; TASK_JOURNAL@ body; TASK_NOTE@ body; "
    "HANDBOOK@ body (a page, or the root page's rules). None of them "
    "echoes the text you sent: content_replace "
    "and content_add answer with the SEAM of the edit, content_set_section with what it CUT, "
    "content_set with the new length. Plus delete(code), one door for every type — for a "
    "FILE@ it takes the file out of its place — and interface_open(code) to put something on "
    "the user's screen."
)


def mcp_server(ctx: "McpServerContext") -> "FastMCP":
    """Build the ``workbench`` MCP server: workspaces (the module below) + the work inside them."""
    from src.core.mcp import make_mcp_server

    mcp = make_mcp_server("workbench", _INSTRUCTIONS, ctx)
    _register_workspace(mcp)
    _register_group(mcp)
    _register_task(mcp)
    _register_stage(mcp)
    _register_journal(mcp)
    _register_task_note(mcp)
    _register_handbook(mcp)
    _register_file(mcp)
    _register_content(mcp)
    _register_delete(mcp)
    _register_skill(mcp)
    _register_interface(mcp)
    _register_resources(mcp)
    return mcp


__all__ = ["mcp_server"]
