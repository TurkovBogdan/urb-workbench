"""``llm_providers`` fixtures: a database with the module's tables, the access table and the storage
tables; xAI answers captured live; the HTTP client of the module's router; a storage layout in a
temp folder.

The xAI answers in ``fixtures/`` were captured live on 2026-09-26 with the installation's key
(``grok-4.3``): a text, a function call, the answer to its result, structured output and both
model catalogues. Parsing is checked on them, not on answers written from the documentation: xAI's
Responses API differs from OpenAI's in details the documentation does not show.

The database is in-memory SQLite built from the ORM models; the ``core_connectors`` access table is
needed because the provider opens the access record on every call.
"""

from __future__ import annotations

import io
import json
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from src.core.api import register_exception_handlers
from src.core.config import Config
from src.core.database import close_database, init_database
from src.core.database.runtime import Base
from src.modules.core_storage import layout as storage_layout
from src.modules.core_storage import settings as storage_settings
from src.modules.core_storage.layout import StorageLayout
from src.modules.llm_providers.api import router
from src.modules.llm_providers.module import LlmProvidersModule
from src.modules.llm_providers.tools.source import reset_tool_source

_FIXTURES = Path(__file__).parent / "fixtures"
STORES = ("public", "private")


def xai_payload(name: str) -> dict[str, Any]:
    return json.loads((_FIXTURES / f"xai_{name}.json").read_text(encoding="utf-8"))


def image_bytes(
    size: tuple[int, int] = (64, 48), *, fmt: str = "PNG", mode: str = "RGB", **save: Any
) -> bytes:
    """A real picture: the module decodes the bytes before the storage takes them."""
    from PIL import Image

    buffer = io.BytesIO()
    Image.new(mode, size, (200, 30, 30, 128) if mode == "RGBA" else (200, 30, 30)).save(
        buffer, format=fmt, **save
    )
    return buffer.getvalue()


@pytest.fixture(autouse=True)
def _no_master_key(monkeypatch):
    """Access records in plain text — whatever ``SECRETS_KEY`` the developer's ``.env`` holds."""
    from src.modules.core_connectors.access import crypto

    monkeypatch.setattr(crypto, "configured_master_key", lambda: "")


@pytest.fixture(autouse=True)
def _clear_access_store():
    """The cache of access values lives in the process while every test has its own database:
    record ids repeat, and without a reset a test would get the values of the one before."""
    from src.modules.core_connectors.access.store import access_store

    access_store.clear()
    yield
    access_store.clear()


@pytest.fixture(autouse=True)
def _no_tool_source():
    """The chats' tool source is process-wide; a test starts without one and leaves none behind."""
    reset_tool_source()
    yield
    reset_tool_source()


@pytest.fixture
def storage(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> StorageLayout:
    """The storage layout in the test's temp folder with the default settings: chat pictures land
    there, not in ``runtime/test``."""
    layout = StorageLayout(tmp_path / "storage", tmp_path / "tmp", STORES)
    layout.ensure_dirs()
    monkeypatch.setattr(storage_layout, "_layout", layout)
    monkeypatch.setattr(storage_settings, "_current", None)
    return layout


@pytest.fixture
async def db(config: Config, storage: StorageLayout):
    engine = await init_database(config)
    import src.modules.core_connectors.access.model  # noqa: F401 — the access table
    import src.modules.core_storage.models  # noqa: F401 — the chat pictures
    import src.modules.llm_providers.models  # noqa: F401

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    try:
        yield storage
    finally:
        await close_database()


@pytest.fixture
async def pg_db(config: Config):
    """The schema on PostgreSQL, built by the module's migration chain — as on an installation."""
    from src.core.database.migrations import AlembicRunner

    engine = await init_database(config)
    await AlembicRunner(modules=[LlmProvidersModule()]).upgrade_head(engine)
    try:
        yield engine
    finally:
        await close_database()


@pytest.fixture
async def xai_access(db):
    from src.modules.core_connectors import service

    return await service.create_access(connector="xai", values={"api_key": "xai-test"})


@pytest.fixture
def xai_answers(monkeypatch):
    """The xAI connector's answers in turn, without the network. Returns the list of bodies sent."""
    from src.modules.core_connectors.connectors.xai import XaiConnector

    sent: list[dict[str, Any]] = []
    queue: list[Any] = []

    async def responses(self, params):
        sent.append(params.to_payload())
        answer = queue.pop(0)
        if isinstance(answer, BaseException):
            raise answer
        return answer

    monkeypatch.setattr(XaiConnector, "responses", responses)

    def load(*answers: Any) -> list[dict[str, Any]]:
        queue.extend(answers)
        return sent

    return load


@pytest.fixture
async def client(db):
    app = FastAPI()
    register_exception_handlers(app)
    app.include_router(router, prefix=LlmProvidersModule.internal_router_prefix)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c
