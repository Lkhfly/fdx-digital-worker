"""Group-scoped FPT product identity and price observations."""
from dataclasses import asdict
from datetime import date
from decimal import Decimal, localcontext
from hashlib import sha256
from pathlib import PurePosixPath
import re
from urllib.parse import urlsplit

from sqlalchemy import select

from fdx.adapters.spreadsheets.reader import read_rows
from fdx.adapters.sqlite import schema as s
from fdx.adapters.sqlite.store import add, row, rows
from fdx.domain.identity import folded, identity_code, resolve
from fdx.domain.market import PERIODS, price_gross, quarter, summarize
from fdx.domain.models import Actor, DomainError, clean, decimal_text, fingerprint, not_found, stale, vnd
from fdx.settings import ROOT
from fixtures.fpt import CATALOGUE, CATEGORIES, FIELDS, MARKET, OBSERVED, ORDERS, UNITS

DB_HEAD = "0003"
POLICY_VERSION = "fpt-price-v2"
SOURCE_DIR = ROOT / "fixtures" / "generated"
UNIT_LABELS = {code: (label, area) for code, label, _region, area, _scope in UNITS}
SCOPES = {code: (region, workspace) for code, _label, region, _area, workspace in UNITS}
SAFE_RECORD = re.compile(r"^[A-Za-z][A-Za-z0-9_-]{0,31}$")
LOCAL_CODE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:/-]{0,63}$")
NUMBERS = ("qty", "pack_size", "unit_price", "tax_pct", "warranty_months")


def safe_source_url(value):
    try:
        url = urlsplit(value)
        return (url.scheme == "https" and bool(url.hostname) and not url.username
                and not url.password and not any(c in value for c in "\r\n\t\\"))
    except ValueError:
        return False


def group_workspaces(cx, actor):
    if actor.role == "analyst":
        return {r["visible_workspace"] for r in rows(cx, s.group_grants, workspace=actor.workspace, actor_id=actor.id)}
    return {actor.workspace}


def get_actor(cx, actor_id, workspace):
    actor = row(cx, s.actors, id=actor_id, workspace=workspace)
    if not actor:
        raise not_found()
    return Actor(**{key: value for key, value in actor.items() if key != "created_at"})


def observation_for(cx, actor, identifier):
    item = row(cx, s.fpt_observations, id=identifier)
    if not item or item["workspace"] not in group_workspaces(cx, actor):
        raise not_found()
    return item


def products(cx):
    return [
        dict(rec["payload"], evidence_id=rec["source_id"], storage_id=rec["id"], version=rec["version"])
        for rec in cx.execute(select(s.fpt_products).order_by(s.fpt_products.c.sku)).mappings()
    ]


def mapping_key(item):
    if item["kind"] != "internal" or not (code := item["payload"].get("local_item_code")):
        return None
    return item["workspace"], item["business_unit"], code.casefold()


def snapshot(cx, actor, item, rules):
    allowed = group_workspaces(cx, actor)
    known = [p for p in products(cx) if row(cx, s.fpt_sources, id=p["evidence_id"])["workspace"] in allowed]
    confirmations = rows(cx, s.fpt_confirmations, observation_id=item["id"], workspace=item["workspace"])
    last = confirmations[-1] if confirmations else None
    selected = row(cx, s.fpt_products, id=last["product_id"]) if last else None
    saved = None
    if key := mapping_key(item):
        saved = row(cx, s.fpt_item_mappings, workspace=key[0], business_unit=key[1], code_key=key[2])
    mapped = next((p["id"] for p in known if saved and p["storage_id"] == saved["product_id"]), None)
    identity = resolve(rules, item["payload"], known, dict(last, product_key=selected["sku"]) if selected else None,
                       mapped_product=mapped)
    revision = last["version"] if last else 0
    return dict(id=item["id"], source_id=item["source_id"], kind=item["kind"], identity=asdict(identity),
                review_version=revision, payload=item["payload"], trusted=item["trusted"], mapped_product=mapped,
                audit=dict(last) if last else None)


def catalogue_view(cx, actor):
    return [dict({key: value for key, value in product.items() if key != "storage_id"},
                 category=product.get("category", CATEGORIES.get(product["id"], "Khác")),
                 default_quantity_band=product.get("default_quantity_band", "single"),
                 warranty_months=product.get("warranty_months", 36))
            for product in products(cx) if row(cx, s.fpt_sources, id=product["evidence_id"])["workspace"]
            in group_workspaces(cx, actor)]


def entries(cx, actor, rules):
    allowed = group_workspaces(cx, actor)
    matches = cx.execute(select(s.fpt_observations).where(
        s.fpt_observations.c.workspace.in_(allowed),
    ).order_by(s.fpt_observations.c.day.desc(), s.fpt_observations.c.record_key)).mappings()
    catalogue = [p for p in products(cx) if row(cx, s.fpt_sources, id=p["evidence_id"])["workspace"] in allowed]
    decisions = {}
    storage = {p["storage_id"]: p["id"] for p in catalogue}
    mappings = {(m["workspace"], m["business_unit"], m["code_key"]): storage[m["product_id"]]
                for m in cx.execute(select(s.fpt_item_mappings).where(
                    s.fpt_item_mappings.c.workspace.in_(allowed))).mappings() if m["product_id"] in storage}
    for choice in cx.execute(select(s.fpt_confirmations).where(s.fpt_confirmations.c.workspace.in_(allowed))
                             .order_by(s.fpt_confirmations.c.version)).mappings():
        if choice["product_id"] in storage:
            decisions[choice["observation_id"]] = dict(choice, product_key=storage[choice["product_id"]])
    output = []
    for item in matches:
        reviewed = decisions.get(item["id"])
        mapped = mappings.get(mapping_key(item))
        result = resolve(rules, item["payload"], catalogue, reviewed, mapped_product=mapped)
        output.append(dict(id=item["id"], source_id=item["source_id"], kind=item["kind"],
                           identity=asdict(result), review_version=reviewed["version"] if reviewed else 0,
                           trusted=item["trusted"], payload=item["payload"], mapped_product=mapped))
    return output


def identity_view(cx, actor, rules, *, query="", status="", kind=""):
    all_items = entries(cx, actor, rules)
    key = folded(rules, query)
    counts = {name: sum(r["identity"]["status"] == name for r in all_items)
              for name in ("verified", "confirmed", "review", "conflict", "unknown")}
    selection = [
        r for r in all_items if (not status or r["identity"]["status"] == status) and (not kind or r["kind"] == kind)
        and (not key or key in folded(rules, " ".join(str(r["payload"].get(k) or "") for k in (
            "name", "mpn", "record_key", "document", "business_unit", "region", "local_item_code"))))
    ]
    priority = {"review": 0, "conflict": 1, "unknown": 2, "confirmed": 3, "verified": 4}
    selection.sort(key=lambda r: priority[r["identity"]["status"]])
    return dict(items=selection[:200], counts=counts, matched=len(selection), total=len(all_items),
                products=catalogue_view(cx, actor))


def benchmark(cx, actor, rules, product_id, period, quantity_band=None):
    product = next((p for p in catalogue_view(cx, actor) if p["id"] == product_id), None)
    if product is None:
        raise not_found()
    records = entries(cx, actor, rules)
    periods = sorted(set(PERIODS) | {quarter(r["payload"]["date"]) for r in records if r["kind"] == "internal"})
    if period not in periods:
        raise DomainError("Chọn kỳ có trong phạm vi đối chiếu.")
    return dict(summarize(records, product, period, quantity_band or product["default_quantity_band"],
                          units=UNIT_LABELS, anchor_day=date.fromisoformat(OBSERVED)),
                periods=periods, policy=POLICY_VERSION)


def source_for(cx, actor, identifier):
    source = row(cx, s.fpt_sources, id=identifier)
    if not source or source["workspace"] not in group_workspaces(cx, actor):
        raise not_found()
    result = {key: source[key] for key in ("id", "kind", "label", "locator", "digest", "payload")}
    if source["kind"] == "internal":
        order = row(cx, s.fpt_observations, source_id=identifier, workspace=source["workspace"])
        if order:
            payload = order["payload"]
            gross = price_gross(payload) if payload["currency"] == "VND" else None
            if gross is not None and payload["qty"] is not None:
                with localcontext() as ctx:
                    ctx.prec = 40
                    result["purchase"] = dict(qty=payload["qty"], unit=payload["unit"], pack_size=payload["pack_size"],
                                              gross_unit_vnd=vnd(gross), gross_total_vnd=vnd(gross * payload["qty"]))
    return result


def store_observation(cx, workspace, kind, payload, *, source, locator, raw, columns, trusted):
    unit = payload.get("business_unit") or ""
    existing = row(cx, s.fpt_observations, workspace=workspace, kind=kind, business_unit=unit,
                   document=payload["document"])
    if existing:
        if any(str(existing["payload"].get(key) or "") != str(payload.get(key) or "") for key in FIELDS):
            raise DomainError(f"Chứng từ {payload['document']} đã có dữ liệu khác.", 409)
        return False
    digest = fingerprint([kind, locator, raw])
    proof = row(cx, s.fpt_sources, workspace=workspace, digest=digest)
    source_id = proof["id"] if proof else add(
        cx, s.fpt_sources, workspace=workspace, kind=kind, label=source, locator=locator,
        digest=digest, payload={"fields": raw, "columns": columns, "capture": payload.get("capture", ""),
                                "access_date": payload.get("access_date"), "url": payload.get("source_url") or None},
    )
    add(cx, s.fpt_observations, workspace=workspace, kind=kind, source_id=source_id, document=payload["document"],
        business_unit=unit, region=payload["region"], day=payload["date"], trusted=trusted, payload=payload,
        record_key=payload["record_key"])
    return True


def seed_fpt(cx, workspaces):
    main = workspaces["W1"]
    for product in CATALOGUE:
        if row(cx, s.fpt_products, sku=product["id"]):
            continue
        public = add(cx, s.fpt_sources, workspace=main, kind="catalog",
                     label="CMS–Logitech · Danh mục Việt Nam" if product["source_url"] else "Danh mục sản phẩm mô phỏng FPT",
                     locator=product["mpn"], digest=fingerprint(product),
                     payload=dict(fields={k: product[k] for k in ("brand", "model", "mpn", "color", "connection", "pack_size")},
                                  url=product["source_url"], access_date=OBSERVED if product["source_url"] else None))
        add(cx, s.fpt_products, workspace=main, sku=product["id"], source_id=public, version="vi-catalogue-v1", payload=product)
    for kind, payloads, file, sheet in (
        ("internal", ORDERS, "fpt_internal.xlsx", "FPT_Purchases"),
        ("market", MARKET, "fpt_market.xlsx", "Market_Observations"),
    ):
        for index, rec in enumerate(payloads, 2):
            payload = {key: rec.get(key) for key in FIELDS}
            workspace = workspaces[SCOPES[payload["business_unit"]][1]] if kind == "internal" else main
            locator = payload["source_url"] if kind == "market" else f"{file} · {sheet} · Dòng {index}"
            store_observation(cx, workspace, kind, payload, source=payload["source_label"], locator=locator,
                              raw=payload, columns={key: col + 1 for col, key in enumerate(FIELDS)}, trusted=True)


def import_prices(store, rules, actor, kind, filename, contents):
    actor.require("analyst")
    if kind not in {"internal", "market"}:
        raise DomainError("Chọn loại dữ liệu nội bộ hoặc thị trường.")
    workbook = read_rows(filename, contents)
    if len(workbook.rows) < 2:
        raise DomainError("Tệp chưa có dòng dữ liệu.")
    header = [value.strip().lower() for value, _ in workbook.rows[0].values]
    mandatory = {"record_key", "document", "name", "qty", "pack_size", "unit", "unit_price", "currency",
                 "tax_basis", "warranty_months", "condition", "region", "date", "state"}
    mandatory |= {"business_unit", "delivery"} if kind == "internal" else {"source_url", "source_label", "access_date", "price_type"}
    if len(set(header)) != len(header) or not mandatory <= set(header) or set(header) - set(FIELDS):
        raise DomainError("Tiêu đề khác mẫu FPT. Tải lại mẫu cùng loại dữ liệu.")
    parsed = []
    for rec in workbook.rows[1:]:
        if any(v.strip() for v, _ in rec.values[len(header):]):
            raise DomainError(f"Dòng {rec.row} có dữ liệu ở cột không có tiêu đề.")
        observed = dict(zip(header, rec.values))
        raw = {name: observed.get(name, ("", False))[0].strip() for name in FIELDS}
        item = {k: v or None for k, v in raw.items()}
        try:
            for field in NUMBERS:
                text, native = observed.get(field, ("", False))
                value = Decimal(text) if text and native else rules.number(text) if text else None
                if value is None and (text or field == "unit_price"):
                    raise ValueError(field)
                if value is not None and (not value.is_finite() or abs(value) > 10**12 or value < 0):
                    raise ValueError(field)
                if field in {"qty", "pack_size", "warranty_months"} and value is not None:
                    if value != value.to_integral_value() or (field != "warranty_months" and value <= 0):
                        raise ValueError(field)
                    item[field] = int(value)
                else:
                    item[field] = decimal_text(value) if value is not None else None
            if (Decimal(item["unit_price"]) <= 0 or item["tax_basis"] not in {"net", "gross"}
                    or (item["tax_pct"] is not None and Decimal(item["tax_pct"]) > 100)):
                raise ValueError("giá hoặc thuế")
            date.fromisoformat(item["date"])
            if not SAFE_RECORD.fullmatch(item["record_key"]) or not item["name"] or not item["document"]:
                raise ValueError("mã dòng, tên hoặc chứng từ")
            if item["local_item_code"] and (kind != "internal" or not LOCAL_CODE.fullmatch(item["local_item_code"])):
                raise ValueError("mã hàng nội bộ")
            if kind == "market":
                date.fromisoformat(item["access_date"])
                if not safe_source_url(item["source_url"]) or not item["source_label"] or item["price_type"] not in {"listed", "promotion"}:
                    raise ValueError("nguồn thị trường")
            elif item["business_unit"] not in SCOPES or item["region"] != SCOPES[item["business_unit"]][0]:
                raise ValueError("đơn vị và vùng")
        except (ValueError, TypeError, ArithmeticError) as exc:
            raise DomainError(f"Dòng {rec.row} có giá trị không hợp lệ. Kiểm tra mã, nguồn, ngày và đơn giá theo mẫu.") from exc
        parsed.append((rec.row, item, raw))
    added = 0
    filename = clean(PurePosixPath(filename.replace("\\", "/")).name, 100)
    with store.write() as cx:
        allowed = group_workspaces(cx, actor)
        for number, item, raw in parsed:
            unit = item["business_unit"]
            target = row(cx, s.workspaces, code=SCOPES[unit][1])["id"] if kind == "internal" else actor.workspace
            if target not in allowed:
                raise DomainError("Chưa được cấp quyền ghi dữ liệu cho đơn vị này.", 403)
            if kind == "internal":
                digest = sha256(contents).hexdigest()
                if not row(cx, s.blobs, workspace=target, hash=digest):
                    add(cx, s.blobs, workspace=target, hash=digest, contents=contents)
            locator = item["source_url"] if kind == "market" else f"{filename} · {workbook.sheet} · Dòng {number}"
            item["source_label"] = item["source_label"] or filename
            added += store_observation(cx, target, kind, item, source=item["source_label"], locator=locator,
                                       raw=raw, columns={key: i+1 for i, key in enumerate(header)}, trusted=False)
    return {"inserted": added, "reused": len(parsed) - added}


def confirm_identity(store, actor, rules, identifier, product_id, part_number, reason, version):
    actor.require("analyst")
    with store.write() as cx:
        item = observation_for(cx, actor, identifier)
        view = snapshot(cx, actor, item, rules)
        if max(0, view["review_version"]) != version:
            raise stale()
        if view["identity"]["status"] not in {"review", "confirmed"}:
            raise DomainError("Cần giải quyết mâu thuẫn hoặc bổ sung căn cứ trước khi xác nhận.", 409)
        choice = next((candidate for candidate in view["identity"]["candidates"]
                       if candidate["product_id"] == product_id and not candidate["conflicts"]), None)
        if not choice or identity_code(rules, part_number) != identity_code(rules, choice["mpn"]):
            raise DomainError("Mã nhà sản xuất phải khớp với chứng từ đã kiểm tra.")
        master = row(cx, s.fpt_products, sku=product_id)
        allowed = group_workspaces(cx, actor)
        if row(cx, s.fpt_sources, id=master["source_id"])["workspace"] not in allowed:
            raise not_found()
        add(cx, s.fpt_confirmations, workspace=item["workspace"], observation_id=item["id"], product_id=master["id"],
            version=version + 1, actor_id=actor.id, source_id=item["source_id"], reason=reason, part_number=part_number)
        return snapshot(cx, actor, item, rules)
