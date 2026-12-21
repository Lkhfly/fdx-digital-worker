from collections import Counter
from pathlib import PurePosixPath
import re

from sqlalchemy import select

from fdx.adapters.spreadsheets.reader import read_rows
from fdx.adapters.sqlite import schema as s
from fdx.adapters.sqlite.store import add, now, row, rows
from fdx.application.fpt import catalogue_view, entries, group_workspaces, mapping_key, observation_for, safe_source_url, snapshot
from fdx.domain.identity import identity_code
from fdx.domain.models import DomainError, clean, fingerprint, not_found, stale
from fixtures.fpt import MASTER_FIELDS

SKU = re.compile(r"[A-Z0-9][A-Z0-9._-]{1,39}")
REQUIRED = {"sku", "category", "name", "brand", "model", "mpn", "pack_size", "warranty_months"}


def _parse_row(rules, data, number):
    item = {key: data.get(key, "").strip() for key in MASTER_FIELDS}
    sku = item.pop("sku").upper()
    invalid = (
        not SKU.fullmatch(sku)
        or any(not item[key] for key in REQUIRED - {"sku", "warranty_months"})
        or any(clean(value, 400) != value for value in item.values())
        or any(len(item[key]) > limit for key, limit in (
            ("category", 60), ("name", 140), ("brand", 60), ("model", 60), ("mpn", 40),
            ("color", 40), ("connection", 60),
        ))
        or not identity_code(rules, item["mpn"])
        or (item["source_url"] and not safe_source_url(item["source_url"]))
    )
    if invalid:
        raise DomainError(f"Dòng {number}: kiểm tra mã chuẩn, nhóm hàng, tên, mã hãng và nguồn HTTPS.")
    limits = {"pack_size": (1, 100_000), "warranty_months": (0, 120)}
    for field, (low, high) in limits.items():
        value = item[field]
        if not re.fullmatch(r"[0-9]{1,6}", value) or not low <= int(value) <= high:
            raise DomainError(f"Dòng {number}: quy cách và bảo hành phải là số nguyên theo mẫu.")
        item[field] = int(value)
    aliases = list(dict.fromkeys(value.strip() for value in item["aliases"].split("|") if value.strip()))
    if len(aliases) > 12 or any(len(value) > 120 for value in aliases):
        raise DomainError(f"Dòng {number}: tối đa 12 tên khác, mỗi tên tối đa 120 ký tự.")
    return dict(item, id=sku, aliases=aliases, source_url=item["source_url"] or None)


def stage_products(store, rules, actor, filename, contents):
    actor.require("analyst")
    workbook = read_rows(filename, contents)
    if len(workbook.rows) < 2:
        raise DomainError("Tệp danh mục chưa có sản phẩm.")
    header = [value.strip().lower() for value, _ in workbook.rows[0].values]
    if len(set(header)) != len(header) or set(header) - set(MASTER_FIELDS) or not REQUIRED <= set(header):
        raise DomainError("Tiêu đề khác mẫu danh mục. Hãy tải mẫu XLSX hoặc CSV.")
    filename = clean(PurePosixPath(filename.replace("\\", "/")).name, 120)
    candidates = []
    seen = set()
    for record in workbook.rows[1:]:
        values = [value for value, _ in record.values]
        if any(value.strip() for value in values[len(header):]):
            raise DomainError(f"Dòng {record.row}: có dữ liệu ở cột không có tiêu đề.")
        candidate = _parse_row(rules, dict(zip(header, values)), record.row)
        if candidate["id"] in seen:
            raise DomainError(f"Dòng {record.row}: trùng mã chuẩn {candidate['id']} trong tệp.")
        seen.add(candidate["id"])
        candidates.append((candidate, f"{filename} · {workbook.sheet} · Dòng {record.row}"))
    inserted = 0
    with store.write() as cx:
        for candidate, locator in candidates:
            digest = fingerprint(candidate)
            if row(cx, s.fpt_master_drafts, workspace=actor.workspace, digest=digest):
                continue
            add(cx, s.fpt_master_drafts, workspace=actor.workspace, digest=digest,
                payload=candidate, locator=locator, created_by=actor.id, state="pending")
            inserted += 1
    return dict(inserted=inserted, reused=len(candidates) - inserted)


def decide_product(store, rules, actor, draft_id, approve):
    actor.require("analyst")
    with store.write() as cx:
        draft = row(cx, s.fpt_master_drafts, id=draft_id, workspace=actor.workspace)
        if not draft:
            raise not_found()
        requested = "approved" if approve else "dismissed"
        if draft["state"] == requested:
            return {"state": requested}
        if draft["state"] != "pending":
            raise stale()
        product_id = None
        if approve:
            product = draft["payload"]
            if row(cx, s.fpt_products, sku=product["id"]):
                raise DomainError("Mã chuẩn đã có. Dòng nhập không ghi đè danh mục.", 409)
            part = identity_code(rules, product["mpn"])
            if any(identity_code(rules, known["mpn"]) == part for known in catalogue_view(cx, actor)):
                raise DomainError("Mã hãng đã có trong danh mục. Hãy sử dụng mã chuẩn hiện có.", 409)
            proof = add(cx, s.fpt_sources, workspace=actor.workspace, kind="catalog",
                        label="Danh mục đã duyệt", locator=draft["locator"],
                        digest=fingerprint(["approved_catalog", draft["id"]]),
                        payload=dict(fields=product, url=product["source_url"]))
            product_id = add(cx, s.fpt_products, workspace=actor.workspace, sku=product["id"], source_id=proof,
                             version="import-v1", payload=product)
        cx.execute(s.fpt_master_drafts.update().where(s.fpt_master_drafts.c.id == draft_id).values(
            state=requested, decided_by=actor.id, decided_at=now(), product_id=product_id))
        return {"state": requested}


def save_mapping(store, rules, actor, observation_id, product_id, reason, version):
    actor.require("analyst")
    with store.write() as cx:
        item = observation_for(cx, actor, observation_id)
        key = mapping_key(item)
        if not key:
            raise DomainError("Dòng đơn mua cần có mã hàng nội bộ để lưu liên kết.")
        existing = row(cx, s.fpt_item_mappings, workspace=key[0], business_unit=key[1], code_key=key[2])
        view = snapshot(cx, actor, item, rules)
        if view["review_version"] != version:
            raise stale()
        if view["identity"]["product_id"] != product_id or view["identity"]["status"] not in {"verified", "confirmed"}:
            raise DomainError("Xác minh định danh và xử lý mâu thuẫn trước khi lưu liên kết.", 409)
        master = row(cx, s.fpt_products, sku=product_id)
        if existing:
            if existing["product_id"] != master["id"]:
                raise DomainError("Mã nội bộ đã được liên kết với sản phẩm khác.", 409)
            return view
        add(cx, s.fpt_item_mappings, workspace=key[0], business_unit=key[1], code_key=key[2],
            local_code=item["payload"]["local_item_code"], product_id=master["id"], source_id=item["source_id"],
            approved_by=actor.id, reason=reason)
        return snapshot(cx, actor, item, rules)


def master_view(cx, actor, rules):
    count = Counter(r["identity"]["product_id"] for r in entries(cx, actor, rules) if r["kind"] == "internal")
    product_list = [dict(product, linked_orders=count[product["id"]]) for product in catalogue_view(cx, actor)]
    pending = []
    if actor.role == "analyst":
        pending = [dict(id=draft["id"], product=draft["payload"], locator=draft["locator"])
                   for draft in rows(cx, s.fpt_master_drafts, workspace=actor.workspace, state="pending")]
    return dict(products=product_list, pending=pending)


def master_product(cx, actor, rules, sku):
    product = next((p for p in catalogue_view(cx, actor) if p["id"] == sku), None)
    if product is None:
        raise not_found()
    stored = row(cx, s.fpt_products, sku=sku)
    query = select(s.fpt_item_mappings, s.actors.c.name.label("approver")).join(
        s.actors, s.actors.c.id == s.fpt_item_mappings.c.approved_by
    ).where(s.fpt_item_mappings.c.product_id == stored["id"],
            s.fpt_item_mappings.c.workspace.in_(group_workspaces(cx, actor))).order_by(
                s.fpt_item_mappings.c.business_unit, s.fpt_item_mappings.c.local_code)
    mappings = [{field: item[field] for field in ("business_unit", "local_code", "reason", "source_id", "approver",
                                                  "created_at")} for item in cx.execute(query).mappings()]
    orders = [item for item in entries(cx, actor, rules) if item["kind"] == "internal"
              and item["identity"]["product_id"] == sku]
    return dict(product=product, total_orders=len(orders), orders=orders[:50], mappings=mappings)
