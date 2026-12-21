'use client'

import { useState } from 'react'
import { ArrowDownToLine, ArrowRight, BadgeCheck, CircleHelp, FileSpreadsheet, ScanLine, Search, Sparkles, TriangleAlert } from 'lucide-react'
import type { IdentityProvider, ModelOption, Run } from '../lib/api'
import type { FptSource, Identities, ProductRecord } from '../lib/fpt'
import { fptReasons, fptTerms, identityLabels, regionNames, unitNames, variants } from '../lib/fpt'
import { amount, currency, day } from '../lib/format'
import { Activity, EvidenceLink, FileButton, Notice } from './shared'

export function IdentityBadge({ status }: { status: string }) {
  return <span className={'pill ' + ({
    verified: 'within_reference', confirmed: 'completed', review: 'needs_review', conflict: 'above_ceiling', unknown: 'cancelled',
  }[status] || '')}><i />{identityLabels[status] || status}</span>
}

export function Imports({ kind, onFile, busy, analyst }: {
  kind: 'internal'|'market'; onFile: (file: File, kind: 'internal'|'market') => void
  busy: boolean; analyst: boolean
}) {
  if (!analyst) return null
  return <div className="actions fpt-import-actions">
    <a className="button secondary" href={'/api/fpt/samples/' + kind + '/xlsx'}><ArrowDownToLine size={16} />Mẫu XLSX</a>
    <a className="button secondary" href={'/api/fpt/samples/' + kind + '/csv'}>CSV</a>
    <FileButton label={kind === 'internal' ? 'Nhập đơn mua' : 'Nhập nguồn giá'} onFile={f => onFile(f, kind)} disabled={busy} />
  </div>
}

export function IdentityTable({ data, query, status, kind, onQuery, onStatus, onKind, onRecord, onFile, buyer, busy }: {
  data: Identities | null; query: string; status: string; kind: string; onQuery: (s: string) => void
  onStatus: (s: string) => void; onKind: (s: string) => void; onRecord: (record: ProductRecord) => void
  onFile: (file: File, kind: 'internal'|'market') => void; buyer: boolean; busy: boolean
}) {
  const verified = (data?.counts.verified || 0) + (data?.counts.confirmed || 0)
  const review = (data?.counts.review || 0) + (data?.counts.conflict || 0) + (data?.counts.unknown || 0)
  return <div className="stack">
    <div className="page-head"><div><span className="eyebrow">Hồ sơ sản phẩm</span><h1>Định danh sản phẩm</h1>
      <p>Đối chiếu tên ghi nhận, mã nhà sản xuất và cấu hình giữa các đơn vị FPT.</p></div>
      <Imports kind="internal" analyst={buyer} busy={busy} onFile={onFile} />
    </div>
    <div className="kpi-grid fpt-kpis">
      <article className="metric opportunity"><div><BadgeCheck size={20} /><h2>Nhận diện có căn cứ</h2></div>
        <strong>{data ? amount(verified) : '—'} <span>quan sát</span></strong><small>Đủ căn cứ đưa vào bước so sánh điều kiện</small></article>
      <article className="metric review"><div><CircleHelp size={20} /><h2>Cần rà soát nhận diện</h2></div>
        <strong>{data ? amount(review) : '—'} <span>quan sát</span></strong><small>Thiếu mã, trùng tên hoặc khác quy cách</small></article>
      <article className="metric fpt-neutral"><div><ScanLine size={20} /><h2>Biến thể trong danh mục</h2></div>
        <strong>{data ? amount(data.products.length) : '—'} <span>mã hãng</span></strong><small>Đối chiếu mã riêng cho từng biến thể</small></article>
    </div>
    <section className="panel fpt-identity-panel">
      <div className="section-head"><div><h2>Quan sát từ các nguồn</h2><p>{data ? `${data.items.length} / ${data.matched} kết quả · Ưu tiên các dòng cần rà soát` : 'Đang tải dữ liệu'}</p></div>
        <div className="table-controls">
          <label className="search"><Search size={16} /><input value={query} onChange={e => onQuery(e.target.value)} placeholder="Tìm tên, mã, chứng từ…" aria-label="Tìm quan sát" /></label>
          <select aria-label="Loại nguồn" value={kind} onChange={e => onKind(e.target.value)}><option value="">Mọi nguồn</option><option value="internal">Nội bộ</option><option value="market">Thị trường</option></select>
          <select aria-label="Trạng thái định danh" value={status} onChange={e => onStatus(e.target.value)}><option value="">Mọi trạng thái</option>
            {Object.entries(identityLabels).map(([value,label]) => <option value={value} key={value}>{label}</option>)}</select>
        </div>
      </div>
      {!!data?.items.length ? <div className="scroll-table"><table className="data-table fpt-table"><thead><tr>
        <th>Tên trên nguồn</th><th>Đơn vị / vùng</th><th>Mã hãng ghi nhận</th><th>Định danh</th><th aria-label="Xem căn cứ" />
      </tr></thead><tbody>{data.items.map(record => {
        const p = record.payload
        const chosen = data.products.find(x => x.id === record.identity.product_id)
        return <tr key={record.id}><td><button type="button" className="row-item" onClick={() => onRecord(record)}><strong>{p.name}</strong><small>{p.document}</small></button></td>
          <td>{record.kind === 'internal' ? unitNames[p.business_unit] : p.source_label}<small>{record.kind === 'internal' ? regionNames[p.region] : 'Thị trường'}</small></td>
          <td className="mono">{p.mpn || '—'}</td><td><IdentityBadge status={record.identity.status} /><small>{chosen?.name || fptReasons[record.identity.reasons[0]]}</small></td>
          <td><button type="button" className="icon-button row-open" aria-label={'Xem định danh ' + p.record_key} onClick={() => onRecord(record)}><ArrowRight size={16} /></button></td></tr>
      })}</tbody></table></div> : <Notice title={data ? 'Không có quan sát phù hợp' : 'Đang đọc danh mục'} />}
    </section>
  </div>
}

export function IdentityDetail({ record, run, busy, analyst, providers, onSource, onInvestigate, onCancel, onConfirm, onMapping }: {
  record: ProductRecord; run: Run | null; busy: boolean; analyst: boolean; providers: ModelOption[]
  onSource: (s: string) => void; onInvestigate: (provider: IdentityProvider) => void; onCancel: (id: string) => void
  onConfirm: (product: string, part: string, reason: string) => void
  onMapping: (product: string, reason: string) => void
}) {
  const [choice, setChoice] = useState('')
  const [part, setPart] = useState('')
  const [comment, setComment] = useState('')
  const [checked, setChecked] = useState(false)
  const [mappingReason, setMappingReason] = useState('')
  const [provider, setProvider] = useState<IdentityProvider | null>(null)
  const selected = providers.find(option => option.id === provider) || providers.find(option => option.available)
  const runModel = providers.find(option => option.id === (run?.provider || 'deepseek'))
  const candidates = record.identity.candidates
  const phase = run?.status
  const active = phase === 'queued' || phase === 'running'
  const candidate = candidates.find(c => c.product_id === record.identity.product_id)
  const result = run?.result
  const needsReview = record.identity.status === 'review'
  const data = record.payload
  return <div className="stack detail">
    <div className="detail-intro"><div><IdentityBadge status={record.identity.status} /><p>{data.document} · {day(data.date)}</p></div>
      <EvidenceLink id={record.source_id} onSource={onSource}>Chứng từ gốc</EvidenceLink></div>
    <div className="explanation"><BadgeCheck size={20} /><div><strong>{candidate?.name || 'Chưa xác nhận cùng sản phẩm'}</strong>
      <p>{record.identity.reasons.map(r => fptReasons[r] || fptTerms[r] || r).join(' · ')}</p></div></div>
    <section className="panel inset"><div className="section-head compact"><div><h3>Ứng viên trong danh mục</h3><p>So sánh mã hãng và đặc điểm từng biến thể</p></div></div>
      {candidates.length ? <div className="fpt-candidate-list">{candidates.map(c => <article key={c.product_id}><div>
        <strong>{c.name}</strong><small>{c.mpn} · {c.connection} · {c.pack_size} chiếc/gói</small></div>
        <div>{c.conflicts.length ? <span className="soft-label">Khác {c.conflicts.map(x => fptTerms[x] || x).join(', ')}</span>
          : <span className="pill within_reference">Phù hợp các trường đã có</span>}
          <EvidenceLink id={c.evidence_id} onSource={onSource}>Căn cứ danh mục</EvidenceLink></div>
      </article>)}</div> : <p className="subtle">Chưa tìm được mã phù hợp trong danh mục được phép.</p>}
    </section>
    <section className="panel inset"><div className="section-head compact"><div><h3>Đề xuất định danh</h3>
      <p>{active ? 'Đang thu thập căn cứ' : selected?.available ? 'Đối chiếu tên gọi và các biến thể' : 'Chưa có mô hình AI sẵn sàng'}</p></div>
      {active && run ? <button className="button secondary" onClick={() => onCancel(run.id)}>Hủy lượt AI</button> :
        <button className="button primary" disabled={!analyst || !selected?.available || !record.trusted || busy}
          onClick={() => { if (selected) onInvestigate(selected.id) }}>
          <Sparkles size={16} />Đề xuất bằng AI</button>}</div>
      {analyst && <label className="field">Mô hình AI
        <select value={selected?.id || ''} disabled={active || busy} onChange={e => setProvider(e.target.value as IdentityProvider)}>
          {!selected && <option value="" disabled>Chưa có mô hình sẵn sàng</option>}
          {providers.map(option => <option key={option.id} value={option.id} disabled={!option.available}>
            {option.label}{option.available ? ` · ${option.model}` : ' · Chưa cấu hình'}
          </option>)}
        </select></label>}
      {result && <p>{runModel?.label || 'AI'} · {candidates.find(c => c.product_id === result.candidate_id)?.name || 'Chuyên viên xem lại'} · {
        Array.isArray(result.reason_codes) ? result.reason_codes.map(r => fptReasons[String(r)] || String(r)).join(', ') : ''
      }</p>}
      {run?.error && <p className="warning-text">Cần rà soát thủ công. Kết quả nhận diện theo quy tắc vẫn có sẵn.</p>}
      {run && <Activity run={run} onSource={onSource} />}
    </section>
    {needsReview && analyst && candidates.some(c => !c.conflicts.length) && <section className="panel inset">
      <h3>Xác nhận từ chứng từ</h3>
      <form className="form-stack" onSubmit={e => { e.preventDefault(); onConfirm(choice, part, comment) }}>
        <label className="field">Biến thể đã kiểm tra<select value={choice} onChange={e => { setChoice(e.target.value); setChecked(false) }} required>
          <option value="">Chọn mã từ danh mục</option>{candidates.filter(c => !c.conflicts.length).map(c =>
            <option key={c.product_id} value={c.product_id}>{c.name} · {c.mpn}</option>)}</select></label>
        <label className="field">Mã hãng trên chứng từ<input value={part} onChange={e => { setPart(e.target.value); setChecked(false) }} required maxLength={40} /></label>
        <label className="field">Nơi tìm thấy mã<textarea value={comment} onChange={e => setComment(e.target.value)} required minLength={8} maxLength={400} /></label>
        <label className="check"><input type="checkbox" checked={checked} onChange={e => setChecked(e.target.checked)} />Tôi đã đối chiếu mã với chứng từ được phép xem</label>
        <button className="button secondary" disabled={!checked || busy}><BadgeCheck size={17} />Xác nhận định danh</button>
      </form>
    </section>}
    {record.identity.status === 'conflict' && <div className="info-bar"><TriangleAlert size={16} />Đối chiếu lại mã hãng và cấu hình trước khi đưa giá vào so sánh.</div>}
    {data.local_item_code && <section className="panel inset"><h3>Mã hàng của đơn vị</h3>
      <p>{data.local_item_code} · {unitNames[data.business_unit] || data.business_unit}</p>
      {record.mapped_product && <p><strong>Đã lưu liên kết</strong> · {record.mapped_product}</p>}
      {analyst && candidate && !record.mapped_product && <form className="form-stack" onSubmit={e => {
        e.preventDefault(); onMapping(candidate.product_id, mappingReason)
      }}>
        <p className="subtle">Dùng liên kết này cho các đơn sau của cùng đơn vị khi thông số phù hợp.</p>
        <label className="field">Căn cứ liên kết mã nội bộ<textarea value={mappingReason} onChange={e => setMappingReason(e.target.value)} required minLength={8} maxLength={400} /></label>
        <button className="button secondary" disabled={busy}>Lưu liên kết mã nội bộ</button>
      </form>}
    </section>}
  </div>
}

export function PublicSource({ source }: { source: FptSource }) {
  const fields = Object.entries(source.payload.fields).filter(([, v]) => v !== null && v !== '')
  const purchase = source.purchase
  let unit = purchase?.unit || 'đơn vị'
  if (unit === 'EA') {
    const packSize = purchase?.pack_size || 0
    unit = 'đơn vị'
    if (packSize === 1) unit = 'chiếc'
    if (packSize > 1) unit = 'gói'
  }
  return <article className="source-card fpt-source">
    <div className="source-title"><FileSpreadsheet size={19} /><div><strong>{source.label}</strong><small>{source.payload.access_date ? 'Ngày xem nguồn ' + day(source.payload.access_date) : source.locator}</small></div></div>
    {source.payload.url && <a className="button secondary" href={source.payload.url} target="_blank" rel="noreferrer noopener">Mở trang nguồn<ArrowRight size={16} /></a>}
    {source.payload.capture && <p className="source-excerpt">{source.payload.capture}</p>}
    {purchase && <div className="purchase-total">
      <small>Giá trị dòng hàng, đã gồm VAT</small><strong>{currency(purchase.gross_total_vnd)}</strong>
      <span>{amount(purchase.qty)} {unit} × {currency(purchase.gross_unit_vnd)} / {unit}</span>
    </div>}
    <dl>{fields.filter(([key]) => !['capture','source_url'].includes(key)).map(([key, value]) => <div key={key}>
      <dt>{fptTerms[key] || key}{source.payload.columns?.[key] && <small>Cột {source.payload.columns[key]}</small>}</dt>
      <dd>{key === 'color' ? variants[String(value)] || String(value) : typeof value === 'number' ? amount(value) : String(value)}</dd>
    </div>)}</dl>
    <details className="details"><summary>Mã dấu vết nguồn</summary><code className="hash">{source.digest}</code></details>
  </article>
}
