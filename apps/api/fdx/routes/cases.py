import re

from fastapi import APIRouter, Depends, File, Form, Query, Request, UploadFile
from fastapi.responses import FileResponse, Response

from fdx.adapters.spreadsheets.reader import MAX_BYTES
from fdx.adapters.sqlite import schema as s
from fdx.adapters.sqlite.store import row, rows, uid
from fdx.application import audit, revisions, sourcing
from fdx.application.cases import case_for, import_quote, preview, revision_for
from fdx.application.export import export_xlsx
from fdx.application.jobs import enqueue
from fdx.domain.insights import benchmarks, clusters
from fdx.domain.models import not_found
from fdx.settings import ROOT

from .auth import actor_for
from .models import AuditInput, CaseView, Evidence, Findings, IdResponse, Preview, SimulateInput, Simulation

router = APIRouter(prefix="/api")
SAMPLES = ROOT / "fixtures" / "generated"


def upload_data(file: UploadFile):
    return file.filename or "quote.xlsx", file.file.read(MAX_BYTES + 1)


@router.get("/cases", response_model=list[CaseView])
def list_cases(request: Request, actor=Depends(actor_for)):
    with request.app.state.services.store.read() as cx:
        return [dict(record) for record in reversed(rows(cx, s.cases, workspace=actor.workspace)) if record["head"] and not record["title"].startswith("heldout-") and record["dedupe"] != "fpt-identity-hub"]


@router.get("/cases/{case_id}", response_model=CaseView)
def get_case(case_id: str, request: Request, actor=Depends(actor_for)):
    with request.app.state.services.store.read() as cx:
        case = case_for(cx, actor.workspace, case_id)
        versions = rows(cx, s.revisions, workspace=actor.workspace, case_id=case_id)
        return dict(case, revisions=[dict(x) for x in sorted(versions, key=lambda a: a["number"], reverse=True)])


@router.get("/samples")
def sample_list(actor=Depends(actor_for)):
    return [p.name for p in sorted(SAMPLES.glob("*.xlsx"))]


@router.get("/samples/{name}")
def sample(name: str, actor=Depends(actor_for)):
    if not re.fullmatch(r"\d\d_[a-z0-9_]+\.(xlsx|csv)", name):
        raise not_found()
    path = SAMPLES / name
    if not path.is_file():
        raise not_found()
    return FileResponse(path, filename=name)


@router.post("/cases", response_model=Preview, status_code=201)
def create_case(request: Request, file: UploadFile = File(), actor=Depends(actor_for)):
    services = request.app.state.services
    return import_quote(services.store, services.rules, actor, *upload_data(file))


@router.post("/cases/{case_id}/revisions", response_model=Preview, status_code=201)
def create_revision(
    case_id: str, request: Request, file: UploadFile = File(),
    parent_id: str = Form(), expected_head: str = Form(), actor=Depends(actor_for),
):
    services = request.app.state.services
    return import_quote(services.store, services.rules, actor, *upload_data(file), case_id, parent_id, expected_head)


@router.get("/revisions/{revision_id}", response_model=Preview)
def get_revision(revision_id: str, request: Request, actor=Depends(actor_for)):
    with request.app.state.services.store.read() as cx:
        return preview(cx, revision_for(cx, actor.workspace, revision_id))


@router.post("/revisions/{revision_id}/audit", response_model=IdResponse, status_code=202)
def enqueue_audit(revision_id: str, request: Request, actor=Depends(actor_for), body: AuditInput = AuditInput()):
    actor.require("buyer")
    with request.app.state.services.store.write() as cx:
        revision = revision_for(cx, actor.workspace, revision_id)
        identifier = enqueue(cx, revision, actor, "rules", uid() if body.rerun else "standard-audit", {},
                             "Dat price_history + FDX demo-v1")
    return IdResponse(run_id=identifier)


@router.get("/revisions/{revision_id}/findings", response_model=Findings)
def read_findings(
    revision_id: str, request: Request, actor=Depends(actor_for), q: str = Query("", max_length=100),
    status: str | None = Query(None, max_length=40),
):
    with request.app.state.services.store.read() as cx:
        return audit.findings_view(cx, revision_for(cx, actor.workspace, revision_id), search=q, status=status)


@router.get("/evidence/{evidence_id}", response_model=Evidence)
def evidence(evidence_id: str, request: Request, actor=Depends(actor_for)):
    with request.app.state.services.store.read() as cx:
        record = row(cx, s.evidence, id=evidence_id, workspace=actor.workspace)
        if not record:
            raise not_found()
        return record


@router.post("/revisions/{revision_id}/simulate", response_model=Simulation)
def simulation(revision_id: str, body: SimulateInput, request: Request, actor=Depends(actor_for)):
    actor.require("buyer")
    services = request.app.state.services
    with services.store.read() as cx:
        revision = revision_for(cx, actor.workspace, revision_id)
        return revisions.simulate(cx, services.rules, revision, body.line_id, body.quantity)


@router.get("/revisions/{revision_id}/diff")
def revision_diff(revision_id: str, request: Request, actor=Depends(actor_for)):
    with request.app.state.services.store.read() as cx:
        return revisions.diff(cx, revision_for(cx, actor.workspace, revision_id))


@router.post("/cases/{case_id}/bids", status_code=201)
def bids(case_id: str, request: Request, file: UploadFile = File(), actor=Depends(actor_for)):
    services = request.app.state.services
    return sourcing.import_bids(services.store, services.rules, actor, case_id, *upload_data(file))


@router.get("/cases/{case_id}/comparison")
def compare(case_id: str, request: Request, actor=Depends(actor_for)):
    services = request.app.state.services
    with services.store.read() as cx:
        return sourcing.comparison(cx, services.rules, actor.workspace, case_id)


@router.get("/benchmarks")
def group_prices(request: Request, actor=Depends(actor_for)):
    services = request.app.state.services
    with services.store.read() as cx:
        return benchmarks(cx, services.rules, actor)


@router.get("/request-clusters")
def scan_requests(request: Request, actor=Depends(actor_for)):
    with request.app.state.services.store.read() as cx:
        return clusters(cx, actor)


@router.get("/revisions/{revision_id}/export")
def export(revision_id: str, request: Request, actor=Depends(actor_for)):
    with request.app.state.services.store.read() as cx:
        revision = revision_for(cx, actor.workspace, revision_id)
        data = export_xlsx(cx, revision)
    return Response(data, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f'attachment; filename="FDX-audit-v{revision["number"]}.xlsx"'})
