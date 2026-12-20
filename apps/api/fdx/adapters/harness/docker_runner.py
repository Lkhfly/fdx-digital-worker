import asyncio
import base64
import contextlib
import json
import secrets
from time import monotonic
from uuid import UUID

import httpx

from fdx.ports.harness import HarnessFailure, HarnessUnavailable, Receipt
from fdx.ports.tools import ALL_TOOL_DESCRIPTIONS, ToolInput, ToolResult
from .proxy import Trace, ApprovedProvider, canonical

IMAGE = "fdx-dsh:0.3.0rc2-1"


class DockerHarness:
    def __init__(self, provider, lookup, request_limit=6, *, allow_negative=False, deadline=60):
        self.provider = provider
        self.lookup = lookup
        self.request_limit = request_limit
        self.allow_negative = allow_negative
        self.deadline = deadline

    async def run(self, *, session, model, system, task, tools, line_id, lookup_token):
        container = "fdx-dsh-" + str(UUID(session))
        trace = Trace(tools, model, line_id, self.request_limit)
        proxy_token = secrets.token_urlsafe(32)
        started = monotonic()
        lookups = 0
        try:
            proc = await asyncio.create_subprocess_exec(
                "docker", "run", "--rm", "-i", "--pull=never", "--name", container, "--network=none",
                "--read-only", "--cap-drop=ALL", "--security-opt=no-new-privileges", "--pids-limit=96",
                "--memory=1g", "--cpus=2", "--tmpfs=/tmp:rw,exec,nosuid,nodev,mode=1777,size=320m",
                IMAGE, stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.DEVNULL, limit=1024 * 1024,
            )
        except (OSError, PermissionError) as exc:
            raise HarnessUnavailable("runner_unavailable") from exc

        async def send(payload):
            proc.stdin.write(canonical(payload) + b"\n")
            await proc.stdin.drain()

        try:
            async with asyncio.timeout(self.deadline):
                await send(dict(session=session, model=model, system=system, task=task, tools=tools,
                                lookup_token=lookup_token, proxy_token=proxy_token))
                while message := await proc.stdout.readline():
                    packet = json.loads(message)
                    kind = packet.get("kind")
                    if kind == "finish":
                        if (packet.get("session") != session or not packet.get("event_count") or
                                packet.get("finish_reason") != "completed"):
                            raise HarnessFailure("session_receipt_missing")
                        if tools and not trace.proven_calls():
                            raise HarnessFailure("round_trip_missing")
                        elapsed = int((monotonic() - started) * 1000)
                        cost = getattr(self.provider, "cost", None) if getattr(self.provider, "has_usage", False) else None
                        return Receipt(session, packet["final"], packet["event_count"], trace.requests,
                                       trace.proven_calls(), self.provider.source, elapsed,
                                       str(cost) if cost is not None else None)
                    if kind == "error":
                        raise HarnessFailure("sdk_" + packet.get("code", "error"))
                    if kind == "model":
                        if not secrets.compare_digest(packet.get("credential", ""), proxy_token) or packet.get("session") != session:
                            raise HarnessFailure("proxy_scope")
                        body = packet["body"]
                        trace.request(body)
                        raw = await self.provider(body, session)
                        trace.selected(raw, allow_negative=self.allow_negative)
                        await send({"status": 200, "body_b64": base64.b64encode(raw).decode()})
                    elif kind in ALL_TOOL_DESCRIPTIONS:
                        lookups += 1
                        if lookups > 8:
                            raise HarnessFailure("lookup_budget")
                        if kind not in tools or not secrets.compare_digest(packet.get("credential", ""), lookup_token):
                            raise HarnessFailure("callback_scope")
                        args = ToolInput.model_validate(packet["body"])
                        data = await self.lookup(kind, args, lookup_token)
                        if data is not None:
                            trace.callback(kind, data)
                        raw = canonical(data.model_dump(mode="json") if data else {"error": "lookup_denied"})
                        await send({"status": 200 if data else 403, "body_b64": base64.b64encode(raw).decode()})
                    else:
                        raise HarnessFailure("runner_protocol")
                raise HarnessUnavailable("runner_unavailable")
        except TimeoutError as exc:
            raise HarnessFailure("model_timeout") from exc
        finally:
            if proc.returncode is None:
                with contextlib.suppress(ProcessLookupError):
                    proc.terminate()
                with contextlib.suppress(TimeoutError):
                    await asyncio.wait_for(proc.wait(), 2)
            with contextlib.suppress(OSError, TimeoutError):
                removal = await asyncio.create_subprocess_exec(
                    "docker", "rm", "-f", container, stdout=asyncio.subprocess.DEVNULL,
                    stderr=asyncio.subprocess.DEVNULL,
                )
                await asyncio.wait_for(removal.wait(), 4)


def approved(settings):
    if settings.live_blockers():
        raise HarnessUnavailable("provider_not_configured")

    async def lookup(tool, args, token):
        try:
            async with httpx.AsyncClient(timeout=4, follow_redirects=False, trust_env=False) as client:
                response = await client.post(
                    f"http://127.0.0.1:{settings.internal_port}/internal/v1/tools/{tool}",
                    json=args.model_dump(), headers={"Authorization": f"Bearer {token}"},
                )
                if response.status_code == 200 and len(response.content) <= 65536:
                    return ToolResult.model_validate_json(response.content)
        except (ValueError, httpx.HTTPError):
            return None
        return None

    return DockerHarness(ApprovedProvider(settings), lookup, settings.request_limit)
