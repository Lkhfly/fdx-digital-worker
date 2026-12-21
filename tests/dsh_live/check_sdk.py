"""Explicit go/no-go for the installed SDK, with zero external provider requests."""
import json
from pathlib import Path
import subprocess
from uuid import uuid4

import httpx
import pytest
import yaml

from fdx.adapters.harness.docker_runner import IMAGE, DockerHarness
from fdx.ports.harness import HarnessFailure
from fdx.ports.tools import ToolResult
from fdx.routes.internal import internal_app

pytest_plugins = ("tests.integration.test_gateway",)


def test_effective_config():
    raw = subprocess.check_output(["docker", "run", "--rm", "--network=none", "--pull=never", IMAGE,
                                   "cat", "/opt/resolved.yml", "/opt/packed/contents"])
    layers, contents = raw.decode().split("package/", 1)
    profile = {r["id"]: r for r in yaml.load(layers, Loader=yaml.BaseLoader)}
    assert profile["sdk-jsonrpc-server"]["name"] == "@deepseek-ai/dsh-sdk-jsonrpc-server"
    assert profile["llm-deepseek"]["name"] == "@deepseek-ai/dsh-llm-deepseek-api-key"
    assert profile["fdx-procurement-tools"]["name"] == "@fdx/procurement-tools"
    for key in ("tool-fs", "persistent-bash", "persistent-pwsh", "terminal-bash", "terminal-pwsh", "mcp-resources"):
        assert profile[key]["disabled"] == "true"
    assert profile["session-log-deepseek"]["config"]["enabled"] == "false"
    assert "package/dist/index.js" in contents and "package/cordis.patch.yml" in "package/" + contents


def create_sse(model, *, tool=None, args=None, text=None, key="toolu_01"):
    def event(kind, **payload):
        return f"event: {kind}\ndata: {json.dumps(dict(type=kind, **payload))}\n\n"
    start = event("message_start", message={
        "id": "msg_demo", "type": "message", "role": "assistant", "content": [],
        "model": model, "stop_reason": None, "stop_sequence": None,
        "usage": {"input_tokens": 200, "output_tokens": 0},
    })
    if tool:
        block = dict(type="tool_use", id=key, name=tool, input={})
        delta = dict(type="input_json_delta", partial_json=json.dumps(args))
    else:
        block = dict(type="text", text="")
        delta = dict(type="text_delta", text=text)
    return (start + event("content_block_start", index=0, content_block=block)
            + event("content_block_delta", index=0, delta=delta)
            + event("content_block_stop", index=0)
            + event("message_delta", delta={"stop_reason": "tool_use" if tool else "end_turn", "stop_sequence": None},
                    usage={"output_tokens": 21})
            + event("message_stop")).encode()


class ProviderTestDouble:
    source = "simulated_provider"

    def __init__(self, model, line_id, disabled):
        self.model, self.line_id, self.disabled = model, line_id, disabled
        self.index = 0

    async def __call__(self, body, _session):
        self.index += 1
        if self.disabled and self.index == 1:
            return create_sse(self.model, tool="bash", args={"command": "printf controlled_test"},
                              key="toolu_denied")
        if self.index == (2 if self.disabled else 1):
            if self.disabled:
                blocks = [b for m in body["messages"] for b in m["content"]]
                assert any(b.get("type") == "tool_result" and b.get("is_error") for b in blocks)
            return create_sse(self.model, tool="get_line", args={"line_id": self.line_id})
        blocks = [b for m in body["messages"] for b in m["content"]]
        latest = next(b for b in blocks if b.get("type") == "tool_result" and b.get("tool_use_id") == "toolu_01")
        if latest.get("is_error") or "error" in json.loads(latest["content"][0]["text"]):
            fake = {"evidence_ids": [str(uuid4())], "line_id": self.line_id}
            return create_sse(self.model, text=json.dumps(fake))
        return create_sse(self.model, text=latest["content"][0]["text"])


@pytest.mark.parametrize("disabled,callback", [(False, True), (True, True), (False, False)])
async def test_sdk_tool_roundtrip(data, disabled, callback):
    _, run, gateway, evidence_id = data
    token = gateway.issue(run, "L1", ["get_line"])
    model = "deepseek-v4-flash"
    provider = ProviderTestDouble(model, "L1", disabled)

    async def lookup(tool, args, secret):
        if not callback:
            return None
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=internal_app(gateway)),
                                     base_url="http://gateway") as client:
            response = await client.post(f"/internal/v1/tools/{tool}", json=args.model_dump(),
                                         headers={"Authorization": f"Bearer {secret}"})
        return ToolResult.model_validate(response.json())

    harness = DockerHarness(provider, lookup, allow_negative=disabled, deadline=30)
    params = dict(session=str(uuid4()), model=model, system="Use your evidence tools.",
                  task="Use get_line for L1 and return its ID.", tools=["get_line"], line_id="L1",
                  lookup_token=token)
    if not callback:
        with pytest.raises(HarnessFailure, match="round_trip_missing"):
            await harness.run(**params)
        return
    receipt = await harness.run(**params)
    assert receipt.source == "simulated_provider"
    assert json.loads(receipt.final)["evidence_ids"] == [evidence_id]
    assert receipt.calls[0]["evidence_ids"] == [evidence_id]
    assert {t for request in receipt.requests for t in request["tools"]} == {"get_line"}
    Path("artifacts").mkdir(exist_ok=True)
    with Path("artifacts/dsh-sdk-check.jsonl").open("a") as out:
        out.write(json.dumps({"source": receipt.source, "session": receipt.session,
                              "requests": receipt.requests, "calls": receipt.calls}) + "\n")

async def test_review_session_exposes_no_tools():
    model = "deepseek-v4-flash"

    class EmptyToolProvider:
        source = "simulated_provider"

        async def __call__(self, body, _session):
            assert not body.get("tools")
            return create_sse(model, text='{"edit":"check_approved_warranty_before_asking"}')

    async def forbidden(*_args):
        pytest.fail("Review session attempted a lookup")

    receipt = await DockerHarness(EmptyToolProvider(), forbidden, deadline=30).run(
        session=str(uuid4()), model=model, system="Review anonymized feedback.",
        task="Propose one change or abstain.", tools=[], line_id=None, lookup_token="",
    )
    assert receipt.calls == []
    assert receipt.requests[0]["tools"] == []


async def test_full_investigation_exposes_exactly_four_tools(data):
    from fdx.ports.tools import TOOL_DESCRIPTIONS
    _, run, gateway, _ = data
    expected = set(TOOL_DESCRIPTIONS)
    token = gateway.issue(run, "L1", sorted(expected))
    model = "deepseek-v4-flash"
    provider = ProviderTestDouble(model, "L1", False)

    async def lookup(tool, args, secret):
        return await gateway.call(secret, tool, args.line_id)

    receipt = await DockerHarness(provider, lookup, deadline=30).run(
        session=str(uuid4()), model=model, system="Read evidence.", task="Read L1.",
        tools=sorted(expected), line_id="L1", lookup_token=token,
    )
    assert all(set(request["tools"]) == expected for request in receipt.requests)


async def test_isolated_model_timeout_terminates_the_job():
    import asyncio
    model = "deepseek-v4-flash"

    class HangingProvider:
        source = "simulated_provider"

        async def __call__(self, _body, _session):
            await asyncio.sleep(30)

    session = str(uuid4())
    with pytest.raises(HarnessFailure, match="model_timeout"):
        await DockerHarness(HangingProvider(), None, deadline=2).run(
            session=session, model=model, system="Synthetic.", task="Test a timeout.",
            tools=[], line_id=None, lookup_token="",
        )
    result = subprocess.run(["docker", "container", "inspect", "fdx-dsh-" + session],
                            capture_output=True, check=False)
    assert result.returncode

@pytest.mark.parametrize("provider_id", ["deepseek", "qwen"])
async def test_fpt_identity_roundtrip_uses_separate_read_only_roster(tmp_path, provider_id):
    from decimal import Decimal

    from fdx.adapters.proterial.rules import DatProcurementRules
    from fdx.adapters.sqlite import schema as s
    from fdx.adapters.sqlite.store import Store, row
    from fdx.application.fpt import get_actor
    from fdx.application.fpt_identity import identity_facts, queue_identity, validate_identity
    from fdx.application.jobs import claim
    from fdx.application.seed import seed
    from fdx.application.tool_gateway import ToolGateway
    from fdx.ports.tools import IDENTITY_SCOPE, IDENTITY_TOOLS
    from fdx.settings import Settings

    db = Store(tmp_path)
    seed(db)
    rules = DatProcurementRules()
    gateway = ToolGateway(db, rules)
    expected = set(IDENTITY_TOOLS)
    # Config/secrets are placeholders for queue admission. The real SDK talks only to the function below.
    settings = Settings(synthetic=True, dsh_enabled=True, live_opt_in=True, provider="deepseek",
                        model="deepseek-v4-flash", provider_url="https://simulation.invalid",
                        provider_host="simulation.invalid", provider_key="placeholder",
                        spend_limit=Decimal(1), input_price=Decimal(1), output_price=Decimal(1),
                        qwen_enabled=True, qwen_model="qwen4-35b-a3b", qwen_key="placeholder",
                        qwen_url="https://dashscope-intl.aliyuncs.com/apps/anthropic",
                        qwen_spend_limit=Decimal(1), qwen_input_price=Decimal(1), qwen_output_price=Decimal(1))
    model = settings.for_identity(provider_id).model
    with db.read() as cx:
        who = row(cx, s.actors, handle="analyst")
        actor = get_actor(cx, who["id"], who["workspace"])
        observation = row(cx, s.fpt_observations, record_key="I-ALIAS")
    identifier = queue_identity(db, actor, settings, rules, observation["id"], provider=provider_id)
    run, *_ = claim(db)
    assert run["id"] == identifier
    credentials = gateway.issue(run, "I-ALIAS", expected, scopes=[IDENTITY_SCOPE])

    class IdentityProvider:
        source = "simulated_provider"

        async def __call__(self, body, _session):
            blocks = [b for m in body["messages"] for b in m["content"] if b.get("type") == "tool_result"]
            if not blocks:
                return create_sse(model, tool="get_product_record", args={"line_id": "I-ALIAS"}, key="toolu_original")
            if len(blocks) == 1:
                return create_sse(model, tool="get_identity_candidates", args={"line_id": "I-ALIAS"}, key="toolu_candidates")
            first, second = [json.loads(b["content"][0]["text"]) for b in blocks]
            grey = next(c for c in second["facts"]["catalogue_candidates"] if c["product_id"] == "M185-GREY")
            return create_sse(model, text=json.dumps(dict(
                line_id="I-ALIAS", action="propose", candidate_id="M185-GREY", reason_codes=["name_similarity"],
                evidence_ids=[first["evidence_ids"][0], grey["evidence_id"]],
            )))

    async def lookup(tool, args, token):
        return await gateway.call(token, tool, args.line_id)

    receipt = await DockerHarness(IdentityProvider(), lookup, deadline=30).run(
        session=run["session_id"], model=model, system="Only suggest identity from the two tools.",
        task="Review I-ALIAS.", tools=sorted(expected), line_id="I-ALIAS", lookup_token=credentials,
    )
    assert len(receipt.calls) == 2 and all(set(request["tools"]) == expected for request in receipt.requests)
    with db.read() as cx:
        facts = [identity_facts(cx, rules, run, tool, "I-ALIAS")
                 for tool in ("get_product_record", "get_identity_candidates")]
        assert validate_identity(receipt.final, *facts, receipt.calls)["candidate_id"] == "M185-GREY"
        assert not row(cx, s.fpt_confirmations, observation_id=observation["id"])
    assert receipt.source == "simulated_provider"
    filename = "fpt-dsh-check.json" if provider_id == "deepseek" else "fpt-qwen-check.json"
    with (Path("artifacts") / filename).open("w") as handle:
        json.dump({"source": receipt.source, "provider": provider_id, "requests": receipt.requests,
                   "calls": receipt.calls}, handle, indent=2)
