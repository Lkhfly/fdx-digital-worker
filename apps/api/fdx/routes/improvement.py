from typing import Any, Literal

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel

from fdx.application.assessment import ModelAssessment, assessment_view, queue_assessment
from fdx.application.improvement import Workflow, get_detail, list_items
from fdx.domain.quality import Assessment
from fdx.routes.auth import actor_for
from fdx.routes.models import IdResponse, Input

router = APIRouter(prefix="/api/improvement")


class Item(BaseModel):
    id: str
    code: str
    name: str
    origin: str
    result: str
    review: Assessment
    has_ai: bool


class Fact(BaseModel):
    label: str
    value: str


class Source(BaseModel):
    id: str
    label: str
    document: str
    kind: str
    facts: list[Fact]
    reason: str | None = None
    conflicts: list[str] = []


class Prior(BaseModel):
    action: str
    model: str | None
    provider: str
    at: str
    value: str | None
    evidence_ids: list[str]


class Feedback(BaseModel):
    at: str
    outcome: str
    code: str | None
    note: str


class QuoteLink(BaseModel):
    case_id: str
    revision_id: str
    line: str
    historical: bool


class AssessmentRun(BaseModel):
    id: str
    status: str
    model: str
    can_cancel: bool
    result: ModelAssessment | None
    error: str | None
    cost_usd: str | None


class AiReview(BaseModel):
    enabled: bool
    blocker: str | None
    model: str | None
    budget_usd: str
    input: dict[str, Any] | None
    run: AssessmentRun | None


class Detail(BaseModel):
    item: Item
    input: list[Fact]
    output: list[Fact]
    reasons: list[str]
    prior: Prior | None
    sources: list[Source]
    feedback: list[Feedback]
    quote: QuoteLink | None
    ai: AiReview


class AssessInput(Input):
    consent: Literal[True]
    retry: bool = False


@router.get("/{workflow}", response_model=list[Item])
def list_reviews(workflow: Workflow, request: Request, actor=Depends(actor_for)):
    services = request.app.state.services
    with services.store.read() as cx:
        return list_items(cx, actor, services.rules, workflow)


@router.get("/{workflow}/{identifier}", response_model=Detail)
def review_detail(workflow: Workflow, identifier: str, request: Request, actor=Depends(actor_for)):
    services = request.app.state.services
    with services.store.read() as cx:
        detail = get_detail(cx, actor, services.rules, workflow, identifier)
        return dict(detail, ai=assessment_view(cx, actor, services.settings, workflow, detail))


@router.post("/{workflow}/{identifier}/assess", response_model=IdResponse, status_code=202)
def assess(workflow: Workflow, identifier: str, body: AssessInput, request: Request, actor=Depends(actor_for)):
    services = request.app.state.services
    return IdResponse(run_id=queue_assessment(services.store, services.rules, actor, services.settings,
                                             workflow, identifier, retry=body.retry))
