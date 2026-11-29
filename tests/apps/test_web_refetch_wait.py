"""The page waits for a refetch as long as the backend may take to answer it.

``REFETCH_TIMEOUT_MS`` in ``web/src/features/content_search/api.ts`` and in
``web/src/features/research/api.ts`` is how long a page waits for the answer of a refetch. The
backend answers once the primary route's batch is back and then the fallback's, and each call may
run up to its connector's timeout. A wait shorter than two of the slowest calls leaves the person
with an error while the backend finishes the fetch anyway.
"""

from __future__ import annotations

import math
import re
from pathlib import Path

import pytest

from src.modules.content_search.providers import fetch_engines
from src.modules.core_connectors.connectors import BUILTIN_CONNECTORS

pytestmark = pytest.mark.pure

FEATURES = Path(__file__).resolve().parents[2] / "web" / "src" / "features"
REFETCHING_APIS = [FEATURES / "content_search" / "api.ts", FEATURES / "research" / "api.ts"]


def _slowest_fetch_call_seconds() -> float:
    timeout_of = {connector.SERVICE: connector.TIMEOUT for connector in BUILTIN_CONNECTORS}
    return max(timeout_of[code] for code in fetch_engines.codes())


def _refetch_wait_seconds(api: Path) -> float:
    [product] = re.findall(
        r"^const REFETCH_TIMEOUT_MS = ([\d *]+)$", api.read_text(encoding="utf-8"), re.MULTILINE
    )
    return math.prod(int(factor) for factor in product.split("*")) / 1000


@pytest.mark.parametrize("api", REFETCHING_APIS, ids=lambda api: api.parent.name)
def test_a_refetch_waits_for_the_primary_and_the_fallback_at_the_slowest_call(api: Path):
    assert _refetch_wait_seconds(api) > 2 * _slowest_fetch_call_seconds()
