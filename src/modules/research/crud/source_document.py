"""CRUD of ``ResearchSourceDocument`` — sources: a found page and its review. Each function owns
its session, or writes in the caller's when it passes one.

**Reads join the page of content_search** by ``page_code`` — the url, the title, the status, and
for the searches its text in ``content_search_page_body``: research consumes the pages, it does
not copy them. They return pairs ``(source, page | None)``; the page may be gone — a purge in
content_search does not reach here, the reference is soft.

The state of a source follows its page in two ways only, as it always did: ``revive_by_pages``
lifts ``error`` from every source of a page that has its material now, in any research, and
``reset_by_codes`` sets the requested sources by their pages after a refetch, verdict dropped.
A review needs the material, and «without material» is one rule for every caller: the source says
``error``, or its page has no text. Such a source is refused a review — there is nothing to judge
it by, or the snapshot of its search has not been moved on by a refetch yet.
"""

from __future__ import annotations

from sqlalchemy import and_, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.database import session_scope, write_scope
from src.modules.content_search.constants import STATUS_DONE
from src.modules.content_search.models import (
    ContentSearchPage,
    ContentSearchPageBody,
    ContentSearchQueryResult,
)
from src.modules.core_changes import UPDATED, mark_changes
from src.modules.research.codes import tagged
from src.modules.research.constants import (
    DOC_ERROR,
    DOC_PENDING,
    DOC_VERDICTS,
    RELEVANCE_MAX,
    RELEVANCE_MIN,
    SOURCE_DOCUMENT_CODE_PREFIX,
    SOURCE_DOCUMENT_ENTITY,
)
from src.modules.research.crud.common import clean, free_code, writing
from src.modules.research.crud.tree import require_live_query, shown_with_research
from src.modules.research.errors import SOURCE_NO_CONTENT, ResearchRuleError
from src.modules.research.models import Research, ResearchSourceDocument, ResearchSourceQuery

SourceDocumentWithPage = tuple[ResearchSourceDocument, ContentSearchPage | None]

_SYNC_OFF = {"synchronize_session": False}


def has_material(page: ContentSearchPage | None) -> bool:
    """The page holds its text. Only a ``done`` page does, and it keeps the text once it has one."""
    return page is not None and page.status == STATUS_DONE


def needs_material(doc: ResearchSourceDocument, page: ContentSearchPage | None) -> bool:
    """A source the material has to be brought to: it says ``error``, or its page has no text — a
    source written before a search checked for the text, or one reviewed blind."""
    return doc.status == DOC_ERROR or not has_material(page)


# ``needs_material`` in SQL, over the page joined to the source; a page that is gone has no text.
_WITHOUT_MATERIAL = or_(
    ResearchSourceDocument.status == DOC_ERROR,
    ContentSearchPage.code.is_(None),
    ContentSearchPage.status != STATUS_DONE,
)


async def source_document_create(
    *,
    query_code: str,
    page_code: str,
    summary: str | None = None,
    status: str = DOC_PENDING,
    session: AsyncSession | None = None,
) -> ResearchSourceDocument:
    """A new source of a live search; its area and research are the search's."""
    async with writing(session) as s:
        search = await require_live_query(s, query_code)
        row = ResearchSourceDocument(
            code=await free_code(s, ResearchSourceDocument),
            research_code=search.research_code,
            area_code=search.area_code,
            query_code=query_code,
            page_code=page_code,
            summary=summary or "",
            status=status,
        )
        s.add(row)
        await s.flush()
        await s.refresh(row)
    return row


def _with_page():
    return select(ResearchSourceDocument, ContentSearchPage).outerjoin(
        ContentSearchPage, ResearchSourceDocument.page_code == ContentSearchPage.code
    )


async def source_document_get(
    code: str, *, include_deleted: bool = False
) -> SourceDocumentWithPage | None:
    statement = _with_page().where(ResearchSourceDocument.code == code)
    if not include_deleted:
        statement = statement.where(ResearchSourceDocument.deleted_at.is_(None))
    async with session_scope() as s:
        row = (await s.execute(statement)).first()
    return (row[0], row[1]) if row else None


async def sources_any(codes: list[str]) -> list[SourceDocumentWithPage]:
    """Sources by codes with their pages, deleted ones included — for the previews of their codes."""
    if not codes:
        return []
    statement = _with_page().where(ResearchSourceDocument.code.in_(codes))
    async with session_scope() as s:
        return [(doc, page) for doc, page in (await s.execute(statement)).all()]


async def _list(
    condition, *, status: str | None, include_deleted: bool, without_material: bool = False
) -> list[SourceDocumentWithPage]:
    """Sources by a condition of their level with their pages, in the order the searches ran.

    Within a search — by the rank of its result: a search writes all its sources within one second,
    and time with a random code as the tiebreaker shuffled them. The rank lives with the run in
    content_search; a source whose result row is gone falls to the end of its search.
    ``without_material`` — only the sources ``needs_material`` names.
    """
    statement = (
        _with_page()
        .join(ResearchSourceQuery, ResearchSourceQuery.code == ResearchSourceDocument.query_code)
        .outerjoin(
            ContentSearchQueryResult,
            and_(
                ContentSearchQueryResult.query_code == ResearchSourceQuery.search_code,
                ContentSearchQueryResult.page_code == ResearchSourceDocument.page_code,
            ),
        )
        .where(condition)
    )
    if status is not None:
        statement = statement.where(ResearchSourceDocument.status == status)
    if without_material:
        statement = statement.where(_WITHOUT_MATERIAL)
    if not include_deleted:
        statement = statement.where(ResearchSourceDocument.deleted_at.is_(None))
    statement = statement.order_by(
        ResearchSourceQuery.created_at.asc(),
        ResearchSourceQuery.code.asc(),
        ContentSearchQueryResult.rank.asc().nulls_last(),
        ResearchSourceDocument.code.asc(),
    )
    async with session_scope() as s:
        return [(doc, page) for doc, page in (await s.execute(statement)).all()]


async def source_document_list_by_query(
    query_code: str,
    *,
    status: str | None = None,
    include_deleted: bool = False,
    without_material: bool = False,
) -> list[SourceDocumentWithPage]:
    return await _list(
        ResearchSourceDocument.query_code == query_code,
        status=status,
        include_deleted=include_deleted,
        without_material=without_material,
    )


async def source_document_list_by_area(
    area_code: str,
    *,
    status: str | None = None,
    include_deleted: bool = False,
    without_material: bool = False,
) -> list[SourceDocumentWithPage]:
    return await _list(
        ResearchSourceDocument.area_code == area_code,
        status=status,
        include_deleted=include_deleted,
        without_material=without_material,
    )


async def source_document_list_by_research(
    research_code: str,
    *,
    status: str | None = None,
    include_deleted: bool = False,
    without_material: bool = False,
) -> list[SourceDocumentWithPage]:
    return await _list(
        ResearchSourceDocument.research_code == research_code,
        status=status,
        include_deleted=include_deleted,
        without_material=without_material,
    )


async def source_document_list_by_codes(
    codes: list[str], *, include_deleted: bool = False
) -> list[SourceDocumentWithPage]:
    """Sources by their codes, in the order the searches ran — a snapshot after a refetch."""
    if not codes:
        return []
    return await _list(
        ResearchSourceDocument.code.in_(codes), status=None, include_deleted=include_deleted
    )


async def source_document_revive_by_pages(page_codes: list[str]) -> None:
    """Put back in the review queue the sources whose pages have their material now.

    By ``page_code``, not by area: one page is shared by several researches, and a page that came
    alive must lift ``error`` from **all** its sources — otherwise a neighbour research keeps
    ``error`` over a page with a text. Reviewed sources (``kept`` / ``filtered``) are left alone:
    their verdict is passed already.
    """
    if not page_codes:
        return
    fetched = select(ContentSearchPage.code).where(
        ContentSearchPage.code.in_(page_codes), ContentSearchPage.status == STATUS_DONE
    )
    async with write_scope() as s:
        codes = list(
            await s.scalars(
                select(ResearchSourceDocument.code).where(
                    ResearchSourceDocument.page_code.in_(fetched),
                    ResearchSourceDocument.status == DOC_ERROR,
                )
            )
        )
        if codes:
            await s.execute(
                update(ResearchSourceDocument)
                .where(ResearchSourceDocument.code.in_(codes))
                .values(status=DOC_PENDING)
                .execution_options(**_SYNC_OFF)
            )
            mark_changes(s, SOURCE_DOCUMENT_ENTITY, UPDATED, codes)


async def source_document_reset_by_codes(codes: list[str]) -> None:
    """Set the requested sources by their pages after a refetch: the material came — ``pending``
    (back in the review queue), it did not — ``error``.

    Unlike ``revive_by_pages`` this takes **exactly** the sources asked for and drops their
    verdict: it was passed on the old material, and the page was just fetched again. The relevance
    and the note stay — the earlier review reads on. A source that went to the trash while its
    page was being fetched keeps its verdict: nobody would see it drop, and the caller answers it
    as gone.
    """
    if not codes:
        return
    statement = (
        select(ResearchSourceDocument.code, ContentSearchPage.status)
        .outerjoin(ContentSearchPage, ResearchSourceDocument.page_code == ContentSearchPage.code)
        .where(ResearchSourceDocument.code.in_(codes), ResearchSourceDocument.deleted_at.is_(None))
    )
    async with write_scope() as s:
        by_material: dict[str, list[str]] = {DOC_PENDING: [], DOC_ERROR: []}
        for code, page_status in (await s.execute(statement)).all():
            by_material[DOC_PENDING if page_status == STATUS_DONE else DOC_ERROR].append(code)
        for status, matching in by_material.items():
            if not matching:
                continue
            await s.execute(
                update(ResearchSourceDocument)
                .where(ResearchSourceDocument.code.in_(matching))
                .values(status=status)
                .execution_options(**_SYNC_OFF)
            )
            mark_changes(s, SOURCE_DOCUMENT_ENTITY, UPDATED, matching)


async def source_material_by_research(
    research_code: str, *, include_deleted: bool = False
) -> list[tuple[str, str]]:
    """``(source code, page text)`` across a research — the corpus of the deep search.

    The material lives in content_search, the source only refers to its page; two columns, not
    rows — on a big research that is a dozen megabytes of text.
    """
    statement = (
        select(ResearchSourceDocument.code, ContentSearchPageBody.body)
        .join(ContentSearchPageBody, ContentSearchPageBody.page_code == ResearchSourceDocument.page_code)
        .where(ResearchSourceDocument.research_code == research_code)
    )
    if not include_deleted:
        statement = statement.where(ResearchSourceDocument.deleted_at.is_(None))
    async with session_scope() as s:
        return [(code, body) for code, body in (await s.execute(statement)).all()]


async def source_search_texts() -> list[tuple[str, str]]:
    """``(research_code, the source's whole text in one string)`` for every source its research's
    page shows.

    What a source consists of for the search its CRUD knows: the engine's snippet (``summary``),
    the reviewer's ``note`` and the page's material. A source without material still brings its
    snippet and note. This is the costliest layer of the registry search — the material is an order
    of magnitude more than everything written by hand — so it is read only when asked for.
    """
    statement = (
        select(
            ResearchSourceDocument.research_code,
            ResearchSourceDocument.summary,
            ResearchSourceDocument.note,
            ContentSearchPageBody.body,
        )
        .join(Research, Research.code == ResearchSourceDocument.research_code)
        .outerjoin(
            ContentSearchPageBody, ContentSearchPageBody.page_code == ResearchSourceDocument.page_code
        )
        .where(shown_with_research(ResearchSourceDocument))
    )
    async with session_scope() as s:
        rows = (await s.execute(statement)).all()
    return [(research_code, "\n".join(filter(None, texts))) for research_code, *texts in rows]


async def source_document_status_counts_by_research_codes(
    research_codes: list[str],
) -> dict[str, dict[str, int]]:
    """``research_code → {status: how many sources its page shows}`` in one ``GROUP BY``."""
    if not research_codes:
        return {}
    statement = (
        select(ResearchSourceDocument.research_code, ResearchSourceDocument.status, func.count())
        .join(Research, Research.code == ResearchSourceDocument.research_code)
        .where(
            ResearchSourceDocument.research_code.in_(research_codes),
            shown_with_research(ResearchSourceDocument),
        )
        .group_by(ResearchSourceDocument.research_code, ResearchSourceDocument.status)
    )
    counts: dict[str, dict[str, int]] = {}
    async with session_scope() as s:
        for research_code, status, count in (await s.execute(statement)).all():
            counts.setdefault(research_code, {})[status] = count
    return counts


async def source_document_review(
    code: str, *, status: str, relevance: int, note: str | None = None
) -> ResearchSourceDocument | None:
    """Review a source in one write: the verdict (``kept`` / ``filtered``), the relevance (1–10)
    and, when given, the note — ``None`` keeps the earlier one. ``None`` — no live source.

    A verdict may be passed again, but only on a source with its material (``needs_material``):
    without a text there is nothing to judge, and a verdict passed blind would hide the source
    from every refetch. A source in ``error`` waits for a refetch even when content_search has
    fetched its page since: the search is a snapshot, and only a refetch moves it on. The refusal
    — ``SOURCE_NO_CONTENT`` — writes nothing.
    """
    if status not in DOC_VERDICTS:
        raise ValueError(f"status must be one of: {', '.join(DOC_VERDICTS)}.")
    if not RELEVANCE_MIN <= relevance <= RELEVANCE_MAX:
        raise ValueError(f"relevance must be between {RELEVANCE_MIN} and {RELEVANCE_MAX}.")
    clean(note, "Review note", prose=True)
    async with write_scope() as s:
        row = await s.get(ResearchSourceDocument, code)
        if row is None or row.deleted_at is not None:
            return None
        if needs_material(row, await s.get(ContentSearchPage, row.page_code)):
            tagged_code = tagged(SOURCE_DOCUMENT_CODE_PREFIX, code)
            raise ResearchRuleError(
                SOURCE_NO_CONTENT,
                f"Source {tagged_code} has no content yet — its search did not get the page's "
                "text. Bring the material in with sources_refetch first: a text the content "
                "archive has fetched since is taken without downloading.",
                params={"code": tagged_code},
            )
        row.status = status
        row.relevance = relevance
        if note is not None:
            row.note = note
        await s.flush()
        await s.refresh(row)
    return row


__all__ = [
    "SourceDocumentWithPage",
    "has_material",
    "needs_material",
    "source_document_create",
    "source_document_get",
    "source_document_list_by_area",
    "source_document_list_by_codes",
    "source_document_list_by_query",
    "source_document_list_by_research",
    "source_document_reset_by_codes",
    "source_document_review",
    "source_document_revive_by_pages",
    "source_document_status_counts_by_research_codes",
    "source_material_by_research",
    "source_search_texts",
    "sources_any",
]
