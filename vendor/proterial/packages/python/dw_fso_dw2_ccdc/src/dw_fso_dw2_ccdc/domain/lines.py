"""One line of a request: an item the requester wants to buy (unit "Item" [I])."""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from datetime import date
from decimal import Decimal
from enum import StrEnum
from typing import Final

from dw_fso_dw2_ccdc.domain.errors import CcdcError

_DRAWING_NO = re.compile(r"^\s*DRV[-_]", re.IGNORECASE)
_ITEM_CODE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/-]{0,39}$")
_FORM_FIELDS = 30  # a chemical form has a handful of fields; more is a mistake
_FORM_VALUE = 300
MAX_LINES: Final = 200  # the most lines one request may hold
# The longest text each field of a line takes: what a person may type, and what a reading of the
# mail may propose to them.
TEXT_LIMITS: Final[Mapping[str, int]] = {
    "name": 300,
    "model": 200,
    "drawing_no": 100,
    "maker": 200,
    "origin": 100,
    "spec": 1000,
    "sample_ref": 500,
    "unit": 40,
}


class ItemCodeSource(StrEnum):
    """How the PIC fixed the line's official item code (CHUNG-01A, CHUNG-03)."""

    PICKED = "picked"  # one of the near matches DW listed
    ENTERED = "entered"  # a code the PIC typed
    CREATED = "created"  # a new code the PIC made on Bravo


class ItemKind(StrEnum):
    """What sort of item a line is; Data Checklist 4-A asks different fields of each."""

    MODEL = "model"  # has a model or P/N
    DRAWING = "drawing"  # made to a drawing, number "DRV-..."
    NO_MODEL = "no_model"
    MACHINE = "machine"  # machinery and equipment


@dataclass(frozen=True)
class RequestLine:
    line_no: int
    name: str | None = None
    model: str | None = None
    drawing_no: str | None = None
    maker: str | None = None
    origin: str | None = None  # optional: empty means "no limit"
    spec: str | None = None  # size, material, packing; for a machine power, voltage, size
    sample_ref: str | None = None  # a photo or a link to a sample
    quantity: Decimal | None = None
    unit: str | None = None
    needed_date: date | None = None
    kind: ItemKind | None = None  # set by whoever read the line; see `kind_of`
    drawing_file_ok: bool = False  # a drawing file is attached and opens
    brand_named: bool = False  # the requester named a maker
    # Slice S7: the official item code is the PIC's (R4), never DW's.
    item_code: str | None = None
    item_code_source: ItemCodeSource | None = None
    is_chemical: bool | None = None  # None until the PIC (or the picked item) says
    chemical_form: Mapping[str, str] = field(default_factory=dict)  # CÓ-02: what the form carries

    def present(self) -> frozenset[str]:
        """The checklist field names this line actually carries."""
        text = {
            "name": self.name,
            "model": self.model,
            "drawing_no": self.drawing_no,
            "maker": self.maker,
            "spec": self.spec,
            "sample": self.sample_ref,
            "unit": self.unit,
        }
        found = {field for field, value in text.items() if value and value.strip()}
        if self.quantity is not None and self.quantity > 0:
            found.add("quantity")
        if self.needed_date is not None:
            found.add("needed_date")
        if self.drawing_file_ok:
            found.add("drawing_file")
        return frozenset(found)


def kind_of(line: RequestLine) -> ItemKind | None:
    """The line's kind, or None when it cannot be told ("do not guess", `CHƯA-03`).

    Only two kinds can be read from the line itself: a drawing number `DRV-...`
    and a model. "No model" and "machine" cannot be told from an absent field
    (an absent model is also just a missing field), so those must be set by
    whoever read the line, or by the PIC.
    """
    if line.kind is not None:
        return line.kind
    if line.drawing_no and _DRAWING_NO.match(line.drawing_no):
        return ItemKind.DRAWING
    if line.model and line.model.strip():
        return ItemKind.MODEL
    return None


def check_item_code(code: str) -> str:
    """The code as the PIC gave it, trimmed; `item_code_invalid` when it cannot be one."""
    text = code.strip()
    if not _ITEM_CODE.match(text):
        raise CcdcError("item_code_invalid")
    return text


def with_item_code(
    line: RequestLine, code: str, source: ItemCodeSource, *, is_chemical: bool
) -> RequestLine:
    """The line with its official code. The chemical answer is explicit: never guessed."""
    return replace(
        line, item_code=check_item_code(code), item_code_source=source, is_chemical=is_chemical
    )


def with_chemical_form(line: RequestLine, fields: Mapping[str, str]) -> RequestLine:
    """The line with the form fields added or changed; a blank value removes the field."""
    merged = dict(line.chemical_form)
    for name, value in fields.items():
        text = value.strip()
        if text:
            merged[name.strip()] = text[:_FORM_VALUE]
        else:
            merged.pop(name.strip(), None)
    if len(merged) > _FORM_FIELDS:
        raise CcdcError("chemical_form_too_long")
    return replace(line, chemical_form=merged)
