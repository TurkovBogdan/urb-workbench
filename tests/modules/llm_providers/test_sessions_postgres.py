"""The chat list page on a real PostgreSQL, on the schema the module's chain builds.

The title search matches in Python on both providers; here it is checked against PostgreSQL's
``jsonb`` and collation too — «СВЕТ» finds «Про свет». Here as well: the turns and failures counted
by subqueries, the order by title with untitled chats, and the chats found by the prompt code in
their ``jsonb`` meta. Skipped without ``TEST_PG_DSN``.
"""

from __future__ import annotations

from typing import Any

import pytest
import sqlalchemy as sa

from src.core.database import write_scope
from src.core.utils.date import utc_now
from src.modules.llm_providers.constants import (
    COMPLETION_STATUS_ERROR,
    SESSION_SORT_ASC,
    SESSION_SORT_TITLE,
    SESSION_STATUS_ACTIVE,
    SESSION_TYPE_CHAT,
)
from src.modules.llm_providers.crud.block import block_append_user_turn
from src.modules.llm_providers.crud.session import session_create, session_get, session_page
from src.modules.llm_providers.crud.system_prompt import (
    prompt_chat_counts,
    prompt_create,
    prompt_update,
)
from src.modules.llm_providers.crud.system_prompt_group import group_create
from src.modules.llm_providers.models import LlmProvidersCompletion, LlmProvidersSession

pytestmark = pytest.mark.heavy


async def _foreign(title: str | None = None, meta: dict[str, Any] | None = None) -> LlmProvidersSession:
    """A session of a type this installation does not write — brought over from another project."""
    async with write_scope() as s:
        row = LlmProvidersSession(type="prompt_pair", title=title, status=SESSION_STATUS_ACTIVE, meta=meta or {})
        s.add(row)
        await s.flush()
    return row


async def test_search_by_title_ignores_the_case_of_cyrillic(pg_db):
    await session_create(type_=SESSION_TYPE_CHAT, title="Про свет")
    await session_create(type_=SESSION_TYPE_CHAT, title="Другое")

    rows, total = await session_page(query="СВЕТ")

    assert [row.session.title for row in rows] == ["Про свет"]
    assert total == 1


async def test_turns_and_failures_are_counted_per_chat(pg_db):
    talked = await session_create(type_=SESSION_TYPE_CHAT, title="talked")
    await _foreign(title="foreign")
    await block_append_user_turn(talked.id, "one", [])
    await block_append_user_turn(talked.id, "two", [])
    async with write_scope() as s:
        await s.execute(
            sa.insert(LlmProvidersCompletion).values(
                session_id=talked.id,
                provider="xai",
                model="m",
                status=COMPLETION_STATUS_ERROR,
                usage={},
                created_at=utc_now(),
            )
        )

    rows, total = await session_page(type_=SESSION_TYPE_CHAT)

    assert total == 1
    assert [(row.session.title, row.turns, row.failed) for row in rows] == [("talked", 2, 1)]


async def test_untitled_chats_come_first_by_title(pg_db):
    for title in ("b", None, "a"):
        await session_create(type_=SESSION_TYPE_CHAT, title=title)

    rows, _ = await session_page(sort=SESSION_SORT_TITLE, direction=SESSION_SORT_ASC)

    assert [row.session.title for row in rows] == [None, "a", "b"]


async def test_chats_are_found_by_the_prompt_code_in_their_jsonb_meta(pg_db):
    group = await group_create(title="G")
    prompt = await prompt_create(group_id=group.id, code="photo", title="Photo")
    agent = await session_create(type_=SESSION_TYPE_CHAT, meta={"system_prompt": "photo"})
    foreign = await _foreign(meta={"system_prompt": "photo"})
    await session_create(type_=SESSION_TYPE_CHAT, meta={"system_prompt": None})

    counted = await prompt_chat_counts()
    await prompt_update(prompt.id, {"code": "photo.v2"})

    assert counted == {"photo": 2}
    assert (await session_get(agent.id)).meta == {"system_prompt": "photo.v2"}
    assert (await session_get(foreign.id)).meta == {"system_prompt": "photo.v2"}
    assert await prompt_chat_counts() == {"photo.v2": 2}
