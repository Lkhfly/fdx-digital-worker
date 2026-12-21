from sqlalchemy import select

from fdx.adapters.sqlite import schema as s
from fdx.adapters.sqlite.store import add, rows
from fdx.application.audit import finding_for
from fdx.application.cases import case_for, revision_for
from fdx.domain.models import DomainError, not_found, stale
from fdx.domain.pricing import audit_line


def revision_lines(cx, revision):
    return {
        record["line_id"]: record
        for record in rows(cx, s.lines, workspace=revision["workspace"], case_id=revision["case_id"],
                           revision_id=revision["id"])
    }


def diff(cx, revision):
    prior_id = revision["parent_id"]
    if not prior_id:
        return dict(parent_id=None, added=[], removed=[], changes=[])
    prior = revision_for(cx, revision["workspace"], prior_id)
    before, after = revision_lines(cx, prior), revision_lines(cx, revision)
    changes = []
    for key in sorted(before.keys() & after.keys()):
        a, b = before[key], after[key]
        first, next_ = a["payload"]["raw"], b["payload"]["raw"]
        for field in sorted(first.keys() | next_.keys()):
            if (old := first.get(field, "")) != (new := next_.get(field, "")):
                changes.append(dict(line_id=key, field=field, before=old, after=new,
                                    before_evidence_id=a["evidence_id"], after_evidence_id=b["evidence_id"],
                                    review=field in {"warranty_months", "fee_vnd", "currency", "delivery", "payment_days"}))
    return dict(parent_id=prior_id, added=[{"line_id": k, "evidence_id": after[k]["evidence_id"]}
                                          for k in sorted(after.keys() - before.keys())],
                removed=[{"line_id": k, "evidence_id": before[k]["evidence_id"]}
                         for k in sorted(before.keys() - after.keys())], changes=changes)


def simulate(cx, rules, revision, line_id, quantity):
    record = revision_lines(cx, revision).get(line_id)
    if not record:
        raise not_found()
    line = record["payload"]
    issues = [issue for issue in line["issues"] if not issue.endswith("_qty")]
    changed = dict(line, qty=str(quantity), issues=issues)
    return {"simulation": True, "original_qty": line["qty"], "scenario_qty": quantity,
            "result": audit_line(rules, changed, revision["reference_snapshot"], revision["policy"],
                                 record["evidence_id"])}


def review_evidence(finding):
    result = finding["payload"]
    sources = []
    for evidence_id in result.get("supporting_evidence_ids", []):
        sources.append(dict(id=evidence_id, label="Phụ lục bảo hành đã duyệt", kind="approved_warranty"))
    if result["selected_evidence_id"]:
        sources.append(dict(id=result["selected_evidence_id"], label=result["ref"],
                            kind="ceiling" if result["status"] == "above_ceiling" else "reference"))
    history = result["history_ref"]
    if history and history["evidence_id"] != result["selected_evidence_id"]:
        sources.append(dict(id=history["evidence_id"], label=history["ref"], kind="history"))
    for reference in result["exclusions"]:
        sources.append(dict(id=reference["evidence_id"], label=reference["ref"],
                            kind="excluded", reason=reference["reason"]))
    return dict(sources=sources, approved_warranty=result.get("approved_warranty"),
                missing_warranty="missing_warranty" in result["reasons"])


def decision(store, actor, finding_id, *, action, reason, outcome, version, correction=None):
    actor.require("buyer")
    with store.write() as cx:
        found = finding_for(cx, actor.workspace, finding_id)
        case = case_for(cx, actor.workspace, found["case_id"])
        latest_run = cx.execute(select(s.runs).filter_by(
            workspace=actor.workspace, revision_id=found["revision_id"], mode="rules", status="completed"
        ).order_by(s.runs.c.created_at.desc()).limit(1)).mappings().first()
        if case["head"] != found["revision_id"] or latest_run["id"] != found["run_id"]:
            raise stale()
        past = rows(cx, s.decisions, workspace=actor.workspace, finding_id=finding_id)
        latest = past[-1]["version"] if past else 0
        if latest != version:
            raise stale()
        if correction and outcome != "confirmed":
            raise DomainError("Xác nhận kết quả trước khi lưu nguyên nhân sửa.")
        data = dict(workspace=actor.workspace, case_id=found["case_id"], revision_id=found["revision_id"],
                    actor_id=actor.id, finding_id=finding_id, action=action, reason=reason,
                    outcome=outcome, version=latest + 1, correction=correction)
        identifier = add(cx, s.decisions, **data)
        return dict(data, id=identifier)
