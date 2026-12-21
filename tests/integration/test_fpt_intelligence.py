from dataclasses import replace
from decimal import Decimal

import httpx
import pytest
from fastapi.testclient import TestClient

from fdx.adapters.proterial.rules import DatProcurementRules
from fdx.adapters.harness import proxy
from fdx.adapters.sqlite import schema as s
from fdx.adapters.sqlite.store import Store, row
from fdx.application.fpt import (
    benchmark, confirm_identity, identity_view, import_prices, source_for,
)
from fdx.application.fpt_identity import validate_identity
from fdx.application.seed import seed
from fdx.domain.models import Actor, DomainError
from fdx.main import create_app
from fdx.ports.harness import HarnessFailure
from fdx.ports.tools import ToolResult
from fdx.settings import Settings
from fixtures.fpt import CATALOGUE, GREY, HEADSET, KEYBOARD, MONITOR
from tests.integration.test_http import login
from tests.unit.test_pricing import FIXTURES

RULES = DatProcurementRules()


@pytest.fixture
def group(tmp_path):
    store = Store(tmp_path)
    seed(store)
    with store.read() as cx:
        accounts = [row(cx, s.actors, handle=handle) for handle in ("analyst", "other-buyer")]
    who, other = [Actor(**{k: v for k, v in x.items() if k != "created_at"}) for x in accounts]
    return store, who, other


def test_identity_match_variants_and_conflicts(group):
    store, actor, _ = group
    with store.read() as cx:
        data = identity_view(cx, actor, RULES)
        items = {item["payload"]["record_key"]: item for item in data["items"]}
        assert items["I131"]["identity"]["product_id"] == GREY
        assert items["I232"]["identity"]["reasons"] == ("complete_specification",)
        assert items["I233"]["identity"]["reasons"] == ("manufacturer_part",)
        assert items["I-BLUE"]["identity"]["product_id"] == CATALOGUE[1]["id"]
        assert items["I-ALIAS"]["identity"]["status"] == "review"
        for key in ("I-KIT", "I-CONFLICT"):
            assert items[key]["identity"]["status"] == "conflict"
            assert items[key]["identity"]["product_id"] is None
        assert items["M-HACOM"]["identity"]["status"] == "review"
        assert identity_view(cx, actor, RULES, query="CHUOT QUANG KHONG DAY")["matched"] == 2


def test_history_and_traceable_market_comparison(group):
    store, actor, _ = group
    with store.read() as cx:
        prior = benchmark(cx, actor, RULES, GREY, "2026-Q3")
        current = benchmark(cx, actor, RULES, GREY, "2026-Q4")
        assert prior["market_count"] == 0 and prior["internal_median_vnd"] == "278000"
        assert current["internal_median_vnd"] == "290000" and current["internal_count"] == 9
        assert current["highest"]["region"] == "HCM" and current["lowest"]["region"] == "HN"
        assert current["regional_gap_vnd"] == "41000"
        assert current["market_median_vnd"] == "255000" and current["market_count"] == 1
        assert current["market_gap_vnd"] == "35000" and current["market_gap_pct"] == "13.73"
        assert current["opportunity"] and not current["market_total_comparable"]
        assert {r["status"] for r in current["excluded_market"]} == {"market_promotion", "identity_ambiguous"}
        assert "255.000" in source_for(cx, actor, current["market"][0]["source_id"])["payload"]["capture"]


def test_volume_cohorts_and_commercial_exclusions(group):
    store, actor, _ = group
    with store.read() as cx:
        data = identity_view(cx, actor, RULES, kind="internal")
        assert data["matched"] == 116 and len(data["products"]) == 6
        assert all(len(p["aliases"]) >= 2 for p in data["products"])
        assert identity_view(cx, actor, RULES, query="I-K120-M-342")["matched"] == 1

        medium = benchmark(cx, actor, RULES, KEYBOARD, "2026-Q4")
        small = benchmark(cx, actor, RULES, KEYBOARD, "2026-Q4", "small")
        assert (medium["quantity_band"], medium["warranty_months"]) == ("medium", 24)
        assert medium["internal_median_vnd"] == "198000" and small["internal_median_vnd"] == "233000"
        assert medium["internal_count"] == small["internal_count"] == 9
        assert medium["internal_quantity_units"] == 537
        assert medium["internal_exclusions"]["price_cancelled"] == 1
        assert medium["internal_exclusions"]["identity_conflict"] == 1
        danang = next(g for g in medium["groups"] if g["region"] == "DN" and g["period"] == "2026-Q4")
        records = [source_for(cx, actor, identifier) for identifier in danang["source_ids"]]
        net = next(rec for rec in records if rec["payload"]["fields"]["tax_basis"] == "net")
        assert net["purchase"] == dict(qty=60, unit="EA", pack_size=1, gross_unit_vnd="198000", gross_total_vnd="11880000")
        bundle = identity_view(cx, actor, RULES, query="I-PACK")["items"][0]
        assert source_for(cx, actor, bundle["source_id"])["purchase"]["pack_size"] == 10

        headset = benchmark(cx, actor, RULES, HEADSET, "2026-Q4")
        monitor = benchmark(cx, actor, RULES, MONITOR, "2026-Q4")
        assert headset["internal_exclusions"]["price_warranty"] == 1
        assert monitor["internal_exclusions"]["price_tax"] == 1
        assert monitor["internal_quantity_units"] == 1647 and monitor["internal_count"] == 9
        mouse = benchmark(cx, actor, RULES, GREY, "2026-Q4", "medium")
        assert mouse["internal_count"] == 9 and mouse["internal_median_vnd"] == "255000"
        assert not mouse["market"] and mouse["market_gap_vnd"] is None
        assert any(r["label"] == "BCA Việt Nam" and r["status"] == "price_qty" for r in mouse["excluded_market"])


def test_manual_confirmation_and_scope(group):
    store, actor, other = group
    with store.read() as cx:
        records = {r["payload"]["record_key"]: r for r in identity_view(cx, actor, RULES)["items"]}
        with pytest.raises(DomainError) as forbidden:
            source_for(cx, other, records["I131"]["source_id"])
        assert forbidden.value.status == 404
        assert all(r["payload"]["business_unit"] != "FPT-A" for r in identity_view(cx, other, RULES)["items"])
    review = records["I-ALIAS"]
    result = confirm_identity(store, actor, RULES, review["id"], GREY, "910-002255", "Đối chiếu mã trên tem.", 0)
    assert result["identity"]["status"] == "confirmed" and result["review_version"] == 1
    with pytest.raises(DomainError, match="đã đổi"):
        confirm_identity(store, actor, RULES, review["id"], GREY, "910-002255", "Đối chiếu lại tem.", 0)
    with pytest.raises(DomainError, match="mâu thuẫn"):
        confirm_identity(store, actor, RULES, records["I-CONFLICT"]["id"], GREY, "910-002255", "Tem màu đỏ.", 0)


def test_sample_reimport_idempotent_and_http_gates(group, tmp_path):
    store, actor, _ = group
    sample = FIXTURES / "fpt_internal.xlsx"
    assert import_prices(store, RULES, actor, "internal", sample.name, sample.read_bytes())["inserted"] == 0
    as_buyer = replace(actor, role="buyer")
    with pytest.raises(DomainError):
        import_prices(store, RULES, as_buyer, "internal", sample.name, sample.read_bytes())
    with TestClient(create_app(Settings(data=tmp_path, dsh_enabled=False), verify=True)) as client:
        headers = login(client, "analyst")
        response = client.get("/api/fpt/benchmarks")
        assert response.status_code == 200, response.text
        assert client.get("/api/fpt/benchmarks?quantity_band=small").json()["quantity_band"] == "small"
        assert client.get("/api/fpt/benchmarks?quantity_band=all").status_code == 422
        one = client.get("/api/fpt/identities", params={"q": "M185 không dây cho văn phòng"}).json()["items"][0]
        assert client.post(f"/api/fpt/observations/{one['id']}/investigate", json={}, headers=headers).status_code == 503


def test_ai_proposal_needs_two_scoped_sources():
    from uuid import uuid4
    q, ref, rev = [str(uuid4()) for _ in range(3)]
    record = ToolResult(line_id="I-ALIAS", revision_id=rev, evidence_ids=[q], facts={})
    candidate = ToolResult(line_id="I-ALIAS", revision_id=rev, evidence_ids=[ref], facts={
        "catalogue_candidates": [{"product_id": GREY, "evidence_id": ref, "matching": [], "conflicts": []}]})
    import json
    answer = dict(line_id="I-ALIAS", action="propose", candidate_id=GREY,
                  reason_codes=["name_similarity"], evidence_ids=[q, ref])
    calls = [{"tool": "get_product_record", "evidence_ids": [q]},
             {"tool": "get_identity_candidates", "evidence_ids": [ref]}]
    assert validate_identity(json.dumps(answer), record, candidate, calls)["candidate_id"] == GREY
    fenced = f"```json\n{json.dumps(answer)}\n```"
    assert validate_identity(fenced, record, candidate, calls)["candidate_id"] == GREY
    with pytest.raises(HarnessFailure, match="unsupported_identity_citation"):
        validate_identity(fenced, record, candidate, calls[:1])
    with pytest.raises(HarnessFailure, match="invalid_identity_json"):
        validate_identity(f"Analysis:\n{fenced}", record, candidate, calls)
    with pytest.raises(HarnessFailure, match="unsupported_identity_reason"):
        validate_identity(json.dumps(dict(answer, reason_codes=["manufacturer_part"])), record, candidate, calls)


def provider_settings(tmp_path):
    return Settings(data=tmp_path, dsh_enabled=True, live_opt_in=True, model="deepseek-flash",
                    provider_url="https://api.deepseek.com/anthropic", provider_host="api.deepseek.com",
                    provider_key="deepseek-test", spend_limit=Decimal("0.10"), input_price=Decimal("0.30"),
                    output_price=Decimal("1.20"), qwen_enabled=True, qwen_model="qwen4-35b-a3b",
                    qwen_url="https://dashscope-intl.aliyuncs.com/apps/anthropic", qwen_key="qwen-test",
                    qwen_spend_limit=Decimal("0.10"), qwen_input_price=Decimal("0.06"), qwen_output_price=Decimal("0.36"))


def test_identity_provider_selection_is_scoped_and_idempotent(group, tmp_path):
    store, _, _ = group
    settings = provider_settings(tmp_path)
    with TestClient(create_app(settings)) as client:
        headers = login(client, "analyst")
        identifier = client.get("/api/fpt/identities", params={"q": "I-ALIAS"}).json()["items"][0]["id"]
        url = f"/api/fpt/observations/{identifier}/investigate"
        offers = client.get("/api/capabilities").json()["identity_providers"]
        assert [(option["id"], option["available"]) for option in offers] == [("deepseek", True), ("qwen", True)]
        assert all(set(option) == {"id", "label", "available", "model"} for option in offers)
        deepseek = client.post(url, json={}, headers=headers).json()["run_id"]
        qwen = client.post(url, json={"provider": "qwen"}, headers=headers).json()["run_id"]
        assert deepseek != qwen
        assert client.post(url, json={"provider": "qwen"}, headers=headers).json()["run_id"] == qwen
        assert client.get(f"/api/runs/{qwen}").json()["provider"] == "qwen"
        assert client.post(url, json={"provider": "custom"}, headers=headers).status_code == 422
        buyer = login(client, "buyer", headers["x-fdx-csrf"])
        assert client.post(url, json={"provider": "qwen"}, headers=buyer).status_code == 403
    with store.read() as cx:
        assert row(cx, s.runs, id=qwen)["data"]["model"] == "qwen4-35b-a3b"
    restricted = replace(settings, qwen_url="https://dashscope-intl.aliyuncs.com.evil.test/apps/anthropic")
    with TestClient(create_app(restricted)) as client:
        headers = login(client, "analyst")
        assert client.post(url, json={"provider": "qwen"}, headers=headers).status_code == 503
        assert client.post(url, json={}, headers=headers).status_code == 202


async def test_qwen_messages_route_and_cost(tmp_path, monkeypatch):
    settings = provider_settings(tmp_path).for_identity("qwen")
    original_client = httpx.AsyncClient

    def reply(request):
        assert str(request.url) == "https://dashscope-intl.aliyuncs.com/apps/anthropic/v1/messages"
        assert request.headers["x-api-key"] == "qwen-test" and "x-deepseek-harness-session-id" not in request.headers
        assert b'"model":"qwen4-35b-a3b"' in request.content
        return httpx.Response(200, headers={"content-type": "text/event-stream"},
                              content=b'data: {"usage":{"input_tokens":1000,"output_tokens":100}}\n\n')

    monkeypatch.setattr(proxy.httpx, "AsyncClient", lambda **kwargs: original_client(transport=httpx.MockTransport(reply), **kwargs))
    provider = proxy.ApprovedProvider(settings)
    await provider({"model": "qwen4-35b-a3b", "stream": True, "max_tokens": 768}, "synthetic-session")
    assert provider.cost == Decimal("0.000096")
