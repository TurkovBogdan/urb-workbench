"""The canonical url of a page — the key two finds of one resource meet under — and its host.

Canonical means: ``https`` always (a page found over ``http`` is the same page), the host in lower
case and in punycode (``пример.рф`` → ``xn--e1afmkfd.xn--p1ai``), no credentials, the default
ports dropped, an empty path read as ``/``, no fragment and no ``utm_*`` parameters. A trailing
``/`` and ``www.`` stay: on part of the sites they lead elsewhere. A url without a host, or of a
scheme other than ``http``/``https``, has no canonical form: it is not a page.
"""

from __future__ import annotations

from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from src.core.utils.hashing import text_hash
from src.modules.content_search.constants import PAGE_TYPE_WEB

_SCHEMES = frozenset({"http", "https"})
_DEFAULT_PORTS = frozenset({80, 443})
_TRACKING_PREFIX = "utm_"


def punycode(host: str) -> str | None:
    """A host in the form pages are stored with: lower case, ``.``-trimmed, punycode; ``None`` —
    not a host."""
    bare = host.strip().lower().strip(".")
    if not bare:
        return None
    try:
        return bare.encode("idna").decode("ascii")
    except UnicodeError:
        return None


def canonical_url(url: str) -> str | None:
    """The canonical form of ``url``; ``None`` — it does not name a page."""
    try:
        parts = urlsplit(url.strip())
        port = parts.port
    except ValueError:
        return None
    if parts.scheme.lower() not in _SCHEMES or not parts.hostname:
        return None
    host = punycode(parts.hostname)
    if host is None:
        return None
    netloc = host if port is None or port in _DEFAULT_PORTS else f"{host}:{port}"
    query = urlencode(
        [
            (key, value)
            for key, value in parse_qsl(parts.query, keep_blank_values=True)
            if not key.lower().startswith(_TRACKING_PREFIX)
        ]
    )
    return urlunsplit(("https", netloc, parts.path or "/", query, ""))


def host_of(canonical: str) -> str:
    """The host of a canonical url: subdomains included, no port."""
    return urlsplit(canonical).hostname or ""


def url_hash(canonical: str) -> str:
    """The dedup key of a page — ``text_hash`` of its canonical url."""
    return text_hash(canonical)


def page_type(canonical: str) -> str:
    """The type of the resource a canonical url names; it picks the fetch route. One type so far."""
    return PAGE_TYPE_WEB


__all__ = ["canonical_url", "host_of", "page_type", "punycode", "url_hash"]
