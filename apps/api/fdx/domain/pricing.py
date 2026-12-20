from datetime import date
from decimal import Decimal, localcontext

from fdx.domain.eligibility import public_ref, reason
from fdx.domain.models import decimal_text, percentage, vnd
from fdx.ports.procurement import ProcurementRules


def net_price(line):
    amount = line.get("unit_vnd")
    if amount is None:
        return None
    price = Decimal(amount)
    if line["tax_basis"] == "net":
        return price
    if line["tax_basis"] == "gross" and line["tax_pct"] is not None:
        return price / (1 + Decimal(line["tax_pct"]) / 100)
    return None


def audit_line(rules: ProcurementRules, line, references, policy, evidence_id):
    with localcontext() as context:
        context.prec = 60
        return _audit_line(rules, line, references, policy, evidence_id)


def _audit_line(rules, line, references, policy, evidence_id):
    day = date.fromisoformat(policy["as_of"])
    start = rules.window_start(day, policy["history_years"])
    threshold = Decimal(policy["history_threshold"])
    net = net_price(line)
    result = dict(
        line_id=line["line_id"], sku=line["sku"], name=line["name"], quantity=line["qty"],
        unit=line["unit"], warranty_months=line["warranty_months"],
        unit_quote_vnd=line["unit_vnd"], tax_basis=line["tax_basis"], tax_pct=line["tax_pct"],
        status="needs_review", policy=policy["version"], net_vnd=vnd(net) if net is not None else None,
        exact_net_vnd=decimal_text(net) if net is not None else None,
        ref=None, ref_vnd=None, gap_vnd=None, variance_pct=None,
        dat_history_pct=None, dat_history_verdict=None, history_ref=None, reasons=list(line["issues"]),
        eligible=[], exclusions=[], evidence_ids=[evidence_id, *line.get("supporting_evidence_ids", [])],
        selected_evidence_id=None, approved_warranty=line.get("approved_warranty"),
        supporting_evidence_ids=line.get("supporting_evidence_ids", []),
    )
    if result["reasons"] or net is None:
        return result
    ceilings, history = [], []
    for ref in references:
        if ref["sku"] != line["sku"]:
            continue
        result["evidence_ids"].append(ref["evidence_id"])
        exclusion = reason(line, ref, day, start, policy)
        if exclusion:
            result["exclusions"].append(dict(public_ref(ref), reason=exclusion))
        elif ref["kind"] == "ceiling":
            ceilings.append(ref)
        else:
            history.append(ref)
    result["eligible"] = [public_ref(ref) for ref in ceilings + history]
    uncertain = [r for r in result["exclusions"]
                 if r["kind"] == "ceiling" and r["reason"] == "reference_terms_missing"]
    if not policy["ceiling_feed_complete"] or uncertain:
        result["reasons"] = ["contract_feed_uncertain"]
        return result
    if len({Decimal(c["net_vnd"]) for c in ceilings}) > 1:
        result["reasons"] = ["conflicting_ceilings"]
        return result
    latest = max((h["as_of"] for h in history), default="")
    current = [h for h in history if h["as_of"] == latest]
    if len({Decimal(h["net_vnd"]) for h in current}) > 1:
        result["reasons"] = ["conflicting_history"]
        return result
    if current:
        dat = rules.history(net, line["currency"], sorted(history, key=lambda r: r["ref"]), threshold)
        result.update(dat_history_pct=str(dat.change_pct), dat_history_verdict=dat.verdict.value,
                      history_ref=public_ref(next(r for r in current if r["ref"] == dat.last.po_no)))
    applicable = ceilings or current
    if not applicable:
        result["reasons"] = ["no_comparable_reference"]
        return result
    selected = min(applicable, key=lambda ref: ref["ref"])
    amount = Decimal(selected["net_vnd"])
    gap = net - amount
    clearing = gap > 0 if ceilings else gap * 100 > threshold * amount
    status = ("above_ceiling" if ceilings else "history_alert") if clearing else "within_reference"
    result.update(
        status=status, ref=selected["ref"], ref_vnd=vnd(amount), gap_vnd=vnd(gap * Decimal(line["qty"])),
        exact_gap_vnd=decimal_text(gap * Decimal(line["qty"])), variance_pct=percentage(gap * 100 / amount),
        selected_evidence_id=selected["evidence_id"],
        reasons=[{"above_ceiling": "ceiling_excess", "history_alert": "history_above_threshold",
                  "within_reference": "within_reference"}[status]],
    )
    return result


def totals(results):
    by_status = {"above_ceiling": Decimal(0), "history_alert": Decimal(0)}
    unresolved = count = 0
    for line in results:
        count += 1
        status = line["status"]
        if status in by_status:
            by_status[status] += Decimal(line["exact_gap_vnd"])
        unresolved += status == "needs_review"
    return dict(ceiling_vnd=vnd(by_status["above_ceiling"]), history_vnd=vnd(by_status["history_alert"]),
                unresolved=unresolved, count=count)
