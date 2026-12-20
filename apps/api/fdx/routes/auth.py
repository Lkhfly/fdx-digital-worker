from dataclasses import dataclass
import secrets

from fastapi import APIRouter, Request, Response

from fdx.adapters.sqlite import schema as s
from fdx.adapters.sqlite.store import add, now, row
from fdx.application.tool_gateway import digest
from fdx.domain.models import Actor, DomainError

from .models import SessionView, SignIn

router = APIRouter(prefix="/api")
COOKIE = "fdx_demo_session"
MAX_AGE = 8 * 60 * 60


@dataclass(frozen=True)
class Session:
    actor: Actor
    csrf: str


def current_session(request: Request, optional=False):
    store = request.app.state.services.store
    token = request.cookies.get(COOKIE, "")
    if 30 <= len(token) <= 96:
        with store.read() as cx:
            session = row(cx, s.sessions, id=digest(token))
            if session and session["expires"] > now():
                actor = row(cx, s.actors, id=session["actor_id"], workspace=session["workspace"])
                if actor:
                    return Session(Actor(**{k: v for k, v in actor.items() if k != "created_at"}), session["csrf"])
    if not optional:
        raise DomainError("Phiên làm việc đã hết hạn. Hãy mở lại phiên mô phỏng.", 401, code="session_required")
    return None


def actor_for(request: Request):
    return current_session(request).actor


def authorize_mutation(request: Request):
    if request.headers.get("origin") not in request.app.state.services.settings.origins:
        raise DomainError("Yêu cầu phải đến từ địa chỉ FDX được cấu hình.", 403, code="origin_denied")
    if request.url.path == "/api/session":
        if request.headers.get("x-fdx-intent") != "open-demo-session":
            raise DomainError("Thiếu xác nhận mở phiên làm việc.", 403, code="csrf_failed")
        session = current_session(request, optional=True)
    else:
        session = current_session(request)
    if session and not secrets.compare_digest(request.headers.get("x-fdx-csrf", ""), session.csrf):
        raise DomainError("Phiên thay đổi. Tải lại trang và thử lại.", 403, code="csrf_failed")


@router.get("/session", response_model=SessionView)
def session_info(request: Request):
    current = current_session(request)
    return SessionView(name=current.actor.name, role=current.actor.role, handle=current.actor.handle,
                       csrf_token=current.csrf)


@router.post("/session", response_model=SessionView)
def create_session(request: Request, response: Response, body: SignIn):
    services = request.app.state.services
    store = services.store
    settings = services.settings
    if not settings.synthetic:
        raise DomainError("Phiên demo yêu cầu dữ liệu mô phỏng.", 503, code="synthetic_only")
    session, csrf = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
    old = request.cookies.get(COOKIE)
    with store.write() as cx:
        actor = row(cx, s.actors, handle=body.identity)
        if not actor:
            raise DomainError("Chưa tạo tài khoản mô phỏng. Chạy make seed.", 503, code="demo_not_seeded")
        cx.execute(s.sessions.delete().where(s.sessions.c.expires <= now()))
        if old:
            cx.execute(s.sessions.delete().where(s.sessions.c.id == digest(old)))
        add(cx, s.sessions, id=digest(session), workspace=actor["workspace"], actor_id=actor["id"],
            csrf=csrf, expires=now(MAX_AGE))
    secure = bool(settings.public_origin and request.headers.get("origin") == settings.public_origin)
    response.set_cookie(COOKIE, session, httponly=True, secure=secure, samesite="strict", max_age=MAX_AGE, path="/")
    return SessionView(name=actor["name"], role=actor["role"], handle=actor["handle"], csrf_token=csrf)
