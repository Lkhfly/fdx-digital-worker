from dataclasses import replace
from pathlib import Path

import pytest

from fdx.adapters.proterial.rules import DatProcurementRules
from fdx.adapters.sqlite import schema as s
from fdx.adapters.sqlite.store import Store, row, rows
from fdx.application.audit import findings_view
from fdx.application.cases import import_quote, revision_for
from fdx.application.intake import parse_quote
from fdx.application.jobs import Worker, enqueue
from fdx.application.seed import seed
from fdx.domain.models import Actor, DomainError
from fdx.domain.policy import POLICY
from fdx.domain.pricing import audit_line
from fixtures import generate

ROOT = Path(__file__).resolve().parents[2]
FIXTURES = ROOT / "fixtures" / "generated"
RULES = DatProcurementRules()
ALIASES = [(label, sku) for sku, fields in generate.CATALOGUE.items() for label in fields[:2]]


def parse(stem, ext="xlsx"):
    path = FIXTURES / f"{stem}.{ext}"
    return parse_quote(RULES, path.name, path.read_bytes(), ALIASES)


def test_all_sample_prices_and_input_formats():
    expected = __import__("json").loads((FIXTURES / "expected.json").read_text())
    refs = [dict(ref, evidence_id=ref["ref"]) for ref in generate.REFERENCES]
    for ext in ("csv", "xlsx"):
        data = parse("01_quote_v1", ext)
        for line in data.lines:
            actual = audit_line(RULES, line, refs, POLICY, line["line_id"])
            assert all(actual[k] == v for k, v in expected[line["line_id"]].items()), actual
    for name, expected_status, gap in [("03_revision_12m", "history_alert", "30000000"),
                                       ("04_revision_36m", "needs_review", None)]:
        actual = audit_line(RULES, parse(name).lines[-1], refs, POLICY, "L4")
        assert (actual["status"], actual["gap_vnd"]) == (expected_status, gap)


def test_exact_threshold_and_contract_uncertainty():
    line = dict(parse("01_quote_v1").lines[0], unit_vnd="105.04")
    po = dict(generate.REFERENCES[1], net_vnd=100, evidence_id="p1")
    result = audit_line(RULES, line, [po], POLICY, "line")
    assert result["status"] == "history_alert" and result["dat_history_pct"] == "5.0"
    assert result["dat_history_verdict"] == "not_higher"
    assert audit_line(RULES, dict(line, unit_vnd="105.00"), [po], POLICY, "line")["status"] == "within_reference"
    c1 = dict(generate.REFERENCES[0], evidence_id="c1")
    c2 = dict(c1, net_vnd=19800000, evidence_id="c2", ref="C2")
    assert audit_line(RULES, line, [po, c1, c2], POLICY, "line")["reasons"] == ["conflicting_ceilings"]
    assert audit_line(RULES, line, [po], dict(POLICY, ceiling_feed_complete=False), "line")["status"] == "needs_review"
    assert audit_line(RULES, line, [po, dict(po, net_vnd=99, ref="P9")], POLICY, "line")["status"] == "needs_review"


def test_bad_files_and_number_validation():
    with pytest.raises(DomainError, match="trùng mã dòng"):
        parse("09_negative_duplicate")
    with pytest.raises(DomainError, match="công thức"):
        parse_quote(RULES, "unsafe.csv", b"line_id,sku,name,qty,unit,unit_vnd\nL1,LAP-A,=1,1,EA,1", ALIASES)
    for raw, flag in [("0", "invalid_unit_vnd"), ("NaN", "invalid_unit_vnd"), ("1.250", "ambiguous_unit_vnd")]:
        data = (f"line_id,sku,name,qty,unit,unit_vnd\nL1,LAP-A,Laptop A,1,EA,{raw}").encode()
        assert flag in parse_quote(RULES, "n.csv", data, ALIASES).lines[0]["issues"]
    assert "unsupported_currency" in parse("10_negative_terms").lines[0]["issues"]


async def test_persisted_one_result_per_line_and_idempotency(tmp_path):
    store = Store(tmp_path)
    seed(store)
    with store.read() as cx:
        actor = Actor(**{k: v for k, v in row(cx, s.actors, handle="buyer").items() if k != "created_at"})
        other = row(cx, s.workspaces, code="W2")
    file = FIXTURES / "01_quote_v1.xlsx"
    result = import_quote(store, RULES, actor, file.name, file.read_bytes())
    assert import_quote(store, RULES, actor, "rename.xlsx", file.read_bytes())["revision_id"] == result["revision_id"]
    assert import_quote(store, RULES, replace(actor, workspace=other["id"]), file.name, file.read_bytes())["case_id"] != result["case_id"]
    with store.write() as cx:
        rev = revision_for(cx, actor.workspace, result["revision_id"])
        initial = enqueue(cx, rev, actor, "rules", "audit", {}, "Dat")
        assert enqueue(cx, rev, actor, "rules", "audit", {}, "Dat") == initial
    assert await Worker(store, RULES).step()
    with store.read() as cx:
        view = findings_view(cx, rev)
        assert view["summary"] == dict(ceiling_vnd="80000000", history_vnd="16000000", unresolved=1, count=4)
        assert len({item["line_id"] for item in view["items"]}) == 4
        assert len(rows(cx, s.findings, run_id=initial)) == 4
        assert "C-PRIVATE" not in str(view)
        item = view["items"][0]
        source = row(cx, s.evidence, workspace=actor.workspace, id=item["evidence_ids"][0])
        assert (source["sheet"], source["row_number"], source["columns"]["unit_vnd"]["column"]) == ("Quote", 2, "F")
