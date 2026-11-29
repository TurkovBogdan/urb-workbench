"""Codes of searches and pages: generation, the presentation prefix and its removal.

The same technique as ``notes.codes``, in a copy of its own: a level-1 module depends on nobody
at its level. The stored code is a **bare hex hash** of length ``CODE_LEN`` in upper case;
``WEB_SEARCH@`` and ``WEB_PAGE@`` are added at the boundary and stripped on input, and every
incoming code is folded to upper case before it reaches SQL. A code of a foreign type is a
mixed-up argument, not a missing row, and the refusal names both types. A retired word
(``SEARCH@``, ``PAGE@`` — ``LEGACY_CODE_PREFIXES``) is read as its current one.

A fresh code must be free in its table, deleted rows included — ``crud.code`` checks that;
``new_code`` here only draws one.
"""

from __future__ import annotations

from typing import Annotated

from pydantic import PlainSerializer

from src.core.utils.hashing import random_hash
from src.modules.web_search.constants import CODE_LEN, LEGACY_CODE_PREFIXES


def new_code() -> str:
    """A candidate code — a bare ``CODE_LEN``-hex ``random_hash``, upper case."""
    return random_hash(CODE_LEN).upper()


def code_prefix(value: str) -> str:
    """The type word of an input code (``WEB_PAGE`` from ``web_page@<hash>``); ``""`` — bare.

    A retired word comes back as its current one (``PAGE`` → ``WEB_PAGE``): every check by type
    goes through here, so an old code is accepted everywhere at once.
    """
    if "@" not in value:
        return ""
    word = value.split("@", 1)[0].upper()
    return LEGACY_CODE_PREFIXES.get(word, word)


def strip_prefix(value: str | None) -> str | None:
    """Boundary → store: the bare hash in upper case; idempotent on a bare code."""
    return value.rpartition("@")[2].upper() if value else value


def bare_code(value: str | None, prefix: str) -> str | None:
    """The bare code of a ``prefix``-type entity; a foreign prefix — a refusal naming both types."""
    if not value:
        return value
    actual = code_prefix(value)
    if actual and actual != prefix:
        raise ValueError(
            f"Code {value!r} is a {actual}@ reference, but a {prefix}@ code is expected here. "
            f"This is a wrong argument, not a missing row — pass the {prefix}@ code of the "
            "entity you mean (or its bare form)."
        )
    return strip_prefix(value)


def tagged(prefix: str, value: str | None) -> str | None:
    """Store → boundary: the presentation form of a bare code; ``None`` → ``None``."""
    return value if value is None else f"{prefix}@{value}"


def prefixed(prefix: str):
    """A ``str`` type whose JSON form carries ``prefix@`` (a bare hash is accepted on input too)."""
    return Annotated[
        str,
        PlainSerializer(lambda value: tagged(prefix, value), return_type=str, when_used="json"),
    ]


__all__ = ["bare_code", "code_prefix", "new_code", "prefixed", "strip_prefix", "tagged"]
