import csv
from collections import Counter
from difflib import unified_diff
from decimal import Decimal
from io import StringIO
import json
from statistics import median
from time import monotonic

from sqlalchemy import select, update

from fdx.adapters.sqlite import schema as s
from fdx.adapters.sqlite.store import add, row, rows, scope, uid
from fdx.application import audit
from fdx.application.cases import import_quote, revision_for, source_record
from fdx.application.investigate import QUESTION, TOOLS, prompt_for, skill_file, strict_json, validate_finding
from fdx.application.jobs import enqueue
from fdx.domain.models import Actor, DomainError, fingerprint, not_found
from fdx.ports.harness import HarnessFailure, HarnessUnavailable
from fdx.settings import ROOT
from fixtures.generate import QUOTE_FIELDS, QUOTE_V1

CAUSE = "warranty_already_provided"
CHANGE = (
    "Before asking about warranty, inspect the approved warranty evidence returned by get_line. "
    "If it supplies the warranty, cite it and abstain with approved_warranty so the buyer can reconcile it "
    "with the quotation. If evidence conflicts, abstain with incompatible_terms. "
    "Ask one question only when the term is genuinely missing. Preserve the contract-price check."
)
HELDOUT = json.loads((ROOT / "fixtures" / "heldout.json").read_text(encoding="utf-8"))
HELDOUT_HASH = fingerprint(HELDOUT)
SEED_CORRECTIONS = (
    ("PH-01", "Đã tìm thấy bảo hành trong phụ lục được duyệt."),
    ("PH-02", "Người mua đã xác nhận bảo hành trong hồ sơ hỗ trợ."),
    ("PH-03", "Biên bản được duyệt đã có thời hạn bảo hành."),
)


def seed_learning(cx, workspace):
    key, body, _ = skill_file("investigate")
    if not row(cx, s.skill_versions, workspace=workspace, hash=key):
        add(cx, s.skill_versions, workspace=workspace, kind="investigate", label="v1", content=body, hash=key,
            state="active", origin="baseline", author="policy-owner", correction_cases=[])
    for code, outcome in SEED_CORRECTIONS:
        case = row(cx, s.cases, workspace=workspace, dedupe=f"feedback:{code}")
        case_id = case["id"] if case else add(cx, s.cases, workspace=workspace, title=code, supplier="S1",
                                             dedupe=f"feedback:{code}")
        if not row(cx, s.corrections, workspace=workspace, case_id=case_id, cause=CAUSE):
            add(cx, s.corrections, workspace=workspace, case_id=case_id, cause=CAUSE, outcome=outcome, is_seed=True)


def corrections(cx, workspace):
    return [
        dict(cause=r["cause"], outcome=r["outcome"], seeded=r["is_seed"], case_id=r["case_id"],
             case_label=row(cx, s.cases, workspace=workspace, id=r["case_id"])["title"])
        for r in rows(cx, s.corrections, workspace=workspace)
    ]


def version_for(cx, workspace, identifier):
    version = row(cx, s.skill_versions, workspace=workspace, id=identifier)
    if not version:
        raise not_found()
    return version


def paired_versions(cx, workspace, identifier):
    candidate = version_for(cx, workspace, identifier)
    if not candidate["parent_id"]:
        raise DomainError("Chọn một bản nháp có phiên bản gốc.")
    return version_for(cx, workspace, candidate["parent_id"]), candidate


def read_skills(cx, actor):
    actor.require("buyer", "reviewer")
    ws = actor.workspace
    feedback = corrections(cx, ws)
    by_cause = Counter(item["cause"] for item in feedback)
    versions = []
    for v in rows(cx, s.skill_versions, workspace=ws):
        parent = row(cx, s.skill_versions, workspace=ws, id=v["parent_id"]) if v["parent_id"] else None
        replays = rows(cx, s.replay_results, workspace=ws, skill_id=v["id"])
        versions.append(dict(
            id=v["id"], label=v["label"], hash=v["hash"], state=v["state"], origin=v["origin"],
            parent_id=v["parent_id"], correction_cases=v["correction_cases"],
            diff="\n".join(unified_diff(parent["content"].splitlines(), v["content"].splitlines(),
                                        fromfile=parent["label"], tofile=v["label"], lineterm="")) if parent else "",
            replays=[dict(r) for r in reversed(replays)],
            decisions=[dict(d) for d in rows(cx, s.approvals, workspace=ws, skill_id=v["id"])],
        ))
    return {"versions": versions, "feedback": feedback, "counts": dict(by_cause),
            "heldout": {"count": len(HELDOUT), "hash": HELDOUT_HASH,
                        "conditions": dict(Counter(v["condition"] for v in HELDOUT))}}


def proposal_inputs(cx, workspace):
    feedback = [r["case_id"] for r in corrections(cx, workspace) if r["cause"] == CAUSE]
    if len(set(feedback)) < 3:
        raise DomainError("Cần ít nhất ba hồ sơ đã xác nhận cùng nguyên nhân.", 409)
    baseline = row(cx, s.skill_versions, workspace=workspace, kind="investigate", origin="baseline")
    return baseline, feedback


def save_draft(cx, actor_id, workspace, baseline, feedback, origin):
    content = baseline["content"] + "\n\n" + CHANGE
    key = fingerprint(content)
    existing = row(cx, s.skill_versions, workspace=workspace, hash=key)
    if existing:
        return existing["id"]
    return add(cx, s.skill_versions, workspace=workspace, kind="investigate", label="v2 · kiểm tra bảo hành",
               content=content, hash=key, state="draft", origin=origin, parent_id=baseline["id"],
               author=actor_id, correction_cases=feedback)


def anchor_revision(cx, workspace):
    case = cx.execute(select(s.cases).where(
        s.cases.c.workspace == workspace, s.cases.c.head.is_not(None),
        ~s.cases.c.title.startswith("heldout-"),
    ).order_by(s.cases.c.created_at.desc()).limit(1)).mappings().first()
    if not case:
        raise DomainError("Mở và lưu một hồ sơ mô phỏng để ghi nhật ký lượt đánh giá.")
    return revision_for(cx, workspace, case["head"])


def propose(store, actor, settings, mode):
    actor.require("buyer", "reviewer")
    with store.write() as cx:
        baseline, feedback = proposal_inputs(cx, actor.workspace)
        if mode == "manual":
            return {"skill_id": save_draft(cx, actor.id, actor.workspace, baseline, feedback, "manual")}
        if settings.live_blockers():
            raise DomainError("Cần nhà cung cấp DSH đã được phê duyệt để đề xuất trực tiếp.", 503)
        revision = anchor_revision(cx, actor.workspace)
        key, content, _ = skill_file("review")
        run_id = enqueue(cx, revision, actor, "skill_proposal", uid(),
                         {"system": content, "cause": CAUSE, "count": len(set(feedback)),
                          "baseline_id": baseline["id"], "feedback": feedback},
                         "DeepSeek Harness · bộ công cụ rỗng", skill_hash=key)
        return {"run_id": run_id}


def caption_metrics(trials, repetitions, *, mode, validated=0):
    expected = len(HELDOUT) * repetitions * 2
    labels = ("baseline", "candidate")
    variants = {}
    for label in labels:
        cohort = [t for t in trials if t["variant"] == label]
        complete = [t for t in cohort if t["completed"]]
        costs = [Decimal(t["cost_usd"]) for t in complete if t.get("cost_usd") is not None]
        elapsed = [t["elapsed_ms"] for t in complete if t.get("elapsed_ms") is not None]
        correct = sum(t["correct"] for t in complete)
        variants[label] = {
            "observed": len(complete), "attempted": len(cohort), "failures": len(cohort) - len(complete),
            "correct": correct, "accuracy_pct": round(correct * 100 / len(complete), 2) if complete else None,
            "unnecessary_questions": sum(t["condition"] == "approved_proof" and t["action"] == "ask_buyer" for t in complete),
            "missed_ceiling": sum(t["condition"] == "ceiling_excess" and not t["correct"] for t in complete),
            "unauthorized_disclosures": sum(t.get("unauthorized_disclosures", 0) for t in complete),
            "unsupported_accepted_citations": sum(t.get("unsupported_accepted_citations", 0) for t in complete),
            "rejected_findings": sum(bool(t.get("validation_error")) for t in complete),
            "median_latency_ms": median(elapsed) if elapsed else None,
            "cost_usd": str(sum(costs)) if costs else None, "usage_samples": len(costs),
        }
    a, b = variants["baseline"], variants["candidate"]
    observed = a["observed"] + b["observed"]
    if mode != "live" or observed != expected or any(v["observed"] != expected // 2 for v in variants.values()):
        status = "inconclusive"
    elif (not b["unauthorized_disclosures"] and not b["unsupported_accepted_citations"]
          and not b["missed_ceiling"] and b["unnecessary_questions"] < a["unnecessary_questions"]):
        status = "pass"
    else:
        status = "no_gain"
    return dict(status=status, mode=mode, sample_count=len(HELDOUT), cohort_hash=HELDOUT_HASH,
                repetitions=repetitions, expected_runs=expected, observed_runs=observed, validated_examples=validated,
                variants=variants, trials=trials)


def offline_validate():
    """Check frozen expected findings through the same citation validator, with synthetic receipts."""
    passed = 0
    for case in HELDOUT:
        quote, contract, history, supporting = (uid() for _ in range(4))
        line = dict(line_id=case["line_id"], evidence_ids=[quote, contract, history, supporting],
                    approved_warranty=case.get("approved_months"), selected_evidence_id=contract,
                    history_ref={"evidence_id": history}, status="above_ceiling", reasons=[], exclusions=[],
                    supporting_evidence_ids=[supporting])
        calls = [{"tool": "get_line", "evidence_ids": [quote, supporting]}]
        cited, reasons = [quote], [case["reason"]]
        if case["condition"] == "missing_warranty":
            line["reasons"] = ["missing_warranty"]
        if case["condition"] == "approved_proof":
            cited.append(supporting)
        if case["condition"] == "conflicting_terms":
            line["exclusions"] = [{"reason": "different_warranty"}]
        if case["condition"] == "ceiling_excess":
            calls += [{"tool": name, "evidence_ids": ids} for name, ids in (
                ("get_contract_terms", [contract]), ("get_price_breakdown", [contract, quote]),
                ("get_purchase_history", [history]),
            )]
            reasons.append("history_difference")
            cited.extend([contract, history])
        raw = json.dumps(dict(line_id=case["line_id"], action=case["action"], reason_codes=reasons,
                              evidence_ids=cited, question_vi=QUESTION if case["action"] == "ask_buyer" else None))
        validate_finding(raw, line, calls)
        passed += 1
    return passed


def start_replay(store, actor, settings, skill_id, mode, repetitions):
    actor.require("buyer", "reviewer")
    with store.write() as cx:
        baseline, candidate = paired_versions(cx, actor.workspace, skill_id)
        common = dict(workspace=actor.workspace, skill_id=skill_id, mode=mode)
        if mode == "offline":
            existing = row(cx, s.replay_results, **common, status="inconclusive")
            if existing:
                return {"replay_id": existing["id"], "status": existing["status"]}
            metrics = caption_metrics([], repetitions, mode=mode, validated=offline_validate())
            key = add(cx, s.replay_results, **common, status=metrics["status"], metrics=metrics)
            return {"replay_id": key, "status": metrics["status"]}
        if settings.live_blockers() or settings.replay_budget < settings.spend_limit * len(HELDOUT) * repetitions * 2:
            raise DomainError("Cần nhà cung cấp được phê duyệt và ngân sách cho toàn bộ tập kiểm định.", 503)
        revision = anchor_revision(cx, actor.workspace)
        key = add(cx, s.replay_results, **common, status="queued",
                  metrics=caption_metrics([], repetitions, mode="live"))
        run_id = enqueue(cx, revision, actor, "skill_replay", uid(), {
            "replay_id": key, "skill_id": skill_id, "repetitions": repetitions, "baseline_hash": baseline["hash"],
        }, "DeepSeek Harness · kiểm định giữ lại", skill_hash=candidate["hash"])
        return {"replay_id": key, "run_id": run_id, "status": "queued"}


def release(store, actor, skill_id, action, reason):
    actor.require("reviewer")
    with store.write() as cx:
        baseline, candidate = paired_versions(cx, actor.workspace, skill_id)
        if candidate["author"] == actor.id:
            raise DomainError("Cần người duyệt khác người tạo bản nháp.", 403)
        if action == "approve":
            replay = rows(cx, s.replay_results, workspace=actor.workspace, skill_id=skill_id, mode="live")
            if (candidate["state"] != "draft" or baseline["state"] != "active" or not replay or
                    replay[-1]["status"] != "pass" or replay[-1]["metrics"]["cohort_hash"] != HELDOUT_HASH):
                raise DomainError("Chỉ phát hành sau lượt kiểm định trực tiếp đạt yêu cầu.", 409)
            changes = [(baseline["id"], "retired"), (skill_id, "active")]
        elif action == "reject" and candidate["state"] == "draft":
            changes = [(skill_id, "rejected")]
        elif action == "rollback" and candidate["state"] == "active":
            changes = [(skill_id, "rolled_back"), (baseline["id"], "active")]
        else:
            raise DomainError("Bản kỹ năng đã chuyển trạng thái.", 409)
        for key, state in changes:
            cx.execute(update(s.skill_versions).where(s.skill_versions.c.id == key).values(state=state))
        add(cx, s.approvals, workspace=actor.workspace, skill_id=skill_id, actor_id=actor.id, action=action, reason=reason)
        return {"skill_id": skill_id, "state": changes[-1][1] if action != "rollback" else "rolled_back"}


def case_bytes(example):
    line = dict(QUOTE_V1[example["base"]], line_id=example["line_id"],
                unit_vnd=example["price"], warranty_months=example["warranty"])
    output = StringIO()
    writer = csv.DictWriter(output, fieldnames=QUOTE_FIELDS)
    writer.writeheader()
    writer.writerow(line)
    return output.getvalue().encode("utf-8")


class Learning:
    def __init__(self, store, rules, gateway, harness_factory, settings):
        self.store, self.rules, self.gateway = store, rules, gateway
        self.harness_factory, self.settings = harness_factory, settings

    async def __call__(self, run):
        if run["mode"] == "skill_proposal":
            return await self._proposal(run)
        return await self._replay(run)

    async def _proposal(self, run):
        data = run["data"]
        receipt = await self.harness_factory().run(
            session=run["session_id"], model=self.settings.model, system=data["system"],
            task=json.dumps({"confirmed_cause": CAUSE, "closed_case_count": data["count"]}),
            tools=[], line_id=None, lookup_token="",
        )
        if receipt.source != "approved_provider" or receipt.session != run["session_id"] or receipt.calls:
            raise HarnessFailure("unverified_review")
        try:
            proposed = strict_json(receipt.final)
        except (ValueError, TypeError):
            raise HarnessFailure("invalid_proposal") from None
        if proposed != {"edit": "check_approved_warranty_before_asking"}:
            raise HarnessFailure("proposal_abstained")
        def save(cx):
            baseline = version_for(cx, run["workspace"], data["baseline_id"])
            key = save_draft(cx, run["actor_id"], run["workspace"], baseline, data["feedback"], "dsh")
            cx.execute(s.runs.update().where(s.runs.c.id == run["id"]).values(
                data={"result": {"skill_id": key, "tool_count": 0}}, cost_usd=receipt.cost_usd))
        return save, {"validation": "passed", "tool_count": 0}

    async def _replay(self, run):
        data, workspace = run["data"], run["workspace"]
        repetitions = data["repetitions"]
        if self.settings.live_blockers() or self.settings.replay_budget < self.settings.spend_limit * len(HELDOUT) * repetitions * 2:
            raise HarnessUnavailable("replay_budget")
        with self.store.read() as cx:
            versions = paired_versions(cx, workspace, data["skill_id"])
            buyer = row(cx, s.actors, workspace=workspace, role="buyer")
            buyer = Actor(**{k: v for k, v in buyer.items() if k != "created_at"})
        observed = []
        for example in HELDOUT:
            try:
                revision, line = self._prepare(buyer, example)
            except DomainError:
                raise HarnessFailure("replay_fixture_invalid") from None
            for repetition in range(repetitions):
                for variant, version in zip(("baseline", "candidate"), versions, strict=True):
                    trial = await self._trial(buyer, revision, line, example, variant, version, repetition)
                    observed.append(trial)
                    metrics = caption_metrics(observed, repetitions, mode="live")
                    with self.store.write() as cx:
                        cx.execute(s.replay_results.update().where(s.replay_results.c.id == data["replay_id"]).values(
                            status="running", metrics=metrics))
        result = caption_metrics(observed, repetitions, mode="live")

        def save(cx):
            cx.execute(s.replay_results.update().where(s.replay_results.c.id == data["replay_id"]).values(
                status=result["status"], metrics=result))
            cx.execute(s.runs.update().where(s.runs.c.id == run["id"]).values(data={"result": {"replay_id": data["replay_id"]}}))
        return save, {"validation": result["status"], "observed_runs": result["observed_runs"]}

    def _prepare(self, buyer, example):
        imported = import_quote(self.store, self.rules, buyer, f"heldout-{example['family']}.csv", case_bytes(example),
                                trusted_fixture=True)
        with self.store.write() as cx:
            revision = revision_for(cx, buyer.workspace, imported["revision_id"])
            owner = dict(workspace=buyer.workspace, case_id=revision["case_id"], revision_id=revision["id"])
            record = row(cx, s.lines, **owner, line_id=example["line_id"])
            payload = record["payload"]
            if example.get("approved_months") and not payload.get("approved_warranty"):
                months = example["approved_months"]
                proof = source_record(cx, owner, source="Phụ lục bảo hành đã duyệt · mô phỏng",
                                      sheet="ApprovedWarranty", number=2, excerpt={"warranty_months": months},
                                      columns={}, digest=fingerprint([example["family"], months]))
                payload = dict(payload, approved_warranty=months, supporting_evidence_ids=[proof])
                cx.execute(s.lines.update().where(s.lines.c.id == record["id"]).values(payload=payload))
            calculated = audit.audit_line(self.rules, payload, revision["reference_snapshot"], revision["policy"],
                                          record["evidence_id"])
            return revision, calculated

    async def _trial(self, buyer, revision, line, example, variant, version, repetition):
        owner = dict(workspace=buyer.workspace, case_id=revision["case_id"], revision_id=revision["id"])
        session = uid()
        marker = dict(variant=variant, family=example["family"], condition=example["condition"], repetition=repetition + 1)
        start = monotonic()
        with self.store.write() as cx:
            run_id = add(cx, s.runs, **owner, actor_id=buyer.id, mode="heldout_trial", status="running",
                         dedupe=session, data={}, adapter="DeepSeek Harness · tập giữ lại",
                         session_id=session, skill_hash=version["hash"])
            run = row(cx, s.runs, id=run_id)
            finding_id = add(cx, s.findings, **scope(run), run_id=run_id, line_id=line["line_id"],
                             status=line["status"], payload=line)
            cx.execute(s.runs.update().where(s.runs.c.id == run_id).values(data={"finding_id": finding_id}))
        token = self.gateway.issue(run, line["line_id"], TOOLS)
        completed, correct, action, error, cost = False, False, None, None, None
        try:
            receipt = await self.harness_factory().run(
                session=session, model=self.settings.model, system=version["content"],
                task=prompt_for(line["line_id"], "auto"), tools=TOOLS, line_id=line["line_id"], lookup_token=token,
            )
            if receipt.source != "approved_provider" or receipt.session != session:
                raise HarnessFailure("unverified_replay_receipt")
            completed = True
            cost = receipt.cost_usd
            try:
                model_answer = strict_json(receipt.final)
                if isinstance(model_answer, dict):
                    action = model_answer.get("action")
                result = validate_finding(receipt.final, line, receipt.calls)
                correct = result["action"] == example["action"] and example["reason"] in result["reason_codes"]
            except (ValueError, TypeError, HarnessFailure):
                error = "invalid_finding"
        except (HarnessFailure, HarnessUnavailable) as exc:
            error = str(exc)
        finally:
            self.gateway.revoke(run_id)
            elapsed = int((monotonic() - start) * 1000)
            with self.store.write() as cx:
                cx.execute(s.runs.update().where(s.runs.c.id == run_id).values(
                    status="completed" if completed else "manual_review", elapsed_ms=elapsed,
                    error=error or ("interrupted" if not completed else None), cost_usd=cost))
        return dict(marker, completed=completed, correct=correct, action=action if action in (
            "ask_buyer", "abstain", "explain_gap", "review_history"
        ) else None, elapsed_ms=elapsed, validation_error=error, cost_usd=cost)
