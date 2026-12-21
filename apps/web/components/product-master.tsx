'use client'

import { useEffect, useState } from 'react'
import { ArrowDownToLine, ArrowRight, PackageSearch, Search } from 'lucide-react'
import { api, fileForm } from '../lib/api'
import type { Product, ProductRecord } from '../lib/fpt'
import { unitNames, variants } from '../lib/fpt'
import { day, stamp } from '../lib/format'
import { EvidenceLink, FileButton, Notice } from './shared'

type MasterProduct = Product & { linked_orders: number }
type Draft = {
  id: string; locator: string
  product: Omit<Product, 'evidence_id' | 'default_quantity_band'> & { source_url: string | null }
}
type Listing = { products: MasterProduct[]; pending: Draft[] }
type ProductDetail = {
  product: Product; total_orders: number; orders: ProductRecord[]
  mappings: { business_unit: string; local_code: string; reason: string; source_id: string; approver: string; created_at: string }[]
}
const sample = '/api/fpt/master/samples/'

function Specifications({ product }: { product: Draft['product'] | Product }) {
  return <dl className="assessment-facts">
    <div><dt>Mã sản phẩm chuẩn</dt><dd>{product.id}</dd></div>
    <div><dt>Nhóm hàng</dt><dd>{product.category}</dd></div>
    <div><dt>Hãng và mẫu</dt><dd>{product.brand} · {product.model}</dd></div>
    <div><dt>Mã nhà sản xuất</dt><dd>{product.mpn}</dd></div>
    <div><dt>Biến thể</dt><dd>{[variants[product.color] || product.color, product.connection].filter(Boolean).join(' · ') || '—'}</dd></div>
    <div><dt>Quy cách</dt><dd>{product.pack_size} chiếc/gói</dd></div>
    <div><dt>Bảo hành</dt><dd>{product.warranty_months} tháng</dd></div>
  </dl>
}

export function ProductMaster({ analyst, csrf, changed, onChanged, onOrder, onSource }: {
  analyst: boolean; csrf: string; changed: number; onChanged: () => void
  onOrder: (order: ProductRecord) => void; onSource: (id: string) => void
}) {
  const [data, setData] = useState<Listing | null>(null)
  const [selected, setSelected] = useState('')
  const [detail, setDetail] = useState<ProductDetail | null>(null)
  const [draft, setDraft] = useState<Draft | null>(null)
  const [search, setSearch] = useState('')
  const [category, setCategory] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [confirmed, setConfirmed] = useState(false)

  useEffect(() => {
    const ctl = new AbortController()
    api.get<Listing>('/fpt/master', { signal: ctl.signal }).then(result => {
      if (!ctl.signal.aborted) setData(result)
    }).catch(err => { if (!ctl.signal.aborted) setError(err.message) })
    return () => ctl.abort()
  }, [changed])
  useEffect(() => {
    if (!selected) return
    const ctl = new AbortController()
    api.get<ProductDetail>('/fpt/master/' + encodeURIComponent(selected), { signal: ctl.signal })
      .then(result => { if (!ctl.signal.aborted) setDetail(result) })
      .catch(err => { if (!ctl.signal.aborted) setError(err.message) })
    return () => ctl.abort()
  }, [selected, changed])

  async function perform(task: () => Promise<void>) {
    setError(''); setNotice(''); setBusy(true)
    try { await task() }
    catch (cause) { setError((cause as Error).message) }
    finally { setBusy(false) }
  }
  async function upload(file: File) {
    const result = await api.post<{ inserted: number; reused: number }>('/fpt/master/import', fileForm(file), csrf)
    onChanged()
    setNotice(`Đưa ${result.inserted} dòng vào chờ duyệt · ${result.reused} dòng đã nhập trước đó`)
  }
  async function useSample() {
    const response = await fetch(sample + 'master/xlsx')
    if (!response.ok) throw new Error('Không tải được mẫu danh mục.')
    await upload(new File([await response.blob()], 'fpt_product_master.xlsx'))
  }
  async function decide(approve: boolean) {
    if (!draft) return
    await api.post('/fpt/master/drafts/' + draft.id + '/decision', { approve }, csrf)
    if (approve) setSelected(draft.product.id)
    setDraft(null); setConfirmed(false); onChanged()
    setNotice(approve ? 'Đã thêm sản phẩm vào danh mục chuẩn.' : 'Đã bỏ qua dòng chờ duyệt.')
  }

  const categories = [...new Set(data?.products.map(p => p.category))].sort((a, b) => a.localeCompare(b, 'vi'))
  const key = search.trim().toLocaleLowerCase('vi')
  const products = data?.products.filter(p => (!category || p.category === category) &&
    [p.id, p.name, p.mpn, ...p.aliases].some(value => value.toLocaleLowerCase('vi').includes(key))) || []
  const current = detail?.product.id === selected ? detail : null

  return <div className="stack">
    <div className="page-head"><div><h1>Danh mục sản phẩm chuẩn</h1>
      <p>Mỗi mã chuẩn đại diện cho một sản phẩm có quy cách xác định. Các đơn vị có thể dùng tên và mã nội bộ khác nhau.</p></div>
      {analyst && <div className="actions">
        <a className="button secondary" href={sample + 'master/xlsx'} download><ArrowDownToLine size={16} />Mẫu danh mục XLSX</a>
        <a className="button secondary" href={sample + 'orders/xlsx'} download>Mẫu đơn mua liên kết</a>
        <FileButton label="Nhập danh mục" disabled={busy} onFile={file => perform(() => upload(file))} />
      </div>}</div>
    {error && <div className="error-bar" role="alert">{error}</div>}
    {notice && <div className="success-bar" role="status">{notice}</div>}
    {analyst && <section className="panel inset">
      <div className="section-head compact"><div><h2>Thêm mã chuẩn</h2>
        <p>Nhập Excel, đối chiếu quy cách và duyệt từng dòng. Đơn mua chỉ dùng mã mới sau khi duyệt.</p></div>
        <button className="button secondary" disabled={busy} onClick={() => perform(useSample)}>Dùng mẫu danh mục</button></div>
      {data?.pending.length ? <div className="master-pending">
        {data.pending.map(item => <button key={item.id} className="button secondary" aria-pressed={draft?.id === item.id}
          onClick={() => { setDraft(item); setConfirmed(false); setError('') }}>Rà soát {item.product.id}</button>)}
      </div> : <p className="subtle">Chưa có sản phẩm chờ duyệt.</p>}
      {draft && <div className="master-draft"><h3>{draft.product.name}</h3><p className="subtle">{draft.locator}</p>
        <Specifications product={draft.product} />
        {draft.product.aliases.length > 0 && <p>{draft.product.aliases.join(' · ')}</p>}
        {draft.product.source_url && <a href={draft.product.source_url} target="_blank" rel="noopener noreferrer">Mở nguồn đối chiếu</a>}
        <label className="check"><input type="checkbox" checked={confirmed} onChange={e => setConfirmed(e.target.checked)} />Tôi đã đối chiếu mã và quy cách</label>
        <div className="actions"><button className="button primary" disabled={!confirmed || busy} onClick={() => perform(() => decide(true))}>Duyệt thêm mã chuẩn</button>
          <button className="button secondary" disabled={busy} onClick={() => perform(() => decide(false))}>Bỏ qua dòng nhập</button></div>
      </div>}
    </section>}
    <section className="panel">
      <div className="section-head"><div><h2>Sản phẩm đã duyệt</h2>
        <p>{data ? `${data.products.length} mã chuẩn · ${categories.length} nhóm hàng` : 'Đang đọc danh mục'}</p></div>
        <div className="actions"><label className="search"><Search size={16} /><input aria-label="Tìm trong danh mục" value={search}
          onChange={e => setSearch(e.target.value)} placeholder="Tìm tên hoặc mã hãng…" /></label>
          <select aria-label="Nhóm hàng" value={category} onChange={e => setCategory(e.target.value)}>
            <option value="">Mọi nhóm hàng</option>{categories.map(item => <option key={item}>{item}</option>)}</select></div>
      </div>
      {products.length ? <div className="scroll-table"><table className="data-table">
        <thead><tr><th>Sản phẩm chuẩn</th><th>Nhóm hàng</th><th>Mã hãng</th><th>Đơn mua đã liên kết</th></tr></thead>
        <tbody>{products.map(product => <tr key={product.id}>
          <td><button className="row-item" aria-pressed={selected === product.id}
            onClick={() => setSelected(product.id)}><strong>{product.name}</strong><small>{product.id}</small></button></td>
          <td>{product.category}</td><td className="mono">{product.mpn}</td><td>{product.linked_orders}</td>
        </tr>)}</tbody></table></div> : <Notice title={data ? 'Không có sản phẩm phù hợp' : 'Đang tải danh mục'} />}
    </section>
    {current && <section className="panel inset master-detail" aria-label="Chi tiết mã chuẩn">
      <div className="section-head compact"><div><h2>{current.product.name}</h2><p>{current.product.id}</p></div>
        <EvidenceLink id={current.product.evidence_id} onSource={onSource}>Nguồn danh mục</EvidenceLink></div>
      <Specifications product={current.product} />
      {!!current.product.aliases.length && <p><strong>Tên khác đã khai báo</strong> · {current.product.aliases.join(' · ')}</p>}
      <h3>Mã nội bộ đã duyệt</h3>
      {current.mappings.length ? current.mappings.map(mapping => <div key={mapping.business_unit + ':' + mapping.local_code} className="master-link">
        <div><strong>{mapping.local_code} · {unitNames[mapping.business_unit] || mapping.business_unit}</strong>
          <small>{mapping.approver} · {stamp(mapping.created_at)} · {mapping.reason}</small></div>
        <EvidenceLink id={mapping.source_id} onSource={onSource}>Chứng từ xác nhận</EvidenceLink>
      </div>) : <p className="subtle">Chưa có mã nội bộ. Sau khi xác minh một đơn mua có mã của đơn vị, chuyên viên có thể lưu liên kết cho các đơn sau.</p>}
      <h3>Đơn mua đã liên kết ({current.total_orders})</h3>
      {current.total_orders > current.orders.length && <p className="subtle">Hiển thị {current.orders.length} đơn gần nhất.</p>}
      {current.orders.map(order => <button className="master-link master-order" key={order.id} onClick={() => onOrder(order)}>
        <div><strong>{order.payload.name}</strong><small>{order.payload.document} · {unitNames[order.payload.business_unit]} · {day(order.payload.date)}
          {order.payload.local_item_code && ' · ' + order.payload.local_item_code}</small></div><ArrowRight size={16} />
      </button>)}
      {!current.orders.length && <p className="subtle">Chưa có đơn mua được xác minh cho mã này.</p>}
    </section>}
    {!selected && !!products.length && <div className="subtle master-foot"><PackageSearch size={16} />Chọn một mã chuẩn để xem tên trên đơn mua và mã nội bộ.</div>}
  </div>
}
