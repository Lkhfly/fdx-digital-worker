# FPT product identity and market evidence

## Product identity

The initial catalogue covers grey, blue and red Logitech M185 variants sold under different manufacturer part numbers in Vietnam. A purchase may say “Logitech M185 Swift Gray”, “CHUOT QUANG KHONG DAY M185 XAM” or use an accounting abbreviation. Candidate retrieval uses Dat's normalization and line-matching primitives. The verifier checks manufacturer, model, variant, connection and pack contents. It can verify a manufacturer part number or an unambiguous complete specification. An alias or similarity score alone produces a review candidate. A conflicting part attribute excludes the record from the price comparison. [CMS–Logitech Vietnam product catalogue](https://logitech.cms.com.vn/san-pham/chuot-khong-day-m185/)

The internal examples have 116 rows across three synthetic FPT units in Hà Nội, TP. Hồ Chí Minh and Đà Nẵng. They retain the 22 original mouse rows, add 90 volume orders for the M185 grey mouse, K120 keyboard, H390 headset and P2422H monitor, and include four additional exceptions for cancelled orders, shorter warranty, missing VAT and a pack mismatch. Additional catalogue entries use simulated `DEMO-` part codes with labelled local catalogue evidence. The evidence view keeps the entered label, explicit fields, source sheet or URL, source fingerprint and, where supported, VAT-inclusive unit and line totals. A human confirmation records the checked manufacturer part, supporting source, reason and version. The isolated DSH identity skill receives the assigned trusted synthetic or public observation and scoped candidates. Its output remains a recommendation.

## Quantity and price comparisons

The price screens compare orders in one size band at a time. The options are 1, 2–24, 25–99 and 100+ units per order. Each order contributes one unit price to the median. The sum of units is displayed separately. The benchmark checks product-specific warranty, VAT, condition and delivery rules, and requires three completed comparable orders in each region and period group. For Q4, nine K120 orders in the 25–99 band cover 537 units at a ₫198,000 median. The 2–24 band median is ₫233,000. A single-unit public M185 listing is excluded when the 25–99 band is selected. Public reference observations cover the M185 example.

## Public listings reviewed on 2026-12-20

- **BCA Việt Nam.** The public page excerpt identifies 910-002255 and lists 255,000 VND including VAT and a three-year warranty. Delivery terms differ by location and card payments may include a surcharge. The benchmark uses the listed merchandise price as a directional reference. [BCA product listing](https://bcavn.com/logitech/chuot-ban-phim/chuot-khong-day-logitech-m185-xam-910-002255-13068.html)
- **Chính Nhân.** The public excerpt identifies the same part and shows a discounted VAT-inclusive list price. The benchmark excludes promotions from its reference calculation and retains the source for inspection. [Chính Nhân product listing](https://chinhnhan.vn/mouse-logitech-m185)
- **HACOM.** The grey product page groups multiple manufacturer codes under its shared specifications and shows promotional pricing. The recorded observation keeps the variant-specific part unresolved and is excluded from the benchmark. [HACOM product listing](https://hacom.vn/mouse-logitech-m185-wireless-blackgrayred)

The review date records when the listing evidence was consulted. The published prices and terms can change. Web excerpts may be cached, so the app shows the listing date of observation and uses it for a follow-up request. The synthetic unit purchases and external listings support a VAT-inclusive merchandise comparison. They do not establish a delivered commercial total.

## Import fields

Use `fpt_internal.xlsx` or `fpt_market.xlsx` from the app for the exact allowed columns. Internal imports identify the business unit, region, purchase document, transaction date, unit, pack size, quantity, VAT basis, price, condition and warranty. Use synthetic internal records in this demo. Market imports also require an HTTPS source URL, source name, date of consultation and a listed or promotional price type. Imports preserve source excerpts, reject conflicting duplicate documents and keep purchase and market evidence separate.

## Maintaining the product master

In **Định danh sản phẩm → Danh mục sản phẩm chuẩn**, view the six starting entries in four categories and open a product to trace its source, alternate names, approved item codes, and matching orders. Use `fpt_product_master.xlsx` to prepare additions. The analyst checks the proposed SKU, part number and product attributes before each row enters the active catalogue. Existing SKUs and manufacturer part numbers are protected from duplicate approval.

For the walkthrough, approve **HUB-U7-GREY** and upload `fpt_master_orders.xlsx` through the purchase import. Open **PO-MASTER-01** and record the evidence for mapping **FPT-A / USB-HUB-07** to the new SKU. The same code on **PO-MASTER-02** is then resolved from the mapping even though the second PO uses a generic description. The business unit and existing identity checks still apply. The optional `local_item_code` column should be stored as text so Excel preserves leading zeroes.
