"""core_connectors fixtures: a database with the access table, an HTTP client, the master key."""

from __future__ import annotations

import base64
import os

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from src.core.api import register_exception_handlers
from src.core.config import Config
from src.core.database import close_database, init_database
from src.core.database.runtime import Base
from src.modules.core_connectors.api import internal_router


@pytest.fixture
async def db(config: Config):
    engine = await init_database(config)
    import src.modules.core_connectors.access.model  # noqa: F401 — register tables

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    try:
        yield
    finally:
        await close_database()


@pytest.fixture
async def client(db):
    app = FastAPI()
    register_exception_handlers(app)
    app.include_router(internal_router, prefix="/internal")
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c


@pytest.fixture(autouse=True)
def _clear_access_store():
    """The cache of access values lives in the process, while every test has its own database.

    Record ids repeat from test to test, so without a reset the second test would get the values
    of the first.
    """
    from src.modules.core_connectors.access.store import access_store

    access_store.clear()
    yield
    access_store.clear()


@pytest.fixture(autouse=True)
def _no_master_key(monkeypatch):
    """By default the run goes without encryption — whatever the developer's `.env` holds.

    An installation issues itself a key at its first start, and it lies in the same `.env` that
    `Config` reads in the tests. Without this stub the run would depend on whether the application
    was ever started on the machine.
    """
    from src.modules.core_connectors.access import crypto

    monkeypatch.setattr(crypto, "configured_master_key", lambda: "")


@pytest.fixture
def master_key(monkeypatch) -> str:
    """Switch encryption on for the test."""
    from src.modules.core_connectors.access import crypto

    key = base64.urlsafe_b64encode(os.urandom(32)).decode().rstrip("=")
    monkeypatch.setattr(crypto, "configured_master_key", lambda: key)
    return key
