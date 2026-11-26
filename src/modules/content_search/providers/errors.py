"""Turning what went wrong into a code of the fetch vocabulary, the HTTP status and the reason.

Two places a failure comes from, two functions:

- ``call_failure(exc)`` — the call to the engine itself failed: no ready access, a refused key
  or plan, a rate limit, a timeout, an unreachable service, a server error. Every page of the
  batch gets it.
- ``status_failure(status)`` — the engine answered, and the page's own HTTP status says why there
  is no material: gone, closed, rate-limited, a server error of the site.

The reason names the class, the host and the path of the request, the service's answer cut to
``RESPONSE_EXCERPT_MAX`` and its ``Retry-After`` — never the request's headers or query, which
may carry a key.
"""

from __future__ import annotations

import httpx

from src.modules.content_search.constants import (
    ACCESS_DENIED,
    BLOCKED,
    BLOCKED_MARKERS,
    BLOCKED_TEXT_MAX,
    EMPTY,
    ENGINE_ERROR,
    ENGINE_RATE_LIMITED,
    ENGINE_REJECTED,
    ENGINE_TIMEOUT,
    ENGINE_UNREACHABLE,
    ERROR_TEXT_MAX,
    NOT_FOUND,
    RATE_LIMITED,
    RESPONSE_EXCERPT_MAX,
    ROUTE_UNAVAILABLE,
    UPSTREAM_DOWN,
    UPSTREAM_ERROR,
)
from src.modules.content_search.providers.base import Failure, FetchOutcome
from src.modules.core_connectors.errors import ConnectorsError

# A refused key, an unpaid account, a plan or pay-as-you-go limit (Tavily 432, 433): the route
# cannot work until someone fixes the access.
_ACCESS_REFUSED = frozenset({401, 402, 403, 432, 433})
# The engine read the request and refused it as such: an error in what the module sent.
_REQUEST_REFUSED = frozenset({400, 404, 405, 409, 413, 422})
_SITE_GONE = frozenset({404, 410})
_SITE_CLOSED = frozenset({401, 403, 451})


def _where(request: httpx.Request | None) -> str:
    """The host and path of a request — without its query, which may carry a key."""
    if request is None:
        return ""
    return f" on {request.url.host}{request.url.path}"


def _excerpt(text: str | None) -> str:
    if not text:
        return ""
    compact = " ".join(text.split())
    return compact if len(compact) <= RESPONSE_EXCERPT_MAX else compact[:RESPONSE_EXCERPT_MAX] + "…"


def _fit(text: str) -> str:
    return text if len(text) <= ERROR_TEXT_MAX else text[: ERROR_TEXT_MAX - 1] + "…"


def _request_of(exc: httpx.HTTPError) -> httpx.Request | None:
    try:
        return exc.request
    except RuntimeError:  # an error raised outside a request has none
        return None


def _status_text(exc: httpx.HTTPStatusError) -> str:
    response = exc.response
    text = f"HTTP {response.status_code}{_where(exc.request)}"
    body = _excerpt(response.text)
    if body:
        text += f": {body}"
    retry_after = response.headers.get("retry-after")
    if retry_after:
        text += f"; Retry-After: {retry_after}"
    return _fit(text)


def _call_status_code(status: int) -> str:
    if status in _ACCESS_REFUSED:
        return ROUTE_UNAVAILABLE
    if status == 429:
        return ENGINE_RATE_LIMITED
    if status == 408:
        return ENGINE_TIMEOUT
    if status in _REQUEST_REFUSED or 400 <= status < 500:
        return ENGINE_REJECTED
    return ENGINE_ERROR


def call_failure(exc: BaseException) -> Failure:
    """The failure of a call to an engine, from the exception it raised."""
    if isinstance(exc, ConnectorsError):
        return Failure(ROUTE_UNAVAILABLE, None, _fit(f"{type(exc).__name__}: {exc}"))
    if isinstance(exc, httpx.HTTPStatusError):
        status = exc.response.status_code
        return Failure(_call_status_code(status), status, _status_text(exc))
    if isinstance(exc, httpx.TimeoutException):
        return Failure(ENGINE_TIMEOUT, None, _fit(f"{type(exc).__name__}{_where(_request_of(exc))}"))
    if isinstance(exc, httpx.HTTPError):
        return Failure(
            ENGINE_UNREACHABLE, None, _fit(f"{type(exc).__name__}{_where(_request_of(exc))}: {exc}")
        )
    return Failure(ENGINE_ERROR, None, _fit(f"{type(exc).__name__}: {exc}"))


def status_failure(status: int | None, text: str | None = None) -> Failure | None:
    """The failure a page's own HTTP status names; ``None`` — the status is not a failure."""
    if status is None or status < 400:
        return None
    if status in _SITE_GONE:
        code = NOT_FOUND
    elif status in _SITE_CLOSED:
        code = ACCESS_DENIED
    elif status == 429:
        code = RATE_LIMITED
    elif status >= 500:
        code = UPSTREAM_DOWN
    else:
        code = UPSTREAM_ERROR
    return Failure(code, status, _fit(text) if text else None)


def looks_blocked(text: str) -> bool:
    """A bot wall or a challenge instead of the page: a short text with a known marker."""
    if len(text) >= BLOCKED_TEXT_MAX:
        return False
    lowered = text.lower()
    return any(marker in lowered for marker in BLOCKED_MARKERS)


def reason(text: str | None) -> str | None:
    """A reason in words for ``error_text``: compact and within the column."""
    return None if not text else _fit(" ".join(text.split()))


def http_status(value: object) -> int | None:
    """An HTTP status as an engine reported it — a number or its string; ``None`` — none."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, str) and value.isdigit():
        return int(value)
    return None


def text_outcome(text: str | None) -> FetchOutcome:
    """The outcome of a text an engine returned without judging it: nothing to read — ``empty``,
    a bot wall — ``blocked``, otherwise the material."""
    if not text or not text.strip():
        return FetchOutcome(failure=Failure(EMPTY, None, "The engine returned no text"))
    if looks_blocked(text):
        return FetchOutcome(failure=Failure(BLOCKED, None, reason(_excerpt(text))))
    return FetchOutcome(content=text)


def no_answer() -> FetchOutcome:
    """A url the engine's answer says nothing about — the engine's own failure."""
    return FetchOutcome(
        failure=Failure(ENGINE_ERROR, None, "The engine answered nothing about the url")
    )


__all__ = [
    "call_failure",
    "http_status",
    "looks_blocked",
    "no_answer",
    "reason",
    "status_failure",
    "text_outcome",
]
