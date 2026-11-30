"""Codes of the research entities: generation, the presentation prefix and its removal.

The same technique as ``web_search.codes``, in a copy of its own: a module takes no codec from
a neighbour. The stored code is a **bare hex hash** of length ``CODE_LEN`` in upper case; the type
word (``RESEARCH@``, ``RESEARCH_AREA@``, …) is added at the boundary and stripped on input, and
every incoming code is folded to upper case before it reaches SQL. A code of a foreign type is a
mixed-up argument, not a missing row, and the refusal names both types.

A fresh code must be free in its table, deleted rows included — ``crud.common.free_code`` checks
that; ``new_code`` here only draws one.
"""

from __future__ import annotations

from typing import Annotated

from pydantic import PlainSerializer

from src.core.utils.hashing import random_hash
from src.modules.research.constants import CODE_LEN


def new_code() -> str:
    """A candidate code — a bare ``CODE_LEN``-hex ``random_hash``, upper case."""
    return random_hash(CODE_LEN).upper()


def code_prefix(value: str) -> str:
    """The type word of an input code, folded up (``research_area@<hash>`` → ``RESEARCH_AREA``);
    ``""`` — bare."""
    return value.split("@", 1)[0].upper() if "@" in value else ""


def strip_prefix(value: str | None) -> str | None:
    """Boundary → store: the bare hash in upper case; idempotent on a bare code."""
    return value.rpartition("@")[2].upper() if value else value


def bare_code(value: str | None, prefix: str) -> str | None:
    """The bare code of a ``prefix``-type entity; a foreign prefix — a refusal naming both types.

    A prefix with nothing after it is refused too: an empty code means "none" further down
    (``group_code=""`` takes a research out of its group), and a truncated code would silently
    turn into that.
    """
    if not value:
        return value
    actual = code_prefix(value)
    if actual and actual != prefix:
        raise ValueError(
            f"Code {value!r} names {actual}@, while this argument takes {prefix}@. This is a "
            f"wrong argument, not a missing row — pass the {prefix}@ code of the entity you mean "
            "(or its bare form)."
        )
    bare = strip_prefix(value)
    if not bare:
        raise ValueError(
            f"{value!r} holds no code after {prefix}@ — pass {prefix}@ followed by the code "
            "itself, exactly as it was returned. To clear the field, pass an empty string."
        )
    return bare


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
