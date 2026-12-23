"""The two surfaces of research's contracts: the agent's (here) and the interface's (``research.dto``).

What the agent sees is held tight, and the border runs by name: a class prefixed ``Agent`` is
returned by the research server's tools and by nobody else; everything in ``research.dto`` belongs
to the pages. The rule rests on an agreement, so it is checked here: drifted, it leaks quietly —
the agent starts getting fields nobody showed it, and nobody notices at once.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import get_args

import pytest
from pydantic import BaseModel

from src.modules.research import dto as web_dto
from src.modules.workbench.research import dto

pytestmark = pytest.mark.pure

TOOLS_SRC = Path(dto.__file__).parent / "tools"

# The way up belongs to a page, not to the artifact: the agent knows where in the tree it works.
WAY_UP_FIELDS = {"research_code", "research_title", "area_code", "area_title"}

# The one exception, and only where the reason above does not hold: a list the agent may ask one
# level up lies mixed across children, and there the parent's code is not the way up but the one
# way to tell them apart.
CROSS_LEVEL_KEYS = {"AgentSourceQueryScan": {"area_code"}}

# What exactly the agent gets from the contracts cut down for it. A field set here is a promise,
# not a detail: an extra field costs the agent context in every session, a missing one silently
# takes an action away — and both are visible only from here.
AGENT_SHAPES = {
    dto.AgentGroupCreated: {"code"},
    dto.AgentGroupScan: {"code", "title", "description", "updated_at"},
    dto.AgentResearchCreated: {"code"},
    dto.AgentResearchScan: {"code", "title", "description", "group_code", "group_name"},
    dto.AgentResearchRow: {"code", "title", "description", "group_code", "group_name", "updated_at"},
    dto.AgentResearchDetail: {
        "code",
        "title",
        "description",
        "group_code",
        "group_name",
        "body",
        "areas",
        "notes",
        "updated_at",
    },
    dto.AgentAreaCreated: {"code"},
    dto.AgentAreaScan: {"code", "title", "description"},
    dto.AgentAreaDetail: {
        "code",
        "title",
        "description",
        "objective",
        "scope",
        "expectations",
        "body",
        "updated_at",
    },
    dto.AgentNoteCreated: {"code"},
    dto.AgentNoteScan: {"code", "kind", "title", "description"},
    dto.AgentNoteDetail: {"code", "kind", "title", "description", "body", "updated_at"},
    dto.AgentSourceQueryScan: {"code", "area_code", "query", "status", "error"},
    dto.AgentSourceQueryRun: {"code", "status", "error", "sources"},
    dto.AgentSourceDocumentScan: {"code", "status", "url", "title", "error", "retry_at"},
    dto.AgentSourceDocumentRow: {"code", "status", "url", "title", "error", "retry_at", "note", "relevance"},
    dto.AgentSourceDocumentReviewed: {"code", "status"},
    dto.AgentSourceDocumentDetail: {
        "code",
        "status",
        "url",
        "title",
        "error",
        "retry_at",
        "summary",
        "note",
        "relevance",
        "body",
        "updated_at",
    },
    dto.AgentSkippedCode: {"code", "reason"},
    dto.AgentSourcesRefetched: {"sources", "skipped"},
    dto.AgentBodySet: {"code", "length"},
    dto.AgentBodyReplaced: {"code", "replaced", "edits"},
    dto.AgentBodySectionSet: {"code", "removed", "removed_length", "stopped_at"},
    dto.AgentBodyAdded: {"code", "edit"},
    dto.AgentMovedArea: {"code", "from_research_code", "searches", "sources"},
    dto.AgentMovedNote: {"code", "from_research_code"},
    dto.AgentMoved: {"areas", "notes", "unchanged"},
}


def _agent_models() -> list[tuple[str, type[BaseModel]]]:
    return [
        (name, value)
        for name, value in vars(dto).items()
        if name.startswith("Agent") and isinstance(value, type) and issubclass(value, BaseModel)
    ]


def _web_model_names() -> set[str]:
    """The pages' contracts — every model ``research.dto`` declares itself."""
    return {
        name
        for name, value in vars(web_dto).items()
        if isinstance(value, type)
        and issubclass(value, BaseModel)
        and value.__module__ == web_dto.__name__
    }


def _nested_models(model: type[BaseModel]) -> list[type[BaseModel]]:
    """The contracts nested in a model's fields — directly and as list items."""
    nested = []
    for field in model.model_fields.values():
        for candidate in (field.annotation, *get_args(field.annotation)):
            if isinstance(candidate, type) and issubclass(candidate, BaseModel):
                nested.append(candidate)
    return nested


def test_every_agent_contract_is_pinned():
    """The walk itself: were the classes no longer found, every rule below would pass in silence."""
    assert {model for _, model in _agent_models()} == set(AGENT_SHAPES)


@pytest.mark.parametrize("model,fields", AGENT_SHAPES.items(), ids=lambda v: getattr(v, "__name__", ""))
def test_agent_shape_is_pinned(model: type[BaseModel], fields: set[str]):
    assert set(model.model_fields) == fields


@pytest.mark.parametrize("name,model", _agent_models(), ids=lambda v: v if isinstance(v, str) else "")
def test_agent_contract_hides_the_way_up(name: str, model: type[BaseModel]):
    leaked = WAY_UP_FIELDS & set(model.model_fields) - CROSS_LEVEL_KEYS.get(name, set())
    assert not leaked, f"{name}: the agent contract carries the page's fields {sorted(leaked)}"


@pytest.mark.parametrize("name,model", _agent_models(), ids=lambda v: v if isinstance(v, str) else "")
def test_agent_contract_nests_only_agent_contracts(name: str, model: type[BaseModel]):
    """Nesting is the second road a page's contract takes to the agent: the tool's name stays the
    agent's, while a list inside the answer arrives as the interface's."""
    leaked = [n.__name__ for n in _nested_models(model) if not n.__name__.startswith("Agent")]

    assert not leaked, f"{name}: nests the interface's contracts {sorted(leaked)}"


def test_no_tool_takes_a_web_contract():
    """No research tool returns a page's contract — neither a detail with the way up nor a row of
    a list: a shared contract grows for a column of a table, and the agent pays for each."""
    for path in sorted(TOOLS_SRC.glob("*.py")):
        source = path.read_text(encoding="utf-8")
        for name in _web_model_names():
            assert not re.search(rf"(?<![A-Za-z]){name}\b", source), f"{path.name}: {name}"


def test_a_code_goes_out_with_its_type_word_and_comes_in_bare():
    scan = dto.AgentSourceQueryScan(code="AAAAAAAAAA", area_code="BBBBBBBBBB", query="q", status="done")

    assert scan.model_dump(mode="json") == {
        "code": "RESEARCH_QUERY@AAAAAAAAAA",
        "area_code": "RESEARCH_AREA@BBBBBBBBBB",
        "query": "q",
        "status": "done",
        "error": None,
    }
    assert scan.model_dump()["code"] == "AAAAAAAAAA"
