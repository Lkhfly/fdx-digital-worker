from dataclasses import asdict
from decimal import Decimal
from typing import Literal

from sqlalchemy import select

from fdx.adapters.sqlite import schema as s
from fdx.adapters.sqlite.store import row, scope
from fdx.application.audit import finding_for
from fdx.application.cases import case_for, revision_for
from fdx.application.fpt import catalogue_view, entries, observation_for, snapshot
from fdx.application.revisions import review_evidence
from fdx.domain.identity import identity_code
from fdx.domain.quality import review_identity, review_quote

Workflow = Literal["quote", "identity"]
QUOTE_LIMIT = 160

QUOTE_STATUS = {
    "above_ceiling": "Vượt giá trần", "history_alert": "Cao hơn lịch sử",
    "within_reference": "Trong tham chiếu", "needs_review": "Cần xác minh",
}
IDENTITY_STATUS = {
    "verified": "Đã định danh", "confirmed": "Đã xác nhận", "review": "Cần xác nhận",
    "conflict": "Mâu thuẫn", "unknown": "Chưa có ứng viên",
}
ACTION = {
    "explain_gap": "Giải thích chênh lệch", "ask_buyer": "Hỏi người mua",
    "review_history": "Xem lại lịch sử", "abstain": "Chuyển chuyên viên xem xét",
    "propose": "Đề xuất khớp sản phẩm", "review": "Cần rà soát",
}


def money(value):
    return f"{Decimal(value):,.0f}".replace(",", ".") + " ₫" if value is not None else "Chưa có"


def facts(fields):
    return [dict(label=label, value=str(value) if value not in (None, "") else "Chưa có") for label, value in fields]


def quote_fields(line):
    return facts((
        ("Mã sản phẩm", line.get("sku")), ("Số lượng", line["qty"]),
        ("Đơn giá báo", money(line.get("unit_vnd"))),
        ("VAT", {"gross": "Đã gồm VAT", "net": "Chưa VAT"}.get(line["tax_basis"])),
        ("Bảo hành trên báo giá (tháng)", line.get("warranty_months")),
    ))


def quote_source_fields(excerpt):
    return facts((
        ("Mã nguồn / sản phẩm", excerpt.get("ref") or excerpt.get("sku")),
        ("Số lượng", excerpt.get("qty")),
        ("Đơn giá thuần", money(excerpt.get("net_vnd"))),
        ("Bảo hành (tháng)", excerpt.get("warranty_months")),
    ))


def product_fields(product):
    return facts((
        ("Hãng", product.get("brand")), ("Mẫu", product.get("model")),
        ("Mã hãng", product.get("mpn")), ("Màu", product.get("color")),
        ("Kết nối", product.get("connection")), ("Quy cách gói", product.get("pack_size")),
    ))


def prior_outputs(cx, actor, workflow):
    mode, key = ("dsh", "finding_id") if workflow == "quote" else ("identity_dsh", "observation_id")
    query = (select(s.runs).filter_by(workspace=actor.workspace, mode=mode, status="completed")
             .order_by(s.runs.c.created_at, s.runs.c.id))
    result = {}
    for run in cx.execute(query).mappings():
        data = run["data"]
        if data.get("verified") and data.get(key) and isinstance(data.get("result"), dict):
            result[data[key]] = dict(data["result"], run_id=run["id"], at=run["created_at"],
                                     provider=data.get("provider", "deepseek"), model=data.get("model"))
    return result


def prior_view(prior):
    if not prior:
        return None
    return dict(action=ACTION.get(prior["action"], prior["action"]), at=prior["at"], model=prior["model"],
                provider=prior["provider"], value=prior.get("candidate_id") or prior.get("question_vi"),
                evidence_ids=prior["evidence_ids"])


def summary(identifier, code, name, origin, output, assessment, prior):
    return dict(id=identifier, code=code, name=name, origin=origin, result=output, review=asdict(assessment),
                has_ai=prior is not None)


def quote_context(cx, finding):
    revision = revision_for(cx, finding["workspace"], finding["revision_id"])
    line = row(cx, s.lines, **scope(finding), line_id=finding["line_id"])
    return revision, line["payload"]


def quote_summary(finding, line, revision, prior):
    result = finding["payload"]
    assessment = review_quote(line, result, revision["reference_snapshot"], prior)
    return summary(finding["id"], finding["line_id"], result["name"], revision["filename"],
                   QUOTE_STATUS[result["status"]], assessment, prior)


def identity_summary(record, rules, models, prior):
    raw = record["payload"]
    assessment = review_identity(rules, record, models, prior)
    return summary(record["id"], raw["record_key"], raw["name"], raw["document"],
                   IDENTITY_STATUS[record["identity"]["status"]], assessment, prior)


def catalogue_models(cx, actor, rules):
    return {item["id"]: identity_code(rules, item["model"]) for item in catalogue_view(cx, actor)}


def list_items(cx, actor, rules, workflow):
    previous = prior_outputs(cx, actor, workflow)
    if workflow == "identity":
        actor.require("analyst")
        models = catalogue_models(cx, actor, rules)
        items = [identity_summary(item, rules, models, previous.get(item["id"]))
                 for item in entries(cx, actor, rules)]
    else:
        latest = (select(s.runs.c.id).where(
            s.runs.c.revision_id == s.cases.c.head, s.runs.c.workspace == s.cases.c.workspace,
            s.runs.c.mode == "rules", s.runs.c.status == "completed",
        ).order_by(s.runs.c.created_at.desc(), s.runs.c.id.desc()).limit(1).correlate(s.cases))
        selection = (select(s.findings).join(
            s.cases, (s.cases.c.id == s.findings.c.case_id) & (s.cases.c.workspace == s.findings.c.workspace),
        ).where(s.cases.c.workspace == actor.workspace, s.findings.c.run_id == latest.scalar_subquery(),
                ~s.cases.c.title.startswith("heldout-"))
            .order_by(s.findings.c.created_at.desc(), s.findings.c.line_id).limit(QUOTE_LIMIT))
        items = []
        for finding in cx.execute(selection).mappings():
            revision, line = quote_context(cx, finding)
            items.append(quote_summary(finding, line, revision, previous.get(finding["id"])))
    priority = {"improve": 0, "more_evidence": 1, "consistent": 2}
    return sorted(items, key=lambda item: priority[item["review"]["verdict"]])


def quote_detail(cx, actor, identifier, prior):
    finding = finding_for(cx, actor.workspace, identifier)
    case = case_for(cx, actor.workspace, finding["case_id"])
    revision, line = quote_context(cx, finding)
    result = finding["payload"]
    proof = [dict(id=result["evidence_ids"][0], label="Dòng báo giá", kind="quote"),
             *review_evidence(finding)["sources"]]
    sources = []
    for entry in proof:
        record = row(cx, s.evidence, **scope(finding), id=entry["id"])
        if record:
            source = dict(entry, document=record["source"],
                          facts=quote_fields(line) if entry["kind"] == "quote" else quote_source_fields(record["excerpt"]))
            sources.append(source)
    # Decisions attach to the immutable finding. Include later reruns of the same revision and line in the local view.
    decision_records = cx.execute(select(s.decisions).join(s.findings, s.decisions.c.finding_id == s.findings.c.id)
                                  .where(s.decisions.c.workspace == actor.workspace,
                                         s.decisions.c.revision_id == revision["id"],
                                         s.findings.c.line_id == finding["line_id"])
                                  .order_by(s.decisions.c.created_at.desc(), s.decisions.c.id.desc())
                                  .limit(12)).mappings()
    feedback = [dict(at=decision["created_at"], outcome=decision["outcome"], code=decision["correction"],
                     note=decision["reason"]) for decision in decision_records]
    return dict(item=quote_summary(finding, line, revision, prior), input=quote_fields(line),
                output=facts((("Đơn giá thuần", money(result["net_vnd"])), ("Tham chiếu áp dụng", result["ref"]),
                              ("Chênh lệch cho số lượng báo", money(result["gap_vnd"])),
                              ("Bảo hành trên báo giá (tháng)", result["warranty_months"]))),
                reasons=result["reasons"], sources=sources, prior=prior_view(prior), feedback=feedback,
                quote=dict(case_id=case["id"], revision_id=revision["id"], line=finding["line_id"],
                           historical=case["head"] != revision["id"]),
                trusted=revision["policy"].get("verified_fixture", False))


def identity_detail(cx, actor, rules, identifier, prior):
    actor.require("analyst")
    observation = observation_for(cx, actor, identifier)
    record = snapshot(cx, actor, observation, rules)
    raw, identity = record["payload"], record["identity"]
    catalogue = {entry["id"]: entry for entry in catalogue_view(cx, actor)}
    models = {code: identity_code(rules, item["model"]) for code, item in catalogue.items()}
    sources = [dict(id=record["source_id"], label="Quan sát gốc", document=raw["source_label"], kind=record["kind"],
                    facts=product_fields(raw))]
    for candidate in identity["candidates"]:
        product = catalogue[candidate["product_id"]]
        sources.append(dict(id=candidate["evidence_id"], label=product["name"], document=product["id"],
                            kind="catalog", facts=product_fields(product), conflicts=candidate["conflicts"]))
    feedback = []
    if audit := record["audit"]:
        feedback.append(dict(at=audit["created_at"], outcome="confirmed", code="identity_confirmed", note=audit["reason"]))
    return dict(item=identity_summary(record, rules, models, prior),
                input=facts((("Tên trên nguồn", raw["name"]), *[(f["label"], f["value"]) for f in product_fields(raw)])),
                output=facts((("Mã đã gán", identity["product_id"]), ("Số ứng viên hiển thị", len(identity["candidates"])))),
                reasons=identity["reasons"], sources=sources, prior=prior_view(prior), feedback=feedback,
                quote=None, trusted=record["trusted"])


def get_detail(cx, actor, rules, workflow, identifier):
    prior = prior_outputs(cx, actor, workflow).get(identifier)
    if workflow == "quote":
        return quote_detail(cx, actor, identifier, prior)
    return identity_detail(cx, actor, rules, identifier, prior)
