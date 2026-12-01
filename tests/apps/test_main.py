"""apps/app: integration assembly — health, CORS, lifespan."""

from __future__ import annotations

import importlib
import sys
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from src.core.config import Config

SERVER = "src.apps.app.server"


@pytest.fixture
def server_app(assembly_config: Config, monkeypatch: pytest.MonkeyPatch) -> Iterator[FastAPI]:
    """The app of ``src.apps.app.server``, imported anew for the test.

    The module builds its app at import from ``Config()``, which reads the checkout's ``.env`` —
    and that names the stand's own file storage. Here ``STORAGE_PATH`` names the folder of
    ``assembly_config``, which puts back what the build sets process-wide; the module is dropped
    after the test, so the next one builds its app anew as well.
    """
    monkeypatch.setenv("STORAGE_PATH", assembly_config.storage_path)
    monkeypatch.delitem(sys.modules, SERVER, raising=False)
    yield importlib.import_module(SERVER).app
    sys.modules.pop(SERVER, None)


@pytest.mark.db
async def test_health(server_app: FastAPI, assembly_config: Config):
    transport = ASGITransport(app=server_app)
    async with server_app.router.lifespan_context(server_app):
        async with AsyncClient(transport=transport, base_url="http://test") as c:
            r = await c.get("/internal/health")
            assert r.status_code == 200
            assert r.json() == {"status": "ok"}

    # The startup makes the stores of the file storage: they lie in the test's folder.
    assert (Path(assembly_config.storage_path) / "public").is_dir()


@pytest.mark.pure
async def test_cors_headers_on_preflight(server_app: FastAPI):
    origin = f"http://localhost:{Config().server_vite_port}"
    transport = ASGITransport(app=server_app)
    async with AsyncClient(transport=transport, base_url="http://test") as c:
        r = await c.options(
            "/internal/health",
            headers={
                "Origin": origin,
                "Access-Control-Request-Method": "GET",
            },
        )
        assert r.status_code in (200, 204)
        assert r.headers.get("access-control-allow-origin") == origin


@pytest.mark.pure
def test_health_route_registered(server_app: FastAPI):
    from fastapi.routing import iter_route_contexts

    paths = {r.path for r in iter_route_contexts(server_app.routes)}
    assert "/internal/health" in paths
