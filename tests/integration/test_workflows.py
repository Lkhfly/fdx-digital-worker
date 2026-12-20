import pytest

from fdx.adapters.sqlite import schema as s
from fdx.adapters.sqlite.store import Store, row
from fdx.application.audit import findings_view
from fdx.application.cases import import_quote, revision_for
from fdx.application.jobs import Worker, enqueue
from fdx.application.revisions import diff, simulate, decision
from fdx.application.seed import seed
from fdx.application.sourcing import bid_eligibility, comparison, import_bids
from fdx.domain.insights import benchmarks, clusters, group_requests, regional
from fdx.domain.models import Actor, DomainError
from fdx.domain.policy import AS_OF, POLICY
from fixtures.generate import PEER_ORDERS, REQUESTS
from tests.unit.test_pricing import ALIASES, FIXTURES, RULES


@pytest.fixture
def scenario(tmp_path):
    store = Store(tmp_path)
    seed(store)
    with store.read() as cx:
        actor = Actor(**{k: v for k, v in row(cx, s.actors, handle="buyer").items() if k != "created_at"})
    f = FIXTURES / "01_quote_v1.xlsx"
    result = import_quote(store, RULES, actor, f.name, f.read_bytes())
    return store, actor, result


async def run_audit(store, actor, revision_id):
    with store.write() as cx:
        rev = revision_for(cx, actor.workspace, revision_id)
        enqueue(cx, rev, actor, "rules", "audit", {}, "original Dat")
    await Worker(store, RULES).step()
    with store.read() as cx:
        return findings_view(cx, rev)


async def test_quantity_revision_and_stale_decisions(scenario):
    store, actor, base = scenario
    original = await run_audit(store, actor, base["revision_id"])
    for quantity, status, ref in [(49, "within_reference", "P1"), (50, "above_ceiling", "C1")]:
        with store.read() as cx:
            revision = revision_for(cx, actor.workspace, base["revision_id"])
            what_if = simulate(cx, RULES, revision, "L1", quantity)
        assert what_if["original_qty"] == "50"
        assert what_if["result"]["status"] == status and what_if["result"]["ref"] == ref
    found = original["items"][0]["id"]
    params = dict(action="request_requote", reason="Xem lại hợp đồng", outcome="pending", version=0)
    assert decision(store, actor, found, **params)["version"] == 1
    with pytest.raises(DomainError) as conflict:
        decision(store, actor, found, **params)
    assert conflict.value.status == 409
    head = base["revision_id"]
    for sample, history_total, changed, expected in [
        ("03_revision_12m.xlsx", "46000000", "12", "history_alert"),
        ("04_revision_36m.xlsx", "16000000", "36", "needs_review"),
    ]:
        data = (FIXTURES / sample).read_bytes()
        new = import_quote(store, RULES, actor, sample, data, base["case_id"], base["revision_id"], head)
        head = new["revision_id"]
        view = await run_audit(store, actor, head)
        assert view["summary"]["history_vnd"] == history_total
        assert [i["status"] for i in view["items"]] == ["above_ceiling", "within_reference", "history_alert", expected]
        with store.read() as cx:
            changes = diff(cx, revision_for(cx, actor.workspace, head))["changes"]
        assert [(d["line_id"], d["field"], d["after"]) for d in changes] == [("L4", "warranty_months", changed)]
    with pytest.raises(DomainError) as old:
        decision(store, actor, found, **dict(params, version=1))
    assert old.value.status == 409


def test_bids_exclusion_revision_and_tie(scenario):
    store, actor, base = scenario
    case_id = base["case_id"]
    for name in ("05_bids.xlsx", "07_bid_tie.xlsx"):
        data = (FIXTURES / name).read_bytes()
        added = import_bids(store, RULES, actor, case_id, name, data)
        assert added["added"]
        assert not import_bids(store, RULES, actor, case_id, name, data)["added"]
        with store.read() as cx:
            view = comparison(cx, RULES, actor.workspace, case_id)
        assert [(q["supplier"], q["reason"]) for q in view["excluded"]] == [("C", "different_warranty")]
        if name.startswith("05"):
            assert view["ranking"][0]["supplier"] == "B"
            assert view["ranking"][0]["total_vnd"] == "995000000"
            assert view["difference_to_a_vnd"] == "85000000"
            assert view["ranking"][0]["ceiling_refs"] == ["C1"]
        else:
            assert view["tie"] and view["lowest_quote_id"] is None
            assert [q["bid_key"] for q in view["superseded"]] == ["B-1"]


def test_full_basket_required():
    request = [dict(sku=sku) for sku in ("LAP-A", "MON-B")]
    bid = dict(as_of="2026-12-01", valid_to="2026-12-31", currency="VND", lines=[dict(sku="LAP-A")])
    assert bid_eligibility(request, bid, AS_OF) == "basket_incomplete"
    assert bid_eligibility(request, dict(bid, valid_to="2026-11-30"), AS_OF) == "expired_offer"


def test_aggregate_scopes_and_split_requests(scenario):
    store, buyer, _ = scenario
    with store.read() as cx:
        with pytest.raises(DomainError, match="cấp quyền"):
            benchmarks(cx, RULES, buyer)
        analyst = Actor(**{k: v for k, v in row(cx, s.actors, handle="analyst").items() if k != "created_at"})
        result = benchmarks(cx, RULES, analyst)
        assert {x["region"]: x["median_vnd"] for x in result["areas"]} == {"HN": "20200000", "HCM": "21000000"}
        assert (result["difference_vnd"], result["difference_pct"]) == ("800000", "3.96")
        assert "PEER-" not in str(result)
        alerts = clusters(cx, buyer)
        assert len(alerts) == 1 and alerts[0]["quantity"] == 50
    modified = regional(RULES, [
        *PEER_ORDERS, PEER_ORDERS[0], dict(PEER_ORDERS[0], variant="OTHER"),
        dict(PEER_ORDERS[0], as_of="2026-11-01"), dict(PEER_ORDERS[0], delivery="different"),
    ], ALIASES, POLICY)
    assert modified["exclusions"] == dict(duplicate_order=1, incompatible_terms=1, outside_period=1, different_delivery=1)
    ambiguous = regional(RULES, PEER_ORDERS, [*ALIASES, ("Laptop A", "OTHER")], POLICY)
    assert not ambiguous["areas"] and ambiguous["exclusions"]["alias_not_unique"] == 2
    for changed in [dict(REQUESTS[1], sku="MON-B"), dict(REQUESTS[1], as_of="2026-12-11"),
                    dict(REQUESTS[1], revision_of="RQ-01"), dict(REQUESTS[1], source_copy="RQ-01")]:
        assert not group_requests([REQUESTS[0], changed], POLICY)
