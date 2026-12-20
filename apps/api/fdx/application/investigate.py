from hashlib import sha256
import json
import re
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, ValidationError
import yaml

from fdx.adapters.sqlite import schema as s
from fdx.adapters.sqlite.store import row, rows, now
from fdx.application.audit import finding_for
from fdx.application.cases import case_for, revision_for
from fdx.domain.models import DomainError, stale
from fdx.ports.harness import HarnessFailure
from fdx.ports.tools import LINE_PATTERN, TOOL_DESCRIPTIONS
from fdx.settings import ROOT

TOOLS = list(TOOL_DESCRIPTIONS)
QUESTION = "Anh/chị vui lòng xác nhận thời hạn bảo hành của sản phẩm này?"
REASONS = {
    "eligible_ceiling", "history_difference", "missing_warranty", "incompatible_terms",
    "insufficient_evidence", "approved_warranty",
}


class Investigation(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    line_id: str = Field(pattern=LINE_PATTERN)
    action: Literal["explain_gap", "ask_buyer", "review_history", "abstain"]
    reason_codes: list[Literal[
        "eligible_ceiling", "history_difference", "missing_warranty", "incompatible_terms",
        "insufficient_evidence", "approved_warranty",
    ]] = Field(min_length=1, max_length=4)
    evidence_ids: list[UUID] = Field(min_length=1, max_length=24)
    question_vi: str | None = Field(max_length=220)


def strict_json(text):
    def unique(pairs):
        result = dict(pairs)
        if len(result) != len(pairs):
            raise ValueError("duplicate keys")
        return result
    def invalid_constant(_value):
        raise ValueError("non-finite JSON value")
    return json.loads(text, object_pairs_hook=unique, parse_constant=invalid_constant)


def skill_file(kind):
    raw = (ROOT / "skills" / kind / "v1.md").read_text(encoding="utf-8")
    _, meta, text = raw.split("---", 2)
    header = yaml.safe_load(meta)
    return sha256(raw.encode()).hexdigest(), text.strip(), header


def skill_content(cx, workspace, kind="investigate"):
    active = row(cx, s.skill_versions, workspace=workspace, kind=kind, state="active")
    if active:
        return active["hash"], active["content"]
    key, text, _ = skill_file(kind)
    return key, text


def prompt_for(line_id, question):
    requests = {
        "explain": "Vì sao giá mua gần như không tăng nhưng vẫn bị cảnh báo?",
        "clarify": "Xác minh điều khoản còn thiếu và đề xuất câu hỏi nếu cần.",
        "auto": "Xác định vấn đề cần người mua xem xét và lý do theo bằng chứng.",
    }
    schema = {"line_id": line_id, "action": "explain_gap|ask_buyer|review_history|abstain",
              "reason_codes": sorted(REASONS), "evidence_ids": ["IDs from the tool results"],
              "question_vi": "Vietnamese question or null"}
    return requests[question] + "\nTrả về đúng một JSON: " + json.dumps(schema, ensure_ascii=False)


def validate_finding(raw, line, calls):
    try:
        parsed = Investigation.model_validate_json(json.dumps(strict_json(raw), ensure_ascii=False))
    except (ValidationError, ValueError, TypeError):
        raise HarnessFailure("invalid_finding_json") from None
    citations = [str(key) for key in parsed.evidence_ids]
    cited = set(citations)
    reason_codes = set(parsed.reason_codes)
    by_tool = {name: {eid for call in calls if call["tool"] == name for eid in call["evidence_ids"]}
               for name in TOOLS}
    allowed = set().union(*by_tool.values()) & set(line["evidence_ids"])
    quote_id = line["evidence_ids"][0]
    history = line.get("history_ref")
    if (len(cited) != len(citations) or len(reason_codes) != len(parsed.reason_codes)
            or parsed.line_id != line["line_id"] or not cited <= allowed
            or quote_id not in cited or quote_id not in by_tool["get_line"]):
        raise HarnessFailure("unsupported_citation")
    if bool(parsed.question_vi) != (parsed.action == "ask_buyer") or (parsed.action != "ask_buyer" and parsed.question_vi is not None):
        raise HarnessFailure("invalid_question")
    if parsed.action == "explain_gap":
        ref = line["selected_evidence_id"]
        if (line["status"] != "above_ceiling" or ref not in cited & by_tool["get_contract_terms"]
                or ref not in by_tool["get_price_breakdown"] or "eligible_ceiling" not in reason_codes
                or not reason_codes <= {"eligible_ceiling", "history_difference"}):
            raise HarnessFailure("unsupported_ceiling")
        if history and (history["evidence_id"] not in cited & by_tool["get_purchase_history"]
                        or "history_difference" not in reason_codes):
            raise HarnessFailure("missing_history_context")
        if not history and "history_difference" in reason_codes:
            raise HarnessFailure("unsupported_history")
    elif parsed.action == "ask_buyer":
        question = parsed.question_vi or ""
        if (line.get("approved_warranty") or "missing_warranty" not in line["reasons"]
                or reason_codes != {"missing_warranty"}
                or not re.fullmatch(r"[^\W\d_][\w\s,/().–-]{10,217}\?", question, re.UNICODE)
                or any(c.isdigit() for c in question) or "bảo hành" not in question.casefold()
                or any(word in question.casefold() for word in ("đặt mua", "cam kết", "chuyển khoản", "thanh toán"))):
            raise HarnessFailure("unsupported_question")
    elif parsed.action == "review_history":
        if (line["status"] not in {"within_reference", "history_alert"} or not history
                or history["evidence_id"] not in cited & by_tool["get_purchase_history"]
                or reason_codes != {"history_difference"}):
            raise HarnessFailure("unsupported_history")
    elif not reason_codes <= {"incompatible_terms", "insufficient_evidence", "approved_warranty"}:
        raise HarnessFailure("unsupported_abstention")
    else:
        if "incompatible_terms" in reason_codes and not (
            any(code.startswith(("conflicting_", "incompatible_", "unsupported_")) for code in line["reasons"])
            or any(entry["reason"].startswith("different_") for entry in line["exclusions"])
        ):
            raise HarnessFailure("unsupported_abstention")
        if "approved_warranty" in reason_codes and not (
            line.get("approved_warranty") and cited & by_tool["get_line"] & set(line.get("supporting_evidence_ids", []))
        ):
            raise HarnessFailure("unsupported_abstention")
    return {
        "line_id": parsed.line_id, "action": parsed.action, "reason_codes": parsed.reason_codes,
        "evidence_ids": citations, "question_vi": QUESTION if parsed.action == "ask_buyer" else None,
    }


def check_current(cx, run):
    case = case_for(cx, run["workspace"], run["case_id"])
    rev = revision_for(cx, run["workspace"], run["revision_id"])
    if case["head"] != rev["id"]:
        raise stale()
    return rev


def persist_receipt(session, payload):
    directory = ROOT / "artifacts" / "live"
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = directory / f"{UUID(session)}.json"
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temp.chmod(0o600)
    temp.replace(path)
    return path


class Investigator:
    def __init__(self, store, gateway, harness_factory, model):
        self.store, self.gateway, self.harness_factory, self.model = store, gateway, harness_factory, model

    async def __call__(self, run):
        config = run["data"]
        with self.store.read() as cx:
            try:
                revision = check_current(cx, run)
            except DomainError as exc:
                raise HarnessFailure("superseded_revision") from exc
            finding = finding_for(cx, run["workspace"], config["finding_id"])
            if not revision["policy"].get("verified_fixture"):
                raise HarnessFailure("synthetic_fixture_required")
            if finding["revision_id"] != revision["id"]:
                raise HarnessFailure("superseded_revision")
            line = finding["payload"]
        tools = config.get("tools", TOOLS)
        token = self.gateway.issue(run, line["line_id"], tools)
        try:
            harness = self.harness_factory()
            receipt = await harness.run(
                session=run["session_id"], line_id=line["line_id"], model=self.model,
                system=config["instructions"], task=prompt_for(line["line_id"], config["question"]),
                tools=tools, lookup_token=token,
            )
        finally:
            self.gateway.revoke(run["id"])
        if receipt.source != "approved_provider" or receipt.session != run["session_id"]:
            raise HarnessFailure("unverified_session")
        with self.store.read() as cx:
            accepted = [c for c in rows(cx, s.tool_calls, workspace=run["workspace"], run_id=run["id"]) if c["code"] == "ok"]
        if not receipt.calls or any(
            call["line_id"] != line["line_id"] or call["revision_id"] != run["revision_id"] or
            not any(a["tool"] == call["tool"] and a["line_id"] == call["line_id"]
                    and a["evidence_ids"] == call["evidence_ids"] for a in accepted)
            for call in receipt.calls
        ):
            raise HarnessFailure("gateway_receipt_missing")
        result = validate_finding(receipt.final, line, receipt.calls)
        proof = dict(run_id=run["id"], revision_id=run["revision_id"], session=receipt.session,
                     sdk_events=receipt.events, requests=receipt.requests, tool_calls=receipt.calls,
                     validation="passed", final_citations=result["evidence_ids"], result=result,
                     source=receipt.source, at=now(), cost_usd=receipt.cost_usd, elapsed_ms=receipt.elapsed_ms)

        def save(cx):
            try:
                check_current(cx, run)
            except DomainError as exc:
                raise HarnessFailure("superseded_revision") from exc
            save_receipt = persist_receipt(receipt.session, proof)
            public_data = dict(finding_id=config["finding_id"], result=result, verified=True,
                               receipt=save_receipt.name, request_count=len(receipt.requests))
            cx.execute(s.runs.update().where(s.runs.c.id == run["id"]).values(data=public_data, cost_usd=receipt.cost_usd))
        return save, {"validation": "passed", "evidence_ids": result["evidence_ids"]}
