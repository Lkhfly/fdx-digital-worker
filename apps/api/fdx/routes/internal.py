from fastapi import FastAPI, Header, HTTPException, Request
from pydantic import ValidationError

from fdx.ports.tools import CapabilityDenied, ToolInput, ToolResult


def internal_app(gateway) -> FastAPI:
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)

    @app.post("/internal/v1/tools/{name}", response_model=ToolResult)
    async def read_tool(name: str, request: Request, authorization: str = Header(default="")):
        if not authorization.startswith("Bearer "):
            raise HTTPException(403, "invalid_capability")
        payload = b""
        async for chunk in request.stream():
            payload += chunk
            if len(payload) > 1024:
                raise HTTPException(422, "invalid_input")
        try:
            tool_input = ToolInput.model_validate_json(payload)
        except ValidationError:
            raise HTTPException(422, "invalid_input") from None
        try:
            return await gateway.call(authorization.removeprefix("Bearer "), name, tool_input.line_id)
        except CapabilityDenied as exc:
            raise HTTPException(403, exc.code) from None

    return app
