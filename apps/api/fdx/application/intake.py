from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
import re

from fdx.adapters.spreadsheets.reader import read_rows
from fdx.domain.models import DomainError, decimal_text
from fdx.ports.procurement import ProcurementRules
from fdx.ports.tools import LINE_PATTERN
from fixtures.generate import CATALOGUE, QUOTE_FIELDS

HEADINGS = {
    "line_id": "Mã dòng", "sku": "Mã sản phẩm", "name": "Tên sản phẩm", "qty": "Số lượng",
    "unit": "Đơn vị", "unit_vnd": "Đơn giá", "tax_basis": "Cơ sở thuế", "tax_pct": "Thuế suất",
    "warranty_months": "Bảo hành (tháng)", "model": "Mã mẫu", "variant": "Biến thể", "spec": "Quy cách",
    "currency": "Tiền tệ", "pack_size": "Quy cách đóng gói", "delivery": "Điều kiện giao",
    "payment_days": "Thanh toán (ngày)", "site": "Điểm nhận", "buyer_bu": "Đơn vị mua",
    "supplier": "Nhà cung cấp", "fee_vnd": "Phí bổ sung",
    "bid_key": "Mã báo giá", "bid_parent": "Báo giá gốc", "as_of": "Ngày báo giá", "valid_to": "Hiệu lực đến",
}
NUMERIC_FIELDS = ("qty", "unit_vnd", "warranty_months", "tax_pct", "pack_size", "payment_days", "fee_vnd")
REQUIRED = {"line_id", "name", "qty", "unit", "unit_vnd"}
MANDATORY_TERMS = ("currency", "variant", "spec", "delivery", "site", "buyer_bu", "supplier")
SKU_BY_CODE = {k.casefold(): k for k in CATALOGUE}


@dataclass(frozen=True)
class ParsedQuote:
    sheet: str
    columns: dict
    lines: list[dict]


def _positive(raw, name, number, issues):
    if name == "fee_vnd":
        valid = 0 <= number <= 10**14
    elif name == "tax_pct":
        valid = 0 <= number <= 100
    elif name in ("warranty_months", "payment_days"):
        valid = 0 <= number <= 1200 and number == number.to_integral_value()
    elif name in ("qty", "pack_size"):
        valid = 0 < number <= 10**7 and number == number.to_integral_value()
    else:
        valid = 0 < number <= 10**14 and number.as_tuple().exponent >= -8
    if not valid:
        issues.append(f"invalid_{name}")
        return None
    return decimal_text(number)


def _number(rules, raw, native, name, notation, issues):
    if not raw:
        if name != "tax_pct":
            issues.append("missing_warranty" if name == "warranty_months" else f"missing_{name}")
        return None
    try:
        value = Decimal(raw) if native else rules.number(raw, notation)
    except InvalidOperation:
        value = None
    if value is None or not value.is_finite():
        issues.append(f"ambiguous_{name}" if rules.ambiguous(raw) else f"invalid_{name}")
        return None
    return _positive(raw, name, value, issues)


def _identity(rules, values, aliases, issues):
    name = rules.norm(values.get("name"))
    declared = rules.code(values.get("sku"))
    model = rules.code(values.get("model"))
    matches = {sku for text, sku in aliases if rules.norm(text) == name}
    known = SKU_BY_CODE.get(declared or model)
    if len(matches) > 1:
        issues.append("ambiguous_alias")
        return None
    if not known and not declared and not model and len(matches) == 1:
        known = next(iter(matches))
    if not known:
        issues.append("unknown_identity")
        return None
    if (declared and declared != rules.code(known)) or (model and model != rules.code(known)) or matches - {known}:
        issues.append("conflicting_identity")
        return None
    if rules.code(values.get("spec")) != rules.code(CATALOGUE[known][2]) or rules.code(values.get("variant")) != "std":
        issues.append("incompatible_spec")
    if not values.get("name"):
        issues.append("missing_name")
    return known


def parse_quote(rules: ProcurementRules, filename, contents, aliases, *, bids=False) -> ParsedQuote:
    workbook = read_rows(filename, contents)
    if not workbook.rows:
        raise DomainError("Tệp chưa có dữ liệu.")
    headers = workbook.rows[0]
    fields = QUOTE_FIELDS + (["bid_key", "bid_parent", "as_of", "valid_to"] if bids else [])
    by_name = {rules.norm(label): field for field in fields for label in (field, HEADINGS[field])}
    mapping = {i: by_name[rules.norm(text)] for i, (text, _) in enumerate(headers.values) if rules.norm(text) in by_name}
    unknown = [i + 1 for i, (t, _) in enumerate(headers.values) if t.strip() and i not in mapping]
    required = REQUIRED | ({"bid_key", "as_of", "valid_to"} if bids else set())
    missing = required - set(mapping.values())
    if unknown or missing or len(set(mapping.values())) != len(mapping):
        raise DomainError(f"Dòng {headers.row}: tiêu đề không hợp lệ. Thiếu: {', '.join(sorted(missing)) or 'không'}."
                          f" Kiểm tra cột {', '.join(map(str, unknown)) or 'trùng hoặc trống'} theo mẫu.")
    if len(workbook.rows) < 2:
        raise DomainError("Tệp chưa có dòng báo giá.")
    rows = workbook.rows[1:]
    # Infer notation per numeric column only. Explicit Excel numeric cells do not provide a text convention.
    notation = {field: rules.notation(" ".join(r.values[i][0] for r in rows
                                               if len(r.values) > i and not r.values[i][1]))
                for i, field in mapping.items() if field in NUMERIC_FIELDS}
    output, seen = [], set()
    for row in rows:
        raw = {name: row.values[i] if i < len(row.values) else ("", False) for i, name in mapping.items()}
        if any(v for v, _ in row.values[max(mapping) + 1:]):
            raise DomainError(f"Dòng {row.row}: có giá trị ngoài các cột đã khai báo.")
        values = {name: value.strip() for name, (value, _) in raw.items()}
        line_id = values.get("line_id", "")
        key = (values.get("bid_key"), line_id) if bids else line_id
        if not re.fullmatch(LINE_PATTERN, line_id):
            raise DomainError(f"Dòng {row.row}: mã dòng không hợp lệ.")
        if key in seen:
            raise DomainError(f"Dòng {row.row}: trùng mã dòng {line_id}.")
        seen.add(key)
        issues = []
        sku = _identity(rules, values, aliases, issues)
        data = {**values, "line_id": line_id, "sku": sku, "row": row.row,
                "catalogue_name": CATALOGUE[sku][0] if sku else None, "raw": {k: x[0] for k, x in raw.items()}}
        for field in NUMERIC_FIELDS:
            value, native = raw.get(field, ("", False))
            data[field] = _number(rules, value.strip(), native, field, notation.get(field), issues)
        data["unit"] = values.get("unit", "").upper()
        data["currency"] = values.get("currency", "").upper()
        data["tax_basis"] = rules.norm(values.get("tax_basis"))
        for field in MANDATORY_TERMS:
            if not values.get(field):
                issues.append(f"missing_{field}")
        if data["unit"] != "EA":
            issues.append("unsupported_unit")
        if data["currency"] and data["currency"] != "VND":
            issues.append("unsupported_currency")
        if data["pack_size"] is not None and data["pack_size"] != "1":
            issues.append("unsupported_pack")
        if data["tax_basis"] not in {"net", "gross"} or (data["tax_basis"] == "gross" and data["tax_pct"] is None):
            issues.append("missing_tax_basis")
        if data["fee_vnd"] not in (None, "0"):
            issues.append("additional_fee")
        data["issues"] = sorted(set(issues))
        output.append(data)
    columns = {name: {"column": workbook.columns(i, filename.lower().endswith(".csv")),
                      "heading": headers.values[i][0], "label": HEADINGS[name]} for i, name in mapping.items()}
    return ParsedQuote(workbook.sheet, columns, output)
