from collections import defaultdict
from datetime import date
from decimal import Decimal
from hashlib import sha256
from pathlib import PurePosixPath
import re

from fdx.adapters.sqlite import schema as s
from fdx.adapters.sqlite.store import add, row, rows, uid
from fdx.application.cases import aliases_for, case_for, revision_for, source_record
from fdx.application.intake import parse_quote
from fdx.application.revisions import revision_lines
from fdx.domain.eligibility import COMPARABLE, reason
from fdx.domain.models import DomainError, clean, decimal_text, fingerprint, stale, vnd
from fdx.domain.pricing import net_price

SAFE_KEY = re.compile(r"[A-Za-z0-9_.-]{1,32}")


def import_bids(store, rules, actor, case_id, filename, data):
    actor.require("buyer")
    filename = clean(PurePosixPath(filename.replace("\\", "/")).name, 160)
    with store.read() as cx:
        case = case_for(cx, actor.workspace, case_id)
        aliases = aliases_for(cx, actor.workspace)
    parsed = parse_quote(rules, filename, data, aliases, bids=True)
    groups = defaultdict(list)
    for line in parsed.lines:
        supplier, key = line.get("supplier", ""), line.get("bid_key", "")
        if not SAFE_KEY.fullmatch(supplier) or not SAFE_KEY.fullmatch(key):
            raise DomainError(f"Dòng {line['row']}: mã nhà cung cấp hoặc mã báo giá không hợp lệ.")
        groups[supplier, key].append(line)
    digest = sha256(data).hexdigest()
    inserted, reused = [], []
    with store.write() as cx:
        current_case = case_for(cx, actor.workspace, case_id)
        if current_case["head"] != case["head"]:
            raise stale()
        rev_id = case["head"]
        owner = dict(workspace=actor.workspace, case_id=case_id, revision_id=rev_id)
        if not row(cx, s.blobs, workspace=actor.workspace, hash=digest):
            add(cx, s.blobs, workspace=actor.workspace, hash=digest, contents=data)
        for (supplier, key), lines in groups.items():
            first = lines[0]
            for name in ("bid_parent", "as_of", "valid_to", "currency"):
                if any(item.get(name) != first.get(name) for item in lines):
                    raise DomainError(f"Báo giá {key}: các dòng có {name} khác nhau.")
            try:
                if date.fromisoformat(first["valid_to"]) < date.fromisoformat(first["as_of"]):
                    raise ValueError
            except (KeyError, ValueError) as exc:
                raise DomainError(f"Báo giá {key}: dùng ngày hợp lệ theo mẫu YYYY-MM-DD.") from exc
            version_hash = fingerprint([line["raw"] for line in lines])
            existing = row(cx, s.bids, workspace=actor.workspace, case_id=case_id, supplier=supplier, bid_key=key)
            if existing and existing["payload"]["fingerprint"] == version_hash:
                reused.append(key)
                continue
            if existing:
                raise DomainError(f"Mã báo giá {key} đã tồn tại. Tạo mã phiên bản mới.", 409)
            active = row(cx, s.bids, workspace=actor.workspace, case_id=case_id, supplier=supplier, superseded_by=None)
            parent = first.get("bid_parent")
            if (active and parent != active["bid_key"]) or (parent and not active):
                raise DomainError(f"Báo giá {key}: phiên bản gốc không còn hiện hành.", 409)
            ids = [
                source_record(cx, owner, source=filename, sheet=parsed.sheet, number=line["row"],
                              excerpt=line["raw"], columns=parsed.columns, digest=digest)
                for line in lines
            ]
            identifier = uid()
            payload = dict(id=identifier, supplier=supplier, bid_key=key, as_of=first["as_of"], valid_to=first["valid_to"],
                           currency=first["currency"], delivery=first["delivery"], payment=first["payment_days"],
                           lines=lines, fingerprint=version_hash)
            add(cx, s.bids, **owner, id=identifier, supplier=supplier, bid_key=key, evidence_ids=ids, payload=payload)
            if active:
                cx.execute(s.bids.update().where(s.bids.c.id == active["id"]).values(superseded_by=identifier))
            inserted.append(key)
    return {"added": inserted, "reused": reused}


def bid_eligibility(request, bid, day):
    if date.fromisoformat(bid["as_of"]) > day:
        return "future_offer"
    if date.fromisoformat(bid["valid_to"]) < day:
        return "expired_offer"
    wanted, offered = {line["sku"]: line for line in request}, {line["sku"]: line for line in bid["lines"]}
    if (len(wanted) != len(request) or len(offered) != len(bid["lines"]) or not wanted.keys() <= offered.keys()
            or wanted.keys() != offered.keys()):
        return "basket_incomplete"
    if bid["currency"] != "VND":
        return "unsupported_currency"
    for sku, line in offered.items():
        right = wanted[sku]
        if line.get("issues"):
            return line["issues"][0]
        if line["qty"] != right["qty"]:
            return "different_quantity"
        for field in COMPARABLE:
            if str(line.get(field)).casefold() != str(right.get(field)).casefold():
                return "different_warranty" if field == "warranty_months" else "different_" + field
    return None


def comparison(cx, rules, workspace, case_id):
    case = case_for(cx, workspace, case_id)
    revision = revision_for(cx, workspace, case["head"])
    basket = [line["payload"] for line in revision_lines(cx, revision).values() if line["payload"]["sku"] == "LAP-A"]
    day = date.fromisoformat(revision["as_of"])
    current, excluded, superseded = [], [], []
    for record in rows(cx, s.bids, workspace=workspace, case_id=case_id):
        bid = record["payload"]
        summary = dict(id=record["id"], supplier=record["supplier"], bid_key=record["bid_key"],
                       evidence_ids=record["evidence_ids"], warranty_months=bid["lines"][0]["warranty_months"],
                       unit_price=bid["lines"][0]["unit_vnd"])
        if record["superseded_by"]:
            superseded.append(dict(summary, superseded_by=record["superseded_by"]))
            continue
        why = bid_eligibility(basket, bid, day) if basket else "basket_missing"
        if why:
            excluded.append(dict(summary, reason=why))
            continue
        lines = [dict(line, net_vnd=decimal_text(net_price(line))) for line in bid["lines"]]
        current.append(dict(bid, lines=lines, summary=summary))
    dat = rules.compare_bids(basket, current, as_of=day) if current else None
    values = dat["totals"] if dat else {}
    ranking = []
    for bid in current:
        total = values[bid["id"]]
        covered = []
        for ref in revision["reference_snapshot"]:
            for line in bid["lines"]:
                if ref["kind"] == "ceiling" and line["sku"] == ref["sku"] and not reason(
                    line, ref, day, rules.window_start(day, revision["policy"]["history_years"]), revision["policy"]
                ):
                    covered.append(ref["ref"])
        ranking.append(dict(bid["summary"], total_vnd=vnd(Decimal(total)), ceiling_refs=sorted(set(covered))))
    ranking.sort(key=lambda r: (Decimal(values[r["id"]]), r["supplier"]))
    tied = len(ranking) > 1 and Decimal(values[ranking[0]["id"]]) == Decimal(values[ranking[1]["id"]])
    a = next((r for r in ranking if r["supplier"] == "A"), None)
    difference = vnd(Decimal(values[a["id"]]) - Decimal(values[ranking[0]["id"]])) if a and ranking else None
    return dict(request=[{k: item[k] for k in ("sku", "name", "qty", "unit", "warranty_months")} for item in basket],
                ranking=ranking, excluded=excluded, superseded=superseded, tie=tied,
                lowest_quote_id=dat["lowest_quote_id"] if dat else None, difference_to_a_vnd=difference,
                dat_table=dat)
