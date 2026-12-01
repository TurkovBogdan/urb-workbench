"""Fetch routes: which engine, through which connection, fetches a page.

A route is a fetch engine together with a connection of its connector. Its code in the settings is
``<engine>`` — through the connector's default connection — or ``<engine>:<id>`` — through that
one. The choice lists the default connection under the bare engine code and the others as options
of their own, and only when a connector has two connections or more: otherwise there is nothing
to choose between.

The policy is the primary route, the fallback and their domain zones. A page of a zone goes by
its zone's route only (a page matching both sides goes by the narrower zone, by the primary on a
tie); the others go by the primary, and what it did not get — by the fallback. Zones and hosts
compare in one form: lower case, punycode (``.рф`` → ``xn--p1ai``).

The labels of the options carry no words: the engine's name from its passport and the
connection's title or number — the interface would have nothing to translate in them.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from src.core.loggers import get_logger
from src.modules.core_connectors.access.model import AccessRow
from src.modules.core_connectors.service import access_rows, passports
from src.modules.web_search.constants import LOG_CHANNEL
from src.modules.web_search.errors import UnknownEngineError
from src.modules.web_search.providers import fetch_engines
from src.modules.web_search.providers.base import FetchEngine
from src.modules.web_search.urls import punycode

_LOG = get_logger(LOG_CHANNEL)

ROUTE_SEPARATOR = ":"
# The fallback setting's value for «no fallback». A word rather than an empty string: the
# interface translates an option by its code.
NO_FALLBACK = "none"


@dataclass(frozen=True)
class FetchRoute:
    """A fetch engine and the connection it goes through.

    ``engine`` is ``None`` when the code names no registered engine; ``access_id`` — the connection
    found (the connector's default for a bare code), ``None`` if there is none. A route that is not
    ready does not go to the network: its pages get ``route_unavailable``.
    """

    code: str
    engine: FetchEngine | None
    access_id: int | None
    ready: bool

    @property
    def engine_code(self) -> str:
        return self.code.partition(ROUTE_SEPARATOR)[0]


@dataclass(frozen=True)
class FetchPolicy:
    primary: FetchRoute
    fallback: FetchRoute | None = None
    primary_zones: tuple[str, ...] = ()
    fallback_zones: tuple[str, ...] = ()

    def route_for(self, host: str) -> tuple[FetchRoute, bool]:
        """The route of a page by its host, and whether the fallback may take it after a miss.

        A fallback that is not ready takes nothing: the reason the primary missed would be
        replaced by the unavailability of a route that never tried. Its zones stay its own — their
        pages get a visible error, not a quiet move.
        """
        own = punycode(host)
        primary_zone = matching_zone(own, self.primary_zones)
        fallback_zone = matching_zone(own, self.fallback_zones) if self.fallback else None
        if fallback_zone is not None and len(fallback_zone) > len(primary_zone or ""):
            return self.fallback, False
        if primary_zone is not None:
            return self.primary, False
        return self.primary, self.fallback is not None and self.fallback.ready

    @property
    def any_ready(self) -> bool:
        """Whether there is a route a page can be given to at all."""
        return any(route is not None and route.ready for route in (self.primary, self.fallback))


def split_route_code(code: str) -> tuple[str, int | None]:
    """``<engine>[:<connection id>]`` → (engine, id). An unreadable code — ``UnknownEngineError``."""
    engine_code, separator, access_part = code.partition(ROUTE_SEPARATOR)
    if not separator:
        return engine_code, None
    if not access_part.isdigit():
        raise UnknownEngineError(f"Unreadable fetch route: {code!r}")
    return engine_code, int(access_part)


def route_code(engine_code: str, access_id: int | None = None) -> str:
    return engine_code if access_id is None else f"{engine_code}{ROUTE_SEPARATOR}{access_id}"


def _connection(rows: Sequence[AccessRow], access_id: int | None) -> AccessRow | None:
    """The route's connection: the one named by id — or the connector's default (the first)."""
    if access_id is not None:
        return next((row for row in rows if row.id == access_id), None)
    return next((row for row in rows if row.is_default), rows[0] if rows else None)


async def resolve_route(code: str) -> FetchRoute:
    """The route of a code from the settings or a launch. An unknown engine or an unreadable code
    — ``UnknownEngineError``.

    Readiness is asked of the engine itself: it knows what it goes through. A connection named by
    an id the connector does not have makes the route not ready without asking.
    """
    engine_code, access_id = split_route_code(code)
    engine = fetch_engines.get(engine_code)
    row = _connection(await access_rows(connector=engine_code), access_id)
    if access_id is not None and row is None:
        return FetchRoute(code=code, engine=engine, access_id=None, ready=False)
    resolved = row.id if row is not None else None
    return FetchRoute(
        code=code, engine=engine, access_id=resolved, ready=await engine.available(access=resolved)
    )


async def _configured_route(code: str) -> FetchRoute:
    """A route from the settings; a code that names no engine gives a route that is not ready —
    its pages are not fetched, and the search as a whole does not fail."""
    try:
        return await resolve_route(code)
    except UnknownEngineError:
        _LOG.warning("web_search: fetch route %r points at no engine — not ready", code)
        return FetchRoute(code=code, engine=None, access_id=None, ready=False)


async def explicit_policy(code: str) -> FetchPolicy:
    """A route named by the launch — only it, without a fallback and zones. Unknown —
    ``UnknownEngineError``."""
    return FetchPolicy(primary=await resolve_route(code))


async def load_policy(
    primary: str,
    fallback: str,
    primary_zones: Iterable[str],
    fallback_zones: Iterable[str],
) -> FetchPolicy:
    """The policy of the settings."""
    return FetchPolicy(
        primary=await _configured_route(primary),
        fallback=await _configured_route(fallback) if fallback != NO_FALLBACK else None,
        primary_zones=normalized_zones(primary_zones),
        fallback_zones=normalized_zones(fallback_zones),
    )


async def route_options() -> list[tuple[str, str]]:
    """The route choice of the settings: a connector with several connections lists each of them.

    The default connection stands under the engine's bare code: that code is the setting's default
    and must stay on the list however many connections appear.
    """
    names = {passport.service: passport.name for passport in passports()}
    options: list[tuple[str, str]] = []
    for engine_code in sorted(fetch_engines.codes(), key=lambda code: names.get(code, code)):
        name = names.get(engine_code, engine_code)
        rows = await access_rows(connector=engine_code)
        if len(rows) < 2:
            options.append((engine_code, name))
            continue
        default = _connection(rows, None)
        for place, row in enumerate(rows, start=1):
            code = engine_code if row is default else route_code(engine_code, row.id)
            options.append((code, f"{name} · {row.title or place}"))
    return options


async def fallback_route_options() -> list[tuple[str, str]]:
    """The same options and «none»: a fallback is optional."""
    return [(NO_FALLBACK, "None"), *await route_options()]


def normalized_zones(zones: Iterable[str]) -> tuple[str, ...]:
    """Zones in the form hosts are kept in; a blank one is skipped, one that is no domain is
    skipped with a warning."""
    result: list[str] = []
    for zone in zones:
        if not zone.strip():
            continue
        normal = punycode(zone.strip().lstrip("*"))
        if normal is None:
            _LOG.warning("web_search: zone %r is not a domain — ignored", zone)
            continue
        result.append(normal)
    return tuple(result)


def matching_zone(host: str | None, zones: Iterable[str]) -> str | None:
    """The narrowest zone the host falls under: the zone itself or its subdomain."""
    if host is None:
        return None
    hits = [zone for zone in zones if host == zone or host.endswith(f".{zone}")]
    return max(hits, key=len, default=None)


__all__ = [
    "NO_FALLBACK",
    "ROUTE_SEPARATOR",
    "FetchPolicy",
    "FetchRoute",
    "explicit_policy",
    "fallback_route_options",
    "load_policy",
    "matching_zone",
    "normalized_zones",
    "resolve_route",
    "route_code",
    "route_options",
    "split_route_code",
]
