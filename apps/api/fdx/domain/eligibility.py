from datetime import date
from decimal import Decimal

COMPARABLE = ("variant", "spec", "unit", "currency", "warranty_months", "pack_size",
              "delivery", "payment_days", "site", "buyer_bu")


def reason(line, ref, day: date, start: date, policy) -> str | None:
    ceiling = ref["kind"] == "ceiling"
    if line["supplier"] not in ref.get("eligible_suppliers", ()):
        return "supplier_ineligible"
    if not ref.get("as_of") or (ceiling and not ref.get("valid_to")):
        return "reference_terms_missing"
    date_from = date.fromisoformat(ref["as_of"])
    if date_from > day:
        return "future_reference"
    if ceiling:
        if ref["state"] != "active" or date.fromisoformat(ref["valid_to"]) < day:
            return "expired_contract"
    elif ref["state"] != "completed" or date_from < start:
        return "inactive_history"
    for key in COMPARABLE:
        quote_value = line.get(key)
        ref_value = ref.get(key)
        if ref_value is None or str(ref_value).strip() == "":
            return "reference_terms_missing"
        if str(quote_value).strip().casefold() != str(ref_value).strip().casefold():
            return "different_warranty" if key == "warranty_months" else "different_" + key
    quantity = Decimal(line["qty"])
    if not ref.get("qty") or not ref.get("net_vnd") or Decimal(ref["net_vnd"]) <= 0:
        return "reference_terms_missing"
    ref_qty = Decimal(ref["qty"])
    if ref_qty <= 0:
        return "reference_terms_missing"
    if ceiling and quantity < ref_qty:
        return "below_tier"
    if not ceiling and not Decimal(policy["history_qty_min_ratio"]) <= quantity / ref_qty <= Decimal(policy["history_qty_max_ratio"]):
        return "different_quantity"
    return None


def public_ref(ref):
    keys = ("ref", "kind", "sku", "qty", "net_vnd", "warranty_months", "as_of",
            "valid_to", "supplier", "eligible_suppliers", "buyer_bu", "unit", "evidence_id")
    return {key: ref[key] for key in keys if key in ref}
