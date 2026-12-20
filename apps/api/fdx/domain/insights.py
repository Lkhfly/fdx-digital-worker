from collections import Counter, defaultdict
from datetime import date, timedelta
from decimal import Decimal
from statistics import median

from fdx.adapters.sqlite import schema as s
from fdx.adapters.sqlite.store import rows
from fdx.domain.models import percentage, vnd
from fdx.domain.policy import POLICY
from fixtures.generate import CATALOGUE


def regional(rules, items, aliases, policy):
    start, end = date(2026, 7, 1), date(2026, 9, 30)
    counted, groups, excluded = set(), defaultdict(list), Counter()
    for item in items:
        label = rules.norm(item["name"])
        candidates = {sku for text, sku in aliases if rules.norm(text) == label}
        if candidates != {"LAP-A"}:
            excluded["alias_not_unique"] += 1
        elif (item["sku"], item["model"], item["variant"], item["spec"], item["unit"], item["currency"],
              item["pack_size"], item["warranty_months"], item["payment_days"], item["qty"]) != (
                  "LAP-A", "LAP-A", "STD", CATALOGUE["LAP-A"][2], "EA", "VND", 1, 36, 30, 50):
            excluded["incompatible_terms"] += 1
        elif item["state"] != "completed" or not start <= date.fromisoformat(item["as_of"]) <= end:
            excluded["outside_period"] += 1
        elif item["delivery"] != "normalized-regional-economics":
            excluded["different_delivery"] += 1
        elif item["order"] in counted:
            excluded["duplicate_order"] += 1
        else:
            counted.add(item["order"])
            groups[item["region"]].append(Decimal(item["net_vnd"]))
    aggregates, minimum = {}, policy["group_min_orders"]
    for region, prices in groups.items():
        if len(prices) < minimum:
            excluded["suppressed_group"] += 1
        else:
            aggregates[region] = dict(region=region, median_vnd=vnd(median(prices)), count=len(prices), unit="EA")
    difference = percent = None
    if {"HN", "HCM"} <= aggregates.keys():
        hn, hcm = (median(groups[key]) for key in ("HN", "HCM"))
        difference, percent = vnd(hcm - hn), percentage((hcm - hn) * 100 / hn)
    return dict(period=policy["group_period"], sku="LAP-A", areas=list(aggregates.values()),
                exclusions=dict(excluded), difference_vnd=difference, difference_pct=percent, minimum=minimum)


def benchmarks(cx, rules, actor):
    actor.require("analyst")
    grants = rows(cx, s.group_grants, workspace=actor.workspace, actor_id=actor.id)
    orders, aliases = [], set()
    for grant in grants:
        ws = grant["visible_workspace"]
        orders.extend(record["payload"] for record in rows(cx, s.group_orders, workspace=ws))
        aliases.update((a["label"], a["sku"]) for a in rows(cx, s.aliases, workspace=ws, version="catalogue-v1"))
    return regional(rules, orders, aliases, POLICY)


def group_requests(items, policy):
    groups, seen, copies = defaultdict(list), set(), set()
    for item in items:
        key = item["request_id"]
        if (key in seen or item["source_copy"] in copies or item["state"] != "open" or item.get("revision_of")
                or item["sku"] != policy["tier_sku"] or not 0 < Decimal(item["qty"]) < policy["tier_minimum"]):
            continue
        seen.add(key)
        copies.add(item["source_copy"])
        identity = tuple(item[k] for k in ("buyer", "supplier", "sku", "variant", "spec", "unit", "site", "delivery", "currency"))
        groups[identity].append(item)
    alerts, emitted = [], set()
    limit = timedelta(days=policy["cluster_window_days"])
    for ordered in groups.values():
        ordered.sort(key=lambda item: (item["as_of"], item["request_id"]))
        for i, left in enumerate(ordered):
            start = date.fromisoformat(left["as_of"])
            window = [r for r in ordered[i:] if date.fromisoformat(r["as_of"]) - start <= limit]
            qty = sum(Decimal(r["qty"]) for r in window)
            ids = frozenset(r["request_id"] for r in window)
            if qty < policy["tier_minimum"] or len(ids) < 2 or any(ids <= found for found in emitted):
                continue
            emitted.add(ids)
            alerts.append(dict(
                sku=left["sku"], supplier=left["supplier"], quantity=int(qty), minimum=policy["tier_minimum"],
                window_days=policy["cluster_window_days"],
                items=[{k: r[k] for k in ("request_id", "qty", "as_of", "source", "unit_vnd")} for r in window],
                reason="pooling_not_confirmed",
            ))
    return alerts


def clusters(cx, actor):
    actor.require("buyer", "analyst", "reviewer")
    return group_requests([r["payload"] for r in rows(cx, s.requests, workspace=actor.workspace)], POLICY)
