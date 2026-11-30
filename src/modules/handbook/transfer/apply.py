"""Applying a handbook import: the codes decided, the files taken, then the tree in one transaction.

Same order as a task import, for the same reason (the storage's own transaction cannot nest in
ours): the final codes; the files under the files lock of every target page; then one
``write_scope`` — under the tree's advisory lock on PostgreSQL, like every structural change —
writes the handbook, the pages parents first, the bindings and the mount. A failure there gives
the owners back.

Segments are resolved as the rows land: a live page takes its archive segment unless a live
sibling here holds it, then the first free ``-2``, ``-3``…; the pages the archive updates are
parked first so their old segments do not block the new layout. After the writes the four levels
are checked once more over the whole handbook: the plan made sure of it, this is the net.

«Update» merges: pages and files the handbook here has and the archive does not stay.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import func, select

from src.core.database import write_scope
from src.core.utils.date import utc_now
from src.modules.core_storage.constants import FILE_CODE_PREFIX
from src.modules.core_storage.dto import Owner
from src.modules.core_storage.services.holder_lock import holder_locks
from src.modules.core_storage.services.ownership import file_owners
from src.modules.core_transfer.constants import CHOICE_UPDATE
from src.modules.core_transfer.container import ArchiveReader
from src.modules.core_transfer.errors import DEPTH_EXCEEDED, TransferError
from src.modules.core_transfer.files import FILE_RECODE, FILE_REUSE, FileVerdict, release_taken, take_file
from src.modules.core_transfer.rows import clip_to_columns, json_to_values
from src.modules.handbook.codes import new_code
from src.modules.handbook.constants import (
    FILE_STORE,
    HANDBOOK_CODE_PREFIX,
    SEGMENT_MAX,
    SORT_DEFAULT,
    SORT_STEP,
)
from src.modules.handbook.crud import transfer as transfer_crud
from src.modules.handbook.crud.page import _lock_tree
from src.modules.handbook.file_owner import page_owner
from src.modules.handbook.models import Handbook, HandbookFile, HandbookMount, HandbookPage
from src.modules.handbook.rules import DEPTH_MAX
from src.modules.handbook.transfer.constants import (
    FILE_TEXTS,
    HANDBOOK_TEXTS,
    PAGE_TEXTS,
    REFERENCES,
    handbook_body_entry,
    page_body_entry,
)
from src.modules.handbook.transfer.plan import ImportPlan

_ENTITIES = ("handbook", "pages", "files")


@dataclass
class ImportReport:
    handbook_code: str
    title: str
    segment: str = ""
    mounted: bool = False
    created: dict[str, int] = field(default_factory=lambda: dict.fromkeys(_ENTITIES, 0))
    updated: dict[str, int] = field(default_factory=lambda: dict.fromkeys(_ENTITIES, 0))
    recoded: list[dict[str, str]] = field(default_factory=list)
    repathed: list[dict[str, str]] = field(default_factory=list)
    # Pages here the archive does not know that went to the bin with a parent the archive binned.
    binned: list[dict[str, str]] = field(default_factory=list)
    truncated: list[dict[str, str]] = field(default_factory=list)
    refs_rewritten: int = 0

    def body(self, dangling: list[str]) -> dict[str, Any]:
        return {
            "handbook": {
                "code": f"{HANDBOOK_CODE_PREFIX}@{self.handbook_code}",
                "title": self.title,
                "segment": self.segment,
            },
            "mounted": self.mounted,
            "counts": {"created": self.created, "updated": self.updated},
            "recoded": self.recoded,
            "repathed": self.repathed,
            "binned": self.binned,
            "truncated": self.truncated,
            "refs_rewritten": self.refs_rewritten,
            "dangling_refs": dangling,
        }


def free_segment(wanted: str, taken: set[str]) -> str:
    """The segment itself, or the first ``<segment>-N`` free among ``taken``, within the width."""
    if wanted not in taken:
        return wanted
    number = 2
    while True:
        suffix = f"-{number}"
        candidate = f"{wanted[: SEGMENT_MAX - len(suffix)]}{suffix}"
        if candidate not in taken:
            return candidate
        number += 1


async def apply_plan(
    reader: ArchiveReader, plan: ImportPlan, choices: dict[str, str], *, workspace_code: str | None
) -> ImportReport:
    content = plan.content
    root = content.handbook["code"]
    reserved = {root, *(row["code"] for row in content.pages)}

    async def fresh() -> str:
        while True:
            code = new_code()
            handbooks, pages = await transfer_crud.code_holders([code])
            if code not in reserved and not handbooks and not pages:
                reserved.add(code)
                return code

    def taken(code: str) -> bool:
        return code in plan.local_handbooks or code in plan.local_pages

    def updates(code: str) -> bool:
        return choices.get(f"{HANDBOOK_CODE_PREFIX}@{code}") == CHOICE_UPDATE

    handbook_final = root if not taken(root) or updates(root) else await fresh()
    page_final = {}
    for row in content.pages:
        code = row["code"]
        page_final[code] = code if not taken(code) or updates(code) else await fresh()

    report = ImportReport(handbook_code=handbook_final, title=content.handbook["title"])
    rules = reader.text(handbook_body_entry(root))

    async with holder_locks(HANDBOOK_CODE_PREFIX, sorted(page_final.values())):
        file_code, owners_taken = await _take_files(reader, plan, page_final)
        try:
            refs = {(HANDBOOK_CODE_PREFIX, root): handbook_final}
            refs.update({(HANDBOOK_CODE_PREFIX, old): new for old, new in page_final.items()})
            refs.update({(FILE_CODE_PREFIX, old): new for old, new in file_code.items()})
            async with write_scope() as s:
                await _lock_tree(s)
                await _write(s, plan, report, refs, rules, reader, handbook_final=handbook_final,
                             page_final=page_final, file_code=file_code, workspace_code=workspace_code)
        except BaseException:
            await release_taken(owners_taken)
            raise

    report.recoded = _recoded(plan, handbook_final, page_final, file_code)
    return report


async def _take_files(reader, plan: ImportPlan, page_final: dict[str, str]):
    holders: dict[str, list[str]] = {}
    for row in plan.content.files:
        holders.setdefault(row["binding"]["file_code"], []).append(page_final[row["binding"]["page_code"]])
    file_code: dict[str, str] = {}
    taken: list[tuple[str, Owner]] = []
    try:
        for code, pages in holders.items():
            verdict = plan.verdicts[code]
            for page in pages:
                owner = page_owner(page)
                known = verdict.local.code if verdict.outcome in (FILE_REUSE, FILE_RECODE) and verdict.local else None
                had = known is not None and owner in {o.owner for o in await file_owners(known)}
                stored = await take_file(reader, verdict, owner=owner, store=FILE_STORE)
                if not had:
                    taken.append((stored.code, owner))
                file_code[code] = stored.code
                verdict = FileVerdict(verdict.archived, FILE_REUSE, stored)
    except BaseException:
        await release_taken(taken)
        raise
    return file_code, taken


def _rewrite(values: dict[str, Any], fields: Iterable[str], refs, report: ImportReport) -> None:
    for name in fields:
        text, count = REFERENCES.rewrite(values.get(name), refs)
        values[name] = text if text is not None else ""
        report.refs_rewritten += count


def _clip(model, values, entity: str, code: str, report: ImportReport) -> dict[str, Any]:
    values, clipped = clip_to_columns(model, values)
    report.truncated += [{"entity": entity, "code": code, "field": name} for name in clipped]
    return values


async def _write(s, plan: ImportPlan, report: ImportReport, refs, rules: str, reader: ArchiveReader, *,
                 handbook_final: str, page_final: dict[str, str], file_code: dict[str, str],
                 workspace_code: str | None) -> None:
    content = plan.content
    now = utc_now()

    # ── the handbook ───────────────────────────────────────────────────────
    values = json_to_values(Handbook, content.handbook, omit=("body",))
    values.update(code=handbook_final, body=rules, updated_at=now)
    _rewrite(values, (*HANDBOOK_TEXTS, "body"), refs, report)
    if values.get("deleted_at") is None:
        holders = (await s.execute(
            select(Handbook.segment).where(Handbook.deleted_at.is_(None), Handbook.code != handbook_final)
        )).scalars().all()
        segment = free_segment(values["segment"], set(holders))
        if segment != values["segment"]:
            report.repathed.append({"entity": "handbook", "title": values["title"],
                                    "from": f"/{values['segment']}", "to": f"/{segment}"})
            values["segment"] = segment
    values = _clip(Handbook, values, "handbook", f"{HANDBOOK_CODE_PREFIX}@{handbook_final}", report)
    existing = await s.get(Handbook, handbook_final)
    if existing is None:
        s.add(Handbook(**values))
        report.created["handbook"] = 1
    else:
        for name, value in values.items():
            if name != "code":
                setattr(existing, name, value)
        report.updated["handbook"] = 1
    report.segment = values["segment"]
    await s.flush()

    # ── pages: the updated ones parked, then parents first ─────────────────
    updated = [await s.get(HandbookPage, final) for final in page_final.values()]
    for row in updated:
        if row is not None:
            row.segment = f"~{row.code.lower()}"
    await s.flush()

    for row in content.pages:
        final = page_final[row["code"]]
        parent = page_final.get(row["parent_code"]) if row.get("parent_code") else None
        values = json_to_values(HandbookPage, row, omit=("body",))
        # One body at a time: the plan bounded each, nothing bounds their sum.
        values.update(code=final, handbook_code=handbook_final, parent_code=parent,
                      body=reader.text(page_body_entry(row["code"])), updated_at=now)
        _rewrite(values, (*PAGE_TEXTS, "body"), refs, report)
        if values.get("deleted_at") is None:
            siblings = select(HandbookPage.segment).where(
                HandbookPage.handbook_code == handbook_final,
                HandbookPage.deleted_at.is_(None),
                HandbookPage.code != final,
                HandbookPage.parent_code.is_(None) if parent is None else HandbookPage.parent_code == parent,
            )
            segment = free_segment(values["segment"], set((await s.execute(siblings)).scalars().all()))
            if segment != values["segment"]:
                report.repathed.append({"entity": "page", "title": values["title"],
                                        "from": values["segment"], "to": segment,
                                        "code": f"{HANDBOOK_CODE_PREFIX}@{final}"})
                values["segment"] = segment
        values = _clip(HandbookPage, values, "page", f"{HANDBOOK_CODE_PREFIX}@{final}", report)
        existing = await s.get(HandbookPage, final)
        if existing is None:
            s.add(HandbookPage(**values))
            report.created["pages"] += 1
        else:
            for name, value in values.items():
                if name != "code":
                    setattr(existing, name, value)
            report.updated["pages"] += 1
        await s.flush()

    await _bin_orphans(s, plan, report, handbook_final=handbook_final, page_final=page_final)

    # ── bindings ───────────────────────────────────────────────────────────
    for row in content.files:
        binding = row["binding"]
        page, final_file = page_final[binding["page_code"]], file_code[binding["file_code"]]
        values = json_to_values(HandbookFile, binding)
        values.update(page_code=page, file_code=final_file, updated_at=now)
        _rewrite(values, FILE_TEXTS, refs, report)
        values = _clip(HandbookFile, values, "file", f"{FILE_CODE_PREFIX}@{final_file}", report)
        existing = await s.get(HandbookFile, (page, final_file))
        if existing is None:
            s.add(HandbookFile(**values))
            report.created["files"] += 1
        else:
            for name, value in values.items():
                if name not in ("page_code", "file_code"):
                    setattr(existing, name, value)
            report.updated["files"] += 1
    await s.flush()

    # ── the mount ──────────────────────────────────────────────────────────
    if workspace_code is not None:
        mount = await s.get(HandbookMount, (handbook_final, workspace_code))
        if mount is None:
            lowest = await s.scalar(
                select(func.min(HandbookMount.sort)).where(HandbookMount.workspace_code == workspace_code)
            )
            s.add(HandbookMount(handbook_code=handbook_final, workspace_code=workspace_code, enabled=True,
                                sort=SORT_DEFAULT if lowest is None else lowest - SORT_STEP))
            await s.flush()
        report.mounted = True

    await _check_depth(s, handbook_final)


async def _bin_orphans(s, plan: ImportPlan, report: ImportReport, *, handbook_final: str,
                       page_final: dict[str, str]) -> None:
    """A page the archive brings in the bin takes its live branch here along, under its mark.

    «Update» writes the archive's ``deleted_at`` over a live page here, and pages the archive
    does not know stay where they were — a live child under a deleted parent, a state the handbook
    service never makes: it deletes a branch whole, and a restore brings back what left with it.
    """
    binned = {page_final[row["code"]] for row in plan.content.pages if row.get("deleted_at") is not None}
    if not binned:
        return
    rows = (
        await s.execute(select(HandbookPage).where(HandbookPage.handbook_code == handbook_final))
    ).scalars().all()
    children: dict[str, list[HandbookPage]] = {}
    for row in rows:
        if row.parent_code is not None:
            children.setdefault(row.parent_code, []).append(row)
    by_code = {row.code: row for row in rows}
    for code in binned:
        mark = by_code[code].deleted_at
        stack = list(children.get(code, []))
        while stack:
            row = stack.pop()
            if row.deleted_at is None:
                row.deleted_at = mark
                report.binned.append({"code": f"{HANDBOOK_CODE_PREFIX}@{row.code}", "title": row.title})
            stack.extend(children.get(row.code, []))
    await s.flush()


async def _check_depth(s, handbook_code: str) -> None:
    rows = (await s.execute(select(HandbookPage).where(HandbookPage.handbook_code == handbook_code,
                                                        HandbookPage.deleted_at.is_(None)))).scalars().all()
    parent = {row.code: row.parent_code for row in rows}
    for code in parent:
        level, cursor = 2, parent[code]
        while cursor is not None:
            level += 1
            cursor = parent.get(cursor)
            if level > DEPTH_MAX:
                # The plan withdraws «update» when updating everything breaks the levels; a mix of
                # «update» and «replace» can still do it — it is the choices, not the archive.
                raise TransferError(DEPTH_EXCEEDED, f"These choices would put {code} deeper than {DEPTH_MAX} levels",
                                    params={"record": f"{HANDBOOK_CODE_PREFIX}@{code}", "levels": DEPTH_MAX})


def _recoded(plan: ImportPlan, handbook_final: str, page_final: dict[str, str], file_code: dict[str, str]):
    content = plan.content
    found = []
    if handbook_final != content.handbook["code"]:
        found.append({"entity": "handbook", "title": content.handbook["title"],
                      "from": f"{HANDBOOK_CODE_PREFIX}@{content.handbook['code']}",
                      "to": f"{HANDBOOK_CODE_PREFIX}@{handbook_final}"})
    titles = {row["code"]: row["title"] for row in content.pages}
    found += [{"entity": "page", "title": titles[old], "from": f"{HANDBOOK_CODE_PREFIX}@{old}",
               "to": f"{HANDBOOK_CODE_PREFIX}@{new}"}
              for old, new in page_final.items() if old != new]
    names = {row["binding"]["file_code"]: row["binding"].get("title") or row.get("name") or "" for row in content.files}
    found += [{"entity": "file", "title": names.get(old, ""), "from": f"{FILE_CODE_PREFIX}@{old}", "to": f"{FILE_CODE_PREFIX}@{new}"}
              for old, new in file_code.items() if old != new]
    return found


__all__ = ["ImportReport", "apply_plan", "free_segment"]
