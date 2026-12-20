"""What the Bravo read commands return, as plain data (list-of-bravo-api-purchasing-ccdc.md).

Nothing here decides anything. A rule reads these records and decides; the adapter that
fills them (the gateway, or the fixture while the gateway has no read command) is the
only thing that knows Bravo's tables. Field names follow the BA's "Expected output
parameter" of each command.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal


@dataclass(frozen=True)
class ItemHit:
    """`bravo.item.search`: one item of the item master."""

    item_code: str
    name: str
    name_en: str | None = None
    model: str | None = None
    drawing_no: str | None = None
    maker: str | None = None
    origin: str | None = None
    item_group: str | None = None
    brand: str | None = None
    is_chemical: bool | None = None  # None: the item list does not say, never "not one"
    # How the hit sits against what was asked (CHUNG-01: "mức khớp, điểm khác"). Set by
    # the adapter that searched, which knows the query; a rule reads it, never decides it.
    level: str = "close"  # "exact" | "close" | "weak"
    differences: tuple[str, ...] = ()


@dataclass(frozen=True)
class PurchaseRecord:
    """`bravo.purchase_history.by_item`: one PO line that bought the item."""

    po_no: str
    po_date: date
    vendor_code: str
    currency_code: str
    quantity: Decimal
    unit: str
    unit_price: Decimal
    exchange_rate: Decimal = Decimal(1)
    doc_status: str | None = None
    delivery_term: str | None = None
    payment_term: str | None = None


@dataclass(frozen=True)
class VendorRecord:
    """`bravo.vendor.get` and `bravo.vendor.search`: a vendor of the vendor master."""

    vendor_code: str
    name: str
    is_avl: bool = False
    is_exclusive: bool = False  # Non-Material Vendor Exception (NCC độc quyền)
    is_active: bool = True
    country: str | None = None
    contact_person: str | None = None
    email: str | None = None
    address: str | None = None
    last_po_date: date | None = None
    profile_valid_to: date | None = None  # when the vendor's registration file lapses


@dataclass(frozen=True)
class VendorCodeCheck:
    """`bravo.vendor.check_code`: whether a vendor the PIC registered has a code yet."""

    found: bool
    vendor_code: str | None = None
    name: str | None = None
    is_active: bool = False


@dataclass(frozen=True)
class QuotationRecord:
    """`bravo.quotation.by_item`: a purchase quotation on Bravo."""

    quotation_no: str
    vendor_code: str
    quotation_date: date
    valid_to: date
    unit: str
    unit_price: Decimal
    currency_code: str
    valid_from: date | None = None
    moq: Decimal | None = None
    spq: Decimal | None = None
    lead_time: str | None = None
    delivery_term: str | None = None
    payment_term: str | None = None
    doc_id: str | None = None  # for `doc_attachments`


@dataclass(frozen=True)
class AttachmentRef:
    """`bravo.doc.attachments`: one file attached to a Bravo document."""

    file_index: int
    file_name: str
    extension: str
    size_bytes: int | None = None


@dataclass(frozen=True)
class AttachmentContent:
    """`bravo.doc.attachment_content`: the bytes of one attached file."""

    file_name: str
    extension: str
    content: bytes


@dataclass(frozen=True)
class PrLine:
    line_id: str
    item_code: str
    description: str
    quantity: Decimal
    unit: str
    unit_price: Decimal | None = None
    required_date: date | None = None
    model_drawing: str | None = None
    rowversion: str | None = None


@dataclass(frozen=True)
class PrRecord:
    """`bravo.pr.get`: a purchase request, header and lines."""

    pr_id: str
    pr_no: str
    doc_date: date
    vendor_code: str | None
    currency_code: str
    doc_status: str
    lines: tuple[PrLine, ...] = ()
    exchange_rate: Decimal = Decimal(1)
    rowversion: str | None = None


@dataclass(frozen=True)
class ApprovalStepRecord:
    step: str
    approver: str
    result: str
    decided_at: date | None = None


@dataclass(frozen=True)
class PrApproval:
    """`bravo.pr.approval_progress`: how far a PR is through its approval."""

    fully_approved: bool
    steps: tuple[ApprovalStepRecord, ...] = ()


@dataclass(frozen=True)
class LinkedPo:
    """`bravo.pr.linked_pos`: a PO already made from a PR."""

    po_id: str
    po_no: str
    po_date: date
    vendor_code: str


@dataclass(frozen=True)
class PoLine:
    line_id: str
    item_code: str
    quantity: Decimal
    unit: str
    unit_price: Decimal
    required_date: date | None = None  # from the PR's line
    delivery_date: date | None = None  # what is written on the PO now
    parent_line_id: str | None = None  # set on a line made by a split
    rowversion: str | None = None


@dataclass(frozen=True)
class PoRecord:
    """`bravo.po.get`: a purchase order, header and lines."""

    po_id: str
    po_no: str
    po_date: date
    vendor_code: str
    pr_no: str | None
    lines: tuple[PoLine, ...] = ()
    attn: str | None = None
    address: str | None = None
    rowversion: str | None = None


@dataclass(frozen=True)
class ReceivedQty:
    """`bravo.po.received_qty`: what was received against one PO line."""

    po_no: str
    line_id: str
    received: Decimal
