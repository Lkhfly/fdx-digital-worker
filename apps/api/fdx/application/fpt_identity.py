"""DeepSeek Harness recommendations grounded in FPT product evidence."""
import json
import re
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from fdx.adapters.sqlite import schema as s
from fdx.adapters.sqlite.store import add, now, row, rows, uid
from fdx.application.fpt import get_actor, group_workspaces, observation_for, snapshot
from fdx.application.investigate import persist_receipt, skill_file, strict_json
from fdx.application.jobs import enqueue
from fdx.domain.models import DomainError, fingerprint
from fdx.ports.harness import HarnessFailure
from fdx.ports.tools import CapabilityDenied, IDENTITY_SCOPE, IDENTITY_TOOLS, LINE_PATTERN, ToolResult
from fdx.settings import IDENTITY_PROVIDER_LABELS, IdentityProvider

HUB = "fpt-identity-hub"
JSON_CODE_BLOCK = re.compile(r"```(?:json)?[ \t]*\r?\n(?P<body>.*?)\r?\n```", re.DOTALL | re.IGNORECASE)


class IdentityProposal(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    line_id: str = Field(pattern=LINE_PATTERN)
    action: Literal["propose", "review", "abstain"]
    candidate_id: str | None
    reason_codes: list[Literal["name_similarity", "manufacturer_part", "specification_match",
                               "material_conflict", "insufficient_evidence"]] = Field(min_length=1, max_length=3)
    evidence_ids: list[UUID] = Field(min_length=1, max_length=7)


def hub(cx, workspace):
    existing = row(cx, s.cases, workspace=workspace, dedupe=HUB)
    if existing:
        return row(cx, s.revisions, id=existing["head"], workspace=workspace)
    digest = fingerprint(HUB)
    add(cx, s.blobs, workspace=workspace, hash=digest, contents=HUB.encode())
    case_id = add(cx, s.cases, workspace=workspace, title="FPT · Định danh sản phẩm", supplier="FDX", dedupe=HUB)
    anchor = add(cx, s.revisions, workspace=workspace, case_id=case_id, hash=digest,
                 filename="fpt-identity", as_of="2026-12-20", supplier="FDX", policy={"verified_fixture": True},
                 reference_snapshot=[], number=1, dedupe=HUB)
    cx.execute(s.cases.update().where(s.cases.c.id == case_id).values(head=anchor))
    return row(cx, s.revisions, id=anchor, workspace=workspace)


def queue_identity(store, actor, settings, rules, identifier, rerun=False, *, provider: IdentityProvider = "deepseek"):
    actor.require("analyst")
    selected = settings.for_identity(provider)
    label = IDENTITY_PROVIDER_LABELS[provider]
    with store.write() as cx:
        record = observation_for(cx, actor, identifier)
        if selected.live_blockers():
            raise DomainError(f"{label} chưa sẵn sàng. Kiểm tra cấu hình hoặc chọn mô hình khác.",
                              503, code="dsh_unavailable")
        if not record["trusted"]:
            raise DomainError("Lượt AI yêu cầu quan sát mô phỏng hoặc nguồn công khai đã xác minh.", 403)
        key, content, _ = skill_file("identity")
        data = store_snapshot(cx, rules, actor, record)
        anchor = hub(cx, actor.workspace)
        return enqueue(cx, anchor, actor, "identity_dsh",
                       uid() if rerun else fingerprint([identifier, key, data["identity_version"], provider, selected.model]),
                       dict(data, instructions=content, provider=provider, model=selected.model),
                       f"{label} · nhận diện sản phẩm", skill_hash=key)


def store_snapshot(cx, rules, actor, record):
    current = snapshot(cx, actor, record, rules)
    identity_version = fingerprint([current["review_version"], current["identity"], record["source_id"]])
    return {"observation_id": record["id"], "line_id": record["record_key"], "identity_version": identity_version}


def authorized_record(cx, run, line_id):
    data = run["data"]
    if data.get("line_id") != line_id:
        return None
    try:
        actor = get_actor(cx, run["actor_id"], run["workspace"])
        actor.require("analyst")
        record = observation_for(cx, actor, data.get("observation_id"))
        if record["trusted"] and record["record_key"] == line_id:
            return actor, record
    except DomainError:
        pass
    return None


def identity_facts(cx, rules, run, tool, line_id):
    target = authorized_record(cx, run, line_id)
    if not target:
        raise CapabilityDenied("lookup_denied")
    actor, record = target
    expected = store_snapshot(cx, rules, actor, record)
    if expected["identity_version"] != run["data"]["identity_version"]:
        raise CapabilityDenied("identity_snapshot_changed")
    permitted = group_workspaces(cx, actor)
    if tool == "get_product_record":
        keys = ("name", "brand", "model", "mpn", "color", "connection", "pack_size")
        ids = [record["source_id"]]
        facts = {"record": {key: record["payload"].get(key) for key in keys}}
    else:
        view = snapshot(cx, actor, record, rules)["identity"]
        candidates = [c for c in view["candidates"] if row(cx, s.fpt_sources, id=c["evidence_id"])["workspace"] in permitted]
        ids = [c["evidence_id"] for c in candidates]
        facts = {"catalogue_candidates": candidates, "deterministic_status": view["status"], "conflicts": list(view["reasons"])}
    return ToolResult(line_id=line_id, revision_id=run["revision_id"], evidence_ids=ids, facts=facts)


def validate_identity(raw, record_facts, candidate_facts, calls):
    try:
        block = JSON_CODE_BLOCK.fullmatch(raw.strip())
        content = block.group("body") if block else raw
        answer = IdentityProposal.model_validate_json(json.dumps(strict_json(content), ensure_ascii=False))
    except (ValidationError, ValueError, TypeError):
        raise HarnessFailure("invalid_identity_json") from None
    cited = {str(key) for key in answer.evidence_ids}
    reasons = set(answer.reason_codes)
    spoken = {c["tool"]: c["evidence_ids"] for c in calls}
    if (answer.line_id != record_facts.line_id or len(cited) != len(answer.evidence_ids)
            or len(reasons) != len(answer.reason_codes)
            or set(spoken) != IDENTITY_TOOLS.keys()
            or not set(record_facts.evidence_ids) <= cited
            or not cited <= set(spoken["get_product_record"] + spoken["get_identity_candidates"])):
        raise HarnessFailure("unsupported_identity_citation")
    by_id = {candidate["product_id"]: candidate for candidate in candidate_facts.facts["catalogue_candidates"]}
    candidate = by_id.get(answer.candidate_id)
    if answer.candidate_id and (not candidate or candidate["evidence_id"] not in cited
                                or candidate["evidence_id"] not in spoken["get_identity_candidates"]):
        raise HarnessFailure("unsupported_identity_candidate")
    if answer.action == "propose":
        if not candidate or candidate["conflicts"] or "material_conflict" in reasons:
            raise HarnessFailure("identity_conflict")
    if ("manufacturer_part" in reasons and (not candidate or "mpn" not in candidate["matching"])
            or "specification_match" in reasons and (not candidate or not
                {"color", "connection", "pack_size"} <= set(candidate["matching"]))
            or "material_conflict" in reasons and not any(c["conflicts"] for c in by_id.values())):
        raise HarnessFailure("unsupported_identity_reason")
    return answer.model_dump(mode="json")


class FptInvestigator:
    def __init__(self, store, rules, gateway, harness_factory, settings):
        self.store, self.rules, self.gateway = store, rules, gateway
        self.harness_factory, self.settings = harness_factory, settings

    async def __call__(self, run):
        config = run["data"]
        line_id = config["line_id"]
        provider = config.get("provider", "deepseek")
        if provider not in IDENTITY_PROVIDER_LABELS:
            raise HarnessFailure("provider_not_configured")
        selected = self.settings.for_identity(provider)
        if config.get("model", selected.model) != selected.model:
            raise HarnessFailure("identity_model_changed")
        with self.store.read() as cx:
            try:
                record_facts = identity_facts(cx, self.rules, run, "get_product_record", line_id)
                candidate_facts = identity_facts(cx, self.rules, run, "get_identity_candidates", line_id)
            except CapabilityDenied as exc:
                raise HarnessFailure("identity_snapshot_changed") from exc
        token = self.gateway.issue(run, line_id, IDENTITY_TOOLS, scopes=(IDENTITY_SCOPE,))
        task = (
            f"Investigate the assigned observation {line_id}. Return exactly JSON with line_id, "
            "action (propose, review, abstain), candidate_id (catalogue key or null), reason_codes "
            "(name_similarity, manufacturer_part, specification_match, material_conflict, insufficient_evidence), "
            "and evidence_ids (opaque source UUIDs returned by the tools)."
        )
        try:
            receipt = await self.harness_factory(selected).run(
                session=run["session_id"], model=selected.model, system=config["instructions"], task=task,
                tools=list(IDENTITY_TOOLS), line_id=line_id, lookup_token=token,
            )
        finally:
            self.gateway.revoke(run["id"])
        if receipt.source != "approved_provider" or receipt.session != run["session_id"]:
            raise HarnessFailure("unverified_session")
        with self.store.read() as cx:
            reviews = rows(cx, s.tool_calls, workspace=run["workspace"], run_id=run["id"], code="ok")
        if any(not any(r["tool"] == c["tool"] and r["evidence_ids"] == c["evidence_ids"] and r["line_id"] == line_id
                       for r in reviews) or c["revision_id"] != run["revision_id"] for c in receipt.calls):
            raise HarnessFailure("gateway_receipt_missing")
        result = validate_identity(receipt.final, record_facts, candidate_facts, receipt.calls)
        proof = dict(run_id=run["id"], kind="fpt_identity", session=receipt.session, requests=receipt.requests,
                     tool_calls=receipt.calls, final_citations=result["evidence_ids"], result=result,
                     validation="passed", source=receipt.source, provider=provider, model=selected.model, at=now())

        def save(cx):
            try:
                identity_facts(cx, self.rules, run, "get_product_record", line_id)
            except CapabilityDenied as exc:
                raise HarnessFailure("identity_snapshot_changed") from exc
            path = persist_receipt(receipt.session, proof)
            cx.execute(s.runs.update().where(s.runs.c.id == run["id"]).values(
                data={"observation_id": config["observation_id"], "result": result, "verified": True,
                      "provider": provider, "model": selected.model,
                      "receipt": path.name}, cost_usd=receipt.cost_usd))
        return save, {"validation": "passed", "evidence_ids": result["evidence_ids"], "provider": provider}
