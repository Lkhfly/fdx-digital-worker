import csv
from io import StringIO

from tests.integration.test_http import http as http, login
from tests.unit.test_pricing import FIXTURES


def upload(client, path, filename, headers, data=None):
    payload = (FIXTURES / filename).read_bytes() if data is None else data
    return client.post(path, files={"file": (filename, payload)}, headers=headers)


def records(client):
    return {item["payload"]["record_key"]: item
            for item in client.get("/api/fpt/identities", params={"q": "MASTER"}).json()["items"]}


def test_analyst_approves_master_import_and_reuses_scoped_item_code(http):
    client, _ = http
    headers = login(client, "analyst")
    master = "/api/fpt/master"
    before = client.get(master).json()
    assert len(before["products"]) == 6
    assert len({item["category"] for item in before["products"]}) == 4
    original = (FIXTURES / "fpt_master_orders.csv").read_text()
    source = list(csv.DictReader(StringIO(original)))
    data = StringIO()
    writer = csv.DictWriter(data, fieldnames=list(source[0]))
    writer.writeheader()
    writer.writerows([*source, dict(source[1], record_key="PO-MASTER-03", document="FPT-MASTER-PO-03",
                                    business_unit="FPT-B", region="HCM"),
                      dict(source[1], record_key="PO-MASTER-04", document="FPT-MASTER-PO-04",
                           name="Logitech M185 xám")])
    assert upload(client, "/api/fpt/imports/internal", "orders.csv", headers, data.getvalue().encode()).status_code == 201
    assert records(client)["PO-MASTER-02"]["identity"]["product_id"] is None

    assert upload(client, master + "/import", "fpt_product_master.xlsx", headers).json()["inserted"] == 1
    assert upload(client, master + "/import", "fpt_product_master.csv", headers).json()["reused"] == 1
    pending = client.get(master).json()
    draft = pending["pending"][0]["id"]
    assert len(pending["products"]) == 6
    decision = f"{master}/drafts/{draft}/decision"
    assert client.post(decision, json={"approve": True}, headers=headers).json()["state"] == "approved"
    assert client.post(decision, json={"approve": True}, headers=headers).json()["state"] == "approved"
    assert len(client.get(master).json()["products"]) == 7

    current = records(client)
    first = current["PO-MASTER-01"]
    assert first["identity"]["product_id"] == "HUB-U7-GREY"
    second = current["PO-MASTER-02"]
    assert second["identity"]["product_id"] is None
    payload = dict(product_id="HUB-U7-GREY", reason="Đã đối chiếu mã trên chứng từ.", version=0)
    map_path = f"/api/fpt/observations/{first['id']}/mapping"
    assert client.post(map_path, json=payload, headers=headers).json()["mapped_product"] == "HUB-U7-GREY"
    assert client.post(map_path, json=payload, headers=headers).status_code == 201
    current = records(client)
    assert current["PO-MASTER-02"]["identity"]["reasons"] == ["approved_local_code"]
    assert current["PO-MASTER-03"]["identity"]["product_id"] is None
    assert current["PO-MASTER-04"]["identity"]["status"] == "conflict"

    detail = client.get(master + "/HUB-U7-GREY").json()
    assert detail["total_orders"] == 2
    assert detail["mappings"][0]["local_code"] == "USB-HUB-07"
    assert client.get("/api/fpt/sources/" + detail["mappings"][0]["source_id"]).status_code == 200
    assert client.get("/api/fpt/benchmarks", params={"product": "HUB-U7-GREY"}).status_code == 200

    buyer = login(client, "buyer", headers["x-fdx-csrf"])
    assert upload(client, master + "/import", "fpt_product_master.xlsx", buyer).status_code == 403
    assert client.post(map_path, json=payload, headers=buyer).status_code == 403
    outside = login(client, "other-buyer", buyer["x-fdx-csrf"])
    assert client.get(master + "/HUB-U7-GREY").status_code == 404
    assert client.post(decision, json={"approve": True}, headers=outside).status_code == 403


def test_master_drafts_do_not_overwrite_existing_catalogue(http):
    client, _ = http
    headers = login(client, "analyst")
    master = "/api/fpt/master"
    data = (FIXTURES / "fpt_product_master.csv").read_bytes().replace(b"DEMO-U7-7G", b"910-002255")
    assert upload(client, master + "/import", "duplicate.csv", headers, data).status_code == 201
    draft = client.get(master).json()["pending"][0]["id"]
    decision = f"{master}/drafts/{draft}/decision"
    assert client.post(decision, json={"approve": True}, headers=headers).status_code == 409
    assert client.post(decision, json={"approve": False}, headers=headers).json()["state"] == "dismissed"
    assert len(client.get(master).json()["products"]) == 6
