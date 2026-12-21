import asyncio
import json
from time import monotonic

from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse

from fdx.adapters.sqlite import schema as s
from fdx.adapters.sqlite.store import rows, uid
from fdx.application.audit import finding_for, findings_view
from fdx.application.cases import case_for, revision_for
from fdx.application.investigate import skill_content
from fdx.application.fpt import observation_for
from fdx.application.jobs import TERMINAL, cancel, enqueue, run_for
from fdx.application.revisions import decision, review_evidence
from fdx.domain.models import DomainError, fingerprint, not_found, stale

from .auth import actor_for
from .models import DecisionInput, IdResponse, InvestigationInput, RunView

router = APIRouter(prefix="/api")


def list_events(cx, workspace, run_id):
    events = rows(cx, s.events, workspace=workspace, run_id=run_id)
    return [dict(event) for event in sorted(events, key=lambda e: e["seq"])]


def observable(record):
    data = record["data"]
    return dict(record, result=data.get("result"), verified=data.get("verified", False), finding_id=data.get("finding_id"),
                provider=data.get("provider"))


def scoped_run(cx, actor, run_id):
    record = run_for(cx, actor.workspace, run_id)
    data = record["data"]
    if record["mode"] == "assessment_dsh" and data["workflow"] == "identity":
        if actor.role != "analyst":
            raise not_found()
        observation_for(cx, actor, data["record_id"])
    elif record["mode"] == "identity_dsh":
        if actor.role != "analyst":
            raise not_found()
        observation_for(cx, actor, record["data"].get("observation_id"))
    return record


@router.get("/runs", response_model=list[RunView])
def recent_runs(request: Request, actor=Depends(actor_for)):
    with request.app.state.services.store.read() as cx:
        records = []
        for item in rows(cx, s.runs, workspace=actor.workspace):
            if item["mode"] not in {"rules", "dsh", "identity_dsh"}:
                continue
            try:
                records.append(scoped_run(cx, actor, item["id"]) if item["mode"] == "identity_dsh" else item)
            except DomainError:
                continue
        return [observable(record) for record in reversed(records[-30:])]


@router.get("/runs/{run_id}", response_model=RunView)
def read_run(run_id: str, request: Request, actor=Depends(actor_for)):
    with request.app.state.services.store.read() as cx:
        return dict(observable(scoped_run(cx, actor, run_id)),
                    events=list_events(cx, actor.workspace, run_id))


@router.get("/runs/{run_id}/events")
async def stream_events(run_id: str, request: Request, actor=Depends(actor_for)):
    store = request.app.state.services.store
    with store.read() as cx:
        scoped_run(cx, actor, run_id)
    try:
        after = int(request.headers.get("last-event-id") or request.query_params.get("after", "0"))
        if after < 0:
            raise ValueError
    except ValueError:
        raise DomainError("Mã thứ tự sự kiện không hợp lệ.") from None

    async def stream():
        cursor = after
        start = monotonic()
        last_ping = start
        while monotonic() - start < 25 and not await request.is_disconnected():
            with store.read() as cx:
                state = scoped_run(cx, actor, run_id)
                events = list_events(cx, actor.workspace, run_id)
            for e in events:
                if e["seq"] > cursor:
                    cursor = e["seq"]
                    yield f"id: {cursor}\nevent: run\ndata: {json.dumps(e, ensure_ascii=False)}\n\n"
            if state["status"] in TERMINAL:
                return
            if monotonic() - last_ping >= 8:
                last_ping = monotonic()
                yield ": keepalive\n\n"
            await asyncio.sleep(0.25)

    return StreamingResponse(stream(), media_type="text/event-stream", headers={"X-Accel-Buffering": "no"})


@router.post("/runs/{run_id}/cancel", response_model=IdResponse)
def cancel_run(run_id: str, request: Request, actor=Depends(actor_for)):
    return cancel(request.app.state.services.store, actor, run_id)


@router.post("/findings/{finding_id}/decision", status_code=201)
def buyer_decision(finding_id: str, body: DecisionInput, request: Request, actor=Depends(actor_for)):
    return decision(request.app.state.services.store, actor, finding_id, **body.model_dump())


@router.get("/findings/{finding_id}/review-evidence")
def finding_evidence(finding_id: str, request: Request, actor=Depends(actor_for)):
    with request.app.state.services.store.read() as cx:
        return review_evidence(finding_for(cx, actor.workspace, finding_id))


@router.post("/findings/{finding_id}/investigate", response_model=IdResponse, status_code=202)
def investigate(finding_id: str, body: InvestigationInput, request: Request, actor=Depends(actor_for)):
    actor.require("buyer")
    services = request.app.state.services
    with services.store.write() as cx:
        finding = finding_for(cx, actor.workspace, finding_id)
        rev = revision_for(cx, actor.workspace, finding["revision_id"])
        case = case_for(cx, actor.workspace, finding["case_id"])
        if case["head"] != rev["id"] or findings_view(cx, rev)["run_id"] != finding["run_id"]:
            raise stale()
        if finding["status"] == "within_reference":
            raise DomainError("Dòng này đã nằm trong tham chiếu. Có thể xem căn cứ trực tiếp.")
        if services.settings.live_blockers():
            raise DomainError("DSH chưa sẵn sàng. Xem căn cứ và kết quả đối chiếu trên hồ sơ.",
                              503, code="dsh_unavailable")
        if not rev["policy"].get("verified_fixture"):
            raise DomainError("DSH chỉ dùng báo giá mô phỏng đã xác minh. Hãy chọn một tệp mẫu của FDX.",
                              403, code="synthetic_fixture_required")
        kind = "clarify" if body.question == "clarify" else "investigate"
        key, text = skill_content(cx, actor.workspace)
        if kind == "clarify":
            _, clarification = skill_content(cx, actor.workspace, kind)
            text = text + "\n\n" + clarification
            key = fingerprint([key, clarification])
        request_data = dict(finding_id=finding_id, question=body.question, instructions=text,
                            request_limit=services.settings.request_limit, cost_cap=str(services.settings.spend_limit),
                            timeout_seconds=60, lookup_limit=8)
        return IdResponse(run_id=enqueue(cx, rev, actor, "dsh",
                                         uid() if body.rerun else fingerprint([finding_id, key, body.question]),
                                         request_data, "DeepSeek Harness + Dat ToolExecutor", skill_hash=key))
