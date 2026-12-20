# Từ điển dữ liệu mô phỏng

Ngày đối chiếu 01/12/2026, múi giờ Asia/Ho_Chi_Minh. Tất cả số tiền đơn vị là VND/EA trừ ca thử lỗi được đánh dấu. Dữ liệu dùng để trình diễn.

| Cột | Ý nghĩa |
| --- | --- |
| line_id, sku, name | Mã dòng, mã sản phẩm và tên hiển thị |
| model, variant, spec, unit, pack_size | Mã mẫu, biến thể, quy cách, đơn vị và số chiếc mỗi gói |
| qty | Số lượng. Trong hợp đồng là bậc số lượng tối thiểu |
| unit_vnd, tax_basis, tax_pct | Đơn giá báo, đã hoặc chưa có thuế (`gross`/`net`), phần trăm thuế khi áp dụng |
| warranty_months | Thời hạn bảo hành. Ô trống là chưa xác nhận |
| delivery, payment_days, site, buyer_bu | Điều kiện giao, kỳ hạn thanh toán, điểm nhận và đơn vị mua |
| supplier, eligible_suppliers | Nhà cung cấp và danh sách đủ điều kiện, nếu có |
| currency, fee_vnd | Tiền tệ và phí bổ sung |
| ref, kind, net_vnd | Mã tham chiếu, giá trần hay đơn quá khứ và đơn giá thuần |
| as_of, valid_to, state | Ngày phát hành hoặc mua, hạn hiệu lực và tình trạng |
| bid_key, bid_parent | Mã báo giá và phiên bản được thay thế |
| region, order | Vùng và mã đơn dùng tính tổng hợp |
| request_id, revision_of, source_copy | Mã đề nghị, phiên bản gốc và mã nguồn sao chép |

Tệp 01 là báo giá gốc. Tệp 03 và 04 thay thời hạn bảo hành ở L4. Tệp 05 là ba báo giá cạnh tranh. Tệp 07 cập nhật nhà cung cấp B để kiểm tra trường hợp đồng hạng. Tệp 02, 06 và 08 minh họa dữ liệu đã được hệ thống cấp quyền. Các tệp 09 và 10 dùng thử lỗi. Mỗi tệp XLSX có tệp CSV UTF-8 tương ứng.
