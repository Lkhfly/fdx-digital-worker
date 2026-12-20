"""The comparison table and the PIC's choice among quotations (slices S3 and S5).

DW builds the table of 13 criteria and marks the lowest price; the PIC chooses (rule R3). A
choice names one quotation (Luồng 1, CÓ-11A) or two, the chosen one and a competing one from
a different vendor (Luồng 2, CHƯA-18A). A reason is required when the chosen quotation is not
the lowest, and when the lowest cannot be told (prices in more than one currency). A vendor
who is exclusive or foreign needs one quotation only; a shortage of quotations is accepted
only as an explicit single-quotation exception with its reason (CÓ-08A).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import datetime
from typing import Any, Final

from dw_fso_dw2_ccdc.domain.errors import CcdcError
from dw_fso_dw2_ccdc.domain.quotes import Quotation, current

CRITERIA: Final[tuple[tuple[str, str], ...]] = (
    ("name", "Tên hàng"),
    ("model", "Model"),
    ("drawing_no", "Bản vẽ"),
    ("origin", "Xuất xứ"),
    ("maker", "Maker"),
    ("power_voltage", "Công suất / điện áp"),
    ("material", "Chất liệu"),
    ("packaging", "Quy cách đóng gói"),
    ("dimension", "Kích thước"),
    ("lead_time", "Leadtime"),
    ("price", "Giá"),
    ("delivery_term", "Điều kiện giao hàng"),
    ("payment_term", "Điều kiện thanh toán"),
)
"""The 13 criteria of `CHƯA-18` / CÓ-11, in the BA's order. Labels are Vietnamese words."""

CRITERIA_KEYS: Final = tuple(key for key, _label in CRITERIA)

# Flags DW puts on a cell. They are notes, not verdicts.
LOWEST = "lowest"
DIFFERS = "differs"
AFTER_NEED_BY = "after_need_by"


@dataclass(frozen=True)
class Cell:
    value: str | None
    flags: tuple[str, ...] = ()


@dataclass(frozen=True)
class Column:
    quote_id: str
    vendor_key: str
    cells: Mapping[str, Cell]  # by criterion key


@dataclass(frozen=True)
class LineComparison:
    line_no: int
    request: Mapping[str, str | None]  # what the request asks, by criterion key
    columns: tuple[Column, ...]


@dataclass(frozen=True)
class ComparisonTable:
    lines: tuple[LineComparison, ...]
    totals: Mapping[str, str | None]  # quote id -> total as text, None when not known
    currency: str | None  # the one currency when every quote shares it, else None
    lowest_quote_id: str | None  # lowest total; None when it cannot be told

    def to_dict(self) -> dict[str, Any]:
        """JSON for the `selections.table` column and the screen."""
        return {
            "criteria": [{"key": key, "label": label} for key, label in CRITERIA],
            "currency": self.currency,
            "lowest_quote_id": self.lowest_quote_id,
            "totals": dict(self.totals),
            "lines": [
                {
                    "line_no": line.line_no,
                    "request": dict(line.request),
                    "columns": [
                        {
                            "quote_id": col.quote_id,
                            "vendor_key": col.vendor_key,
                            "cells": {
                                key: {"value": cell.value, "flags": list(cell.flags)}
                                for key, cell in col.cells.items()
                            },
                        }
                        for col in line.columns
                    ],
                }
                for line in self.lines
            ],
        }


@dataclass(frozen=True)
class QuoteSelection:
    """One attempt at choosing (`selections`): DW's table, then the PIC's choice."""

    session_id: str
    attempt: int
    table: Mapping[str, Any]
    lowest_quote_id: str | None
    selected_quote_id: str | None = None
    competitor_quote_id: str | None = None
    reason: str | None = None
    single_quote_reason: str | None = None
    decided_by: str | None = None
    decided_at: datetime | None = None

    @property
    def decided(self) -> bool:
        return self.decided_by is not None


def open_attempt(
    session_id: str, attempt: int, table: Mapping[str, Any], lowest_quote_id: str | None
) -> QuoteSelection:
    return QuoteSelection(session_id, attempt, table, lowest_quote_id)


def _needs_reason(selected_id: str, lowest_quote_id: str | None) -> bool:
    return lowest_quote_id is None or selected_id != lowest_quote_id


def choose(
    selection: QuoteSelection,
    quotes: Sequence[Quotation],
    *,
    selected_id: str,
    competitor_id: str | None,
    reason: str | None,
    need_competitor: bool,
    decided_by: str,
    decided_at: datetime,
) -> QuoteSelection:
    """The PIC's choice, refused when it breaks a rule. Only newest quotations can be chosen."""
    if selection.decided:
        raise CcdcError("selection_decided")
    by_id = {q.id: q for q in current(quotes)}
    chosen = by_id.get(selected_id)
    if chosen is None:
        raise CcdcError("quote_not_found")
    competitor: Quotation | None = None
    if competitor_id is not None:
        competitor = by_id.get(competitor_id)
        if competitor is None:
            raise CcdcError("quote_not_found")
        if competitor.vendor_key == chosen.vendor_key:
            raise CcdcError("competitor_same_vendor")
    elif need_competitor and len(by_id) > 1:
        raise CcdcError("competitor_required")
    text = (reason or "").strip()
    if (
        _needs_reason(selected_id, selection.lowest_quote_id)
        and len(by_id) > 1
        and not (text or selection.single_quote_reason)
    ):
        raise CcdcError("reason_required")
    return replace(
        selection,
        selected_quote_id=selected_id,
        competitor_quote_id=competitor_id,
        reason=text or None,
        decided_by=decided_by,
        decided_at=decided_at,
    )


def accept_single(
    selection: QuoteSelection, *, reason: str, decided_by: str, decided_at: datetime
) -> QuoteSelection:
    """CÓ-08A: the PIC accepts one quotation although two are needed, and says why."""
    text = reason.strip()
    if not text:
        raise CcdcError("reason_required")
    if selection.decided:
        raise CcdcError("selection_decided")
    return replace(selection, single_quote_reason=text)
