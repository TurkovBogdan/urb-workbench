"""The ``research`` server as a client sees it — pinned against a committed snapshot.

The same guard as ``tests/modules/workbench/test_surface_snapshot.py``, for the second server: a
connected client caches tool schemas at connect time, so a renamed argument, a reworded refusal in a
description or a field dropped from an answer breaks it while the write still lands. The whole
listing — every tool with its name, description, input and output JSON schema, the resource
templates and the server instructions — is compared with ``research_surface.json`` as a whole, and
so are the refusals the tools give by the code's TYPE or an argument's form alone, before anything
is read. The server version is left out: it follows the release number.

A deliberate change to the surface regenerates the file:
``UPDATE_SURFACE_SNAPSHOT=1 uv run pytest tests/modules/workbench/research/test_surface_snapshot.py``,
and the diff of the JSON is what gets reviewed.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest
from fastmcp import Client
from fastmcp.server.middleware import Middleware

from src.core.mcp.context import McpServerContext
from src.modules.workbench.research.server import research_mcp_server

pytestmark = pytest.mark.pure

SNAPSHOT = Path(__file__).with_name("research_surface.json")

# urb-research's thirty, in its order of registration: an agent that knew that server finds every
# tool where it was. ``move``, which urb-research did not have, stands next to ``delete``.
URB_RESEARCH_TOOLS = [
    "group_create",
    "group_list",
    "group_get",
    "group_update",
    "research_create",
    "research_get",
    "research_list",
    "research_update",
    "query_search_run",
    "query_search_list",
    "area_create",
    "areas_list",
    "area_get",
    "area_update",
    "sources_list",
    "sources_refetch",
    "source_get",
    "source_review",
    "note_create",
    "notes_list",
    "note_get",
    "note_update",
    "body_set",
    "body_replace",
    "body_set_section",
    "body_add",
    "delete",
    "move",
    "skills_list",
    "skill_get",
    "interface_open",
]

_HASH = "0" * 10

# Refusals given before any row is read — by a code's type word, or an argument's form. Their
# wording is assembled from what each tool dispatches on, so it is pinned with the schemas.
_REFUSAL_CALLS = (
    ("delete", {"code": f"RESEARCH_SOURCE@{_HASH}"}),
    ("delete", {"code": f"WEB_PAGE@{_HASH}"}),
    ("delete", {"code": f"TASK_GROUP@{_HASH}"}),
    ("delete", {"code": f"TASK_NOTE@{_HASH}"}),
    ("delete", {"code": _HASH}),
    ("interface_open", {"code": f"TASK@{_HASH}"}),
    ("body_set", {"code": f"RESEARCH_QUERY@{_HASH}", "text": "x"}),
    ("body_set", {"code": f"TASK_NOTE@{_HASH}", "text": "x"}),
    ("body_replace", {"code": f"RESEARCH@{_HASH}", "find": "a", "text": "b", "mode": "every"}),
    ("body_add", {"code": f"RESEARCH@{_HASH}", "text": "x", "position": "before"}),
    ("body_add", {"code": f"RESEARCH@{_HASH}", "text": "x", "position": "sideways"}),
    ("sources_list", {"code": f"RESEARCH_SOURCE@{_HASH}"}),
    ("sources_list", {"code": f"RESEARCH_AREA@{_HASH}", "status": "pendng"}),
    ("query_search_list", {"code": f"RESEARCH_SOURCE@{_HASH}"}),
    ("sources_refetch", {"codes": []}),
    ("sources_refetch", {"codes": [f"RESEARCH_SOURCE@{_HASH}"] * 7}),
    ("source_review", {"source_code": f"RESEARCH_SOURCE@{_HASH}", "decision": "maybe", "relevance": 5}),
    ("source_review", {"source_code": f"RESEARCH_SOURCE@{_HASH}", "decision": "keep", "relevance": 11}),
    ("note_create", {"research_code": f"RESEARCH@{_HASH}", "kind": "bogus", "title": "N"}),
    ("research_get", {"research_code": f"RESEARCH_AREA@{_HASH}"}),
    ("group_get", {"group_code": f"TASK_GROUP@{_HASH}"}),
    ("note_get", {"note_code": f"TASK_NOTE@{_HASH}"}),
    ("move", {"codes": [], "research_code": f"RESEARCH@{_HASH}"}),
    ("move", {"codes": [f"RESEARCH_AREA@{_HASH}"] * 51, "research_code": f"RESEARCH@{_HASH}"}),
    ("move", {"codes": [f"RESEARCH_SOURCE@{_HASH}"], "research_code": f"RESEARCH@{_HASH}"}),
    ("move", {"codes": [_HASH], "research_code": f"RESEARCH@{_HASH}"}),
    ("move", {"codes": [f"RESEARCH_AREA@{_HASH}"], "research_code": f"RESEARCH_AREA@{_HASH}"}),
    # A retired word of the web search: named nothing, answered as a code that does not exist.
    ("interface_open", {"code": f"SEARCH@{_HASH}"}),
    # And a research's own word from before it took ``RESEARCH_``.
    ("delete", {"code": f"SOURCE@{_HASH}"}),
)


def _server():
    return research_mcp_server(McpServerContext(auth=None, audit=Middleware(), allowed_hosts=[]))


async def _surface() -> dict:
    async with Client(_server()) as client:
        tools = await client.list_tools()
        templates = await client.list_resource_templates()
        instructions = client.instructions
        refusals = []
        for name, arguments in _REFUSAL_CALLS:
            result = await client.call_tool(name, arguments, raise_on_error=False)
            refusals.append(
                {
                    "tool": name,
                    "arguments": arguments,
                    "refusal": "".join(block.text for block in result.content),
                }
            )
    # By alias — the listing as it travels: the SDK's models name their fields in snake_case and
    # keep the wire names (`inputSchema`, `outputSchema`) as aliases.
    return {
        "instructions": instructions,
        "tools": [
            tool.model_dump(mode="json", exclude_none=True, by_alias=True) for tool in tools
        ],
        "resource_templates": [
            template.model_dump(mode="json", exclude_none=True, by_alias=True)
            for template in templates
        ],
        "refusals": refusals,
    }


async def test_the_surface_matches_the_snapshot():
    surface = await _surface()
    if os.environ.get("UPDATE_SURFACE_SNAPSHOT"):
        SNAPSHOT.write_text(
            json.dumps(surface, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
    assert surface == json.loads(SNAPSHOT.read_text(encoding="utf-8"))


async def test_the_tools_keep_urb_research_s_order_with_move_after_delete():
    async with Client(_server()) as client:
        names = [tool.name for tool in await client.list_tools()]

    assert names == URB_RESEARCH_TOOLS


async def test_every_refusal_comes_before_the_database():
    """No database is opened here: a probe that slipped past its check would reach for one and
    pin that crash — or a success — as if it were the refusal."""
    async with Client(_server()) as client:
        for name, arguments in _REFUSAL_CALLS:
            result = await client.call_tool(name, arguments, raise_on_error=False)
            text = "".join(block.text for block in result.content)
            assert result.is_error, f"{name}{arguments} did not refuse"
            assert "init_database" not in text, f"{name}{arguments} reached the database"


async def test_no_agent_dto_leaks_its_prose_into_the_schema():
    """An agent DTO's docstring ends up in the tool schema and is paid for on every connection."""
    async with Client(_server()) as client:
        tools = await client.list_tools()
    for tool in tools:
        schema = tool.output_schema or {}
        assert "description" not in schema, f"{tool.name}: the response DTO carries a docstring"
        for name, nested in (schema.get("$defs") or {}).items():
            assert "description" not in nested, f"{tool.name}/{name}: a nested DTO has a docstring"
