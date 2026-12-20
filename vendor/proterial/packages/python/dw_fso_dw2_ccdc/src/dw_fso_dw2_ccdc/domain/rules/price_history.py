"""GLS, CHUNG-05A and GGC: has the item been bought before, and is the quote dearer?

Pure functions over what `bravo.purchase_history.by_item` returned. History is not a quotation
(R12): it only warns the PIC that the chosen quote is dearer than the last purchase; DW never
accepts or rejects a price. A comparison that cannot be made (no quote price, a different
currency, a zero price) is never read as "not higher": it goes to the PIC (failure-modes 7).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from enum import StrEnum

from dw_fso_dw2_ccdc.domain.bravo import PurchaseRecord


class Verdict(StrEnum):
    HIGHER = "higher"  # the quote is over the last price by more than the threshold
    NOT_HIGHER = "not_higher"
    NO_HISTORY = "no_history"
    NO_QUOTE = "no_quote"  # the selected quote has no price for this line
    CANNOT_COMPARE = "cannot_compare"  # another currency, or a last price of zero


class Next(StrEnum):
    """Where a line with an official code goes next (GLS, then GHC)."""

    HISTORY = "history"  # has a purchase history: CHUNG-05A
    CHEMICAL = "chemical"  # no history, chemical flag: CÓ-02
    PLAIN = "plain"  # no history, not a chemical: CHUNG-05


@dataclass(frozen=True)
class PriceComparison:
    verdict: Verdict
    quoted: Decimal | None = None
    currency: str | None = None
    last: PurchaseRecord | None = None
    change_pct: Decimal | None = None  # one decimal place, signed


def has_history(records: Sequence[PurchaseRecord]) -> bool:
    """GLS: "Có lịch sử mua?"."""
    return bool(records)


def window_start(today: date, years: int) -> date:
    """The first day of the history window (the BA: 1 to 2 years, a configured number)."""
    try:
        return today.replace(year=today.year - years)
    except ValueError:  # 29 February
        return today.replace(year=today.year - years, day=28)


def route_after_code(*, history: bool, chemical: bool) -> Next:
    """GLS then GHC, for a line that has an official item code."""
    if history:
        return Next.HISTORY
    return Next.CHEMICAL if chemical else Next.PLAIN


def compare(
    quoted: Decimal | None,
    currency: str | None,
    history: Sequence[PurchaseRecord],
    *,
    higher_over_pct: Decimal,
) -> PriceComparison:
    """CHUNG-05A: the selected quote against the latest purchase of the window."""
    if not history:
        return PriceComparison(Verdict.NO_HISTORY, quoted, currency)
    last = max(history, key=lambda record: record.po_date)
    if quoted is None:
        return PriceComparison(Verdict.NO_QUOTE, None, currency, last)
    if (currency or "").upper() != last.currency_code.upper() or last.unit_price <= 0:
        return PriceComparison(Verdict.CANNOT_COMPARE, quoted, currency, last)
    change = ((quoted - last.unit_price) / last.unit_price * 100).quantize(
        Decimal("0.1"), rounding=ROUND_HALF_UP
    )
    verdict = Verdict.HIGHER if change > higher_over_pct else Verdict.NOT_HIGHER
    return PriceComparison(verdict, quoted, currency, last, change)


def after_price_check(comparison: PriceComparison, *, chemical: bool) -> str:
    """GGC "Giá cao hơn?": the outcome of CHUNG-05A.

    A price DW cannot compare goes to the PIC like a dearer one.
    """
    if comparison.verdict in (Verdict.HIGHER, Verdict.CANNOT_COMPARE, Verdict.NO_QUOTE):
        return "higher"
    return "chemical" if chemical else "plain"
