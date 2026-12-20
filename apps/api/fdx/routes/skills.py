from typing import Literal

from fastapi import APIRouter, Depends, Request
from pydantic import Field

from fdx.application import learning
from fdx.routes.auth import actor_for
from fdx.routes.models import Input

router = APIRouter(prefix="/api/skills")


class ProposalInput(Input):
    mode: Literal["manual", "live"] = "manual"


class ReplayInput(Input):
    mode: Literal["offline", "live"] = "offline"
    repetitions: Literal[1, 3] = 1


class SkillDecision(Input):
    action: Literal["approve", "reject", "rollback"]
    reason: str = Field(min_length=3, max_length=350)


@router.get("")
def dashboard(request: Request, actor=Depends(actor_for)):
    with request.app.state.services.store.read() as cx:
        return learning.read_skills(cx, actor)


@router.post("/proposals", status_code=201)
def new_proposal(body: ProposalInput, request: Request, actor=Depends(actor_for)):
    services = request.app.state.services
    return learning.propose(services.store, actor, services.settings, body.mode)


@router.post("/{skill_id}/replay", status_code=202)
def replay(skill_id: str, body: ReplayInput, request: Request, actor=Depends(actor_for)):
    services = request.app.state.services
    return learning.start_replay(services.store, actor, services.settings, skill_id, body.mode, body.repetitions)


@router.post("/{skill_id}/decision", status_code=201)
def release(skill_id: str, body: SkillDecision, request: Request, actor=Depends(actor_for)):
    return learning.release(request.app.state.services.store, actor, skill_id, body.action, body.reason)
