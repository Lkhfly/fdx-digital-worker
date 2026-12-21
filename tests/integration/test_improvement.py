from decimal import Decimal
import json

from fastapi.testclient import TestClient
import pytest

from fdx.adapters.sqlite import schema as s
from fdx.adapters.sqlite.store import Store, add, row
from fdx.application.assessment import OutputAssessor, validate_assessment
from fdx.application.fpt_identity import hub
from fdx.application.jobs import Worker
from fdx.application.seed import seed
from fdx.main import create_app
from fdx.ports.harness import HarnessFailure, Receipt
from fdx.settings import Settings
from tests.integration.test_http import login
from tests.unit.test_pricing import FIXTURES, RULES


@pytest.fixture
def review_app(tmp_path):
    settings = Settings(data=tmp_path, web_port=3210, public_origin="", synthetic=True, dsh_enabled=True,
                        live_opt_in=True, provider="deepseek", model="deepseek-flash", provider_host="api.deepseek.com",
                        provider_url="https://api.deepseek.com/anthropic", provider_key="simulated",
                        request_limit=6, spend_limit=Decimal("0.10"), input_price=Decimal("0.3"),
                        output_price=Decimal("1.2"))
    store = Store(tmp_path)
    seed(store)
    with TestClient(create_app(settings)) as client:
        yield client, store, settings


async def audit_sample(client, store, headers, filename="11_evidence_walkthrough.xlsx", data=None):
    payload = (FIXTURES / filename).read_bytes() if data is None else data
    uploaded = client.post("/api/cases", files={"file": (filename, payload)}, headers=headers)
    assert uploaded.status_code == 201, uploaded.text
    revision = uploaded.json()["revision_id"]
    opened = client.post(f"/api/revisions/{revision}/audit", json={}, headers=headers)
    assert opened.status_code == 202, opened.text
    assert await Worker(store, RULES).step()
    return {line["line_id"]: line["id"] for line in client.get(f"/api/revisions/{revision}/findings").json()["items"]}


def correction(client, headers, identifier):
    return client.post(f"/api/findings/{identifier}/decision", json={
        "action": "close_review", "outcome": "confirmed", "correction": "warranty_already_provided",
        "reason": "Ghi chú riêng của người mua về phụ lục.", "version": 0,
    }, headers=headers)


async def test_reviews_show_actual_outputs_and_separate_feedback_from_model_packet(review_app):
    client, store, _ = review_app
    assert client.get("/api/improvement/quote").status_code == 401
    headers = login(client, "buyer")
    assert client.get("/api/improvement/quote").json() == []
    assert client.get("/api/skills").status_code == 404
    ids = await audit_sample(client, store, headers)
    entries = client.get("/api/improvement/quote").json()
    assert {line["code"]: line["review"]["verdict"] for line in entries} == {
        "L1": "consistent", "L4": "improve", "L5": "more_evidence", "L6": "consistent",
    }
    path = f"/api/improvement/quote/{ids['L4']}"
    source = client.get(path).json()
    assert source["item"]["result"] == "Cần xác minh"
    assert source["input"][-1]["value"] == "Chưa có"
    assert source["sources"][1]["facts"][-1]["value"] == "12"
    assert source["feedback"] == []
    assert correction(client, headers, ids["L4"]).status_code == 201
    detail = client.get(path).json()
    assert detail["feedback"][0]["note"].startswith("Ghi chú riêng")
    assert detail["ai"]["input"]["feedback_codes"] == ["warranty_already_provided"]
    assert "Ghi chú riêng" not in json.dumps(detail["ai"]["input"], ensure_ascii=False)
    assert client.get("/api/improvement/identity").status_code == 403
    login(client, "other-buyer", headers["x-fdx-csrf"])
    assert client.get(path).status_code == 404


async def test_assessment_is_bounded_source_checked_and_persists_output(review_app):
    client, store, settings = review_app
    headers = login(client, "buyer")
    ids = await audit_sample(client, store, headers)
    path = f"/api/improvement/quote/{ids['L4']}"
    assert client.post(path + "/assess", json={}, headers=headers).status_code == 422
    started = client.post(path + "/assess", json={"consent": True}, headers=headers)
    assert started.status_code == 202, started.text
    assert client.post(path + "/assess", json={"consent": True, "retry": True}, headers=headers).json() == started.json()

    class Harness:
        async def run(self, *, session, model, system, task, tools, line_id, lookup_token):
            assert model == "deepseek-flash" and "Vietnamese" in system
            assert not tools and line_id is None and lookup_token == ""
            assert json.loads(task)["sources"][1]["facts"][-1]["value"] == "12"
            return Receipt(session, json.dumps({
                "verdict": "concern", "finding": "Phụ lục có thời hạn bảo hành.",
                "next_step": "Hiện phụ lục cạnh kết quả.", "evidence": ["N2"],
            }), 2, [{"max_tokens": 768}], [], "approved_provider", 50, "0.001")

    def factory(config):
        assert config.request_limit == 1 and config.spend_limit == Decimal("0.03")
        return Harness()

    assessor = OutputAssessor(store, RULES, settings, factory)
    assert await Worker(store, RULES, assess=assessor).step()
    output = client.get(path).json()["ai"]["run"]
    assert output["status"] == "completed" and output["result"]["evidence"] == ["N2"]
    assert output["cost_usd"] == "0.001"
    assert client.post(path + "/assess", json={"consent": True, "retry": True}, headers=headers).json() == started.json()
    with pytest.raises(HarnessFailure, match="unsupported_assessment_citation"):
        validate_assessment('{"verdict":"supported","finding":"Found it","next_step":"Keep it","evidence":["N9"]}',
                            {"sources": [{"reference": "N1"}]})


async def test_changed_feedback_stops_queued_assessment_and_uploads_stay_local(review_app):
    client, store, settings = review_app
    headers = login(client, "buyer")
    ids = await audit_sample(client, store, headers)
    path = f"/api/improvement/quote/{ids['L4']}"
    attempt = client.post(path + "/assess", json={"consent": True}, headers=headers).json()
    assert correction(client, headers, ids["L4"]).status_code == 201

    def unexpected(_settings):
        pytest.fail("Changed inputs were sent to the provider")

    assert await Worker(store, RULES, assess=OutputAssessor(store, RULES, settings, unexpected)).step()
    with store.read() as cx:
        assert row(cx, s.runs, id=attempt["run_id"])["error"] == "assessment_input_changed"
    workbook = (FIXTURES / "11_evidence_walkthrough.csv").read_bytes().replace(b"15000000", b"15100000")
    custom = await audit_sample(client, store, headers, "custom.csv", workbook)
    new_path = f"/api/improvement/quote/{custom['L4']}"
    assert client.get(new_path).json()["ai"]["input"] is None
    assert client.post(new_path + "/assess", json={"consent": True}, headers=headers).status_code == 403


def test_identity_review_flags_retrieval_noise_and_protects_conflict(review_app):
    client, store, _ = review_app
    headers = login(client, "analyst")
    response = client.get("/api/improvement/identity")
    assert response.status_code == 200, response.text
    items = {item["code"]: item for item in response.json()}
    assert items["I-ALIAS"]["review"]["title"] == "Danh sách ứng viên lẫn mẫu khác"
    assert items["I-CONFLICT"]["review"]["title"] == "Đã chặn ghép nhầm biến thể"
    detail = client.get(f"/api/improvement/identity/{items['I-ALIAS']['id']}").json()
    assert detail["item"]["result"] == "Cần xác nhận"
    assert detail["prior"] is None
    assert any(source["document"] == "K120-BLACK" for source in detail["sources"])
    identifier = items["I-ALIAS"]["id"]
    confirmed = client.post(f"/api/fpt/observations/{identifier}/confirm", json={
        "product_id": "M185-GREY", "part_number": "910-002255", "reason": "Đã đối chiếu tem chuột.", "version": 0,
    }, headers=headers)
    assert confirmed.status_code == 201
    after = client.get(f"/api/improvement/identity/{identifier}").json()
    assert after["item"]["result"] == "Đã xác nhận"
    assert after["item"]["review"]["verdict"] == "improve"
    with store.write() as cx:
        actor = row(cx, s.actors, handle="analyst")
        revision = hub(cx, actor["workspace"])
        observed = row(cx, s.fpt_observations, id=identifier)
        blue = row(cx, s.fpt_products, sku="M185-BLUE")
        # A grounded earlier suggestion can disagree with a later analyst confirmation.
        add(cx, s.runs, workspace=actor["workspace"], case_id=revision["case_id"], revision_id=revision["id"],
            actor_id=actor["id"], mode="identity_dsh", status="completed", dedupe="earlier-suggestion",
            adapter="DeepSeek", data={
                "observation_id": identifier, "verified": True, "model": "deepseek-flash",
                "result": {"action": "propose", "candidate_id": blue["sku"],
                           "evidence_ids": [observed["source_id"], blue["source_id"]]},
            })
    earlier = client.get(f"/api/improvement/identity/{identifier}").json()
    assert earlier["prior"]["value"] == "M185-BLUE"
    assert earlier["item"]["review"]["title"] == "Đề xuất AI khác căn cứ hiện có"
    assert earlier["ai"]["input"]["earlier_ai"]["references"] == ["N1", "N3"]
