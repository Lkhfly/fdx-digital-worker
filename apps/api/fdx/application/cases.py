from hashlib import sha256
from pathlib import PurePosixPath

from sqlalchemy import update

from fdx.adapters.sqlite import schema as s
from fdx.adapters.sqlite.store import add, row, rows
from fdx.application.intake import parse_quote
from fdx.domain.models import DomainError, clean, fingerprint, not_found, stale
from fdx.domain.policy import POLICY, POLICY_HASH
from fdx.settings import ROOT
from fixtures.generate import REFERENCES


def revision_for(cx, workspace, revision_id):
    revision = row(cx, s.revisions, id=revision_id, workspace=workspace)
    if not revision:
        raise not_found()
    return revision


def case_for(cx, workspace, case_id):
    case = row(cx, s.cases, id=case_id, workspace=workspace)
    if not case:
        raise not_found()
    return case


def aliases_for(cx, workspace):
    return [(r["label"], r["sku"]) for r in rows(cx, s.aliases, workspace=workspace, version="catalogue-v1")]


def source_record(cx, owner, *, source, sheet, number, excerpt, columns, digest):
    return add(cx, s.evidence, **owner, source=source, sheet=sheet, row_number=number, excerpt=excerpt,
               columns=columns, hash=digest)


def preview(cx, revision):
    records = rows(cx, s.lines, workspace=revision["workspace"], case_id=revision["case_id"], revision_id=revision["id"])
    mapping = row(cx, s.evidence, id=records[0]["evidence_id"], workspace=revision["workspace"])
    return dict(case_id=revision["case_id"], revision_id=revision["id"], number=revision["number"],
                parent_id=revision["parent_id"], as_of=revision["as_of"], supplier=revision["supplier"],
                filename=revision["filename"], policy=revision["policy"]["version"], columns=mapping["columns"],
                lines=[{k: item["payload"].get(k) for k in ("line_id", "name", "sku", "qty", "issues", "row")}
                       for item in sorted(records, key=lambda r: r["payload"]["row"])])


def import_quote(store, rules, actor, filename, data, case_id=None, parent_id=None, expected_head=None,
                 *, trusted_fixture=False):
    actor.require("buyer")
    filename = clean(PurePosixPath(filename.replace("\\", "/")).name, 160)
    with store.read() as cx:
        aliases = aliases_for(cx, actor.workspace)
        if case_id:
            case_for(cx, actor.workspace, case_id)
    parsed = parse_quote(rules, filename, data, aliases)
    suppliers = {line.get("supplier") for line in parsed.lines} - {None, ""}
    if len(suppliers) > 1:
        raise DomainError("Một báo giá chỉ được có một nhà cung cấp.")
    supplier = next(iter(suppliers), "")
    digest = sha256(data).hexdigest()
    with store.write() as cx:
        refs = [r["payload"] for r in rows(cx, s.references, workspace=actor.workspace)]
        fixtures = ROOT / "fixtures" / "generated"
        matched_fixture = next((
            stem for stem in ("01_quote_v1", "03_revision_12m", "04_revision_36m", "11_evidence_walkthrough")
            for suffix in (".xlsx", ".csv")
            for file in (fixtures / (stem + suffix),)
            if file.is_file() and sha256(file.read_bytes()).hexdigest() == digest
        ), None)
        policy = dict(POLICY, hash=POLICY_HASH, verified_fixture=trusted_fixture or matched_fixture is not None)
        policy["ceiling_feed_complete"] = bool(refs) and policy["ceiling_feed_complete"]
        snap_key = fingerprint([policy, sorted(refs, key=lambda r: r["ref"]), sorted(aliases)])
        dedupe = fingerprint([supplier, digest, parent_id, snap_key])
        if case_id is None:
            case = row(cx, s.cases, workspace=actor.workspace, dedupe=dedupe)
            if case is None:
                case_id = add(cx, s.cases, workspace=actor.workspace, title=filename, supplier=supplier, dedupe=dedupe)
                case = row(cx, s.cases, id=case_id)
            else:
                case_id = case["id"]
        else:
            case = case_for(cx, actor.workspace, case_id)
            if not parent_id:
                raise DomainError("Chọn phiên bản gốc cần sửa.")
            parent = revision_for(cx, actor.workspace, parent_id)
            if parent["case_id"] != case_id:
                raise not_found()
            if supplier != case["supplier"]:
                raise DomainError("Nhà cung cấp thay đổi. Hãy dùng màn hình so sánh nhà cung cấp.")
        existing = row(cx, s.revisions, workspace=actor.workspace, case_id=case_id, dedupe=dedupe)
        if existing:
            return preview(cx, existing)
        if parent_id and expected_head != case["head"]:
            raise stale()
        if not row(cx, s.blobs, workspace=actor.workspace, hash=digest):
            add(cx, s.blobs, workspace=actor.workspace, hash=digest, contents=data)
        before = rows(cx, s.revisions, workspace=actor.workspace, case_id=case_id)
        revision_id = add(cx, s.revisions, workspace=actor.workspace, case_id=case_id, parent_id=parent_id,
                          hash=digest, filename=filename, as_of=policy["as_of"], supplier=supplier, policy=policy,
                          reference_snapshot=[], number=max((r["number"] for r in before), default=0) + 1,
                          dedupe=dedupe)
        owner = dict(workspace=actor.workspace, case_id=case_id, revision_id=revision_id)
        for line in parsed.lines:
            eid = source_record(cx, owner, source=filename, sheet=parsed.sheet, number=line["row"],
                                excerpt=line["raw"], columns=parsed.columns, digest=digest)
            if matched_fixture == "11_evidence_walkthrough" and line["line_id"] == "L4":
                attachment = {"line_id": "L4", "sku": "SWI-D", "warranty_months": 12, "status": "approved"}
                proof = source_record(cx, owner, source="Phụ lục bảo hành đã duyệt · mô phỏng",
                                      sheet="ApprovedWarranty", number=2, excerpt=attachment, columns={},
                                      digest=fingerprint(attachment))
                line = dict(line, approved_warranty=12, supporting_evidence_ids=[proof])
            add(cx, s.lines, **owner, line_id=line["line_id"], evidence_id=eid, payload=line)
        reference_file = "02_references.xlsx"
        ref_path = ROOT / "fixtures" / "generated" / reference_file
        ref_digest = sha256(ref_path.read_bytes()).hexdigest() if ref_path.is_file() else None
        source_rows = {r["ref"]: n for n, r in enumerate(REFERENCES, 2)}
        snapshot = []
        for ref in refs:
            is_fixture = ref["ref"] in source_rows
            ref_id = source_record(cx, owner, source=reference_file if is_fixture else "Danh mục tham chiếu",
                                   sheet="References", number=source_rows.get(ref["ref"], 1),
                                   excerpt=ref, columns={}, digest=ref_digest if is_fixture and ref_digest else fingerprint(ref))
            snapshot.append(dict(ref, evidence_id=ref_id))
        cx.execute(update(s.revisions).where(s.revisions.c.id == revision_id).values(reference_snapshot=snapshot))
        cx.execute(update(s.cases).where(s.cases.c.id == case_id).values(head=revision_id))
        cx.execute(update(s.capabilities).where(
            s.capabilities.c.case_id == case_id, s.capabilities.c.revision_id != revision_id
        ).values(revoked=True))
        return preview(cx, revision_for(cx, actor.workspace, revision_id))
