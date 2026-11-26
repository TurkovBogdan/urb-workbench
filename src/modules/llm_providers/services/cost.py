"""The cost of a call and of a session: the one billed by the provider if it said, else by the
registry.

xAI reports the cost itself (``usage.cost_usd``), and it is more exact than any recount: it takes
the long context, the server-side tools and the cache price into account. The recount by registry
prices stays for providers that keep silent, and for a call whose model is in the registry while
the answer carries no cost.

The cache price lies in the registry as a column of its own: cache multipliers differ between
providers, and none is applied across the board.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any

from src.modules.llm_providers.constants import COMPLETION_STATUS_OK
from src.modules.llm_providers.crud.completion import completion_list_by_session
from src.modules.llm_providers.crud.llm_model import model_code, model_get

_PER_MILLION = 1_000_000


def _finite(value: float | None) -> float | None:
    if value is None:
        return None
    number = float(value)
    return number if math.isfinite(number) else None


def calculate_cost(
    usage: dict[str, Any],
    *,
    price_input: float | None,
    cached_price_input: float | None,
    price_output: float | None,
) -> float | None:
    """USD by the token counters and the prices per 1M. ``None`` — there is no price at all."""
    billed = usage.get("cost_usd")
    if billed:
        return float(billed)
    input_price = _finite(price_input)
    output_price = _finite(price_output)
    if input_price is None and output_price is None:
        return None
    cached_price = _finite(cached_price_input)
    fresh = int(usage.get("input_tokens") or 0) + int(
        usage.get("cache_creation_input_tokens") or 0
    )
    cached = int(usage.get("cache_read_input_tokens") or 0)
    output = int(usage.get("output_tokens") or 0)
    cost = 0.0
    if input_price is not None:
        cost += fresh * input_price / _PER_MILLION
        cost += cached * (cached_price if cached_price is not None else input_price) / _PER_MILLION
    if output_price is not None:
        cost += output * output_price / _PER_MILLION
    return cost


@dataclass
class SessionCost:
    session_id: int
    total_cost: float | None
    input_tokens: int
    cached_input_tokens: int
    output_tokens: int
    completions: int
    failed: int
    duration_ms: int
    per_model: dict[str, float | None] = field(default_factory=dict)


async def session_cost(session_id: int) -> SessionCost:
    """The session's total. Failed calls are counted but cost nothing — xAI does not bill them."""
    rows = await completion_list_by_session(session_id)
    prices: dict[str, tuple[float | None, float | None, float | None]] = {}
    per_model: dict[str, float | None] = {}
    total = SessionCost(
        session_id=session_id,
        total_cost=None,
        input_tokens=0,
        cached_input_tokens=0,
        output_tokens=0,
        completions=len(rows),
        failed=0,
        duration_ms=0,
    )
    for row in rows:
        total.duration_ms += row.duration_ms or 0
        if row.status != COMPLETION_STATUS_OK:
            total.failed += 1
            continue
        usage = row.usage or {}
        total.input_tokens += int(usage.get("input_tokens") or 0)
        total.cached_input_tokens += int(usage.get("cache_read_input_tokens") or 0)
        total.output_tokens += int(usage.get("output_tokens") or 0)
        code = model_code(row.provider, row.model)
        if code not in prices:
            record = await model_get(code)
            prices[code] = (
                (record.price_input, record.cached_price_input, record.price_output)
                if record
                else (None, None, None)
            )
        price_input, cached_price_input, price_output = prices[code]
        cost = calculate_cost(
            usage,
            price_input=price_input,
            cached_price_input=cached_price_input,
            price_output=price_output,
        )
        if cost is not None:
            per_model[code] = (per_model.get(code) or 0.0) + cost
            total.total_cost = (total.total_cost or 0.0) + cost
        else:
            per_model.setdefault(code, None)
    total.per_model = per_model
    return total


__all__ = ["SessionCost", "calculate_cost", "session_cost"]
