from io import BytesIO

from fastapi.testclient import TestClient
from openpyxl import load_workbook
import pytest

from fdx.adapters.sqlite.store import Store
from fdx.application.jobs import Worker
from fdx.application.seed import seed
from fdx.main import create_app
from fdx.ports.harness import HarnessFailure
from fdx.application.investigate import validate_finding
from fdx.settings import Settings
from tests.unit.test_pricing import FIXTURES, RULES


@pytest.fixture
def http(tmp_path):
    settings = Settings(data=tmp_path, dsh_enabled=False, web_port=3210)
    store = Store(tmp_path)
    seed(store)
    with TestClient(create_app(settings, verify=True)) as client:
        yield client, store


def login(client, identity, known=None):
    header = {"Origin": "http://127.0.0.1:3210", "x-fdx-intent": "open-demo-session"}
    if known:
        header["x-fdx-csrf"] = known
    response = client.post("/api/session", json={"identity": identity}, headers=header)
    assert response.status_code == 200, response.text
    assert "HttpOnly" in response.headers["set-cookie"]
    return {"Origin": header["Origin"], "x-fdx-csrf": response.json()["csrf_token"]}


def upload(client, headers):
    sample = FIXTURES / "01_quote_v1.xlsx"
    res = client.post("/api/cases", files={"file": (sample.name, sample.read_bytes())}, headers=headers)
    assert res.status_code == 201, res.text
    return res.json()


def test_configured_https_demo_origin_and_session_cookie(tmp_path):
    origin = "https://fdx.demo.example"
    for invalid in ("http://fdx.demo.example", origin + "/", origin + "?x", "https://*.example"):
        with pytest.raises(ValueError, match="FDX_PUBLIC_ORIGIN"):
            Settings(data=tmp_path, public_origin=invalid)
    seed(Store(tmp_path))
    settings = Settings(data=tmp_path, public_origin=origin)
    with TestClient(create_app(settings, verify=True), base_url=origin) as client:
        headers = {"Origin": origin, "x-fdx-intent": "open-demo-session"}
        assert client.post("/api/session", json={"identity": "analyst"}, headers=dict(headers, Origin=origin + ".elsewhere.test")).status_code == 403
        response = client.post("/api/session", json={"identity": "analyst"}, headers=headers)
        assert response.status_code == 200
        assert "Secure" in response.headers["set-cookie"]
        assert client.get("/api/fpt/benchmarks").status_code == 200
        assert client.post("/api/session", json={"identity": "buyer"}, headers=headers).status_code == 403
        headers["x-fdx-csrf"] = response.json()["csrf_token"]
        assert client.post("/api/session", json={"identity": "buyer"}, headers=headers).status_code == 200


async def test_http_scopes_events_and_export(http):
    client, store = http
    headers = login(client, "buyer")
    assert client.post("/api/cases", headers={"Origin": headers["Origin"]}).status_code == 403
    assert client.post("/api/cases", headers=dict(headers, Origin="https://invalid.test")).status_code == 403
    base = upload(client, headers)
    revision = base["revision_id"]
    start = client.post(f"/api/revisions/{revision}/audit", json={}, headers=headers)
    assert start.status_code == 202
    run = start.json()["run_id"]
    assert await Worker(store, RULES).step()
    output = client.get(f"/api/revisions/{revision}/findings").json()
    assert [r["line_id"] for r in output["items"]] == ["L1", "L2", "L3", "L4"]
    assert output["summary"]["ceiling_vnd"] == "80000000"
    first = output["items"][0]
    source = first["evidence_ids"][0]
    assert client.get(f"/api/evidence/{source}").json()["row_number"] == 2
    events = client.get(f"/api/runs/{run}/events", headers={"Last-Event-ID": "1"}).text
    assert "id: 1\n" not in events and "id: 2\n" in events and "id: 3\n" in events
    res = client.post(f"/api/findings/{first['id']}/investigate", json={"question": "explain"}, headers=headers)
    assert res.status_code == 503 and res.json()["request_id"]
    assert client.get("/internal/v1/tools/get_line").status_code == 404
    book = load_workbook(BytesIO(client.get(f"/api/revisions/{revision}/export").content), read_only=True)
    assert book["Tổng hợp"]["B5"].value == "80000000"
    assert book["Bằng chứng"].max_row > 8
    book.close()
    login(client, "other-buyer", headers["x-fdx-csrf"])
    assert client.get(f"/api/evidence/{source}").status_code == 404
    assert client.get(f"/api/runs/{run}").status_code == 404
    assert client.get(f"/api/revisions/{revision}/findings").status_code == 404
    assert client.get("/api/benchmarks").status_code == 403


async def test_cancel_preserves_rules_output(http):
    client, store = http
    headers = login(client, "buyer")
    revision = upload(client, headers)["revision_id"]
    endpoint = f"/api/revisions/{revision}/audit"
    client.post(endpoint, json={}, headers=headers)
    assert await Worker(store, RULES).step()
    rerun = client.post(endpoint, json={"rerun": True}, headers=headers).json()["run_id"]
    assert client.post(f"/api/runs/{rerun}/cancel", json={}, headers=headers).status_code == 200
    assert client.get(f"/api/runs/{rerun}").json()["status"] == "cancelled"
    assert client.get(f"/api/revisions/{revision}/findings").json()["summary"]["count"] == 4


def test_rejects_invalid_model_json_and_unbacked_citation():
    with pytest.raises(HarnessFailure, match="invalid_finding_json"):
        validate_finding("not a JSON finding", {}, [])
    with pytest.raises(HarnessFailure, match="invalid_finding_json"):
        validate_finding('{"line_id":"L1","line_id":"L2"}', {}, [])
    with pytest.raises(HarnessFailure, match="unsupported_citation"):
        validate_finding('{"line_id":"L1","action":"abstain","reason_codes":["insufficient_evidence"],'
                         '"evidence_ids":["2d367b52-75c1-4f01-8935-65071db11093"],"question_vi":null}',
                         {"line_id": "L1", "evidence_ids": ["evidence"]}, [])
