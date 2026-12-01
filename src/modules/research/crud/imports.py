"""Rows another installation's research kept — written as they were: the data migration's write
(``data_migration``).

An import moves data, it does not edit it: the texts land as they came, control characters too,
and the dates are the source's. What holds is the column — a text longer than it is refused, as
PostgreSQL would refuse the row and SQLite would keep it silently — and the rules of the tree
(``crud.tree``):

- a row under a parent in the trash takes the parent's mark, so a restore of the root brings it
  back together with the rest of the branch;
- a research whose group is in the trash or not here lands without a group: no research points at
  a group in the trash;
- the codes a row repeats of its chain — ``research_code`` of a search, ``research_code`` and
  ``area_code`` of a source — are its parent's, as the CRUD takes them.

What is here stays: a row whose code is taken — deleted rows included — or whose pair a unique
index holds already is not written; neither is a row whose parent is not here. Each call is one
transaction, and the change feed hears of the rows it created.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from sqlalchemy import insert, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.database import write_scope
from src.modules.core_changes import CREATED, mark_changes
from src.modules.research.constants import (
    AREA_ENTITY,
    GROUP_ENTITY,
    NOTE_ENTITY,
    RESEARCH_ENTITY,
    SOURCE_DOCUMENT_ENTITY,
    SOURCE_QUERY_ENTITY,
)
from src.modules.research.models import (
    Research,
    ResearchArea,
    ResearchGroup,
    ResearchNote,
    ResearchSourceDocument,
    ResearchSourceQuery,
)

# A row as its table's columns name it — codes bare and upper case, as the table keeps them.
Row = Mapping[str, Any]


@dataclass(frozen=True)
class Imported:
    """What became of a batch: the codes written, the codes left because they or their pair are
    here already, the codes left because their parent is not here."""

    added: tuple[str, ...]
    existing: tuple[str, ...]
    orphans: tuple[str, ...]


@dataclass(frozen=True)
class _Parent:
    """The parent a row hangs under: its table, the row's column naming it, and the parent's own
    columns the row repeats."""

    model: type
    reference: str
    chain: tuple[str, ...] = ()


async def group_import_many(rows: Sequence[Row]) -> Imported:
    async with write_scope() as s:
        return await _write(s, ResearchGroup, rows, entity=GROUP_ENTITY)


async def research_import_many(rows: Sequence[Row]) -> Imported:
    """Researches; one whose group is in the trash or not here lands without a group."""
    async with write_scope() as s:
        named = {row["group_code"] for row in rows if row.get("group_code")}
        live_groups = set(
            await s.scalars(
                select(ResearchGroup.code).where(
                    ResearchGroup.code.in_(named), ResearchGroup.deleted_at.is_(None)
                )
            )
        )
        filed = [
            {**row, "group_code": _group_if_live(row.get("group_code"), live_groups)}
            for row in rows
        ]
        return await _write(s, Research, filed, entity=RESEARCH_ENTITY)


async def area_import_many(rows: Sequence[Row]) -> Imported:
    async with write_scope() as s:
        return await _write(
            s, ResearchArea, rows, entity=AREA_ENTITY, parent=_Parent(Research, "research_code")
        )


async def note_import_many(rows: Sequence[Row]) -> Imported:
    async with write_scope() as s:
        return await _write(
            s, ResearchNote, rows, entity=NOTE_ENTITY, parent=_Parent(Research, "research_code")
        )


async def source_query_import_many(rows: Sequence[Row]) -> Imported:
    """Searches of areas; one run lands in an area once (``ux_research_source_query_area_search``)."""
    async with write_scope() as s:
        return await _write(
            s,
            ResearchSourceQuery,
            rows,
            entity=SOURCE_QUERY_ENTITY,
            parent=_Parent(ResearchArea, "area_code", chain=("research_code",)),
            pair=("area_code", "search_code"),
        )


async def source_document_import_many(rows: Sequence[Row]) -> Imported:
    """Sources; one page lands in a search once (``ux_research_source_document_query_page``)."""
    async with write_scope() as s:
        return await _write(
            s,
            ResearchSourceDocument,
            rows,
            entity=SOURCE_DOCUMENT_ENTITY,
            parent=_Parent(ResearchSourceQuery, "query_code", chain=("research_code", "area_code")),
            pair=("query_code", "page_code"),
        )


async def _write(
    s: AsyncSession,
    model: type,
    rows: Sequence[Row],
    *,
    entity: str,
    parent: _Parent | None = None,
    pair: tuple[str, ...] | None = None,
) -> Imported:
    _checked(model, rows)
    codes = [row["code"] for row in rows]
    taken = set(await s.scalars(select(model.code).where(model.code.in_(codes))))
    parents = await _parents(s, parent, rows) if parent is not None else {}
    held = await _pairs(s, model, pair, rows) if pair is not None else set()
    fresh: list[dict[str, Any]] = []
    existing: list[str] = []
    orphans: list[str] = []
    for row in rows:
        values = dict(row)
        if values["code"] in taken:
            existing.append(values["code"])
            continue
        if parent is not None:
            found = parents.get(values[parent.reference])
            if found is None:
                orphans.append(values["code"])
                continue
            values.update({column: getattr(found, column) for column in parent.chain})
            if found.deleted_at is not None:
                values["deleted_at"] = found.deleted_at
        if pair is not None:
            key = tuple(values[column] for column in pair)
            if key in held:
                existing.append(values["code"])
                continue
            held.add(key)
        taken.add(values["code"])
        fresh.append(values)
    if fresh:
        await s.execute(insert(model), fresh)
        mark_changes(s, entity, CREATED, [values["code"] for values in fresh])
    return Imported(
        added=tuple(values["code"] for values in fresh),
        existing=tuple(existing),
        orphans=tuple(orphans),
    )


async def _parents(s: AsyncSession, parent: _Parent, rows: Sequence[Row]) -> dict[str, Any]:
    """The parents the rows name, deleted ones too, with their mark and their chain."""
    columns = [getattr(parent.model, name) for name in ("code", "deleted_at", *parent.chain)]
    named = {row[parent.reference] for row in rows}
    found = await s.execute(select(*columns).where(parent.model.code.in_(named)))
    return {row.code: row for row in found.all()}


async def _pairs(
    s: AsyncSession, model: type, pair: tuple[str, ...], rows: Sequence[Row]
) -> set[tuple[Any, ...]]:
    """The pairs the unique index holds already among those the rows begin with."""
    first, *_ = pair
    columns = [getattr(model, name) for name in pair]
    leading = {row[first] for row in rows}
    found = await s.execute(select(*columns).where(getattr(model, first).in_(leading)))
    return {tuple(row) for row in found.all()}


def _group_if_live(group_code: str | None, live_groups: set[str]) -> str | None:
    return group_code if group_code in live_groups else None


def _checked(model: type, rows: Sequence[Row]) -> None:
    """Refuse a column the table does not have and a text longer than its column — before any
    write."""
    table = model.__table__
    for row in rows:
        for field, value in row.items():
            if field not in table.columns:
                raise ValueError(f"{table.name}.{field} is not a column of the research module.")
            width = getattr(table.columns[field].type, "length", None)
            if width is not None and isinstance(value, str) and len(value) > width:
                raise ValueError(
                    f"{table.name}.{field} of {row.get('code')} takes {width} characters, "
                    f"the text has {len(value)}."
                )


__all__ = [
    "Imported",
    "Row",
    "area_import_many",
    "group_import_many",
    "note_import_many",
    "research_import_many",
    "source_document_import_many",
    "source_query_import_many",
]
