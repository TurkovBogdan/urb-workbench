"""Reference tools — the skills of the ``research`` server, fetched before work instead of carried.

Two tools: the catalogue (name and trigger condition, no texts) and reading — whole or one section.
The texts are files in the server's ``skills/`` (``body-markup``, ``mermaid``), served as they are;
the reading is the module's shared ``SkillCatalogue``, and the answers are the shapes the
``workbench`` server's skill tools give.

Nothing can guarantee that a skill gets loaded: a pointer in a description competes with the
model's confidence, and the client is free to outweigh it. So the pointers sit where the reference
is needed — the ``body_*`` tools, every ``body`` argument, the server instructions — and whatever can
be checked is checked by a refusal instead.
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from src.modules.workbench.services.skills import SkillCatalogue
from src.modules.workbench.tools.skill import AgentSkill, AgentSkillRow

if TYPE_CHECKING:  # fastmcp fork — backend only (via research_mcp_server(ctx))
    from fastmcp import FastMCP

RESEARCH_SKILLS = SkillCatalogue(Path(__file__).resolve().parent.parent / "skills")


def register(mcp: "FastMCP") -> None:

    @mcp.tool()
    async def skills_list() -> list[AgentSkillRow]:
        """List the skills this server can teach you — name, when to use it, its sections.

        A skill is reference material the server keeps for you: the rules of a format it
        accepts, written out once so you do not have to guess them. Anything this app renders in
        its own way — body markup, diagrams — has a skill here, and reading it is the difference
        between output the app renders and output it silently mangles.

        Cheap to call — the catalogue carries no skill text, only names and the condition each
        one is for. Read one with skill_get(skill_name).
        """
        return [AgentSkillRow.model_validate(skill) for skill in RESEARCH_SKILLS.list_skills()]

    @mcp.tool()
    async def skill_get(skill_name: str, section: str | None = None) -> AgentSkill:
        """Return a skill — the whole guide, or one section of it.

        Read it BEFORE the work it covers, not after the result comes back wrong. Your own
        knowledge of a format is not enough here: what matters is how THIS app renders it, and
        that is what the skill describes.

        The answer carries the skill's `sections`: take the whole guide first, then pull the
        section for the branch you are actually on.

        Args:
            skill_name: The skill to read — a name from skills_list.
            section: One name from that skill's `sections`; omit for the whole guide.
        """
        return AgentSkill.model_validate(RESEARCH_SKILLS.read_skill(skill_name, section))


__all__ = ["RESEARCH_SKILLS", "register"]
