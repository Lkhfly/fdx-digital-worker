"""Synthetic FPT orders and traceable Vietnamese market observations."""
from fixtures.generate import write_samples

OBSERVED = "2026-12-20"
GREY, BLUE, RED = "M185-GREY", "M185-BLUE", "M185-RED"
KEYBOARD, HEADSET, MONITOR = "K120-BLACK", "H390-BLACK", "P2422H-BLACK"
CATEGORIES = {GREY: "Chuột", BLUE: "Chuột", RED: "Chuột", KEYBOARD: "Bàn phím",
              HEADSET: "Tai nghe", MONITOR: "Màn hình"}
DISTRIBUTOR = "https://logitech.cms.com.vn/san-pham/chuot-khong-day-m185/"
CATALOGUE = [
    {"id": key, "name": f"Logitech M185 · {label}", "brand": "Logitech", "model": "M185",
     "mpn": mpn, "color": color, "connection": "USB-2.4G", "pack_size": 1,
     "aliases": aliases, "source_url": DISTRIBUTOR}
    for key, label, mpn, color, aliases in (
        (GREY, "Xám", "910-002255", "grey", ["Chuột không dây Logitech M185 xám",
                                           "Logitech M185 Swift Gray", "Mouse M185 xám USB"]),
        (BLUE, "Xanh", "910-002502", "blue", ["Chuột Logitech M185 xanh dương", "Logitech M185 Blue"]),
        (RED, "Đỏ", "910-002503", "red", ["Chuột Logitech M185 đỏ", "Logitech M185 Red"]),
    )
]
CATALOGUE += [
    dict(id=key, name=name, brand=brand, model=model, mpn=f"DEMO-{model}-BK", color="black",
         connection=connection, pack_size=1, warranty_months=warranty, default_quantity_band=band,
         aliases=aliases, source_url=None)
    for key, name, brand, model, connection, warranty, band, aliases in (
        (KEYBOARD, "Bàn phím Logitech K120", "Logitech", "K120", "USB-A", 24, "medium",
         ["Bàn phím có dây Logitech K120", "Logi K120 USB keyboard", "KB K120 văn phòng"]),
        (HEADSET, "Tai nghe Logitech H390", "Logitech", "H390", "USB-A", 24, "medium",
         ["Tai nghe USB Logitech H390", "Logi H390 headset", "H390 tai nghe tổng đài"]),
        (MONITOR, "Màn hình Dell P2422H", "Dell", "P2422H", "HDMI/DisplayPort", 36, "bulk",
         ["Màn hình Dell P2422H 24 inch", "Dell P2422H office monitor", "LCD P2422H 24in"]),
    )
]
UNITS = [
    ("FPT-A", "Đơn vị FPT A", "HN", "Hà Nội", "W1"),
    ("FPT-B", "Đơn vị FPT B", "HCM", "TP. Hồ Chí Minh", "W2"),
    ("FPT-C", "Đơn vị FPT C", "DN", "Đà Nẵng", "W2"),
]
BASE = dict(brand="Logitech", model="M185", mpn="910-002255", color="grey", connection="USB-2.4G",
            pack_size=1, qty=1, unit="EA", warranty_months=36, currency="VND", tax_basis="gross",
            tax_pct=None, condition="new", delivery="standard_region", state="completed", price_type="transaction")
FIELDS = [
    "record_key", "document", "name", "brand", "model", "mpn", "color", "connection", "pack_size",
    "qty", "unit", "warranty_months", "condition", "currency", "unit_price", "tax_basis", "tax_pct",
    "date", "region", "business_unit", "delivery", "state", "source_label", "source_url", "access_date",
    "price_type", "capture", "local_item_code",
]
MASTER_FIELDS = [
    "sku", "category", "name", "brand", "model", "mpn", "color", "connection", "pack_size",
    "warranty_months", "aliases", "source_url",
]
MASTER_SAMPLE = dict(
    sku="HUB-U7-GREY", category="Phụ kiện USB", name="Hub USB-C 7 cổng · xám", brand="FDX Demo",
    model="U7", mpn="DEMO-U7-7G", color="grey", connection="USB-C", pack_size=1,
    warranty_months=12, aliases="Hub USB-C 7 cổng|Cổng mở rộng USB-C U7", source_url="",
)
NAMES = [
    ("Chuột không dây Logitech M185 xám", "LOGI M185 | xám than | USB", "LEDGER HN · Logitech Mouse M185 Grey"),
    ("Logitech M185 Swift Gray", "CHUOT QUANG KHONG DAY M185 XAM", "M185 2.4G Mouse · Grey · Logitech"),
    ("Mouse M185 xám USB", "Logitech M185 – Charcoal / Nano receiver", "Chuột quang LOGI M185 Grey"),
]
PRICES = [
    ((253000, 259000, 265000), (267000, 274000, 281000)),
    ((296000, 301000, 307000), (306000, 315000, 323000)),
    ((273000, 278000, 284000), (284000, 290000, 296000)),
]
ORDERS = [
    dict(BASE, record_key=f"I{u+1}{quarter}{i+1}", document=f"FPT-{u+1}-PO-{quarter}-{i+1:02d}",
         name=NAMES[u][i], mpn=("" if i == 1 else "910 002255" if i == 2 else BASE["mpn"]),
         brand="LOGI" if i == 1 else BASE["brand"], model="m-185" if i == 2 else BASE["model"],
         color=("xám" if i == 1 else "grey"), connection="nano USB 2.4 GHz" if i == 1 else BASE["connection"],
         business_unit=code, region=region, date=f"2026-{8 if quarter == 3 else 11:02d}-{10+i*3:02d}",
         unit_price=price, source_label="Lịch sử mua FPT mô phỏng")
    for u, (code, _, region, _, _workspace) in enumerate(UNITS)
    for quarter, prices in enumerate(PRICES[u], 3)
    for i, price in enumerate(prices)
]
ORDERS += [
    dict(BASE, record_key="I-ALIAS", document="FPT-REVIEW-01", name="M185 không dây cho văn phòng", mpn="",
         brand="", model="", color="", connection="", business_unit="FPT-A", region="HN",
         date="2026-11-24", unit_price=269000, source_label="Phiếu mua thiếu mã mẫu"),
    dict(BASE, record_key="I-CONFLICT", document="FPT-REVIEW-02", name="Logitech M185 ghi xám nhưng tem màu đỏ",
         mpn="910-002255", color="red", business_unit="FPT-A", region="HN",
         date="2026-11-24", unit_price=194000, source_label="Tem sản phẩm mâu thuẫn"),
    dict(BASE, record_key="I-KIT", document="FPT-REVIEW-03", name="Chuột Logitech M185 xám, gói 2",
         pack_size=2, business_unit="FPT-B", region="HCM", date="2026-11-22",
         unit_price=380000, source_label="Phiếu mua theo bộ"),
    dict(BASE, record_key="I-BLUE", document="FPT-REVIEW-04", name="Chuột Logitech M185 xanh dương",
         mpn="910-002502", color="blue", business_unit="FPT-C", region="DN", date="2026-11-21",
         unit_price=185000, source_label="Biến thể khác"),
]

# The prices are synthetic unit prices. Each row is one independent order for one SKU.
# Keep this block after the original mouse examples so their workbook citations stay stable.
VOLUME_SCENARIOS = (
    (GREY, "M", (30, 48, 75), 239000, (0, 23000, 11000), 5000, 3000),
    (KEYBOARD, "S", (8, 14, 19), 218000, (0, 18000, 9000), 6000, 4000),
    (KEYBOARD, "M", (35, 55, 80), 181000, (0, 22000, 10000), 7000, 5000),
    (HEADSET, "M", (28, 48, 70), 487000, (0, 47000, 24000), 13000, 9000),
    (MONITOR, "B", (120, 180, 240), 3380000, (0, 180000, 85000), 55000, 50000),
)

for product_key, band_suffix, quantities, price, regional_offsets, seasonal_delta, price_step in VOLUME_SCENARIOS:
    product = next(p for p in CATALOGUE if p["id"] == product_key)
    for u, (code, _, region, _, _workspace) in enumerate(UNITS):
        for q in (3, 4):
            for i, qty in enumerate(quantities):
                key = f"{product['model']}-{band_suffix}-{u+1}{q}{i+1}"
                ORDERS.append(dict(
                    BASE, record_key=f"I-{key}", document=f"FPT-PO-{key}",
                    name=product["aliases"][(u + i) % len(product["aliases"])],
                    brand=product["brand"], model=product["model"], mpn=product["mpn"] if i != 1 else "",
                    color=product["color"], connection=product["connection"], pack_size=product["pack_size"],
                    qty=qty + u * 2 + (q - 3), warranty_months=product.get("warranty_months", 36),
                    business_unit=code, region=region, date=f"2026-{8 if q == 3 else 11:02d}-{10+i*3:02d}",
                    unit_price=price + regional_offsets[u] + (q - 3) * seasonal_delta + (i - 1) * price_step,
                    source_label="Lịch sử mua FPT mô phỏng",
                ))

# Commercial exceptions exercise the exclusions after identity has been established.
next(order for order in ORDERS if order["record_key"] == "I-K120-M-342").update(
    unit_price=180000, tax_basis="net", tax_pct=10,
)
for parent, suffix, changes in (
    ("I-K120-M-141", "CANCELLED", dict(state="cancelled", unit_price=149000)),
    ("I-H390-M-241", "WARRANTY", dict(warranty_months=12, unit_price=425000)),
    ("I-P2422H-B-341", "TAX", dict(tax_basis="net", unit_price=2600000)),
    ("I-K120-M-341", "PACK", dict(pack_size=10, name="KB K120 văn phòng · bộ 10", unit_price=1950000)),
):
    original = next(order for order in ORDERS if order["record_key"] == parent)
    ORDERS.append(dict(original, record_key=f"I-{suffix}", document=f"FPT-DEMO-{suffix}", **changes))

MARKET = [
    dict(BASE, record_key="M-BCA", document="BCA-M185-2255", name="Logitech M185 xám 910-002255",
         date=OBSERVED, access_date=OBSERVED, region="VN", business_unit="", unit_price=255000, state="listed",
         delivery="hcm_free_else_unknown", source_label="BCA Việt Nam",
         source_url="https://bcavn.com/logitech/chuot-ban-phim/chuot-khong-day-logitech-m185-xam-910-002255-13068.html",
         price_type="listed", capture="Bản trích xuất công khai hiển thị 255.000 đồng có VAT, bảo hành 3 năm, giao miễn phí tại TP.HCM. Kiểm tra lại giá và phụ phí thẻ khi hỏi báo giá."),
    dict(BASE, record_key="M-CN", document="CHINHNHAN-M185-2255", name="Chuột Logitech M185 - Xám (910-002255)",
         date=OBSERVED, access_date=OBSERVED, region="VN", business_unit="", unit_price=223000, state="listed",
         delivery="unknown", source_label="Chính Nhân",
         source_url="https://chinhnhan.vn/mouse-logitech-m185", price_type="promotion",
         capture="Trang niêm yết 223.000 đồng đã gồm VAT, bảo hành 36 tháng, có mức giá gạch ngang 230.000 đồng."),
    dict(BASE, record_key="M-HACOM", document="HACOM-MELO0055", name="Logitech M185 Wireless USB/Xám đen",
         date=OBSERVED, access_date=OBSERVED, region="VN", business_unit="", unit_price=219000, state="listed",
         delivery="national_free", source_label="HACOM", mpn="", color="grey", connection="",
         source_url="https://hacom.vn/mouse-logitech-m185-wireless-blackgrayred", price_type="promotion",
         capture="Trang hiển thị 219.000 đồng gồm VAT cho biến thể xám đen và liệt kê ba mã linh kiện trong thông số chung."),
]


def main():
    from fixtures.generate import OUTPUT
    OUTPUT.mkdir(parents=True, exist_ok=True)
    write_samples("fpt_internal", "FPT_Purchases", ORDERS, FIELDS)
    write_samples("fpt_market", "Market_Observations", MARKET, FIELDS)
    write_samples("fpt_product_master", "Product_Master", [MASTER_SAMPLE], MASTER_FIELDS)
    demo_base = dict(BASE, business_unit="FPT-A", region="HN", date="2026-11-27", unit_price=375000,
                     model="U7", brand="FDX Demo", mpn="DEMO-U7-7G", connection="USB-C",
                     warranty_months=12, local_item_code="USB-HUB-07", source_label="Đơn mua mô phỏng danh mục")
    demo_orders = [
        dict(demo_base, record_key="PO-MASTER-01", document="FPT-MASTER-PO-01", name="Hub USB-C U7 7 cổng"),
        dict(demo_base, record_key="PO-MASTER-02", document="FPT-MASTER-PO-02", name="Phụ kiện bàn làm việc",
             brand="", model="", mpn="", color="", connection=""),
    ]
    write_samples("fpt_master_orders", "FPT_Purchases", demo_orders, FIELDS)


if __name__ == "__main__":
    main()
