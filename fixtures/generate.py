"""Rebuild synthetic samples with fixed row ordering and workbook metadata."""
import csv
from datetime import datetime
from io import BytesIO
import json
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter

OUTPUT = Path(__file__).resolve().parent / "generated"
AS_OF = "2026-12-01"
CATALOGUE = {
    "LAP-A": ("Máy tính xách tay A", "Laptop A", "RAM16-SSD512"),
    "MON-B": ("Màn hình B", "Monitor B", "24IN-IPS"),
    "CHA-C": ("Ghế C", "Chair C", "ERGO-BASIC"),
    "SWI-D": ("Switch D", "Network switch D", "24PORT-GE"),
}
TERMS = dict(unit="EA", currency="VND", variant="STD", pack_size=1, delivery="standard-HN",
             payment_days=30, site="HN", buyer_bu="BU-A", supplier="S1")
QUOTE_FIELDS = [
    "line_id", "sku", "name", "qty", "unit", "unit_vnd", "tax_basis", "tax_pct", "warranty_months",
    "model", "variant", "spec", "currency", "pack_size", "delivery", "payment_days", "site", "buyer_bu",
    "supplier", "fee_vnd",
]
QUOTE_V1 = [
    dict(TERMS, line_id=f"L{i}", sku=sku, model=sku, name=CATALOGUE[sku][0],
         spec=CATALOGUE[sku][2], qty=qty, unit_vnd=price, tax_basis=tax, tax_pct=rate,
         warranty_months=warranty, fee_vnd=0)
    for i, (sku, qty, price, tax, rate, warranty) in enumerate([
        ("LAP-A", 50, 21600000, "net", 0, 36), ("MON-B", 100, 3300000, "gross", 10, 24),
        ("CHA-C", 80, 2500000, "net", 0, 12), ("SWI-D", 10, 15000000, "net", 0, None),
    ], 1)
]
REFERENCES = [
    dict(TERMS, ref=key, kind=kind, sku=sku, model=sku, spec=CATALOGUE[sku][2], net_vnd=price,
         warranty_months=warranty, qty=qty, as_of=date, valid_to=valid, state="completed" if kind == "history" else "active",
         eligible_suppliers=["S1", "A", "B", "C"] if kind == "ceiling" else ["S1"])
    for key, kind, sku, price, warranty, qty, date, valid in [
        ("C1", "ceiling", "LAP-A", 20000000, 36, 50, "2026-01-01", "2026-12-31"),
        ("P1", "history", "LAP-A", 21500000, 36, 50, "2026-11-08", None),
        ("P2", "history", "MON-B", 3000000, 24, 100, "2026-10-02", None),
        ("P3", "history", "CHA-C", 2300000, 12, 80, "2026-11-15", None),
        ("P4", "history", "SWI-D", 12000000, 12, 10, "2026-11-17", None),
    ]
]
BID_FIELDS = ["bid_key", "bid_parent", "as_of", "valid_to", *QUOTE_FIELDS]
BIDS = [
    dict(QUOTE_V1[0], supplier=supplier, unit_vnd=price, warranty_months=warranty, as_of=AS_OF,
         valid_to="2026-12-31", bid_key=f"{supplier}-1", bid_parent=None)
    for supplier, price, warranty in [("A", 21600000, 36), ("B", 19900000, 36), ("C", 19500000, 12)]
]
PEER_ORDERS = [
    dict(TERMS, order=f"PEER-{i}-{region}", region=region, buyer_bu=bu, sku="LAP-A", model="LAP-A",
         name=CATALOGUE["LAP-A"][i % 2], spec=CATALOGUE["LAP-A"][2], qty=50,
         net_vnd=price, state="completed", as_of=f"2026-0{i+7}-10", warranty_months=36,
         site=region, delivery="normalized-regional-economics")
    for region, bu, prices in [("HN", "BU-A", (20000000, 20200000, 20400000)),
                                ("HCM", "BU-B", (20800000, 21000000, 21200000))]
    for i, price in enumerate(prices)
]
REQUESTS = [
    dict(QUOTE_V1[0], request_id=key, buyer="BUYER-DEMO", qty=qty, as_of=date, state="open",
         source=f"Đề nghị tổng hợp · {key}", revision_of=None, source_copy=key)
    for key, qty, date in [("RQ-01", 30, "2026-11-26"), ("RQ-02", 20, "2026-12-01")]
]


def spell(value):
    return "|".join(value) if isinstance(value, list) else value


def write_samples(stem, sheet, records, fields):
    with (OUTPUT / f"{stem}.csv").open("w", newline="", encoding="utf-8") as output:
        writer = csv.writer(output, lineterminator="\n")
        writer.writerow(fields)
        writer.writerows([spell(r.get(key)) for key in fields] for r in records)
    book = Workbook()
    book.properties.creator = "FDX synthetic demo"
    book.properties.created = datetime(2026, 12, 1)
    book.properties.modified = book.properties.created
    ws = book.active
    ws.title = sheet
    ws.append(fields)
    for cell in ws[1]:
        cell.font = Font(color="FFFFFF", bold=True)
        cell.fill = PatternFill("solid", fgColor="163342")
    for rec in records:
        ws.append([spell(rec.get(key)) for key in fields])
    ws.freeze_panes = "D2"
    ws.auto_filter.ref = ws.dimensions
    for i, key in enumerate(fields, 1):
        ws.column_dimensions[get_column_letter(i)].width = max(14, len(key) + 4, 28 if key == "name" else 0)
    temporary = BytesIO()
    book.save(temporary)
    with ZipFile(temporary) as source, ZipFile(OUTPUT / f"{stem}.xlsx", "w", ZIP_DEFLATED) as target:
        for filename in sorted(source.namelist()):
            data = source.read(filename)
            if filename == "docProps/core.xml":
                import re
                data = re.sub(rb'(<dcterms:modified[^>]*>)[^<]*', rb'\g<1>2026-12-01T00:00:00Z', data)
            info = ZipInfo(filename, (2026, 12, 1, 0, 0, 0))
            target.writestr(info, data, compress_type=ZIP_DEFLATED)


def main():
    OUTPUT.mkdir(exist_ok=True, parents=True)
    write_samples("01_quote_v1", "Quote", QUOTE_V1, QUOTE_FIELDS)
    write_samples("02_references", "References", REFERENCES, list(REFERENCES[0]))
    for i, warranty in [(3, 12), (4, 36)]:
        write_samples(f"0{i}_revision_{warranty}m", "Quote",
                      [*QUOTE_V1[:3], dict(QUOTE_V1[3], warranty_months=warranty)], QUOTE_FIELDS)
    write_samples("05_bids", "Bids", BIDS, BID_FIELDS)
    write_samples("06_peer_orders", "Orders", PEER_ORDERS, list(PEER_ORDERS[0]))
    write_samples("07_bid_tie", "Bids", [dict(BIDS[1], bid_key="B-2", bid_parent="B-1", unit_vnd=21600000)], BID_FIELDS)
    write_samples("08_request_clusters", "Requests", REQUESTS, list(REQUESTS[0]))
    write_samples("09_negative_duplicate", "Quote", [QUOTE_V1[0], QUOTE_V1[0]], QUOTE_FIELDS)
    write_samples("10_negative_terms", "Quote",
                  [dict(QUOTE_V1[0], warranty_months=12, currency="USD", fee_vnd=1000)], QUOTE_FIELDS)
    write_samples("11_evidence_walkthrough", "Quote", [
        QUOTE_V1[0], QUOTE_V1[3], dict(QUOTE_V1[3], line_id="L5"),
        dict(QUOTE_V1[3], line_id="L6", warranty_months=36),
    ], QUOTE_FIELDS)
    expected = {
        "L1": {"status": "above_ceiling", "ref": "C1", "gap_vnd": "80000000", "variance_pct": "8.00", "dat_history_pct": "0.5"},
        "L2": {"status": "within_reference", "ref": "P2", "net_vnd": "3000000", "gap_vnd": "0"},
        "L3": {"status": "history_alert", "ref": "P3", "gap_vnd": "16000000", "variance_pct": "8.70"},
        "L4": {"status": "needs_review", "ref": None, "gap_vnd": None},
    }
    (OUTPUT / "expected.json").write_text(json.dumps(expected, indent=2) + "\n")


if __name__ == "__main__":
    main()
