"""References ``WORD@hash`` in a text, rewritten in one pass.

The pattern looks for the words it is given — a word nobody gave it (a code of another service,
``MAIL@…``) is not a reference here. A word is read whole — not after a letter or a digit
(``SUBTASK@``), and not after one joined to it by an underscore, which is how a current word ends
in an old one (``TASK_NOTE@``, ``WEB_PAGE@``); an underscore of markdown emphasis (``_NOTE@…_``)
does not join anything. The word and the hash are matched in any case: bodies written before codes
were upper case quote them in lower case. The hash is taken whole, all its hex characters, and its
length is the resolver's to judge.

One pass of one pattern: each occurrence is resolved once and its replacement is not looked at
again, so a rewritten reference cannot be rewritten twice.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable

# ``(word, hash)`` as the text has them → the reference as it should read, or ``None`` to keep it.
Resolver = Callable[[str, str], str | None]


def reference_pattern(words: Iterable[str]) -> re.Pattern[str]:
    """The pattern of references to ``words`` — a longer word first, so a prefix never wins."""
    alternatives = "|".join(map(re.escape, sorted(set(words), key=len, reverse=True)))
    return re.compile(rf"(?<![^\W_])(?<![^\W_]_)({alternatives})@([0-9a-f]+)", re.IGNORECASE)


def rewrite(text: str, pattern: re.Pattern[str], resolver: Resolver) -> tuple[str, int]:
    """``text`` with every reference ``resolver`` answers for rewritten, and how many it rewrote."""
    rewritten = 0

    def substitute(match: re.Match[str]) -> str:
        nonlocal rewritten
        replacement = resolver(match.group(1), match.group(2))
        if replacement is None or replacement == match.group(0):
            return match.group(0)
        rewritten += 1
        return replacement

    return pattern.sub(substitute, text), rewritten


__all__ = ["Resolver", "reference_pattern", "rewrite"]
