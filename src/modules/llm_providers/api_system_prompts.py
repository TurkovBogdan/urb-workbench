"""HTTP API of the system prompts (internal zone, ``/llm-providers``): the groups and the prompts.

A file apart from the registry and the journal: the prompts have their own screen and their own
set of routes, and in one file they would dissolve both subjects.

The lists come whole, without pages: groups and prompts number in tens, and the screen lays the
prompts out by group cards itself. Refusals a person fixes (a code taken, a group not empty, a
neighbour from a stale list) answer 409 with a code the interface words.
"""

from __future__ import annotations

from typing import Annotated, Literal

from fastapi import APIRouter, Query
from pydantic import BaseModel, Field, StringConstraints

from src.core.api import ApiError
from src.core.utils.date import DatetimeUTCStr
from src.modules.llm_providers.constants import (
    GROUP_COLOR_MAX,
    GROUP_ICON_MAX,
    PROMPT_CODE_MAX,
    PROMPT_CODE_PATTERN,
    PROMPT_DESCRIPTION_MAX,
    PROMPT_TEXT_MAX,
    PROMPT_TITLE_MAX,
    SORT_DEFAULT,
)
from src.modules.llm_providers.crud import system_prompt as prompt_crud
from src.modules.llm_providers.crud import system_prompt_group as group_crud
from src.modules.llm_providers.errors import (
    FIELD_NOT_NULLABLE,
    GROUP_NOT_FOUND,
    SYSTEM_PROMPT_NOT_FOUND,
    SystemPromptRefusal,
)
from src.modules.llm_providers.models import LlmProvidersSystemPrompt, LlmProvidersSystemPromptGroup

router = APIRouter()

Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=PROMPT_TITLE_MAX)]
Description = Annotated[str, StringConstraints(strip_whitespace=True, max_length=PROMPT_DESCRIPTION_MAX)]
Icon = Annotated[str, StringConstraints(strip_whitespace=True, max_length=GROUP_ICON_MAX)]
Color = Annotated[str, StringConstraints(strip_whitespace=True, max_length=GROUP_COLOR_MAX)]
Code = Annotated[
    str,
    StringConstraints(strip_whitespace=True, max_length=PROMPT_CODE_MAX, pattern=PROMPT_CODE_PATTERN),
]
PromptText = Annotated[str, StringConstraints(max_length=PROMPT_TEXT_MAX)]
Sort = Annotated[int, Field(ge=0, le=1_000_000)]


# ── DTO ─────────────────────────────────────────────────────────────────


class GroupView(BaseModel):
    id: int
    title: str
    description: str
    icon: str
    color: str
    sort: int
    prompt_count: int
    created_at: DatetimeUTCStr
    updated_at: DatetimeUTCStr


class GroupBody(BaseModel):
    model_config = {"extra": "forbid"}

    title: Title
    description: Description = ""
    icon: Icon = ""
    color: Color = ""
    sort: Sort = SORT_DEFAULT


class GroupPatch(BaseModel):
    """A field sent is written; a field not sent is left alone."""

    model_config = {"extra": "forbid"}

    title: Title | None = None
    description: Description | None = None
    icon: Icon | None = None
    color: Color | None = None
    sort: Sort | None = None


class GroupMove(BaseModel):
    direction: Literal[-1, 1]


class PromptRow(BaseModel):
    """A prompt; ``chat_count`` — the chats that take it by code: changing the code carries them
    over to the new one, while deleting it leaves their next turn without the prompt — refused."""

    model_config = {"from_attributes": True}

    id: int
    group_id: int
    code: str
    title: str
    description: str
    text: str
    sort: int
    chat_count: int = 0
    created_at: DatetimeUTCStr
    updated_at: DatetimeUTCStr


class PromptBody(BaseModel):
    model_config = {"extra": "forbid"}

    group_id: int
    code: Code
    title: Title
    description: Description = ""
    text: PromptText = ""
    sort: Sort = SORT_DEFAULT


class PromptPatch(BaseModel):
    model_config = {"extra": "forbid"}

    group_id: int | None = None
    code: Code | None = None
    title: Title | None = None
    description: Description | None = None
    text: PromptText | None = None
    sort: Sort | None = None


class PromptReorder(BaseModel):
    """Which prompt to go under (``null`` — first) and, for a move, into which group."""

    model_config = {"extra": "forbid"}

    after_id: int | None
    group_id: int | None = None


# ── helpers ─────────────────────────────────────────────────────────────


def _group_view(row: LlmProvidersSystemPromptGroup, count: int) -> GroupView:
    return GroupView(
        id=row.id,
        title=row.title,
        description=row.description,
        icon=row.icon,
        color=row.color,
        sort=row.sort,
        prompt_count=count,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def _prompt_row(row: LlmProvidersSystemPrompt, chats: dict[str, int]) -> PromptRow:
    view = PromptRow.model_validate(row)
    view.chat_count = chats.get(row.code, 0)
    return view


async def _prompt_view(row: LlmProvidersSystemPrompt) -> PromptRow:
    return _prompt_row(row, await prompt_crud.prompt_chat_counts())


def _set_fields(body: BaseModel) -> dict:
    """The fields sent, without explicit ``null``s: these columns know no «unknown», empty is
    ``''``."""
    fields = body.model_dump(exclude_unset=True)
    nulls = sorted(name for name, value in fields.items() if value is None)
    if nulls:
        raise ApiError.validation(
            f"Fields take no null: {', '.join(nulls)}",
            fields={name: "null" for name in nulls},
            code=FIELD_NOT_NULLABLE,
            params={"fields": ", ".join(nulls)},
        )
    return fields


def _refused(exc: SystemPromptRefusal) -> ApiError:
    return ApiError.conflict(str(exc), code=exc.code, params=exc.params)


def _group_missing(group_id: int) -> ApiError:
    return ApiError.not_found(
        f"No group {group_id}", code=GROUP_NOT_FOUND, params={"group_id": group_id}
    )


def _prompt_missing(prompt_id: int) -> ApiError:
    return ApiError.not_found(
        f"No prompt {prompt_id}", code=SYSTEM_PROMPT_NOT_FOUND, params={"prompt_id": prompt_id}
    )


async def _group_view_by_id(group_id: int) -> GroupView:
    row = await group_crud.group_get(group_id)
    if row is None:
        raise _group_missing(group_id)
    counts = await prompt_crud.prompt_count_by_group()
    return _group_view(row, counts.get(group_id, 0))


# ── groups ──────────────────────────────────────────────────────────────


@router.get("/system-prompt-groups", response_model=list[GroupView])
async def groups_list() -> list[GroupView]:
    counts = await prompt_crud.prompt_count_by_group()
    return [_group_view(row, counts.get(row.id, 0)) for row in await group_crud.group_list()]


@router.post("/system-prompt-groups", response_model=GroupView, status_code=201)
async def groups_create(body: GroupBody) -> GroupView:
    row = await group_crud.group_create(**body.model_dump())
    return _group_view(row, 0)


@router.patch("/system-prompt-groups/{group_id}", response_model=GroupView)
async def groups_update(group_id: int, body: GroupPatch) -> GroupView:
    if await group_crud.group_update(group_id, _set_fields(body)) is None:
        raise _group_missing(group_id)
    return await _group_view_by_id(group_id)


@router.post("/system-prompt-groups/{group_id}/move", response_model=GroupView)
async def groups_move(group_id: int, body: GroupMove) -> GroupView:
    try:
        row = await group_crud.group_move(group_id, body.direction)
    except SystemPromptRefusal as exc:
        raise _refused(exc) from exc
    if row is None:
        raise _group_missing(group_id)
    return await _group_view_by_id(group_id)


@router.delete("/system-prompt-groups/{group_id}", status_code=204)
async def groups_delete(group_id: int) -> None:
    try:
        deleted = await group_crud.group_delete_by_id(group_id)
    except SystemPromptRefusal as exc:
        raise _refused(exc) from exc
    if not deleted:
        raise _group_missing(group_id)


# ── prompts ─────────────────────────────────────────────────────────────


@router.get("/system-prompts", response_model=list[PromptRow])
async def prompts_list(
    query: str | None = Query(default=None, max_length=PROMPT_TITLE_MAX),
    group_id: int | None = None,
) -> list[PromptRow]:
    rows = await prompt_crud.prompt_list(query=(query or "").strip() or None, group_id=group_id)
    chats = await prompt_crud.prompt_chat_counts()
    return [_prompt_row(row, chats) for row in rows]


@router.post("/system-prompts", response_model=PromptRow, status_code=201)
async def prompts_create(body: PromptBody) -> PromptRow:
    try:
        row = await prompt_crud.prompt_create(**body.model_dump())
    except SystemPromptRefusal as exc:
        raise _refused(exc) from exc
    return await _prompt_view(row)


@router.get("/system-prompts/{prompt_id}", response_model=PromptRow)
async def prompts_get(prompt_id: int) -> PromptRow:
    row = await prompt_crud.prompt_get(prompt_id)
    if row is None:
        raise _prompt_missing(prompt_id)
    return await _prompt_view(row)


@router.patch("/system-prompts/{prompt_id}", response_model=PromptRow)
async def prompts_update(prompt_id: int, body: PromptPatch) -> PromptRow:
    try:
        row = await prompt_crud.prompt_update(prompt_id, _set_fields(body))
    except SystemPromptRefusal as exc:
        raise _refused(exc) from exc
    if row is None:
        raise _prompt_missing(prompt_id)
    return await _prompt_view(row)


@router.post("/system-prompts/{prompt_id}/reorder", response_model=PromptRow)
async def prompts_reorder(prompt_id: int, body: PromptReorder) -> PromptRow:
    try:
        row = await prompt_crud.prompt_reorder(
            prompt_id, after_id=body.after_id, group_id=body.group_id
        )
    except SystemPromptRefusal as exc:
        raise _refused(exc) from exc
    if row is None:
        raise _prompt_missing(prompt_id)
    return await _prompt_view(row)


@router.delete("/system-prompts/{prompt_id}", status_code=204)
async def prompts_delete(prompt_id: int) -> None:
    if not await prompt_crud.prompt_delete_by_id(prompt_id):
        raise _prompt_missing(prompt_id)


__all__ = ["router"]
