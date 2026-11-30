"""The HTTP shapes of ``content_repair``."""

from __future__ import annotations

from pydantic import BaseModel, Field

from src.modules.content_repair.constants import PIECE_ROWS_MAX


class KindTotal(BaseModel):
    """A kind of texts and how many rows it holds, deleted ones too."""

    kind: str
    total: int


class OverviewOut(BaseModel):
    """What the page shows before a run: the content version and the rows of every kind."""

    content_version: int
    kinds: list[KindTotal]


class PlannedKind(KindTotal):
    """A kind in a run's plan, with the rows a piece of it takes."""

    piece_rows: int


class RunOut(BaseModel):
    """A run started: its code, the copy taken before it, and its plan in the order to walk."""

    code: str
    backup: str
    kinds: list[PlannedKind]


class PieceBody(BaseModel):
    """The next piece: the kind and how many of its rows."""

    kind: str
    limit: int = Field(ge=1, le=PIECE_ROWS_MAX)


class SkippedOut(BaseModel):
    """A text left as it was: its rewritten form does not fit the column."""

    kind: str
    codes: list[str]
    field: str
    references: int
    length: int
    limit: int


class PieceOut(BaseModel):
    """What a piece did. ``done`` — the kind is walked; ``finished`` — the whole run is."""

    kind: str
    processed: int
    fixed: int
    skipped: list[SkippedOut]
    done: bool
    finished: bool


__all__ = [
    "KindTotal",
    "OverviewOut",
    "PieceBody",
    "PieceOut",
    "PlannedKind",
    "RunOut",
    "SkippedOut",
]
