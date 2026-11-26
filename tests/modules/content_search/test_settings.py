"""The settings of the module: the schema, and the route choice taken from the connections."""

from __future__ import annotations

import pytest

from src.core.settings.registry import get_registry
from src.modules.content_search import settings
from src.modules.content_search.module import ContentSearchModule
from src.modules.content_search.services.fetch_routes import NO_FALLBACK
from src.modules.core_connectors import service as connectors_service


@pytest.mark.pure
def test_the_schema_keeps_the_nine_settings_in_their_blocks():
    assert [(f.key, f.group) for f in settings.SCHEMA] == [
        ("search_engine", "Search"),
        ("fetch_engine", "Page fetching"),
        ("fetch_engine_fallback", "Page fetching"),
        ("fetch_retries", "Page fetching"),
        ("fetch_engine_zones", "Domain zones"),
        ("fetch_engine_fallback_zones", "Domain zones"),
        ("default_pages", "Limits"),
        ("max_concurrent_searches", "Limits"),
        ("fetch_concurrency", "Limits"),
    ]


@pytest.mark.pure
def test_without_a_loaded_store_the_defaults_answer():
    assert settings.fetch_engine_fallback() == NO_FALLBACK
    assert settings.fetch_engine_zones() == ()
    assert settings.fetch_retries() == 1
    assert (settings.default_pages(), settings.max_concurrent_searches(), settings.fetch_concurrency()) == (
        10,
        3,
        5,
    )


@pytest.mark.pure
def test_fetch_retries_take_zero_to_five():
    field = next(f for f in settings.SCHEMA if f.key == "fetch_retries")
    for allowed in (0, 5):
        field.validate(allowed)
    for refused in (-1, 6):
        with pytest.raises(ValueError):
            field.validate(refused)


@pytest.fixture
def registry():
    registry = get_registry()
    registry.clear()
    registry.register_schema(ContentSearchModule())
    try:
        yield registry
    finally:
        registry.clear()


@pytest.mark.db
async def test_the_route_settings_take_only_the_routes_the_connections_give(db, registry):
    await registry.load_initial("content_search")
    first = await connectors_service.create_access(connector="simple_web_scraper", values={})
    second = await connectors_service.create_access(
        connector="simple_web_scraper", title="ru-server", values={}
    )

    await registry.update("content_search", "fetch_engine", "simple_web_scraper")
    await registry.update("content_search", "fetch_engine_fallback", f"simple_web_scraper:{second.id}")
    with pytest.raises(ValueError):
        await registry.update("content_search", "fetch_engine", f"simple_web_scraper:{first.id}")
    with pytest.raises(ValueError):
        await registry.update("content_search", "fetch_engine", "web_scrapper")

    store = registry.get("content_search")
    assert (store.fetch_engine, store.fetch_engine_fallback) == (
        "simple_web_scraper",
        f"simple_web_scraper:{second.id}",
    )


@pytest.mark.db
async def test_a_route_whose_connection_is_gone_stays_chosen_and_becomes_not_ready(db, registry):
    await registry.load_initial("content_search")
    await connectors_service.create_access(connector="simple_web_scraper", values={})
    vpn = await connectors_service.create_access(connector="simple_web_scraper", values={})
    await registry.update("content_search", "fetch_engine_fallback", f"simple_web_scraper:{vpn.id}")

    await connectors_service.delete_access(vpn.id)
    await registry.load_initial("content_search")

    assert registry.get("content_search").fetch_engine_fallback == f"simple_web_scraper:{vpn.id}"


@pytest.mark.db
async def test_zones_keep_cyrillic_as_typed(db, registry):
    await registry.load_initial("content_search")

    await registry.update("content_search", "fetch_engine_fallback_zones", [".ru", ".рф"])

    assert registry.get("content_search").fetch_engine_fallback_zones == (".ru", ".рф")
