from typing import Literal

from fastapi import APIRouter, Depends, File, Query, Request, UploadFile
from fastapi.responses import FileResponse
from pydantic import Field

from fdx.application import fpt
from fdx.application.fpt_identity import queue_identity
from fdx.domain.market import QuantityBand
from fdx.routes.auth import actor_for
from fdx.routes.cases import upload_data
from fdx.routes.models import IdResponse, Input

router = APIRouter(prefix="/api/fpt")


class ConfirmInput(Input):
    product_id: str = Field(min_length=2, max_length=40)
    part_number: str = Field(min_length=3, max_length=40)
    reason: str = Field(min_length=8, max_length=400)
    version: int = Field(ge=0)


class IdentityInput(Input):
    rerun: bool = False


@router.get("/identities")
def identities(
    request: Request, actor=Depends(actor_for), q: str = Query("", max_length=120),
    status: Literal["", "verified", "confirmed", "review", "conflict", "unknown"] = "",
    kind: Literal["", "internal", "market"] = "",
):
    services = request.app.state.services
    with services.store.read() as cx:
        return fpt.identity_view(cx, actor, services.rules, query=q, status=status, kind=kind)


@router.get("/benchmarks")
def benchmark(
    request: Request, actor=Depends(actor_for),
    product: str = Query("M185-GREY", max_length=50), period: str = Query("2026-Q4", pattern=r"^20[0-9]{2}-Q[1-4]$"),
    quantity_band: QuantityBand | None = None,
):
    services = request.app.state.services
    with services.store.read() as cx:
        return fpt.benchmark(cx, actor, services.rules, product, period, quantity_band)


@router.get("/sources/{identifier}")
def evidence(identifier: str, request: Request, actor=Depends(actor_for)):
    with request.app.state.services.store.read() as cx:
        return fpt.source_for(cx, actor, identifier)


@router.post("/observations/{identifier}/confirm", status_code=201)
def confirm(identifier: str, body: ConfirmInput, request: Request, actor=Depends(actor_for)):
    services = request.app.state.services
    return fpt.confirm_identity(services.store, actor, services.rules, identifier, **body.model_dump())


@router.post("/observations/{identifier}/investigate", response_model=IdResponse, status_code=202)
def investigate(identifier: str, body: IdentityInput, request: Request, actor=Depends(actor_for)):
    services = request.app.state.services
    return IdResponse(run_id=queue_identity(services.store, actor, services.settings, services.rules, identifier, body.rerun))


@router.get("/samples/{kind}/{extension}")
def sample(kind: Literal["internal", "market"], extension: Literal["xlsx", "csv"], actor=Depends(actor_for)):
    actor.require("analyst")
    path = fpt.SOURCE_DIR / f"fpt_{kind}.{extension}"
    return FileResponse(path, filename=path.name)


@router.post("/imports/{kind}", status_code=201)
def import_prices(kind: Literal["internal", "market"], request: Request, file: UploadFile = File(), actor=Depends(actor_for)):
    services = request.app.state.services
    return fpt.import_prices(services.store, services.rules, actor, kind, *upload_data(file))
