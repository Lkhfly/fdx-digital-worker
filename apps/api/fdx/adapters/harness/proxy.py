from decimal import Decimal
import json
import re

import httpx

from fdx.ports.harness import HarnessFailure
from fdx.ports.tools import ToolInput

MAX_MODEL_BYTES = 24_000
MAX_SSE_BYTES = 240_000
CALL_ID = re.compile(r"^[a-zA-Z0-9_-]{1,100}$")


def canonical(payload) -> bytes:
    return json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode()


class ApprovedProvider:
    source = "approved_provider"

    def __init__(self, settings):
        self.settings = settings
        self.reserved = Decimal(0)
        self.cost = Decimal(0)
        self.has_usage = False

    async def __call__(self, body, session):
        settings = self.settings
        base = settings.provider_url.rstrip("/")
        url = base + ("/messages" if base.endswith("/v1") else "/v1/messages")
        pessimistic_input = len(canonical(body)) + 4096
        worst_case = (pessimistic_input * settings.input_price +
                      body["max_tokens"] * settings.output_price) / Decimal(1_000_000)
        if self.reserved + worst_case > settings.spend_limit:
            raise HarnessFailure("spend_limit")
        self.reserved += worst_case
        headers = {
            "x-api-key": settings.provider_key, "anthropic-version": "2023-06-01",
            "accept": "text/event-stream",
        }
        if settings.provider == "deepseek":
            headers["x-deepseek-harness-session-id"] = session
        try:
            async with httpx.AsyncClient(timeout=45, follow_redirects=False, trust_env=False) as client:
                async with client.stream("POST", url, headers=headers, json=body) as response:
                    if response.status_code != 200 or "text/event-stream" not in response.headers.get("content-type", ""):
                        raise HarnessFailure(f"provider_http_{response.status_code}")
                    buf = bytearray()
                    async for chunk in response.aiter_bytes():
                        buf.extend(chunk)
                        if len(buf) > MAX_SSE_BYTES:
                            raise HarnessFailure("provider_response_limit")
            charge = usage_cost(bytes(buf), settings)
            if charge is not None:
                self.cost += charge
                self.has_usage = True
            return bytes(buf)
        except httpx.HTTPError as exc:
            raise HarnessFailure("provider_network") from exc


def sse_events(raw):
    for line in raw.splitlines():
        if line.startswith(b"data:"):
            try:
                payload = json.loads(line[5:])
                if isinstance(payload, dict):
                    yield payload
            except ValueError:
                continue


def usage_cost(raw, settings):
    input_tokens = output_tokens = 0
    found = False
    for event in sse_events(raw):
        usage = event.get("usage") or event.get("message", {}).get("usage")
        if isinstance(usage, dict):
            values = [usage.get(k, 0) for k in (
                "input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens", "output_tokens",
            )]
            if all(type(v) is int and v >= 0 for v in values):
                input_tokens = max(input_tokens, sum(values[:3]))
                output_tokens = max(output_tokens, values[3])
                found = True
    if found:
        return (input_tokens * settings.input_price + output_tokens * settings.output_price) / Decimal(1_000_000)
    return None


class Trace:
    """Accept proof only when the model selected a tool and received its exact callback result."""

    def __init__(self, allowed, model, line_id, request_limit):
        self.allowed = set(allowed)
        self.model = model
        self.line_id = line_id
        self.limit = request_limit
        self.requests = []
        self.calls = []
        self.expected = {}
        self.returned = {}

    def request(self, body):
        if len(self.requests) >= self.limit:
            raise HarnessFailure("request_budget")
        if not isinstance(body, dict) or len(canonical(body)) > MAX_MODEL_BYTES:
            raise HarnessFailure("model_request_limit")
        allowed_fields = {
            "model", "messages", "system", "tools", "tool_choice", "max_tokens", "stream",
            "thinking", "temperature", "top_p", "top_k", "stop_sequences", "metadata",
            "output_config",
        }
        if set(body) - allowed_fields:
            raise HarnessFailure("extra_model_fields")
        count = body.get("max_tokens")
        if body.get("model") != self.model or type(count) is not int or not 0 < count <= 768:
            raise HarnessFailure("invalid_model_budget")
        tools = body.get("tools", [])
        if not isinstance(tools, list) or any(not isinstance(t, dict) for t in tools):
            raise HarnessFailure("tool_exposure")
        names = [t.get("name") for t in tools]
        if (any(not isinstance(n, str) for n in names) or set(names) != self.allowed or
                len(set(names)) != len(names)):
            raise HarnessFailure("tool_exposure")
        for tool in tools:
            shape = tool.get("input_schema", {})
            if (not isinstance(shape, dict) or not isinstance(shape.get("properties"), dict)
                    or set(shape["properties"]) != {"line_id"} or shape.get("required") != ["line_id"]):
                raise HarnessFailure("tool_schema")
        returned = []
        for message in body.get("messages", []):
            for block in message.get("content", []) if isinstance(message.get("content"), list) else []:
                if block.get("type") != "tool_result" or block.get("is_error"):
                    continue
                call_id = block.get("tool_use_id")
                if call_id not in self.returned:
                    continue
                content = block.get("content", [])
                try:
                    text = "".join(part.get("text", "") for part in content) if isinstance(content, list) else content
                    payload = json.loads(text)
                except (ValueError, TypeError):
                    continue
                if payload == self.returned[call_id]:
                    returned.append(call_id)
        self.requests.append({"tools": sorted(names), "result_call_ids": sorted(set(returned))})
        body["stream"] = True

    def selected(self, raw, *, allow_negative=False):
        blocks = {}
        for event in sse_events(raw):
            block = event.get("content_block", {})
            delta = event.get("delta", {})
            index = event.get("index")
            if event.get("type") == "content_block_start" and block.get("type") == "tool_use":
                blocks[index] = (block, [])
            if event.get("type") == "content_block_delta" and index in blocks and delta.get("type") == "input_json_delta":
                blocks[index][1].append(delta.get("partial_json", ""))
        for block, parts in blocks.values():
            key, name = block.get("id"), block.get("name")
            try:
                args = ToolInput.model_validate(json.loads("".join(parts)) if parts else block["input"])
                valid = (isinstance(key, str) and CALL_ID.fullmatch(key) and key not in self.expected
                         and name in self.allowed and args.line_id == self.line_id)
            except (ValueError, KeyError, TypeError):
                valid = False
            if not valid:
                if allow_negative:
                    continue
                raise HarnessFailure("undeclared_model_action")
            self.expected[key] = (name, args.line_id)

    def callback(self, name, data):
        match = next((key for key, target in self.expected.items()
                      if target == (name, data.line_id) and key not in self.returned), None)
        if match is None:
            raise HarnessFailure("uncorrelated_lookup")
        self.returned[match] = data.model_dump(mode="json")
        self.calls.append({"tool": name, "line_id": data.line_id, "call_id": match,
                           "revision_id": data.revision_id, "evidence_ids": data.evidence_ids})

    def proven_calls(self):
        returned_ids = {key for request in self.requests for key in request["result_call_ids"]}
        return [call for call in self.calls if call["call_id"] in returned_ids]
