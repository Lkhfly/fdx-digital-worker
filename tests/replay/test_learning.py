from dataclasses import replace

import pytest

from fdx.adapters.proterial.rules import DatProcurementRules
from fdx.adapters.sqlite import schema as s
from fdx.adapters.sqlite.store import Store, add, row, rows
from fdx.application.investigate import skill_content
from fdx.application.learning import (
    HELDOUT, HELDOUT_HASH, Learning, caption_metrics, propose, read_skills, release, start_replay,
)
from fdx.application.seed import seed
from fdx.application.tool_gateway import ToolGateway
from fdx.domain.models import Actor, DomainError
from fdx.settings import Settings


@pytest.fixture
def data(tmp_path):
    store = Store(tmp_path)
    seed(store)
    with store.read() as cx:
        actors = [
            Actor(**{k: v for k, v in row(cx, s.actors, handle=role).items() if k != "created_at"})
            for role in ("buyer", "reviewer", "analyst")
        ]
    return store, *actors


def test_offline_replay_only_checks_validation(data):
    store, buyer, reviewer, analyst = data
    settings = Settings(dsh_enabled=False)
    draft = propose(store, buyer, settings, "manual")
    assert propose(store, buyer, settings, "manual") == draft
    skill_id = draft["skill_id"]
    offline = start_replay(store, buyer, settings, skill_id, "offline", 1)
    assert offline["status"] == "inconclusive"
    with store.read() as cx:
        result = read_skills(cx, buyer)
        assert result["counts"]["warranty_already_provided"] == 3
        assert set(result["heldout"]["conditions"].values()) == {3}
        assert len(result["heldout"]["conditions"]) == 4
        candidate = next(v for v in result["versions"] if v["id"] == skill_id)
        metrics = candidate["replays"][0]["metrics"]
        assert (metrics["validated_examples"], metrics["observed_runs"], metrics["expected_runs"]) == (12, 0, 24)
        assert candidate["origin"] == "manual" and candidate["diff"].count("Before asking") == 1
        assert all(f["seeded"] for f in result["feedback"])
        with pytest.raises(DomainError) as denied:
            read_skills(cx, analyst)
        assert denied.value.status == 403
    with pytest.raises(DomainError) as blocked:
        release(store, reviewer, skill_id, "approve", "Kiểm tra ngoại tuyến đã hoàn thành")
    assert blocked.value.status == 409
    with pytest.raises(DomainError) as unavailable:
        start_replay(store, buyer, settings, skill_id, "live", 3)
    assert unavailable.value.status == 503


def cohort(unnecessary, missed=False):
    trials = []
    for label in ("baseline", "candidate"):
        for example in HELDOUT:
            wrong = example["condition"] == "approved_proof" and (label == "baseline" or unnecessary)
            missed_here = missed and label == "candidate" and example["condition"] == "ceiling_excess"
            trials.append(dict(variant=label, condition=example["condition"], completed=True, correct=not wrong and not missed_here,
                               action="ask_buyer" if wrong else example["action"], elapsed_ms=20, cost_usd=None))
    return trials


def test_measured_gate_and_unfinished_runs():
    assert caption_metrics(cohort(False), 1, mode="live")["status"] == "pass"
    assert caption_metrics(cohort(True), 1, mode="live")["status"] == "no_gain"
    assert caption_metrics(cohort(False, missed=True), 1, mode="live")["status"] == "no_gain"
    assert caption_metrics(cohort(False)[:-1], 1, mode="live")["status"] == "inconclusive"
    assert caption_metrics(cohort(False), 3, mode="live")["status"] == "inconclusive"
    blocked = cohort(False)
    blocked[-1]["unsupported_accepted_citations"] = 1
    assert caption_metrics(blocked, 1, mode="live")["status"] == "no_gain"


def test_independent_approval_release_and_rollback(data):
    store, buyer, reviewer, _ = data
    draft = propose(store, buyer, Settings(), "manual")["skill_id"]
    with pytest.raises(DomainError) as denied:
        release(store, buyer, draft, "approve", "Không có quyền duyệt")
    assert denied.value.status == 403
    with pytest.raises(DomainError) as self_review:
        release(store, replace(reviewer, id=buyer.id), draft, "approve", "Tự duyệt")
    assert self_review.value.status == 403
    with store.write() as cx:
        version = row(cx, s.skill_versions, id=draft, workspace=buyer.workspace)
        baseline_hash = skill_content(cx, buyer.workspace)[0]
        test_metrics = caption_metrics(cohort(False), 1, mode="live")
        assert test_metrics["cohort_hash"] == HELDOUT_HASH
        add(cx, s.replay_results, workspace=buyer.workspace, skill_id=draft, mode="live",
            status="pass", metrics=test_metrics)
    assert release(store, reviewer, draft, "approve", "Tập kiểm định đạt các chỉ số.")["state"] == "active"
    with store.read() as cx:
        assert skill_content(cx, buyer.workspace)[0] == version["hash"]
    release(store, reviewer, draft, "rollback", "Khôi phục phiên bản trước.")
    with store.read() as cx:
        assert skill_content(cx, buyer.workspace)[0] == baseline_hash
        assert [r["action"] for r in rows(cx, s.approvals, skill_id=draft)] == ["approve", "rollback"]


def test_heldout_sets_are_distinct_and_grounded(data):
    store, buyer, _, _ = data
    learning = Learning(store, DatProcurementRules(), ToolGateway(store), None, Settings())
    assert len({x["family"] for x in HELDOUT}) == 12
    assert len({x["line_id"] for x in HELDOUT}) == 12
    for example in HELDOUT:
        _, line = learning._prepare(buyer, example)
        if example["condition"] == "ceiling_excess":
            assert line["status"] == "above_ceiling" and line["history_ref"]
        elif example["condition"] == "conflicting_terms":
            assert line["status"] == "needs_review"
            assert "different_warranty" in [x["reason"] for x in line["exclusions"]]
        else:
            assert "missing_warranty" in line["reasons"]
            assert bool(line.get("supporting_evidence_ids")) == (example["condition"] == "approved_proof")
