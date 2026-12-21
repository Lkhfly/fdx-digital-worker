'use client'

import { ArrowDownRight, ArrowLeftRight, ChartColumn, ExternalLink, FileCheck2, Tag, TrendingUp } from 'lucide-react'
import type { Benchmark, MarketQuote, Product, QuantityBand } from '../lib/fpt'
import { fptReasons, quantityLabels, quarterName } from '../lib/fpt'
import { amount, currency, day, percent } from '../lib/format'
import { EvidenceLink, Notice } from './shared'
import { Imports } from './fpt-review'

type Props = {
  data: Benchmark | null; product: string; period: string; products: Product[]
  quantityBand: QuantityBand; onQuantityBand: (band: QuantityBand) => void
  onSource: (id: string) => void; onProduct: (id: string) => void; onPeriod: (key: string) => void
  market: boolean; onFile?: (file: File, kind: 'internal'|'market') => void; analyst: boolean; busy: boolean
  embedded?: boolean
}

const shipment: Record<string, string> = {
  hcm_free_else_unknown: 'Miễn phí tại TP. Hồ Chí Minh',
  unknown: 'Chưa xác nhận vận chuyển',
  national_free: 'Trang nêu giao hàng toàn quốc',
  standard_region: 'Giao tiêu chuẩn trong vùng',
}

export function PriceFilters({ product, period, products, data, onProduct, onPeriod, quantityBand, onQuantityBand, fixedTerms }: Pick<Props,
  'product'|'period'|'data'|'onProduct'|'onPeriod'|'quantityBand'|'onQuantityBand'> & {
    products: Pick<Product, 'id'|'name'|'mpn'>[]; fixedTerms?: boolean
  }) {
  return <div className="actions">
    <label className="fpt-filter"><span>Sản phẩm</span><select aria-label="Sản phẩm đối chiếu" value={product} onChange={e => onProduct(e.target.value)}>
      {products.map(p => <option key={p.id} value={p.id}>{p.name} · {p.mpn}</option>)}</select></label>
    {!fixedTerms && <>
    <label className="fpt-filter"><span>Kỳ mua</span><select aria-label="Kỳ mua" value={period} onChange={e => onPeriod(e.target.value)}>
      {(data?.periods || ['2026-Q3', '2026-Q4']).map(p => <option value={p} key={p}>{quarterName(p)}</option>)}</select></label>
    <label className="fpt-filter"><span>Số lượng mỗi đơn</span><select value={quantityBand} onChange={e => onQuantityBand(e.target.value as QuantityBand)}>
      {Object.entries(quantityLabels).map(([key, label]) => <option value={key} key={key}>{label}</option>)}</select></label></>}
  </div>
}

function PriceList({ rows, onSource, excluded = false }: { rows: MarketQuote[]; onSource: Props['onSource']; excluded?: boolean }) {
  return <div className="scroll-table"><table className="data-table"><thead><tr>
    <th>Nhà cung cấp</th><th>Giá công khai / chiếc</th><th>Điều kiện và ngày xem</th><th>Chứng từ</th>
  </tr></thead><tbody>{rows.map(quote => <tr key={quote.record_id}>
    <td><strong>{quote.label}</strong><small>{excluded ? fptReasons[quote.status] || 'Cần xác minh' : 'Giá tham khảo'}</small></td>
    <td className="numbers"><strong>{currency(quote.posted_vnd)}</strong><small>{quote.basis === 'gross' ? 'Đã gồm VAT' : 'Cơ sở thuế theo nguồn'}</small></td>
    <td>{shipment[quote.delivery] || shipment.unknown}<small>{quote.qty == null ? 'Chưa rõ số lượng' : amount(quote.qty) + ' chiếc'} · {day(quote.access_date)}</small></td>
    <td><EvidenceLink id={quote.source_id} onSource={onSource}>Trích dẫn nguồn</EvidenceLink>
      <a className="external-source" href={quote.source_url} target="_blank" rel="noopener noreferrer">Trang công khai<ExternalLink size={12} /></a></td>
  </tr>)}</tbody></table></div>
}

export function FptPrices(props: Props) {
  const { data, period, market, onSource } = props
  if (!props.products.length && !props.busy) return <Notice title="Danh mục chưa có trong phạm vi phiên này">
    Chọn vai trò Chuyên viên phân tích FPT để xem dữ liệu được cấp quyền.
  </Notice>
  const groups = data?.groups.filter(g => g.period === period) || []
  const trend = data?.trend || []
  const max = Math.max(1, ...(data?.groups.map(g => Number(g.median_vnd)) || []))
  const periodsShown = (data?.periods || []).filter(p => p !== period).slice(-1).concat(period)
  const selected = props.products.find(p => p.id === props.product)
  return <div className="stack">
    {!props.embedded && <div className="page-head"><div><span className="eyebrow">Phân tích chi phí FPT</span>
      <h1>{market ? 'Giá thị trường' : 'Giá mua nội bộ'}</h1>
      <p>{market ? 'Giá công khai có nguồn, mã sản phẩm và điều kiện công bố.' : 'So sánh giá mua lịch sử của cùng sản phẩm theo đơn vị, vùng và kỳ.'}</p></div>
      <PriceFilters {...props} />
    </div>}
    <div className="fpt-basis"><span><FileCheck2 size={15} />{selected?.mpn || '—'} · VND / chiếc · Giá đã gồm VAT</span>
      <span>{quarterName(period)} · {quantityLabels[props.quantityBand]} · Bảo hành {selected?.warranty_months ?? '—'} tháng</span></div>
    {!data ? <Notice title="Đang đọc số liệu được phép" /> : market ? <>
      <div className="kpi-grid fpt-kpis">
        <article className="metric opportunity"><div><ChartColumn size={19} /><h2>Trung vị mua nội bộ</h2></div><strong>{currency(data.internal_median_vnd)}</strong>
          <small>{data.internal_count} đơn · {amount(data.internal_quantity_units)} chiếc · Mô phỏng</small></article>
        <article className="metric fpt-neutral"><div><Tag size={19} /><h2>Giá công khai tham khảo</h2></div><strong>{currency(data.market_median_vnd)}</strong>
          <small>{data.market_count} nguồn niêm yết cùng mã và cơ sở VAT</small></article>
        <article className="metric review"><div><ArrowLeftRight size={19} /><h2>Chênh lệch giá hàng</h2></div><strong>{currency(data.market_gap_vnd)}</strong>
          <small>{data.market_gap_pct == null ? 'Chưa đủ nguồn cùng kỳ' : percent(data.market_gap_pct) + ' so với giá công khai'}</small></article>
      </div>
      {data.opportunity && <div className="opportunity-strip"><TrendingUp size={23} /><div><strong>Cơ hội thương lượng cho cùng mã hàng</strong>
        <p>Giá mua mô phỏng cao hơn nguồn công khai {currency(data.market_gap_vnd)} mỗi chiếc. Xác nhận giá hiện hành và điều kiện giao nhận, thanh toán trước khi yêu cầu báo giá.</p></div></div>}
      <section className="panel"><div className="section-head"><div><h2>Nguồn được dùng để tham khảo</h2>
        <p>Giá niêm yết của mặt hàng. Phí giao, phí thanh toán và giá theo số lượng cần được xác nhận.</p></div>
        {props.onFile && <Imports kind="market" onFile={props.onFile} analyst={props.analyst} busy={props.busy} />}</div>
        {data.market.length ? <PriceList rows={data.market} onSource={onSource} /> : <Notice title="Chưa có giá công khai đủ căn cứ trong kỳ">
          Tìm nguồn ghi rõ mức giá cho quy mô {quantityLabels[props.quantityBand]} và điều kiện bảo hành tương ứng.
        </Notice>}
      </section>
      {!!data.excluded_market.length && <section className="panel"><div className="section-head"><div><h2>Nguồn cần rà soát</h2>
        <p>Xem lý do trước khi đưa các nguồn này vào mức tham khảo.</p></div></div><PriceList rows={data.excluded_market} onSource={onSource} excluded /></section>}
    </> : <>
      <div className="kpi-grid fpt-kpis">
        <article className="metric opportunity"><div><ChartColumn size={19} /><h2>Trung vị toàn nhóm</h2></div><strong>{currency(data.internal_median_vnd)}</strong><small>{quarterName(period)} · {selected?.mpn}</small></article>
        <article className="metric fpt-neutral"><div><FileCheck2 size={19} /><h2>Đơn mua đủ căn cứ</h2></div><strong>{amount(data.internal_count)} <span>đơn</span></strong><small>{amount(data.internal_quantity_units)} chiếc · {groups.length} nhóm có ít nhất 3 đơn</small></article>
        <article className="metric review"><div><ArrowLeftRight size={19} /><h2>Chênh lệch giữa đơn vị</h2></div><strong>{currency(data.regional_gap_vnd)}</strong>
          <small>{data.highest && data.lowest && data.regional_gap_vnd ? data.highest.region_label + ' so với ' + data.lowest.region_label : 'Chưa đủ nhóm so sánh'}</small></article>
      </div>
      <div className="fpt-trend-grid"><section className="panel"><div className="section-head"><div><h2>Trung vị theo vùng và kỳ</h2><p>Mỗi đơn đóng góp một đơn giá. Biểu đồ dùng cùng dải số lượng.</p></div>
        <div className="price-legend">{periodsShown.map((p, i) => <span key={p}><i className={i === 0 ? 'past' : 'present'} />{quarterName(p)}</span>)}</div></div>
        {groups.length ? <div className="price-chart">{groups.map(g => <div className="bar-row" key={g.business_unit}>
          <div><strong>{g.region_label}</strong><small>{g.business_label}</small></div><div className="bar-pair">
            {periodsShown.map((p, i) => {
              const match = data.groups.find(x => x.period === p && x.business_unit === g.business_unit && x.region === g.region)
              return <div className="bar-line" key={p}><div className="bar-track"><div className={i === 0 ? 'past' : 'present'}
                style={{ width: `${Number(match?.median_vnd || 0) * 100 / max}%` }} /></div>
                <strong title={quarterName(p)}>{currency(match?.median_vnd)}</strong></div>
            })}
          </div></div>)}</div> : <Notice title="Chưa đủ đơn cùng điều kiện trong kỳ" />}
      </section><section className="panel fpt-periods"><div className="section-head"><div><h2>Giá mua theo kỳ</h2><p>Trung vị các đơn đủ căn cứ</p></div><ArrowDownRight size={20} /></div>
        {trend.map(t => <div className="period-row" key={t.period}><div><strong>{quarterName(t.period)}</strong><small>{t.count} đơn · {amount(t.quantity_units)} chiếc</small></div><strong>{currency(t.median_vnd)}</strong></div>)}
        {data.regional_gap_vnd && <div className="regional-question"><strong>Điểm cần xác minh</strong><p>Rà soát báo giá tại {data.highest?.region_label} so với {data.lowest?.region_label}. Kiểm tra chiết khấu, giao nhận và thời điểm đặt hàng với từng đơn vị.</p></div>}
      </section></div>
      <section className="panel"><div className="section-head"><div><h2>Căn cứ theo đơn vị</h2><p>Xem chứng từ mua được cấp quyền trong {quarterName(period).toLocaleLowerCase('vi')}.</p></div></div>
        {groups.length > 0 && <div className="scroll-table"><table className="data-table"><thead><tr>
          <th>Đơn vị</th><th>Vùng</th><th>Số đơn</th><th>Tổng số chiếc</th><th>Trung vị / chiếc</th><th>Thấp nhất – cao nhất</th><th>Chứng từ</th>
        </tr></thead><tbody>{groups.map(group => <tr key={group.business_unit}><td><strong>{group.business_label}</strong></td><td>{group.region_label}</td>
          <td>{group.count}</td><td>{amount(group.quantity_units)}</td><td><strong>{currency(group.median_vnd)}</strong></td>
          <td>{currency(group.min_vnd)} – {currency(group.max_vnd)}</td><td>
            {group.source_ids.slice(0, 4).map((id,i) => <EvidenceLink key={id} id={id} onSource={onSource}>Đơn {i+1}</EvidenceLink>)}
          </td></tr>)}</tbody></table></div>}
        {!!Object.entries(data.internal_exclusions).length && <footer className="table-foot">Loại khỏi so sánh · {
          Object.entries(data.internal_exclusions).map(([k,v]) => (fptReasons[k] || k) + ' (' + v + ')').join(' · ')
        }</footer>}
      </section>
    </>}
  </div>
}
