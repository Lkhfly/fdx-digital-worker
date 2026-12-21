export type Candidate = {
  product_id: string; name: string; mpn: string; color: string; connection: string
  pack_size: number; evidence_id: string; matching: string[]; conflicts: string[]
}
export type Product = {
  id: string; name: string; model: string; mpn: string; color: string; evidence_id: string; aliases: string[]
  default_quantity_band: QuantityBand; warranty_months: number; category: string; brand: string
  connection: string; pack_size: number
}
export type QuantityBand = 'single' | 'small' | 'medium' | 'bulk'
export const quantityLabels: Record<QuantityBand, string> = {
  single: '1 chiếc/đơn', small: '2–24 chiếc/đơn', medium: '25–99 chiếc/đơn', bulk: '100+ chiếc/đơn',
}
export type ProductRecord = {
  id: string; kind: 'internal' | 'market'; source_id: string; review_version: number; trusted: boolean
  mapped_product: string | null
  identity: { status: 'verified' | 'confirmed' | 'review' | 'conflict' | 'unknown'; product_id: string | null; reasons: string[]; candidates: Candidate[] }
  payload: { record_key: string; document: string; name: string; brand: string | null; mpn: string | null; model: string | null
    warranty_months: number; business_unit: string; region: string; date: string; source_label: string; local_item_code?: string | null }
}
export type Identities = { items: ProductRecord[]; counts: Record<string, number>; matched: number; total: number; products: Product[] }
export type PurchaseGroup = {
  business_unit: string; business_label: string; region: string; region_label: string; period: string
  median_vnd: string; count: number; quantity_units: number; min_vnd: string; max_vnd: string; source_ids: string[]
}
export type MarketQuote = {
  record_id: string; source_id: string; label: string; source_url: string; date: string; access_date: string; capture: string
  posted_vnd: string; delivery: string; status: string; basis: string; qty: number | null
}
export type Benchmark = {
  period: string; periods: string[]; policy: string; day: string; product_id: string; basis: string
  quantity_band: QuantityBand; warranty_months: number
  groups: PurchaseGroup[]; trend: { period: string; count: number; quantity_units: number; median_vnd: string }[]
  internal_count: number; internal_quantity_units: number; internal_median_vnd: string | null
  market_count: number; market_median_vnd: string | null
  market_gap_vnd: string | null; market_gap_pct: string | null; regional_gap_vnd: string | null
  highest: PurchaseGroup | null; lowest: PurchaseGroup | null
  market: MarketQuote[]; excluded_market: MarketQuote[]; internal_exclusions: Record<string, number>
  opportunity: boolean; market_total_comparable: boolean
}
export type FptSource = {
  id: string; kind: string; label: string; locator: string; digest: string
  purchase?: { qty: number; unit: string | null; pack_size: number | null; gross_unit_vnd: string; gross_total_vnd: string }
  payload: { fields: Record<string, unknown>; columns?: Record<string, number>; capture?: string; url?: string; access_date?: string }
}
export const identityLabels: Record<string, string> = {
  verified: 'Đã định danh', confirmed: 'Đã xác nhận', review: 'Cần xác nhận', conflict: 'Mâu thuẫn', unknown: 'Chưa có ứng viên',
}
export const fptReasons: Record<string, string> = {
  manufacturer_part: 'Mã nhà sản xuất trùng khớp', complete_specification: 'Cùng hãng, mẫu và cấu hình',
  analyst_confirmed_part: 'Chuyên viên đã xác nhận mã hãng', identity_conflict: 'Thông tin nhận dạng không nhất quán',
  approved_local_code: 'Khớp theo mã nội bộ đã được duyệt',
  local_mapping_conflict: 'Mã nội bộ đã lưu mâu thuẫn với thông tin trên chứng từ',
  identity_ambiguous: 'Có nhiều biến thể cùng tên', identity_incomplete: 'Thiếu thuộc tính để xác nhận',
  identity_unknown: 'Chưa có ứng viên trong danh mục', price_unit: 'Khác tiền tệ, đơn vị hoặc đóng gói',
  price_qty: 'Khác quy mô đơn', price_condition: 'Khác tình trạng sản phẩm', price_warranty: 'Khác thời hạn bảo hành',
  price_tax: 'Thiếu cơ sở VAT', price_cancelled: 'Đơn chưa hoàn tất', price_delivery: 'Điều kiện giao khác nhau',
  market_small_sample: 'Nhóm có ít hơn 3 đơn', market_outside_period: 'Quan sát ngoài kỳ hoặc đã cũ',
  market_promotion: 'Giá khuyến mại cần kiểm tra', insufficient_evidence: 'Bằng chứng chưa đủ',
  material_conflict: 'Có thuộc tính mâu thuẫn', specification_match: 'Quy cách cùng loại', name_similarity: 'Tên gọi tương tự',
}
export const fptTerms: Record<string, string> = {
  local_item_code: 'Mã hàng của đơn vị', category: 'Nhóm hàng',
  record_key: 'Mã dòng', document: 'Chứng từ', name: 'Tên ghi nhận', brand: 'Thương hiệu', model: 'Mẫu',
  mpn: 'Mã nhà sản xuất', color: 'Màu', connection: 'Kết nối', pack_size: 'Số chiếc/gói', qty: 'Số lượng',
  warranty_months: 'Bảo hành (tháng)', unit_price: 'Đơn giá gốc', tax_basis: 'Cơ sở VAT', tax_pct: 'Thuế suất',
  date: 'Ngày đơn mua', access_date: 'Ngày xem nguồn', source_label: 'Nguồn', source_url: 'Đường dẫn',
  business_unit: 'Đơn vị', region: 'Vùng', condition: 'Tình trạng', price_type: 'Loại giá', delivery: 'Điều kiện giao',
  currency: 'Tiền tệ', unit: 'Đơn vị tính', state: 'Trạng thái', capture: 'Ghi chú nguồn',
}
export const unitNames: Record<string, string> = { 'FPT-A': 'Đơn vị FPT A', 'FPT-B': 'Đơn vị FPT B', 'FPT-C': 'Đơn vị FPT C' }
export const regionNames: Record<string, string> = { HN: 'Hà Nội', HCM: 'TP. Hồ Chí Minh', DN: 'Đà Nẵng', VN: 'Việt Nam' }
export const variants: Record<string, string> = { grey: 'Xám', blue: 'Xanh dương', red: 'Đỏ', black: 'Đen' }
export function quarterName(period: string) {
  const [year, number] = period.split('-Q')
  return `Quý ${number}/${year}`
}
