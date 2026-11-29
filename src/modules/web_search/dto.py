"""DTOs of ``web_search`` — what the pages of the interface receive.

A code goes out as ``WEB_SEARCH@…`` or ``WEB_PAGE@…`` (``prefixed``: the type word only in JSON,
``model_dump()`` stays bare). Dates are the core's ``DatetimeUTCStr`` — the SQL format the
frontend parser expects.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict

from src.core.utils.date import DatetimeUTCStr
from src.modules.web_search.codes import prefixed
from src.modules.web_search.constants import PAGE_CODE_PREFIX, SEARCH_CODE_PREFIX

SearchCode = prefixed(SEARCH_CODE_PREFIX)
PageCode = prefixed(PAGE_CODE_PREFIX)


class SearchRow(BaseModel):
    """A search run in the list."""

    model_config = ConfigDict(from_attributes=True)

    code: SearchCode
    search_engine: str
    fetch_route: str | None
    status: str
    status_at: DatetimeUTCStr
    query: str
    params: dict[str, Any] | None
    error_status: int | None
    error_text: str | None
    created_at: DatetimeUTCStr
    updated_at: DatetimeUTCStr


class ResultRow(BaseModel):
    """A line of a run's results with the fields of its page: its state, the reason of its last
    attempt and, while it waits, when it is retried."""

    page_code: PageCode
    rank: int
    score: float | None
    summary: str | None
    meta: dict[str, Any] | None
    page_url: str
    page_title: str | None
    page_host: str
    page_status: str
    page_fetched_at: DatetimeUTCStr | None
    page_last_error: str | None = None
    page_retry_at: DatetimeUTCStr | None = None


class SearchDetail(SearchRow):
    results: list[ResultRow]


class PageRow(BaseModel):
    """A page in the list: its state, the reason of its last attempt and, while it waits in
    ``pending`` after a failed round, when the retry task fetches it again — without the text."""

    model_config = ConfigDict(from_attributes=True)

    code: PageCode
    type: str
    url: str
    host: str
    status: str
    status_at: DatetimeUTCStr
    title: str | None
    body_size: int | None
    revision: int
    fetched_at: DatetimeUTCStr | None
    created_at: DatetimeUTCStr
    updated_at: DatetimeUTCStr
    last_engine: str | None = None
    last_error: str | None = None
    retry_at: DatetimeUTCStr | None = None


class PageFetchRow(BaseModel):
    """One attempt to fetch a page; ``retry`` — its round: 0 for a run or a manual refetch."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    fetch_engine: str
    fetch_access_id: int | None
    retry: int
    error: str | None
    error_status: int | None
    error_text: str | None
    finished_at: DatetimeUTCStr | None
    created_at: DatetimeUTCStr


class PageDetail(PageRow):
    """A page whole: its text and every attempt, the newest first."""

    body: str | None
    fetches: list[PageFetchRow]


class RefetchPlan(BaseModel):
    """A run's pages without material and how many codes one refetch takes — the interface sends
    them piece by piece, so each request stays one wave of the primary route."""

    pages: list[PageRow]
    chunk_size: int


class EngineOption(BaseModel):
    """An engine or a route the launch form may name."""

    code: str
    label: str
    ready: bool


class EnginesInfo(BaseModel):
    """What the launch form chooses from: search engines, fetch routes, the default engine, and how
    many links a search takes — the module's default and the ceiling a launch may ask.

    The fetch route is empty by default: the pages then go by the module settings — the primary
    route, the fallback and their zones.
    """

    search: list[EngineOption]
    fetch: list[EngineOption]
    search_default: str
    pages_default: int
    pages_max: int


__all__ = [
    "EngineOption",
    "EnginesInfo",
    "PageCode",
    "PageDetail",
    "PageFetchRow",
    "PageRow",
    "RefetchPlan",
    "ResultRow",
    "SearchCode",
    "SearchDetail",
    "SearchRow",
]
