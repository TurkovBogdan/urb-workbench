"""Fixtures for the ``content_repair`` tests: an in-memory base with every table a run walks, the
installation's code words in the lookup, a stand-in for the copy, and the HTTP router on a bare app.

``db`` builds the schema from the models of every module the run reads — a single-module run
catches a missing FK target at once. ``copies`` replaces ``back_up``: the base is in memory, there
is nothing on disk to copy, and the test sees each copy asked for. ``world`` is one row of every
kind with codes the tests choose (``rows.py``).
"""

from __future__ import annotations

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
from src.modules.content_repair import runs
from src.modules.content_repair.api import router

from tests.modules.content_repair.rows import World, build_world

BASE = "/internal/content-repair"


@pytest.fixture(autouse=True)
def _registered_words(code_words) -> None:
    """The code words the assembled app registers, in a lookup registry of the test's own."""


@pytest.fixture(autouse=True)
def _no_run_left(monkeypatch: pytest.MonkeyPatch) -> None:
    """The current run is the process's: a run one test started must not reach the next."""
    monkeypatch.setattr(runs, "_current", None)


@pytest.fixture
async def db(config: Config):
    engine = await init_database(config)
    import src.core.models  # noqa: F401 — the module state, where the content version lives
    import src.modules.core_storage.models  # noqa: F401 — the files the bindings point at
    import src.modules.handbook.models  # noqa: F401
    import src.modules.research.models  # noqa: F401
    import src.modules.tasks.models  # noqa: F401
    import src.modules.web_search.models  # noqa: F401
    import src.modules.workspace.models  # noqa: F401 — the ``workspace_code`` FK target

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    try:
        yield engine
    finally:
        await close_database()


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
async def world(db) -> World:
    return await build_world()


@pytest.fixture
async def client(db):
    app = FastAPI()
    register_exception_handlers(app)
    app.include_router(router, prefix=BASE)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c
