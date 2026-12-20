"""Which quoted line answers which requested line: one answer for CÓ-03 and `CHƯA-18`.

The PR check (`pr_vs_quote.py`, CÓ-03) and the comparison table (`comparison.py`, `CHƯA-18`)
both have to tie a vendor's line to a line of the request when the quotation does not number
its lines (a machine-read quotation never does). Two answers to that question would put a price
under one line in the table and under another in the PR check, so this module is the only one
that decides it.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Callable, Sequence
from typing import Protocol


class LineIdentity(Protocol):
    """What a line is known by: a PR line, a request line or a quoted line."""

    @property
    def name(self) -> str | None: ...

    @property
    def model(self) -> str | None: ...

    @property
    def drawing_no(self) -> str | None: ...


_SPACE = re.compile(r"\s+")


def norm(text: str | None) -> str:
    """Text as compared: composed, case-folded, one space between words."""
    if text is None:
        return ""
    return _SPACE.sub(" ", unicodedata.normalize("NFKC", text).casefold()).strip()


def code(text: str | None) -> str:
    """A model or drawing number as compared: no case, no spaces."""
    return norm(text).replace(" ", "")


def _by_key(line: LineIdentity, offered: Sequence[LineIdentity], used: set[int]) -> int | None:
    """The first free offered line with the same model, drawing number or name, in that order.

    A vendor prints a drawing number in the model column (neither the reading nor the hand form
    has a cell of its own for it), so an offered line's drawing number is its own, else its model.
    """
    free = [i for i in range(len(offered)) if i not in used]
    keys: tuple[tuple[str, Callable[[LineIdentity], str]], ...] = (
        (code(line.model), lambda q: code(q.model)),
        (code(line.drawing_no), lambda q: code(q.drawing_no or q.model)),
        (norm(line.name), lambda q: norm(q.name)),
    )
    for wanted, of in keys:
        if not wanted:
            continue
        for i in free:
            if of(offered[i]) == wanted:
                return i
    return None


def match_lines(
    wanted: Sequence[LineIdentity], offered: Sequence[LineIdentity]
) -> list[int | None]:
    """For each wanted line, the index of the offered line that answers it, or None.

    By model, drawing number or name first, each offered line taken once; a wanted line no key
    ties then takes the offered line at its own position, if that one is still free. Every key is
    tried before any position, so a line placed by position never takes a line another one names.
    """
    tied: list[int | None] = [None] * len(wanted)
    used: set[int] = set()
    for i, line in enumerate(wanted):
        index = _by_key(line, offered, used)
        if index is not None:
            tied[i] = index
            used.add(index)
    for i in range(len(wanted)):
        if tied[i] is None and i < len(offered) and i not in used:
            tied[i] = i
            used.add(i)
    return tied
