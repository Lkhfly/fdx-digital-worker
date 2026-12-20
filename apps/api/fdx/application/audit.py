from sqlalchemy import select

from fdx.adapters.sqlite import schema as s
from fdx.adapters.sqlite.store import add, row, rows, scope
from fdx.application.cases import revision_for
from fdx.domain.models import not_found
from fdx.domain.pricing import audit_line, totals


def compute(store, rules, run):
    with store.read() as cx:
        revision = revision_for(cx, run["workspace"], run["revision_id"])
        records = rows(cx, s.lines, **scope(run))
    return [
        audit_line(rules, line["payload"], revision["reference_snapshot"], revision["policy"], line["evidence_id"])
        for line in sorted(records, key=lambda r: r["payload"]["row"])
    ]


def persist(cx, run, results):
    for result in results:
        add(cx, s.findings, **scope(run), run_id=run["id"], line_id=result["line_id"],
            status=result["status"], payload=result)


def finding_for(cx, workspace, finding_id):
    result = row(cx, s.findings, workspace=workspace, id=finding_id)
    if not result:
        raise not_found()
    return result


def findings_view(cx, revision, *, search="", status=None):
    run = cx.execute(select(s.runs).filter_by(
        workspace=revision["workspace"], case_id=revision["case_id"], revision_id=revision["id"],
        mode="rules", status="completed",
    ).order_by(s.runs.c.created_at.desc()).limit(1)).mappings().first()
    if not run:
        return dict(run_id=None, items=[], summary=totals([]), realized_vnd="0")
    records = sorted(rows(cx, s.findings, **scope(run), run_id=run["id"]), key=lambda r: r["created_at"])
    selected = []
    for record in records:
        result = record["payload"]
        history = rows(cx, s.decisions, **scope(run), finding_id=record["id"])
        decision = history[-1] if history else None
        if status and result["status"] != status:
            continue
        if search and search.casefold() not in f"{result['line_id']} {result['name']} {result['sku']}".casefold():
            continue
        selected.append(dict(result, id=record["id"], decision_version=decision["version"] if decision else 0,
                             decision=dict(decision) if decision else None))
    return dict(run_id=run["id"], items=selected, summary=totals(r["payload"] for r in records),
                realized_vnd="0")
