"""A vendor's quotation and its versions (slices S3 and S5).

A `Quotation` belongs to one vendor of one case. A vendor who sends a second version
supersedes the first: the first stays (it is evidence, nothing is deleted) and points to the
one that replaced it, and only the newest of each vendor counts (rule R6: two versions of one
vendor are one quotation). Nothing here decides a vendor, a price or a rejection (rule R3).
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum

from dw_fso_dw2_ccdc.domain.errors import CcdcError

_KEY = re.compile(r"^[A-Za-z0-9_.-]{1,60}$")
_CURRENCY = re.compile(r"^[A-Z]{3}$")


class QuoteSource(StrEnum):
    EMAIL = "email"  # a vendor's mail (the mail lane, or the PIC recording it by hand)
    PIC_UPLOAD = "pic_upload"  # the PIC uploaded or typed it outside an email
    BRAVO = "bravo"  # a valid quotation read from Bravo (CÓ-01, PR without a quotation)


class ReadBy(StrEnum):
    """Who turned the document into these values. Only a person's reading is settled."""

    MODEL = "model"  # a model read it; no person has checked ("máy đọc")
    MODEL_CONFIRMED = "model_confirmed"  # a model read it and the PIC confirmed
    PERSON = "person"  # the PIC typed the values
    BRAVO = "bravo"  # the values are Bravo's


@dataclass(frozen=True)
class QuoteLine:
    """One quoted line: the 13 comparison criteria live here and in `Quotation.terms`."""

    line_no: int | None = None  # the request line it answers; None when the quote does not say
    name: str | None = None
    model: str | None = None
    drawing_no: str | None = None
    origin: str | None = None
    maker: str | None = None
    power_voltage: str | None = None
    material: str | None = None
    packaging: str | None = None
    dimension: str | None = None
    lead_time_days: int | None = None  # the longer end of a range: the one a deadline meets
    lead_time_min_days: int | None = None  # the shorter end of a range ("5-7 days"); else None
    quantity: Decimal | None = None
    unit: str | None = None
    unit_price: Decimal | None = None

    @property
    def amount(self) -> Decimal | None:
        if self.unit_price is None or self.quantity is None:
            return None
        return self.unit_price * self.quantity


@dataclass(frozen=True)
class ReadMark:
    """One field the machine's reading of a file left for the PIC, and why (a stable code, never
    the document's words). `line` is the 1-based position of the line in `Quotation.lines`; None
    for a field of the quotation as a whole."""

    field: str
    reason: str
    line: int | None = None


@dataclass(frozen=True)
class DroppedRow:
    """A row of the model's answer that is not a line of the quotation, and why. `index` is the
    row's 1-based place in the model's own answer, which no kept line carries."""

    index: int
    reason: str


@dataclass(frozen=True)
class QuoteReading:
    """What a machine reading left unfinished, kept with the quotation it made (a quotation read
    by a person or taken from Bravo has none). `not_read`: the value is empty because it could not
    be read. `to_confirm`: the value is kept but the PIC has to look at it."""

    not_read: tuple[ReadMark, ...] = ()
    to_confirm: tuple[ReadMark, ...] = ()
    dropped_rows: tuple[DroppedRow, ...] = ()
    # Set when a numeric date was read under the rules' default order because the document does
    # not fix its own (`day_first` or `month_first`).
    assumed_date_order: str | None = None


@dataclass(frozen=True)
class Quotation:
    id: str
    session_id: str
    vendor_key: str
    quote_no: str | None
    quote_date: date | None
    valid_to: date | None
    currency: str
    terms: Mapping[str, str] = field(default_factory=dict)  # delivery, payment
    lines: tuple[QuoteLine, ...] = ()
    file_key: str | None = None
    source: QuoteSource = QuoteSource.EMAIL
    read_by: ReadBy = ReadBy.PERSON
    superseded_by: str | None = None
    created_at: datetime | None = None
    # The name the file was stored under (None: no file, or a name that was not kept), and what
    # the machine left unfinished when it read the file.
    file_name: str | None = None
    reading: QuoteReading | None = None

    @property
    def is_current(self) -> bool:
        return self.superseded_by is None

    @property
    def delivery_term(self) -> str | None:
        return self.terms.get("delivery")

    @property
    def payment_term(self) -> str | None:
        return self.terms.get("payment")

    @property
    def total(self) -> Decimal | None:
        """Sum of price x quantity; None unless every line has both (never a guess)."""
        amounts = [line.amount for line in self.lines]
        if not amounts or any(amount is None for amount in amounts):
            return None
        return sum((a for a in amounts if a is not None), Decimal(0))

    @property
    def lead_time_days(self) -> int | None:
        """The longest lead time of its lines, or None while one line states none."""
        days = [line.lead_time_days for line in self.lines]
        if not days or any(d is None for d in days):
            return None
        return max(d for d in days if d is not None)


def require_vendor_key(vendor_key: str) -> None:
    """`quote_vendor_invalid` unless the key is one a quotation may carry."""
    if not _KEY.match(vendor_key):
        raise CcdcError("quote_vendor_invalid")


def new_quote(
    *,
    quote_id: str,
    session_id: str,
    vendor_key: str,
    quote_no: str | None,
    quote_date: date | None,
    valid_to: date | None,
    currency: str,
    terms: Mapping[str, str],
    lines: Sequence[QuoteLine],
    file_key: str | None,
    source: QuoteSource,
    read_by: ReadBy,
    max_lines: int,
    created_at: datetime,
    file_name: str | None = None,
    reading: QuoteReading | None = None,
) -> Quotation:
    """A quotation as recorded, refused when it cannot be one (`quote_invalid`)."""
    require_vendor_key(vendor_key)
    if not _CURRENCY.match(currency):
        raise CcdcError("quote_currency_invalid")
    if not lines or len(lines) > max_lines:
        raise CcdcError("quote_lines_invalid")
    for line in lines:
        if line.unit_price is not None and line.unit_price < 0:
            raise CcdcError("quote_price_invalid")
        if line.quantity is not None and line.quantity <= 0:
            raise CcdcError("quote_quantity_invalid")
    if quote_date is not None and valid_to is not None and valid_to < quote_date:
        raise CcdcError("quote_dates_invalid")
    return Quotation(
        id=quote_id,
        session_id=session_id,
        vendor_key=vendor_key,
        quote_no=quote_no,
        quote_date=quote_date,
        valid_to=valid_to,
        currency=currency,
        terms=dict(terms),
        lines=tuple(lines),
        file_key=file_key,
        source=source,
        read_by=read_by,
        created_at=created_at,
        file_name=file_name if file_key is not None else None,
        reading=reading,
    )


def current(quotes: Sequence[Quotation]) -> list[Quotation]:
    """The newest quotation of each vendor, oldest first."""
    return [quote for quote in quotes if quote.is_current]


def superseded_by_new(quotes: Sequence[Quotation], vendor_key: str) -> list[str]:
    """Ids of the current quotations of `vendor_key`: the ones a new version replaces."""
    return [q.id for q in quotes if q.is_current and q.vendor_key == vendor_key]


def distinct_vendors(quotes: Sequence[Quotation]) -> frozenset[str]:
    return frozenset(quote.vendor_key for quote in current(quotes))


def confirmed(quote: Quotation) -> Quotation:
    """A model's reading the PIC has checked. Only a model reading can be confirmed."""
    if quote.read_by is not ReadBy.MODEL:
        raise CcdcError("quote_not_machine_read")
    return replace(quote, read_by=ReadBy.MODEL_CONFIRMED)
