const number = new Intl.NumberFormat('vi-VN', { maximumFractionDigits: 2 })
export const amount = (value?: number | string | null) => value == null ? '—' : number.format(Number(value))
export const currency = (value?: number | string | null) => value == null ? '—' : amount(value) + ' ₫'
export function percent(value?: number | string | null) {
  if (value == null) return '—'
  const digits = Math.min(2, String(value).split('.')[1]?.length || 0)
  const localized = new Intl.NumberFormat('vi-VN', { minimumFractionDigits: digits, maximumFractionDigits: 2 })
  return (Number(value) > 0 ? '+' : '') + localized.format(Number(value)) + '%'
}
export const day = (value: string) => value.slice(0, 10).split('-').reverse().join('/')
export const stamp = (value: string) => new Intl.DateTimeFormat('vi-VN', {
  dateStyle: 'short', timeStyle: 'short', timeZone: 'Asia/Ho_Chi_Minh',
}).format(new Date(value))

export const statusLabels: Record<string, string> = {
  above_ceiling: 'Vượt giá trần', history_alert: 'Cao hơn lịch sử',
  needs_review: 'Cần xác minh', within_reference: 'Trong tham chiếu',
  completed: 'Hoàn tất', manual_review: 'Cần xem thủ công', cancelled: 'Đã hủy', failed: 'Lỗi',
  queued: 'Đang xếp hàng', running: 'Đang xử lý',
}
export const roleLabels: Record<string, string> = { buyer: 'Người mua', reviewer: 'Người duyệt', analyst: 'Chuyên viên phân tích' }
export const toolLabels: Record<string, string> = {
  get_product_record: 'Đọc tên và mã trên nguồn', get_identity_candidates: 'Đọc ứng viên trong danh mục',
  get_line: 'Đọc dòng báo giá', get_contract_terms: 'Đọc điều khoản hợp đồng',
  get_purchase_history: 'Đọc lịch sử mua', get_price_breakdown: 'Đọc phép tính giá',
}
export const terms: Record<string, string> = {
  line_id: 'Mã dòng', sku: 'Mã sản phẩm', name: 'Tên sản phẩm', qty: 'Số lượng', unit: 'Đơn vị',
  unit_vnd: 'Đơn giá gốc', tax_basis: 'Cơ sở thuế', tax_pct: 'Thuế suất',
  warranty_months: 'Bảo hành (tháng)', currency: 'Tiền tệ', fee_vnd: 'Phí bổ sung', net_vnd: 'Đơn giá thuần',
  ref: 'Mã tham chiếu', as_of: 'Ngày tham chiếu', valid_to: 'Hiệu lực đến',
  delivery: 'Giao hàng', payment_days: 'Thanh toán (ngày)', site: 'Điểm nhận', eligible_suppliers: 'Nhà cung cấp áp dụng',
  variant: 'Biến thể', model: 'Mã mẫu', spec: 'Quy cách', pack_size: 'Số chiếc mỗi gói', supplier: 'Nhà cung cấp',
  buyer_bu: 'Đơn vị mua', kind: 'Loại tham chiếu', state: 'Trạng thái nguồn',
  bid_key: 'Mã báo giá', bid_parent: 'Báo giá gốc',
}
export const reasonLabels: Record<string, string> = {
  ceiling_excess: 'Đủ điều kiện áp dụng giá trần', history_above_threshold: 'Tăng trên ngưỡng 5%',
  within_reference: 'Giá thuần trong tham chiếu', missing_warranty: 'Chưa có thời hạn bảo hành',
  no_comparable_reference: 'Chưa có tham chiếu cùng điều kiện', different_warranty: 'Khác thời hạn bảo hành',
  conflicting_ceilings: 'Giá trần đang mâu thuẫn', conflicting_history: 'Giá lịch sử cùng ngày mâu thuẫn',
  contract_feed_uncertain: 'Nguồn hợp đồng chưa đầy đủ', supplier_ineligible: 'Nhà cung cấp ngoài phạm vi',
  below_tier: 'Chưa đạt bậc số lượng', different_quantity: 'Số lượng không tương đương',
  unsupported_currency: 'Tiền tệ chưa hỗ trợ', additional_fee: 'Có phí bổ sung cần kiểm tra',
  missing_tax_basis: 'Thiếu căn cứ thuế', unsupported_pack: 'Chưa có quy đổi đóng gói', different_delivery: 'Khác điều kiện giao',
  basket_incomplete: 'Thiếu hoặc thừa mặt hàng trong rổ', expired_offer: 'Báo giá đã hết hạn',
  future_offer: 'Báo giá sau ngày đối chiếu', basket_missing: 'Chưa có LAP-A trong hồ sơ',
  unknown_identity: 'Chưa xác nhận mã sản phẩm', ambiguous_alias: 'Tên trùng nhiều sản phẩm',
  conflicting_identity: 'Mã và tên sản phẩm xung đột', incompatible_spec: 'Khác cấu hình hoặc biến thể',
  expired_contract: 'Hợp đồng hết hiệu lực', future_reference: 'Tham chiếu sau ngày đối chiếu',
  inactive_history: 'Đơn mua chưa hoàn tất hoặc quá kỳ', reference_terms_missing: 'Thiếu điều khoản tham chiếu',
  alias_not_unique: 'Tên chưa xác nhận', incompatible_terms: 'Điều kiện khác nhau',
  outside_period: 'Ngoài kỳ hoặc chưa hoàn tất', duplicate_order: 'Đơn trùng', suppressed_group: 'Nhóm thiếu mẫu',
  warranty_already_provided: 'Bằng chứng bảo hành đã có', processing_error: 'Lỗi xử lý',
  model_timeout: 'Mô hình hết thời gian', provider_not_configured: 'Chưa cấu hình nhà cung cấp',
  round_trip_missing: 'Thiếu lượt trả về từ nguồn', unsupported_citation: 'Trích dẫn không đủ căn cứ',
  superseded_revision: 'Phiên bản đã được thay thế', invalid_finding_json: 'Kết quả không đúng cấu trúc',
  dsh_unavailable: 'DeepSeek Harness chưa sẵn sàng',
}
export function reason(code?: string | null) {
  if (!code) return '—'
  if (reasonLabels[code]) return reasonLabels[code]
  for (const [key, label] of [['missing_', 'Thiếu'], ['invalid_', 'Không hợp lệ'], ['ambiguous_', 'Dấu số chưa rõ'], ['different_', 'Khác']]) {
    if (code.startsWith(key)) return label + ' · ' + (terms[code.slice(key.length)] || 'Điều khoản')
  }
  return 'Cần kiểm tra · ' + code
}
