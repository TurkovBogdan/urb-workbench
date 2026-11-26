"""The model registry and the cost: a sync only fills in, the cost is the provider's when it says."""

from __future__ import annotations

import pytest

from src.modules.llm_providers.client import LlmClient
from src.modules.llm_providers.constants import (
    COMPLETION_STATUS_ERROR,
    COMPLETION_STATUS_OK,
    PROVIDER_XAI,
)
from src.modules.llm_providers.crud.llm_model import (
    model_get,
    model_list,
    model_update,
    model_upsert_many,
)
from src.modules.llm_providers.models import LlmProvidersCompletion
from src.modules.llm_providers.providers.xai import model_infos
from src.modules.llm_providers.services.cost import calculate_cost, session_cost
from src.modules.llm_providers.services.registry import registry_rows, sync_models
from src.modules.llm_providers.services.sessions import chat_open
from tests.modules.llm_providers.conftest import xai_payload


class _CatalogueProvider:
    name = PROVIDER_XAI

    def __init__(self, fail: bool = False) -> None:
        self.fail = fail

    async def list_models(self):
        if self.fail:
            raise RuntimeError("catalogue is down")
        payload = xai_payload("models")
        return model_infos(payload["models"], payload["language_models"])


def _client(provider) -> LlmClient:
    client = LlmClient()
    client.register_provider(provider)
    return client


# ── the sync ────────────────────────────────────────────────────────────


@pytest.mark.db
async def test_first_sync_registers_the_whole_catalogue(db):
    report = await sync_models(_client(_CatalogueProvider()))

    assert (report.providers_synced, report.models_total, report.models_added) == (1, 13, 13)
    grok = await model_get("xai@grok-4.3")
    assert grok is not None
    assert grok.enabled is True
    assert grok.price_input == pytest.approx(1.25)
    assert grok.cached_price_input == pytest.approx(0.2)
    assert grok.context_window == 1000000
    assert grok.published_at is not None


@pytest.mark.db
async def test_generators_arrive_switched_off(db):
    await sync_models(_client(_CatalogueProvider()))

    enabled = {row.model for row in await model_list(enabled=True)}
    assert "grok-imagine-image" not in enabled
    assert "grok-4.3" in enabled
    assert len(enabled) == 8


@pytest.mark.db
async def test_resync_keeps_manual_edits_and_only_fills_gaps(db):
    client = _client(_CatalogueProvider())
    await sync_models(client)
    await model_update(
        "xai@grok-4.3",
        {"price_input": 9.99, "enabled": False, "supports_function": True, "context_window": None},
    )

    report = await sync_models(client)

    grok = await model_get("xai@grok-4.3")
    assert report.models_added == 0
    assert report.models_updated == 1
    assert grok.price_input == pytest.approx(9.99)
    assert grok.enabled is False
    assert grok.supports_function is True
    # The context window the person erased is a blank, and the sync fills it in.
    assert grok.context_window == 1000000


@pytest.mark.db
async def test_second_sync_of_an_unchanged_catalogue_changes_nothing(db):
    client = _client(_CatalogueProvider())
    await sync_models(client)

    report = await sync_models(client)

    assert (report.models_added, report.models_updated) == (0, 0)


@pytest.mark.db
async def test_failing_provider_lands_in_errors(db):
    report = await sync_models(_client(_CatalogueProvider(fail=True)))

    assert report.providers_synced == 0
    assert report.errors == ["xai: RuntimeError: catalogue is down"]
    assert await model_list() == []


@pytest.mark.db
async def test_upsert_skips_rows_without_identity_and_duplicates(db):
    added, updated = await model_upsert_many(
        [
            {"provider": "xai", "model": ""},
            {"provider": "xai", "model": "a", "price_input": 1.0},
            {"provider": "xai", "model": "a", "price_input": 2.0},
        ]
    )

    assert (added, updated) == (1, 0)
    assert (await model_get("xai@a")).price_input == 1.0


@pytest.mark.db
async def test_update_refuses_columns_that_are_not_editable(db):
    await model_upsert_many([{"provider": "xai", "model": "a"}])

    with pytest.raises(ValueError, match="provider"):
        await model_update("xai@a", {"provider": "other"})


@pytest.mark.db
async def test_query_filters_by_code_substring_case_insensitively(db):
    await sync_models(_client(_CatalogueProvider()))

    found = [row.model for row in await model_list(query="IMAGINE-IMAGE")]

    assert found == ["grok-imagine-image", "grok-imagine-image-2.0", "grok-imagine-image-quality"]


@pytest.mark.db
async def test_query_folds_the_case_of_cyrillic_too(db):
    """SQLite's ``lower()`` folds ASCII only; the registry compares in Python, so a capitalised
    Cyrillic code is found by a lower-case query — the same answer as on PostgreSQL."""
    await model_upsert_many(
        [{"provider": "xai", "model": "Модель-Тест"}, {"provider": "xai", "model": "другая"}]
    )

    found = [row.model for row in await model_list(query="модель-тест")]

    assert found == ["Модель-Тест"]


@pytest.mark.db
async def test_query_takes_wildcards_literally(db):
    await model_upsert_many(
        [{"provider": "xai", "model": "a_b"}, {"provider": "xai", "model": "aXb"}, {"provider": "xai", "model": "100%"}]
    )

    assert [row.model for row in await model_list(query="a_")] == ["a_b"]
    assert [row.model for row in await model_list(query="%")] == ["100%"]


@pytest.mark.pure
def test_rows_leave_unknown_capabilities_out():
    """What the provider kept silent about is not in the row: a new model gets ``NULL``, not a
    guess."""
    payload = xai_payload("models")
    infos = model_infos(payload["models"], payload["language_models"])
    rows = {row["model"]: row for row in registry_rows(infos)}

    assert "supports_function" not in rows["grok-4.3"]
    assert "input_text" not in rows["grok-imagine-video"]
    assert rows["grok-imagine-video"]["enabled"] is False


# ── the cost ────────────────────────────────────────────────────────────


@pytest.mark.pure
def test_billed_cost_wins_over_the_price_list():
    usage = {"cost_usd": 0.0005581, "input_tokens": 10**6}

    assert calculate_cost(
        usage, price_input=100.0, cached_price_input=None, price_output=100.0
    ) == pytest.approx(0.0005581)


@pytest.mark.pure
def test_price_list_cost_uses_the_cached_price_for_cache_reads():
    """The same tokens as in the live answer: 78 fresh, 128 from the cache, 174 out."""
    usage = {"input_tokens": 78, "cache_read_input_tokens": 128, "output_tokens": 174}

    cost = calculate_cost(usage, price_input=1.25, cached_price_input=0.2, price_output=2.5)

    assert cost == pytest.approx(0.0005581, rel=1e-3)


@pytest.mark.pure
def test_unknown_cached_price_falls_back_to_the_input_price():
    usage = {"input_tokens": 0, "cache_read_input_tokens": 10**6, "output_tokens": 0}

    assert calculate_cost(
        usage, price_input=1.0, cached_price_input=None, price_output=None
    ) == pytest.approx(1.0)


@pytest.mark.pure
def test_no_prices_means_unknown_cost():
    assert calculate_cost(
        {"input_tokens": 5}, price_input=None, cached_price_input=None, price_output=None
    ) is None


@pytest.mark.pure
def test_non_finite_price_is_ignored():
    assert calculate_cost(
        {"input_tokens": 5}, price_input=float("nan"), cached_price_input=None, price_output=None
    ) is None


async def _completion(session_id: int, *, status: str, usage: dict, model: str = "grok-4.3"):
    from src.core.database import write_scope

    async with write_scope() as s:
        s.add(
            LlmProvidersCompletion(
                session_id=session_id,
                provider=PROVIDER_XAI,
                model=model,
                status=status,
                usage=usage,
                duration_ms=100,
            )
        )


@pytest.mark.db
async def test_session_cost_sums_billed_and_priced_calls_and_counts_failures(db):
    await model_upsert_many(
        [{"provider": "xai", "model": "grok-4.3", "price_input": 1.0, "price_output": 2.0}]
    )
    session = await chat_open()
    await _completion(session.id, status=COMPLETION_STATUS_OK, usage={"cost_usd": 0.5, "input_tokens": 1})
    await _completion(
        session.id,
        status=COMPLETION_STATUS_OK,
        usage={"input_tokens": 10**6, "output_tokens": 10**6},
    )
    await _completion(session.id, status=COMPLETION_STATUS_ERROR, usage={})

    cost = await session_cost(session.id)

    assert cost.total_cost == pytest.approx(3.5)
    assert cost.per_model == {"xai@grok-4.3": pytest.approx(3.5)}
    assert (cost.completions, cost.failed, cost.duration_ms) == (3, 1, 300)
    assert cost.input_tokens == 10**6 + 1


@pytest.mark.db
async def test_session_cost_of_an_unpriced_model_is_unknown(db):
    session = await chat_open()
    await _completion(
        session.id, status=COMPLETION_STATUS_OK, usage={"input_tokens": 5}, model="mystery"
    )

    cost = await session_cost(session.id)

    assert cost.total_cost is None
    assert cost.per_model == {"xai@mystery": None}
