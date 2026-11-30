"""The HTTP shapes of ``data_migration``."""

from __future__ import annotations

from pydantic import BaseModel


class UploadOut(BaseModel):
    """An archive taken in: its upload id, the browser's name for it, its size."""

    upload_id: str
    file_name: str
    size: int


class RunBody(BaseModel):
    """The upload a run imports."""

    upload_id: str


class ArchiveOut(BaseModel):
    """What the manifest says of the archive: its name, its build and the installation it came
    from. ``created_at`` — the build's start, UTC, ``YYYY-MM-DD HH:MM:SS``."""

    file_name: str
    archive_id: str
    created_at: str
    install_id: str
    app_version: str


class PlannedTable(BaseModel):
    """A table of the run's plan and how many rows the archive holds in it."""

    table: str
    total: int


class RunOut(BaseModel):
    """A run started: its code, the copy taken before it, the archive, and its tables in the order
    they are written."""

    code: str
    backup: str
    archive: ArchiveOut
    tables: list[PlannedTable]


class PieceOut(BaseModel):
    """What a piece did: the rows it took of its table — written, skipped as here already, missing
    what they hang on; ``dangling`` — of those written, the ones naming a run or a page the archive
    lacks. ``done`` — the table is walked; ``finished`` — the whole run is."""

    table: str | None
    processed: int
    added: int
    skipped: int
    missing: int
    dangling: int
    done: bool
    finished: bool


__all__ = ["ArchiveOut", "PieceOut", "PlannedTable", "RunBody", "RunOut", "UploadOut"]
