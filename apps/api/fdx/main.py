from contextlib import asynccontextmanager
import json

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import OperationalError

from fdx.adapters.sqlite import schema as s
from fdx.adapters.sqlite.store import rows, uid
from fdx.bootstrap import compose
from fdx.application.fpt import DB_HEAD
from fdx.domain.models import DomainError
from fdx.routes import auth, cases, fpt, improvement, runs
from fdx.routes.models import Capabilities, ModelOption
from fdx.settings import IDENTITY_PROVIDER_LABELS, ROOT, Settings


def gateway_app():
    from fdx.routes.internal import internal_app
    return internal_app(compose().gateway)


def create_app(settings: Settings | None = None, *, verify=True):
    @asynccontextmanager
    async def lifespan(app):
        app.state.services = compose(settings, verify=verify)
        yield
        app.state.services.store.engine.dispose()

    app = FastAPI(title="FDX Digital Worker", version="1.0.0", lifespan=lifespan)
    app.include_router(auth.router)
    app.include_router(cases.router)
    app.include_router(runs.router)
    app.include_router(improvement.router)
    app.include_router(fpt.router)

    def error(request, message, status, code, details=None):
        payload = dict(message=message, code=code, request_id=request.state.request_id)
        if details:
            payload["fields"] = details
        return JSONResponse(payload, status_code=status, headers={"Cache-Control": "no-store"})

    @app.exception_handler(DomainError)
    async def domain_error(request, exc):
        return error(request, exc.message, exc.status, exc.code)

    @app.exception_handler(RequestValidationError)
    async def invalid_input(request, exc):
        fields = [".".join(str(x) for x in e["loc"]) for e in exc.errors()][:8]
        return error(request, "Kiểm tra các trường thông tin và thử lại.", 422, "validation", fields)

    @app.exception_handler(OperationalError)
    async def database_error(request, _):
        return error(request, "Kho dữ liệu đang bận hoặc chưa khởi tạo. Hãy thử lại.", 503, "db_unavailable")

    @app.middleware("http")
    async def boundary(request: Request, call_next):
        request.state.request_id = uid()
        try:
            if request.method not in {"GET", "HEAD", "OPTIONS"}:
                auth.authorize_mutation(request)
                length = request.headers.get("content-length")
                if length and (not length.isdigit() or int(length) > 5 * 1024 * 1024 + 70_000):
                    raise DomainError("Tệp tối đa 5 MB.", 422, code="invalid_file")
            response = await call_next(request)
        except DomainError as exc:
            response = await domain_error(request, exc)
        response.headers["X-Request-ID"] = request.state.request_id
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response

    def capability_status(request: Request):
        service = request.app.state.services
        try:
            with service.store.read() as cx:
                ready = cx.exec_driver_sql("SELECT version_num FROM alembic_version").scalar() == DB_HEAD
                session = auth.current_session(request, optional=True)
                recent = [run for run in rows(cx, s.runs, workspace=session.actor.workspace)
                          if run["mode"] in {"dsh", "identity_dsh"}] if session else []
        except OperationalError:
            ready, recent = False, []
        at = next((item["created_at"] for item in reversed(recent)
                   if item["status"] == "completed" and item["data"].get("verified")
                   and item["data"].get("provider", "deepseek") == "deepseek"), None)
        blockers = service.settings.live_blockers()
        identity_providers = []
        for provider, label in IDENTITY_PROVIDER_LABELS.items():
            selected = service.settings.for_identity(provider)
            identity_providers.append(ModelOption(id=provider, label=label, model=selected.model or None,
                                                   available=not selected.live_blockers()))
        proof = ROOT / "contracts" / "build-verification.json"
        verification = json.loads(proof.read_text(encoding="utf-8")) if proof.is_file() else {}
        return Capabilities(db_ready=ready, synthetic=service.settings.synthetic, dat_commit=service.commit,
                            pricing_adapter="Dat price_history · Dat build_table", tool_executor="Dat ToolExecutor",
                            dsh_state="verified" if at else "unavailable" if blockers else "configured",
                            model=service.settings.model or None, last_verified_at=at, blockers=blockers,
                            build_verification=verification, identity_providers=identity_providers)

    @app.get("/health", response_model=Capabilities)
    @app.get("/api/capabilities", response_model=Capabilities)
    def capabilities(request: Request):
        result = capability_status(request)
        if not result.db_ready:
            return JSONResponse(result.model_dump(), status_code=503)
        return result

    return app


app = create_app()
