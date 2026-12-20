"""`CHƯA-18` / CÓ-11: lay the quotations side by side on the 13 criteria. Mark; never choose.

DW marks the lowest price (per line, and the lowest total when every quotation is in one
currency), notes where a value differs from what the request states, and notes a lead time that
ends after the date the goods are needed. It never drops a quotation and never picks one (R3):
the table is for the PIC.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from dw_fso_dw2_ccdc.domain.lines import RequestLine
from dw_fso_dw2_ccdc.domain.quotes import Quotation, QuoteLine, current
from dw_fso_dw2_ccdc.domain.rules.line_match import match_lines
from dw_fso_dw2_ccdc.domain.selection import (
    AFTER_NEED_BY,
    CRITERIA_KEYS,
    DIFFERS,
    LOWEST,
    Cell,
    Column,
    ComparisonTable,
    LineComparison,
)

# Criteria the request states in a field of its own, so a difference can be told by code.
_COMPARED = ("model", "drawing_no", "origin", "maker")


@dataclass(frozen=True)
class ComparisonRules:
    flag_lead_time_after_need_by: bool = True


def comparison_rules(raw: Mapping[str, object]) -> ComparisonRules:
    return ComparisonRules(
        flag_lead_time_after_need_by=bool(raw.get("flag_lead_time_after_need_by", True))
    )


def _fold(text: str | None) -> str:
    return " ".join((text or "").casefold().split())


def _money(value: Decimal | None) -> str | None:
    return None if value is None else format(value.normalize(), "f")


def _answers(quote: Quotation, lines: Sequence[RequestLine]) -> list[QuoteLine | None]:
    """The line of `quote` that answers each request line, in the order of `lines`.

    By number when the quote names its lines. Otherwise (a machine-read quotation never does) the
    way the PR check ties them, `line_match.match_lines`: by model, drawing number or name, else
    by position. A request line nothing answers keeps an empty column.
    """
    named = [line for line in quote.lines if line.line_no is not None]
    if named:
        return [
            next((line for line in named if line.line_no == request.line_no), None)
            for request in lines
        ]
    return [None if i is None else quote.lines[i] for i in match_lines(lines, quote.lines)]


def _request_values(line: RequestLine) -> dict[str, str | None]:
    values: dict[str, str | None] = dict.fromkeys(CRITERIA_KEYS)
    values.update(
        name=line.name,
        model=line.model,
        drawing_no=line.drawing_no,
        origin=line.origin,
        maker=line.maker,
        dimension=line.spec,
    )
    if line.needed_date is not None:
        values["lead_time"] = f"trước {line.needed_date:%d/%m/%Y}"
    return values


def _cells(
    quote: Quotation,
    line: QuoteLine | None,
    request: Mapping[str, str | None],
    *,
    need_by: date | None,
    as_of: date,
    rules: ComparisonRules,
) -> dict[str, Cell]:
    cells: dict[str, Cell] = {}
    for key in CRITERIA_KEYS:
        value: str | None
        flags: list[str] = []
        if key == "lead_time":
            days = None if line is None else line.lead_time_days
            low = None if line is None else line.lead_time_min_days
            value = (
                None if days is None else f"{days} ngày" if low is None else f"{low}-{days} ngày"
            )
            late = (
                rules.flag_lead_time_after_need_by
                and days is not None
                and need_by is not None
                and as_of + timedelta(days=days) > need_by
            )
            if late:
                flags.append(AFTER_NEED_BY)
        elif key == "price":
            value = None if line is None else _money(line.unit_price)
        elif key == "delivery_term":
            value = quote.delivery_term
        elif key == "payment_term":
            value = quote.payment_term
        else:
            value = None if line is None else getattr(line, key)
            asked = request.get(key)
            if key in _COMPARED and asked and value and _fold(asked) != _fold(value):
                flags.append(DIFFERS)
        cells[key] = Cell(value, tuple(flags))
    return cells


def _lowest(candidates: Sequence[tuple[str, Decimal]]) -> str | None:
    """The id with the least value; None on an empty list or a tie (no single lowest)."""
    if not candidates:
        return None
    best = min(price for _id, price in candidates)
    winners = [quote_id for quote_id, price in candidates if price == best]
    return winners[0] if len(winners) == 1 else None


def build_table(
    lines: Sequence[RequestLine],
    quotes: Sequence[Quotation],
    *,
    need_by: date | None,
    as_of: date,
    rules: ComparisonRules,
) -> ComparisonTable:
    """The comparison of the newest quotation of each vendor. Marks only; chooses nothing."""
    chosen = current(quotes)
    currencies = {q.currency for q in chosen}
    currency = next(iter(currencies)) if len(currencies) == 1 else None
    rows: list[LineComparison] = []
    answers = {quote.id: _answers(quote, lines) for quote in chosen}
    for row, request_line in enumerate(lines):
        request = _request_values(request_line)
        columns: list[Column] = []
        prices: list[tuple[str, Decimal]] = []
        picked = {quote.id: answers[quote.id][row] for quote in chosen}
        for quote in chosen:
            line = picked[quote.id]
            if line is not None and line.unit_price is not None:
                prices.append((quote.id, line.unit_price))
        # A lowest price is told only between prices in one currency.
        lowest = _lowest(prices) if currency is not None else None
        for quote in chosen:
            cells = _cells(
                quote,
                picked[quote.id],
                request,
                need_by=need_by or request_line.needed_date,
                as_of=as_of,
                rules=rules,
            )
            if quote.id == lowest:
                price = cells["price"]
                cells["price"] = Cell(price.value, (*price.flags, LOWEST))
            columns.append(Column(quote.id, quote.vendor_key, cells))
        rows.append(LineComparison(request_line.line_no, request, tuple(columns)))
    totals = {q.id: _money(q.total) for q in chosen}
    comparable = [(q.id, q.total) for q in chosen if q.total is not None]
    lowest_total = _lowest(comparable) if currency is not None else None
    return ComparisonTable(tuple(rows), totals, currency, lowest_total)
