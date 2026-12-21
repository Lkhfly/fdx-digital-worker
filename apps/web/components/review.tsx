'use client'

import { useEffect, useState } from 'react'
import { ArrowLeftRight, ChartColumnIncreasing, Check, FileSpreadsheet, GitCompareArrows, Shield, TriangleAlert } from 'lucide-react'
import type { Benchmarks, Capabilities, Case, Cluster, Comparison, Difference } from '../lib/api'
import { api } from '../lib/api'
import { currency, day, percent, reason, terms } from '../lib/format'
import type { Benchmark, FptSource, Identities, Product, QuantityBand } from '../lib/fpt'
import { FptPrices, PriceFilters } from './fpt-prices'
import { PublicSource } from './fpt-review'
import { WORKER_NAME } from './product-brand'
import { EvidenceLink, FileButton, Notice, Sheet } from './shared'

export function Suppliers({ selectedCase, data, onFile, onSample, onSource, buyer, busy }: {
  selectedCase: Case | null; data: Comparison | null; onFile: (file: File) => void
  onSample: (file: string) => void; onSource: (id: string) => void; buyer: boolean; busy: boolean
}) {
  if (!selectedCase) return <Notice title="Chưa chọn hồ sơ">Mở một báo giá trong Công việc để bắt đầu so sánh.</Notice>
  const rows = data?.ranking || []
  return <div className="stack"><div className="page-head"><div><span className="eyebrow">Đối chiếu mua sắm</span><h1>So sánh nhà cung cấp</h1>
    <p>{data?.request[0] ? `${data.request[0].sku} · ${data.request[0].qty} chiếc · Bảo hành ${data.request[0].warranty_months} tháng` : selectedCase.title}</p></div>
    {buyer && <div className="actions"><FileButton label="Tải báo giá NCC" onFile={onFile} disabled={busy} />
      <button className="button secondary" disabled={busy} onClick={() => onSample('05_bids.xlsx')}><FileSpreadsheet size={16} />Dùng mẫu A, B, C</button>
      <button className="button secondary" disabled={busy || !rows.some(b => b.bid_key === 'B-1')} onClick={() => onSample('07_bid_tie.xlsx')}>Mẫu B đồng hạng</button></div>}</div>
    {data?.tie && <div className="info-bar"><GitCompareArrows size={18} />Đồng hạng ở mức giá thấp nhất. Xem điều kiện và căn cứ từng nhà cung cấp.</div>}
    {rows.length > 0 && data?.difference_to_a_vnd != null && Number(data.difference_to_a_vnd) > 0 &&
      <div className="comparison-callout"><ArrowLeftRight size={24} /><div><span>Chênh lệch giữa các báo giá tương đương</span>
        <strong>{currency(data.difference_to_a_vnd)}</strong><p>So với nhà cung cấp A. Đây là một phương án thay thế cho kịch bản giá trần.</p></div></div>}
    <section className="panel"><div className="section-head"><div><h2>Báo giá đủ điều kiện</h2><p>Tổng giá thuần của đủ mặt hàng</p></div></div>
      {rows.length > 0 ? <div className="scroll-table"><table className="data-table"><thead><tr>
        <th>Nhà cung cấp</th><th>Phiên bản</th><th>Bảo hành</th><th>Tổng giá thuần</th><th>Giá trần áp dụng</th><th>Căn cứ</th>
      </tr></thead><tbody>{rows.map(b => <tr key={b.id}><td><span className="supplier-initial">{b.supplier}</span>Nhà cung cấp {b.supplier}</td>
        <td>{b.bid_key}</td><td>{b.warranty_months} tháng</td><td className="numbers"><strong>{currency(b.total_vnd)}</strong>
          {data?.lowest_quote_id === b.id && <small className="good-text">Thấp nhất trong nhóm đủ điều kiện</small>}</td>
        <td>{b.ceiling_refs?.join(', ') || '—'}</td><td>{b.evidence_ids.map((id, i) => <EvidenceLink id={id} key={id} onSource={onSource}>Nguồn {i + 1}</EvidenceLink>)}</td></tr>)}</tbody></table></div>
        : <Notice title="Chưa có báo giá đủ điều kiện">Dùng bộ mẫu ba nhà cung cấp hoặc tải tệp báo giá cạnh tranh.</Notice>}
    </section>
    {!!data?.excluded.length && <section className="panel"><div className="section-head"><div><h2>Báo giá loại trừ</h2><p>Các điều kiện cần xác minh trước khi xếp hạng</p></div><TriangleAlert size={20} className="warning-text" /></div>
      {data.excluded.map(b => <div className="excluded-row" key={b.id}>
        <span className="supplier-initial">{b.supplier}</span><div><strong>Nhà cung cấp {b.supplier} · {b.bid_key}</strong>
          <small>{currency(b.unit_price)} / chiếc · {b.warranty_months || 'Chưa rõ'} tháng</small></div>
        <span className="soft-label">{reason(b.reason)}</span>{b.evidence_ids.map((id, i) => <EvidenceLink id={id} key={id} onSource={onSource}>Nguồn {i + 1}</EvidenceLink>)}</div>)}</section>}
    {!!data?.superseded.length && <section className="panel"><div className="section-head"><div><h2>Phiên bản đã thay thế</h2><p>Lịch sử báo giá</p></div></div>
      {data.superseded.map(b => <div className="excluded-row" key={b.id}><strong>{b.bid_key}</strong>
        <span>{currency(b.unit_price)} / chiếc</span>{b.evidence_ids.map((id, i) => <EvidenceLink id={id} key={id} onSource={onSource}>Nguồn {i + 1}</EvidenceLink>)}</div>)}</section>}
  </div>
}

export function Differences({ data, onSource }: { data: Difference | null; onSource: (id: string) => void }) {
  if (!data?.parent_id) return null
  return <section className="panel"><div className="section-head"><div><h2>Thay đổi của bản sửa đổi</h2><p>So với phiên bản gốc đã chọn</p></div><GitCompareArrows size={18} /></div>
    {data.changes.map(c => <div key={c.line_id + c.field} className="diff-row">
      <strong>{c.line_id} · {terms[c.field] || c.field}</strong><EvidenceLink id={c.before_evidence_id} onSource={onSource}>{c.before || 'Chưa có'}</EvidenceLink>
      <ArrowLeftRight size={16} /><EvidenceLink id={c.after_evidence_id} onSource={onSource}>{c.after || 'Chưa có'}</EvidenceLink>
      {c.review && <span className="soft-label">Đổi điều kiện so sánh</span>}
    </div>)}
    {data.added.map(c => <div className="diff-row" key={c.line_id}>Dòng mới <EvidenceLink id={c.evidence_id} onSource={onSource}>{c.line_id}</EvidenceLink></div>)}
    {data.removed.map(c => <div className="diff-row" key={c.line_id}>Dòng đã xóa <EvidenceLink id={c.evidence_id} onSource={onSource}>{c.line_id}</EvidenceLink></div>)}
    {!(data.changes.length || data.added.length || data.removed.length) && <Notice title="Không có trường thay đổi" />}
  </section>
}

const laptop = { id: 'LAP-A', name: 'Máy tính xách tay A', mpn: 'LAP-A' }

export function Insights({ analyst }: { analyst: boolean }) {
  const [mode, setMode] = useState<'benchmarks'|'clusters'>(analyst ? 'benchmarks' : 'clusters')
  const [benchmark, setBenchmark] = useState<Benchmarks | null>(null)
  const [clusters, setClusters] = useState<Cluster[] | null>(null)
  const [products, setProducts] = useState<Product[]>([])
  const [product, setProduct] = useState(laptop.id)
  const [period, setPeriod] = useState('2026-Q4')
  const [quantityBand, setQuantityBand] = useState<QuantityBand>('single')
  const [regional, setRegional] = useState<Benchmark | null>(null)
  const [source, setSource] = useState<FptSource | null>(null)
  const [error, setError] = useState('')
  const isLaptop = product === laptop.id
  const current = regional?.product_id === product && regional.period === period &&
    regional.quantity_band === quantityBand ? regional : null
  useEffect(() => {
    let live = true
    if (analyst) {
      api.get<Benchmarks>('/benchmarks').then(data => { if (live) setBenchmark(data) })
        .catch(e => { if (live) setError(e.message) })
      api.get<Identities>('/fpt/identities').then(data => { if (live) setProducts(data.products) })
        .catch(e => { if (live) setError(e.message) })
    }
    api.get<Cluster[]>('/request-clusters').then(data => { if (live) setClusters(data) })
      .catch(e => { if (live) setError(e.message) })
    return () => { live = false }
  }, [analyst])
  useEffect(() => {
    if (!analyst || isLaptop || mode !== 'benchmarks') return
    let live = true
    const query = new URLSearchParams({ product, period, quantity_band: quantityBand })
    api.get<Benchmark>('/fpt/benchmarks?' + query)
      .then(data => { if (live) setRegional(data) })
      .catch(e => { if (live) setError(e.message) })
    return () => { live = false }
  }, [analyst, isLaptop, mode, product, period, quantityBand])

  const filters = {
    product, period, quantityBand,
    onProduct: (id: string) => {
      setError('')
      setProduct(id)
      setQuantityBand(products.find(item => item.id === id)?.default_quantity_band || 'single')
    },
    onPeriod: (value: string) => { setError(''); setPeriod(value) },
    onQuantityBand: (value: QuantityBand) => { setError(''); setQuantityBand(value) },
  }
  return <div className="stack"><div className="page-head"><div><span className="eyebrow">Dữ liệu mua sắm</span><h1>Phân tích tập đoàn</h1><p>Đối chiếu vùng và rà soát đề nghị mua</p></div></div>
    <div className="segmented"><button aria-pressed={mode === 'benchmarks'} onClick={() => setMode('benchmarks')}><ChartColumnIncreasing size={17} />Giá theo vùng</button>
      <button aria-pressed={mode === 'clusters'} onClick={() => setMode('clusters')}><GitCompareArrows size={17} />Đề nghị liên quan</button></div>
    {error && <div className="error-bar" role="alert">{error}</div>}
    {mode === 'benchmarks' ? !analyst ? <Notice title="Giá theo vùng dành cho chuyên viên phân tích">Chọn phiên mô phỏng của chuyên viên phân tích để xem các giá trị tổng hợp được cấp quyền.</Notice> : <>
      <PriceFilters {...filters} products={[laptop, ...products]} data={regional} fixedTerms={isLaptop} />
      {isLaptop ? benchmark ? <><div className="fpt-basis"><span>Mẫu mua sắm · Quý III/2026 · 50 chiếc/đơn · Giá chưa VAT</span></div>
      <div className="kpi-grid">{benchmark.areas.map(area => <article className="metric opportunity" key={area.region}><div><ChartColumnIncreasing size={20} /><h2>{area.region === 'HN' ? 'Hà Nội' : 'TP. Hồ Chí Minh'}</h2></div>
        <strong>{currency(area.median_vnd)}</strong><small>Trung vị mỗi {area.unit} · {area.count} đơn · Quý III/2026</small></article>)}
        <article className="metric review"><div><ArrowLeftRight size={20} /><h2>Chênh lệch giữa vùng</h2></div><strong>{currency(benchmark.difference_vnd)}</strong>
          <small>{percent(benchmark.difference_pct)} so với Hà Nội · LAP-A</small></article></div>
        <section className="panel inset"><h2>Điều kiện so sánh</h2><p>Cùng quy cách, bảo hành và chi phí giao hàng tương đương. Tối thiểu {benchmark.minimum} đơn khác nhau mỗi vùng.</p>
          {Object.entries(benchmark.exclusions).length ? <ul>{Object.entries(benchmark.exclusions).map(([key, count]) => <li key={key}>{reason(key)} · {count}</li>)}</ul>
            : <p className="subtle">Không có đơn cần loại trong tập được phép.</p>}<p>Hỏi bộ phận mua sắm về khoản chênh lệch giữa hai vùng.</p></section></>
        : <Notice title={error ? 'Chưa có dữ liệu vùng' : 'Đang tải số liệu vùng'} />
      : error && !current ? <Notice title="Chưa có dữ liệu vùng" />
      : <FptPrices {...filters} products={products} data={current} market={false} embedded analyst busy={!current}
          onSource={id => api.get<FptSource>('/fpt/sources/' + id).then(setSource).catch(e => setError(e.message))} />}
      </> :
      clusters?.length ? clusters.map(cluster => <section key={cluster.items[0].request_id} className="panel">
        <div className="section-head"><div><h2>{cluster.sku} · {cluster.supplier}</h2><p>{cluster.quantity} chiếc trong khoảng {cluster.window_days} ngày</p></div><span className="soft-label">Cần xác nhận gộp</span></div>
        {cluster.items.map(item => <div className="excluded-row" key={item.request_id}><FileSpreadsheet size={18} /><div><strong>{item.source}</strong>
          <small>{day(item.as_of)} · {item.qty} chiếc · {currency(item.unit_vnd)} / chiếc</small></div></div>)}
        <p className="table-foot">Xác minh hợp đồng cho phép gộp trước khi cân nhắc bậc {cluster.minimum} chiếc.</p>
      </section>) : <Notice title={clusters ? 'Chưa thấy đề nghị liên quan' : 'Đang kiểm tra đề nghị'} />}
    {source && <Sheet title="Bằng chứng nguồn" onClose={() => setSource(null)}><PublicSource source={source} /></Sheet>}
  </div>
}

export function SystemStatus({ cap }: { cap: Capabilities | null }) {
  const gateLabels: Record<string, string> = {
    standalone: 'Chạy độc lập', reuse: 'Tái sử dụng Proterial', business: 'Nghiệp vụ mua sắm',
    live_dsh: 'Điều tra trực tiếp', improvement: 'Đánh giá kết quả FDX', usability: 'Trải nghiệm tiếng Việt',
  }
  const checks = [
    ['Kho dữ liệu', cap?.db_ready ? 'SQLite sẵn sàng' : 'Kho dữ liệu chưa sẵn sàng', !!cap?.db_ready],
    ['Đối chiếu giá và RFQ', cap?.pricing_adapter || 'Đang kiểm tra', !!cap?.dat_commit],
    ['Cổng bằng chứng', cap?.tool_executor || 'Đang kiểm tra', !!cap?.db_ready],
    ['DeepSeek Harness', cap?.dsh_state === 'verified' ? 'Đã kiểm chứng nhà cung cấp'
      : cap?.dsh_state === 'configured' ? 'Đã cấu hình · Chờ kiểm chứng' : 'Chưa sẵn sàng', cap?.dsh_state === 'verified'],
  ] as const
  return <div className="stack"><div className="page-head"><div><span className="eyebrow">{WORKER_NAME}</span><h1>Trạng thái hệ thống</h1><p>Dữ liệu và kết nối của phiên trình diễn</p></div></div>
    <section className="panel">{checks.map(([label, value, ok]) => <div className="system-row" key={label}><span className={'feature-icon' + (ok ? '' : ' inactive')}>{ok ? <Check size={18} /> : <Shield size={18} />}</span>
      <div><strong>{label}</strong><p>{value}</p></div></div>)}
      <div className="system-meta">{cap?.dat_commit && <p>Phiên bản nguồn <code>{cap.dat_commit.slice(0, 12)}</code></p>}
        {cap?.model && <p>Mô hình <code>{cap.model}</code></p>}
        {cap?.blockers.length ? <details className="details"><summary>Điều kiện kết nối chưa có</summary><ul>{cap.blockers.map(b => <li key={b}>{b}</li>)}</ul></details> : null}</div>
    </section>
    {!!Object.keys(cap?.build_verification || {}).length && <section className="panel"><div className="section-head"><h2>Kiểm tra bản dựng</h2></div>
      {Object.entries(cap?.build_verification || {}).map(([gate, state]) => <div className="system-row" key={gate}>
        <span className={'feature-icon' + (state === 'PASS' ? '' : ' inactive')}>{state === 'PASS' ? <Check size={18} /> : <Shield size={18} />}</span>
        <div><strong>{gateLabels[gate] || gate}</strong><p>{state === 'PASS' ? 'Đã kiểm tra' : state === 'FAIL' ? 'Chưa đạt' : 'Đang chờ kiểm chứng'}</p></div>
      </div>)}
    </section>}
  </div>
}
