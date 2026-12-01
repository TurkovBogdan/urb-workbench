"""The research an area or a note is made and listed under — read live before anything else.

The CRUD refuses a missing or a deleted parent itself, but in words for the person («restore it
first»); the tools ask first, so the agent reads the one «not found» every tool of the server gives.
"""

from __future__ import annotations

from src.modules.research.constants import RESEARCH_CODE_PREFIX
from src.modules.research.crud import research as research_crud
from src.modules.workbench.research.codes import bare_code
from src.modules.workbench.research.refusals import not_found


async def live_research(research_code: str) -> str:
    """The bare code of a live research; a missing or a deleted one is a refusal."""
    bare = bare_code(research_code, RESEARCH_CODE_PREFIX) or ""
    if await research_crud.research_get(bare) is None:
        raise not_found(RESEARCH_CODE_PREFIX, bare)
    return bare


__all__ = ["live_research"]
