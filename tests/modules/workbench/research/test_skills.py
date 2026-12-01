"""research server: its own skill catalogue — ``body-markup`` and ``mermaid`` — and the pointers to it.

The catalogue is read by the module's shared ``SkillCatalogue``; the ``workbench`` server keeps its
own four, untouched. The texts are this app's: the code words are the server's, and what they say
of the renderer is what the interface does — the pill of a code shows the code, a code span holding
one code still links. A skill that drifted from the renderer is worse than none: the agent trusts it.
"""

from __future__ import annotations

import re

import pytest
from fastmcp.exceptions import ToolError

from src.modules.workbench.research.tools.skill import RESEARCH_SKILLS
from src.modules.workbench.services.skills import list_skills as workbench_skills

BODY_MARKUP = "body-markup"


def _every_text() -> dict[str, str]:
    """Every file of the catalogue: ``skill`` or ``skill/section`` → its text."""
    texts = {}
    for skill in RESEARCH_SKILLS.list_skills():
        texts[skill.name] = RESEARCH_SKILLS.read_skill(skill.name).text
        for section in skill.sections:
            texts[f"{skill.name}/{section}"] = RESEARCH_SKILLS.read_skill(skill.name, section).text
    return texts


@pytest.mark.pure
def test_the_catalogue_is_the_two_skills_with_their_sections():
    catalogue = {skill.name: skill for skill in RESEARCH_SKILLS.list_skills()}

    assert list(catalogue) == [BODY_MARKUP, "mermaid"]
    assert catalogue[BODY_MARKUP].sections == ["markdown", "references", "structure"]
    assert catalogue["mermaid"].sections == ["chart", "class", "er", "flowchart", "sequence", "state"]
    for skill in catalogue.values():
        assert skill.description.startswith("Read before"), skill.name


@pytest.mark.pure
def test_the_workbench_catalogue_stays_its_own():
    assert {skill.name for skill in workbench_skills()} == {"journal", "markdown", "task-brief", "task-plan"}


@pytest.mark.pure
def test_a_section_reads_alone_and_keeps_the_list_of_its_neighbours():
    section = RESEARCH_SKILLS.read_skill(BODY_MARKUP, "references")

    assert (section.section, section.text.splitlines()[0]) == ("references", "# References: codes as links")
    assert "markdown" in section.sections
    assert RESEARCH_SKILLS.read_skill(BODY_MARKUP, "").text == RESEARCH_SKILLS.read_skill(BODY_MARKUP).text


@pytest.mark.pure
@pytest.mark.parametrize("name", ["graphviz", "", "../../services", "/etc/passwd", "./body-markup"])
def test_an_unknown_or_path_shaped_name_is_refused_with_the_catalogue(name):
    with pytest.raises(ValueError, match=f"Unknown skill {name!r}. Available: body-markup, mermaid"):
        RESEARCH_SKILLS.read_skill(name)


@pytest.mark.pure
@pytest.mark.parametrize("section", ["tables", "../SKILL"])
def test_an_unknown_section_is_refused_with_the_sections(section):
    with pytest.raises(ValueError, match="Sections: markdown, references, structure"):
        RESEARCH_SKILLS.read_skill(BODY_MARKUP, section)


@pytest.mark.pure
def test_the_texts_speak_this_server_s_code_words():
    """A research group and a research note carry the module in their word here; ``TASK_GROUP@``
    and ``TASK_NOTE@`` are other entities of this app, a bare ``GROUP@`` or ``NOTE@`` names
    nothing, and a text teaching any of them would teach a refusal."""
    for name, text in _every_text().items():
        assert not re.search(r"(?<![A-Z_])(?:TASK_)?(?:GROUP|NOTE)@", text), name


@pytest.mark.pure
def test_the_references_say_what_the_pill_of_a_code_shows():
    """The renderer labels a pill with the code and shows the title in the hover card, and a code
    span holding one code is still a link (``web/src/components/markdown/shared/contracts.ts``)."""
    references = RESEARCH_SKILLS.read_skill(BODY_MARKUP, "references").text

    assert "pill that shows the code" in references
    assert "a span holding just the code is still a link" in references
    assert "never shown to the reader" not in references


@pytest.mark.pure
def test_the_mermaid_guide_names_the_section_editor():
    assert "body_set_section" in RESEARCH_SKILLS.read_skill("mermaid").text


@pytest.mark.db
async def test_skills_list_lists_both_skills_with_their_conditions(call):
    catalogue = (await call("skills_list"))["result"]

    assert [skill["name"] for skill in catalogue] == [BODY_MARKUP, "mermaid"]
    assert all(skill["description"] and "text" not in skill for skill in catalogue)


@pytest.mark.db
async def test_skill_get_returns_a_section(call):
    section = await call("skill_get", skill_name=BODY_MARKUP, section="structure")

    assert section["section"] == "structure"
    assert "Headings are the page outline" in section["text"]


@pytest.mark.db
async def test_skill_get_refuses_an_unknown_skill(call):
    with pytest.raises(ToolError, match="Unknown skill 'nope'. Available: body-markup, mermaid"):
        await call("skill_get", skill_name="nope")


@pytest.mark.db
async def test_every_tool_that_writes_a_body_points_at_the_skills(mcp):
    """The pointer has to stand where a body is written, or the agent never meets it."""
    writers = {
        tool.name: tool
        for tool in await mcp.list_tools()
        if "body" in (tool.input_schema.get("properties") or {})
    }
    assert set(writers) == {"research_create", "research_update", "area_update", "note_create", "note_update"}
    for name, tool in writers.items():
        hint = tool.input_schema["properties"]["body"].get("description") or ""
        assert "skill_get('body-markup')" in hint, name
        assert "skill_get('mermaid')" in hint, name


@pytest.mark.db
async def test_the_body_editor_points_at_the_skills(mcp):
    editors = [tool for tool in await mcp.list_tools() if tool.name.startswith("body_")]

    assert len(editors) == 4
    for tool in editors:
        assert "skill_get('body-markup')" in tool.description
        assert "skill_get('mermaid')" in tool.description
