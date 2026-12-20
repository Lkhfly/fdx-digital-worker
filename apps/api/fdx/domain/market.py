from collections import Counter, defaultdict
from datetime import date
from decimal import Decimal, localcontext
from statistics import median
from typing import Literal

from fdx.domain.models import percentage, vnd

PERIODS = ("2026-Q3", "2026-Q4")
MIN_GROUP = 3
QuantityBand = Literal["single", "small", "medium", "bulk"]
QUANTITY_BANDS = (
    ("single", "1 chiếc/đơn", 1, 1),
    ("small", "2–24 chiếc/đơn", 2, 24),
    ("medium", "25–99 chiếc/đơn", 25, 99),
    ("bulk", "100+ chiếc/đơn", 100, None),
)


def quarter(iso_date):
    day = date.fromisoformat(iso_date)
    return f"{day.year}-Q{(day.month - 1) // 3 + 1}"


def price_gross(payload):
    raw = Decimal(payload["unit_price"])
    if payload["tax_basis"] == "gross":
        return raw
    if payload.get("tax_pct") is not None and payload["tax_basis"] == "net":
        with localcontext() as ctx:
            ctx.prec = 40
            return raw * (1 + Decimal(payload["tax_pct"]) / 100)
    return None


def eligibility(payload, minimum, maximum, warranty_months):
    if payload["currency"] != "VND" or payload["unit"] != "EA" or payload["pack_size"] != 1:
        return "price_unit"
    qty = payload["qty"]
    if qty is None or qty < minimum or (maximum is not None and qty > maximum):
        return "price_qty"
    if payload["condition"] != "new":
        return "price_condition"
    if payload["warranty_months"] != warranty_months:
        return "price_warranty"
    if price_gross(payload) is None:
        return "price_tax"
    return None


def summarize(entries, product, period, quantity_band, *, units, anchor_day):
    product_id = product["id"]
    warranty = product.get("warranty_months", 36)
    _, _, minimum, maximum = next(band for band in QUANTITY_BANDS if band[0] == quantity_band)
    grouped, market, excluded, notes = defaultdict(list), [], [], Counter()
    internal_counts = Counter()
    for item in entries:
        resolved, payload = item["identity"], item["payload"]
        matches = resolved["product_id"] == product_id
        candidate = any(c["product_id"] == product_id for c in resolved["candidates"])
        if not (matches or candidate):
            continue
        if item["kind"] == "internal":
            p = quarter(payload["date"])
            if not matches:
                if p == period:
                    internal_counts[resolved["reasons"][0]] += 1
                continue
            reason = eligibility(payload, minimum, maximum, warranty)
            if reason or payload["state"] != "completed":
                if p == period:
                    internal_counts[reason or "price_cancelled"] += 1
                continue
            grouped[(payload["business_unit"], payload["region"], p, payload["delivery"])].append(item)
        else:
            invalid = eligibility(payload, minimum, maximum, warranty) if matches else resolved["reasons"][0]
            age = (anchor_day - date.fromisoformat(payload["access_date"])).days
            if not invalid and (quarter(payload["date"]) != period or not 0 <= age <= 45):
                invalid = "market_outside_period"
            if not invalid and payload["price_type"] != "listed":
                invalid = "market_promotion"
            detail = dict(source_id=item["source_id"], label=payload["source_label"], source_url=payload["source_url"],
                          record_id=item["id"], date=payload["date"], access_date=payload["access_date"],
                          posted_vnd=vnd(price_gross(payload) or Decimal(payload["unit_price"])),
                          delivery=payload["delivery"], capture=payload["capture"], status=invalid or "reference",
                          basis=payload["tax_basis"], qty=payload["qty"])
            (excluded if invalid else market).append(detail)
            if not invalid:
                notes[payload["delivery"]] += 1
    groups, period_totals = [], defaultdict(list)
    period_quantities = Counter()
    for (unit, region, p, delivery), orders in sorted(grouped.items()):
        if delivery != "standard_region" or len(orders) < MIN_GROUP:
            if p == period:
                internal_counts["price_delivery" if delivery != "standard_region" else "market_small_sample"] += len(orders)
            continue
        prices = [price_gross(r["payload"]) for r in orders]
        quantity_units = sum(r["payload"]["qty"] for r in orders)
        period_totals[p].extend(prices)
        period_quantities[p] += quantity_units
        labels = units[unit]
        groups.append(dict(business_unit=unit, business_label=labels[0], region=region, region_label=labels[1],
                           period=p, median_vnd=vnd(median(prices)), count=len(prices), quantity_units=quantity_units,
                           min_vnd=vnd(min(prices)), max_vnd=vnd(max(prices)), source_ids=[r["source_id"] for r in orders]))
    latest = period_totals[period]
    base = median(latest) if latest else None
    market_median = median(Decimal(r["posted_vnd"]) for r in market) if market else None
    gap = base - market_median if base is not None and market_median else None
    current_groups = [g for g in groups if g["period"] == period]
    highest = max(current_groups, key=lambda item: Decimal(item["median_vnd"]), default=None)
    lowest = min(current_groups, key=lambda item: Decimal(item["median_vnd"]), default=None)
    regional_gap = (Decimal(highest["median_vnd"]) - Decimal(lowest["median_vnd"])
                    if highest and lowest and highest != lowest else None)
    return dict(
        period=period, product_id=product_id, basis="gross_vnd_per_ea", day=anchor_day.isoformat(),
        quantity_band=quantity_band, warranty_months=warranty,
        quantity_bands=[dict(id=key, label=label) for key, label, *_ in QUANTITY_BANDS],
        groups=groups, trend=[dict(period=p, count=len(prices), quantity_units=period_quantities[p], median_vnd=vnd(median(prices)))
                              for p, prices in sorted(period_totals.items()) if prices],
        internal_median_vnd=vnd(base) if base is not None else None, internal_count=len(latest),
        internal_quantity_units=period_quantities[period],
        market_median_vnd=vnd(market_median) if market_median is not None else None, market_count=len(market),
        market_gap_vnd=vnd(gap) if gap is not None else None,
        market_gap_pct=percentage(gap * 100 / market_median) if gap is not None else None,
        regional_gap_vnd=vnd(regional_gap) if regional_gap is not None else None,
        lowest=lowest, highest=highest, market=market, excluded_market=excluded,
        internal_exclusions=dict(internal_counts), market_delivery_variants=list(notes),
        opportunity=bool(gap and gap > 0), market_total_comparable=False,
    )
