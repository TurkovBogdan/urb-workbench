"""Fixtures for the ``data_migration`` tests: an in-memory base with the tables of ``research`` and
``web_search``, the module's upload folder and the copy of the installation in temporary stand-ins,
the HTTP router on a bare app, and archives built from ``snapshots.world()``.

``db`` builds the schema from the models of the modules the import writes into, and of
``core_connectors`` for the fetch routes the background tasks of web search look up. ``copies``
replaces ``back_up``: the base is in memory, there is nothing on disk to copy, and the test sees
each copy asked for.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from pathlib import Path

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from src.core.api import register_exception_handlers
from src.core.backup import BackupRefused
from src.core.config import Config
from src.core.database import close_database, init_database
from src.core.database.runtime import Base
from src.modules.core_transfer import uploads
from src.modules.data_migration import runs
from src.modules.data_migration.api import router

from tests.modules.data_migration import snapshots

BASE = "/internal/data-migration"


@pytest.fixture(autouse=True)
def _no_run_left(monkeypatch: pytest.MonkeyPatch) -> None:
    """The current run is the process's: a run one test started must not reach the next."""
    monkeypatch.setattr(runs, "_current", None)


@pytest.fixture(autouse=True)
def uploads_folder(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    root = tmp_path / "transfer"
    monkeypatch.setattr(uploads, "transfer_root", lambda: root)
    return root


@pytest.fixture
async def db(config: Config):
    engine = await init_database(config)
    import src.modules.core_connectors.access.model  # noqa: F401 — the connections of a fetch route
    import src.modules.research.models  # noqa: F401
    import src.modules.web_search.models  # noqa: F401

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    try:
        yield engine
    finally:
        await close_database()


@pytest.fixture(autouse=True)
def _clear_access_store():
    from src.modules.core_connectors.access.store import access_store

    access_store.clear()
    yield
    access_store.clear()


@dataclass
class Copies:
    """The copies a run asked for; ``refusal`` — the next one is refused with it."""

    folder: Path
    taken: list[Path] = field(default_factory=list)
    refusal: str | None = None


@dataclass(frozen=True)
class _Copy:
    target: Path


@pytest.fixture
def copies(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Copies:
    record = Copies(folder=tmp_path / "copies")

    def back_up(config, target=None, *, made_by):
        if record.refusal is not None:
            raise BackupRefused(record.refusal)
        copy = record.folder / f"app.sqlite3.{len(record.taken) + 1}"
        record.taken.append(copy)
        return _Copy(target=copy)

    monkeypatch.setattr(runs, "back_up", back_up)
    return record


@pytest.fixture
async def client(db):
    app = FastAPI()
    register_exception_handlers(app)
    # The prefix mirrors the production one (``DataMigrationModule.internal_router_prefix``).
    app.include_router(router, prefix=BASE)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c


@pytest.fixture
def world_archive(tmp_path: Path) -> tuple[Path, snapshots.World]:
    build, world = snapshots.world()
    return snapshots.write(tmp_path / "urb-research-2026-11-30-0633.urbk", build), world


async def _chunks(path: Path) -> AsyncIterator[bytes]:
    yield path.read_bytes()


async def upload(path: Path) -> str:
    """The archive taken in as the page sends it; its upload id."""
    stored = await runs.UPLOADS.take(_chunks(path), path.name)
    return stored.upload_id


async def walk(run: runs.Run, *, pieces: int | None = None) -> list[runs.Piece]:
    """Send the run's pieces until it is finished — or ``pieces`` of them."""
    sent: list[runs.Piece] = []
    while pieces is None or len(sent) < pieces:
        piece = await runs.run_piece(run.code)
        sent.append(piece)
        if piece.finished:
            break
    return sent


async def imported(path: Path) -> tuple[runs.Run, list[runs.Piece]]:
    """A whole import of the archive: upload, run, every piece."""
    run = await runs.run_start(await upload(path))
    return run, await walk(run)
