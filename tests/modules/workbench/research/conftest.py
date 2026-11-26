"""Fixtures for the ``research`` server's tests: its tables, its server, stub engines for the web.

``db`` overrides the parent's: the research server reaches ``research``'s tables and the
content_search tables its sources point at — a source is a page of content_search, a search run
fills them — plus the ``core_connectors`` access table, which the fetch routes of a run or a refetch
look up. None of ``workbench``'s own tables is needed: researches are not bound to workspaces.

``mcp`` / ``call`` bring the ``research`` server up in-memory, and tools are called exactly as the
agent sees them (``@`` prefixes in codes, DTOs, ``ToolError`` on a refusal). ``engines`` — a stub
search engine and a stub fetch engine as content_search's choice — and the cleared access store are
the domain tests' own fixtures (``tests/modules/research/conftest.py``), so a run or a page here is
shaped exactly as it is there.
"""

from __future__ import annotations

import pytest
from fastmcp import Client
from fastmcp.server.middleware import Middleware

from src.core.config import Config
from src.core.database import close_database, init_database
from src.core.database.runtime import Base
from src.core.mcp.context import McpServerContext
from src.modules.workbench.research.server import research_mcp_server

# Fixtures, not helpers: a conftest offers whatever fixture its namespace holds.
from tests.modules.research.conftest import _clear_access_store, engines  # noqa: F401

# A code no row holds: ten hex, the form every code has.
MISSING = "0" * 10


@pytest.fixture
async def db(config: Config):
    engine = await init_database(config)
    import src.modules.content_search.models  # noqa: F401 — the pages and runs a source points at
    import src.modules.core_connectors.access.model  # noqa: F401 — the connections of a fetch route
    import src.modules.research.models  # noqa: F401 — the module's tables

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    try:
        yield engine
    finally:
        await close_database()


@pytest.fixture
async def mcp(db):
    """The ``research`` MCP server in-memory: auth off, audit a no-op."""
    server = research_mcp_server(McpServerContext(auth=None, audit=Middleware(), allowed_hosts=[]))
    async with Client(server) as client:
        yield client


@pytest.fixture
def call(mcp):
    """Call a tool and return ``structured_content``. A refusal → ``ToolError``."""

    async def _call(name: str, **args):
        return (await mcp.call_tool(name, args)).structured_content

    return _call
