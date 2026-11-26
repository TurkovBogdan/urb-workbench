"""CRUD of ``LlmProvidersSystemPrompt``. A database session per function.

A prompt's position is set by a neighbour, not by a number: ``prompt_reorder`` puts it **under**
the named prompt (``after_id``; ``None`` — first) in the row of its own or a new group, and the
row is renumbered whole. Moving to another group and the new place in it are one transaction: a
refused position rolls the move back too, otherwise the person would see an error while the
prompt already lay in another group.

A code is unique across the table; a taken code is a refusal naming it, not an ``IntegrityError``.

Chats take a prompt by its code (``meta.system_prompt`` of the session), with no foreign key on
that link. So changing a code carries every chat that named the old code over to the new one in
the same transaction: otherwise a rename would mean the same to them as a deletion. The journal's
records of which prompt a call ran under move along too: otherwise the timeline would show a
change of prompt where it was only renamed.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import func, select, update

from src.core.database import session_scope, write_scope
from src.modules.llm_providers.constants import SORT_DEFAULT
from src.modules.llm_providers.crud.search import text_hit
from src.modules.llm_providers.ordering import display_key, renumber
from src.modules.llm_providers.errors import (
    GROUP_NOT_FOUND,
    SYSTEM_PROMPT_AFTER_ITSELF,
    SYSTEM_PROMPT_CODE_TAKEN,
    SYSTEM_PROMPT_NEIGHBOUR_MISSING,
    SystemPromptMissing,
    SystemPromptRefusal,
)
from src.modules.llm_providers.models import (
    LlmProvidersCompletion,
    LlmProvidersSession,
    LlmProvidersSystemPrompt,
    LlmProvidersSystemPromptGroup,
)

EDITABLE_COLUMNS = frozenset({"group_id", "code", "title", "description", "text", "sort"})

_CHAT_PROMPT = LlmProvidersSession.meta["system_prompt"].as_string()


async def _require_group(s: Any, group_id: int) -> None:
    if await s.get(LlmProvidersSystemPromptGroup, group_id) is None:
        raise SystemPromptRefusal(
            f"No group {group_id}", code=GROUP_NOT_FOUND, params={"group_id": group_id}
        )


async def _require_free_code(s: Any, code: str, *, besides: int | None) -> None:
    stmt = select(LlmProvidersSystemPrompt.id).where(LlmProvidersSystemPrompt.code == code)
    if besides is not None:
        stmt = stmt.where(LlmProvidersSystemPrompt.id != besides)
    if (await s.execute(stmt.limit(1))).scalar_one_or_none() is not None:
        raise SystemPromptRefusal(
            f"Code {code!r} is already taken by another prompt",
            code=SYSTEM_PROMPT_CODE_TAKEN,
            params={"code": code},
        )


async def _carry_chats_over(s: Any, old: str, new: str) -> None:
    chats = (await s.execute(select(LlmProvidersSession).where(_CHAT_PROMPT == old))).scalars().all()
    for chat in chats:
        chat.meta = {**(chat.meta or {}), "system_prompt": new}
    await s.execute(
        update(LlmProvidersCompletion)
        .where(LlmProvidersCompletion.system_prompt == old)
        .values(system_prompt=new)
    )


async def prompt_list(
    *, query: str | None = None, group_id: int | None = None
) -> list[LlmProvidersSystemPrompt]:
    """Prompts in display order. ``query`` is a substring of the code, title, description or
    text, case aside."""
    stmt = select(LlmProvidersSystemPrompt)
    if group_id is not None:
        stmt = stmt.where(LlmProvidersSystemPrompt.group_id == group_id)
    async with session_scope() as s:
        rows = sorted((await s.execute(stmt)).scalars().all(), key=display_key)
    if not query:
        return rows
    return [row for row in rows if text_hit(query, row.code, row.title, row.description, row.text)]


async def prompt_count_by_group() -> dict[int, int]:
    stmt = select(LlmProvidersSystemPrompt.group_id, func.count()).group_by(
        LlmProvidersSystemPrompt.group_id
    )
    async with session_scope() as s:
        return {group_id: count for group_id, count in (await s.execute(stmt)).all()}


async def prompt_chat_counts() -> dict[str, int]:
    """How many chats take each code. Deleting a prompt leaves their turn without it."""
    stmt = select(_CHAT_PROMPT, func.count()).where(_CHAT_PROMPT.is_not(None)).group_by(_CHAT_PROMPT)
    async with session_scope() as s:
        return {code: count for code, count in (await s.execute(stmt)).all() if code}


async def prompt_get(prompt_id: int) -> LlmProvidersSystemPrompt | None:
    async with session_scope() as s:
        return await s.get(LlmProvidersSystemPrompt, prompt_id)


async def prompt_get_by_code(code: str) -> LlmProvidersSystemPrompt | None:
    """A prompt by its key — the way the project's code takes it."""
    async with session_scope() as s:
        return (
            await s.execute(
                select(LlmProvidersSystemPrompt).where(LlmProvidersSystemPrompt.code == code)
            )
        ).scalar_one_or_none()


async def prompt_text_by_code(code: str) -> str:
    """A prompt's text by its key — the way a chat turn takes it, anew on every turn. A key that
    names nothing any more is ``SystemPromptMissing``: a turn without the chosen prompt would answer
    in the wrong role, and that is not done silently."""
    prompt = await prompt_get_by_code(code)
    if prompt is None:
        raise SystemPromptMissing(code)
    return prompt.text


async def prompt_create(
    *,
    group_id: int,
    code: str,
    title: str,
    description: str = "",
    text: str = "",
    sort: int = SORT_DEFAULT,
) -> LlmProvidersSystemPrompt:
    async with write_scope() as s:
        await _require_group(s, group_id)
        await _require_free_code(s, code, besides=None)
        row = LlmProvidersSystemPrompt(
            group_id=group_id,
            code=code,
            title=title,
            description=description,
            text=text,
            sort=sort,
        )
        s.add(row)
        await s.flush()
    return row


async def prompt_update(prompt_id: int, fields: dict[str, Any]) -> LlmProvidersSystemPrompt | None:
    """An edit from the dialog. Changing the group keeps ``sort``: the place in the new row is
    given by the number the person sees in the same form, not by neighbours. Changing the code
    carries the chats over to it."""
    unknown = set(fields) - EDITABLE_COLUMNS
    if unknown:
        raise ValueError(f"not editable: {sorted(unknown)}")
    async with write_scope() as s:
        row = await s.get(LlmProvidersSystemPrompt, prompt_id)
        if row is None:
            return None
        if "group_id" in fields and fields["group_id"] != row.group_id:
            await _require_group(s, fields["group_id"])
        old_code = row.code
        if "code" in fields and fields["code"] != old_code:
            await _require_free_code(s, fields["code"], besides=prompt_id)
            await _carry_chats_over(s, old_code, fields["code"])
        for column, value in fields.items():
            setattr(row, column, value)
        await s.flush()
    return row


async def prompt_delete_by_id(prompt_id: int) -> bool:
    async with write_scope() as s:
        row = await s.get(LlmProvidersSystemPrompt, prompt_id)
        if row is None:
            return False
        await s.delete(row)
    return True


async def prompt_reorder(
    prompt_id: int, *, after_id: int | None, group_id: int | None = None
) -> LlmProvidersSystemPrompt | None:
    """A drag: the prompt goes under ``after_id`` (``None`` — first) in the group's row.

    ``group_id`` moves it to that group; ``None`` keeps it in its own. The neighbour must lie in
    the target row: otherwise the place was named from a stale list, and inventing it is worse
    than refusing.
    """
    async with write_scope() as s:
        row = await s.get(LlmProvidersSystemPrompt, prompt_id)
        if row is None:
            return None
        target_group = row.group_id if group_id is None else group_id
        if target_group != row.group_id:
            await _require_group(s, target_group)
        if after_id == prompt_id:
            raise SystemPromptRefusal(
                "A prompt cannot be put under itself", code=SYSTEM_PROMPT_AFTER_ITSELF
            )
        siblings = sorted(
            (
                await s.execute(
                    select(LlmProvidersSystemPrompt).where(
                        LlmProvidersSystemPrompt.group_id == target_group,
                        LlmProvidersSystemPrompt.id != prompt_id,
                    )
                )
            )
            .scalars()
            .all(),
            key=display_key,
        )
        if after_id is None:
            at = 0
        else:
            at = next((i + 1 for i, item in enumerate(siblings) if item.id == after_id), None)
            if at is None:
                raise SystemPromptRefusal(
                    f"Prompt {after_id} is not in group {target_group} — the list is stale",
                    code=SYSTEM_PROMPT_NEIGHBOUR_MISSING,
                    params={"after_id": after_id, "group_id": target_group},
                )
        row.group_id = target_group
        siblings.insert(at, row)
        renumber(siblings)
        await s.flush()
    return row


__all__ = [
    "EDITABLE_COLUMNS",
    "prompt_list",
    "prompt_count_by_group",
    "prompt_chat_counts",
    "prompt_get",
    "prompt_get_by_code",
    "prompt_text_by_code",
    "prompt_create",
    "prompt_update",
    "prompt_delete_by_id",
    "prompt_reorder",
]
