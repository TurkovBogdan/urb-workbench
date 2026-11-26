"""What every CRUD file of the module shares: checking a text before it is written, drawing a free
code, writing in the caller's transaction."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from sqlalchemy import exists, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.database import write_scope
from src.core.utils.text import control_character
from src.modules.research.codes import new_code
from src.modules.research.constants import CODE_ATTEMPTS
from src.modules.research.errors import FIELD_CONTROL_CHARACTER, FIELD_TOO_LONG, ResearchRuleError


def clean(value: str | None, field: str, *, prose: bool = False) -> str | None:
    """``value`` as it came, or a refusal naming ``field`` and the control character it holds.

    The rule is the project's (``src.core.utils.text``): PostgreSQL cannot store U+0000 while
    SQLite keeps it, so a check left to the database passes on one provider and fails on the other
    after the work is done. A one-line field takes no line break or tab; ``prose`` keeps them.
    """
    control = control_character(value, prose=prose)
    if control is None:
        return value
    allowed = (
        "only tabs and line breaks are allowed there"
        if prose
        else "it is a single line, so line breaks and tabs are not allowed either"
    )
    raise ResearchRuleError(
        FIELD_CONTROL_CHARACTER,
        f"{field} holds a control character ({control}); {allowed}. Remove it and send again.",
        params={"field": field, "control": control},
    )


def fit(value: str | None, limit: int, field: str, *, prose: bool = False) -> str:
    """The whole text, or a refusal: a control character (``clean``) or more than ``limit``
    characters; ``None`` → ``""``.

    A text is never cut: a title cut mid-word reads as the writer's own mistake, and nothing would
    say otherwise. Counted by code points, as ``VARCHAR(n)`` counts on PostgreSQL; SQLite does not
    check the width at all, so the check is the only limit there.
    """
    text = clean(value, field, prose=prose) or ""
    if len(text) > limit:
        raise ResearchRuleError(
            FIELD_TOO_LONG,
            f"{field} is {len(text)} characters long, the limit is {limit} — shorten it by "
            f"{len(text) - limit} and send again.",
            params={"field": field, "limit": limit, "length": len(text)},
        )
    return text


async def free_code(session: AsyncSession, model) -> str:
    """A code no row of ``model`` holds, deleted rows included."""
    for _ in range(CODE_ATTEMPTS):
        code = new_code()
        if not await session.scalar(select(exists().where(model.code == code))):
            return code
    raise RuntimeError(
        f"No free {model.__tablename__} code after {CODE_ATTEMPTS} draws — the generator is broken."
    )


@asynccontextmanager
async def writing(session: AsyncSession | None) -> AsyncIterator[AsyncSession]:
    """The caller's transaction when it passes one — writes that must land together — or a scope
    of the function's own."""
    if session is not None:
        yield session
        return
    async with write_scope() as own:
        yield own


__all__ = ["clean", "fit", "free_code", "writing"]
