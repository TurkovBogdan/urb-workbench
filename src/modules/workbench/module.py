"""The ``workbench`` module — everything the agent sees, and nothing the data needs.

**Level 3.** Two surfaces sit on one set of data, and they are split by level: a domain module
(``workspace``, ``notes``, ``tasks``) owns its rows, its rules — what may and may not happen to
them (``rules.py``) — and the person's HTTP API; this module owns what the agent sees: tool names
and arguments, answers, refusal texts, the server instructions, the skills. It imports the
modules below, they never import it — ``tests/apps/test_python_layer_boundaries.py`` holds that.

A new domain arrives here with its own tools and its own handlers for the shared methods
(``content_*``, ``delete``, ``interface_open``, the workspace fence) — registered by code prefix,
without touching a neighbour's domain module.

No tables, no migrations, no HTTP routes: the module is the servers — plus the lookup of
``FILE@`` / ``IMAGE@``, which only this module can answer (``lookup.py``). Its place is
last in ``build_modules``, after every module whose data it serves; the core mounts its servers
after every ``configure()``, so the order is a statement of dependency, not a requirement of the
mount.

**Two servers.** ``workbench`` (``server.py``) — workspaces and the work inside them; ``research``
(``research/``) — the registry of researches, urb-research's surface over the ``research`` module,
bound to no workspace. Each has its own tools, instructions and skills, and none of the first's
shared registries knows a research type.

**The application's only MCP token resolver is here** (``auth.py``): ``mount_mcp_servers`` takes
exactly one for the whole application, and the gate belongs with the servers it guards — both.
"""

from __future__ import annotations

from typing import ClassVar

from fastapi import FastAPI

from src.core.config import Config
from src.core.module import Module
from src.modules.core_lookup import LookupType, register_type
from src.modules.core_storage_upload.services.requests import register_upload_answer
from src.modules.llm_providers.tools.source import register_tool_source
from src.modules.tasks.constants import FILE_CODE_PREFIX
from src.modules.workbench.auth import resolve_mcp_token
from src.modules.workbench.chat_tools import InstallationMcpTools
from src.modules.workbench.entities.file import IMAGE_CODE_PREFIX
from src.modules.workbench.files.answers import upload_answer
from src.modules.workbench.lookup import file_preview
from src.modules.workbench.research.server import research_mcp_server
from src.modules.workbench.server import mcp_server

# A file is looked up under both words a text writes it with — a link and a picture — and the
# answer comes back under the word that was asked. Only this module reads both binding tables.
LOOKUP_TYPES = (
    LookupType(FILE_CODE_PREFIX, file_preview),
    LookupType(IMAGE_CODE_PREFIX, file_preview),
)


class WorkbenchModule(Module):
    name: ClassVar[str] = "workbench"
    description: ClassVar[str] = (
        "The agent surface: the workbench MCP server over workspaces, notes and tasks, and the "
        "research MCP server over researches."
    )
    # The values are FUNCTIONS, not built servers: the dict is declared at module import, and an
    # instance here would drag ``fastmcp`` into every process, the worker included. A connection
    # that names no server opens ``workbench`` (``apps/app/mcp_stdio.py``).
    mcp_servers = {"workbench": mcp_server, "research": research_mcp_server}
    # ``staticmethod`` is mandatory: access through an instance (``m.mcp_token_resolver``) would
    # bind the function as a method and pass ``self`` first.
    mcp_token_resolver = staticmethod(resolve_mcp_token)

    def configure(self, app: FastAPI, config: Config) -> None:
        """Answer for ``FILE@`` and ``IMAGE@`` in the lookup; word the answer to the PUT that
        completes an upload ``attach_file`` asked for (``files/answers.py``); give the chats of
        ``llm_providers`` the installation's MCP servers as their tools (``chat_tools.py``)."""
        for kind in LOOKUP_TYPES:
            register_type(kind)
        register_upload_answer(upload_answer)
        register_tool_source(InstallationMcpTools(config))


__all__ = ["LOOKUP_TYPES", "WorkbenchModule"]
