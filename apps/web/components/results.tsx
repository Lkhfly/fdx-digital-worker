'use client'

import { useMemo, useState } from 'react'
import { ArrowDownToLine, ArrowDownUp, ArrowRight, CalendarDays, CircleHelp, FileText, Printer, Search, ShieldAlert, TrendingUp } from 'lucide-react'
import type { Case, Finding, Findings, Preview, Run } from '../lib/api'
import { amount, currency, day, percent, reason, statusLabels } from '../lib/format'
import { Notice, Pill } from './shared'

type SortKey = 'line_id' | 'name' | 'quantity' | 'net_vnd' | 'ref_vnd' | 'variance_pct' | 'gap_vnd' | 'status'
const headers: [SortKey, string][] = [
  ['name', 'Mặt hàng'], ['quantity', 'SL'], ['net_vnd', 'Giá thuần'], ['ref_vnd', 'Tham chiếu'],
  ['variance_pct', 'Thay đổi'], ['gap_vnd', 'Chênh lệch'], ['status', 'Kết quả'],
]

export function Results({ preview, data, selectedCase, run, onLine, choose, onAudit, onWork }: {
  preview: Preview | null; data: Findings | null; selectedCase: Case | null; run: Run | null
  onLine: (line: Finding) => void; choose: (id: string) => void; onAudit: () => void; onWork: () => void
}) {
  const [q, setQ] = useState('')
  const [filter, setFilter] = useState('')
  const [sort, setSort] = useState<SortKey>('line_id')
  const [reverse, setReverse] = useState(false)
  const items = useMemo(() => (data?.items || []).filter(line => (!filter || line.status === filter)
    && (line.name + ' ' + line.line_id + ' ' + line.sku).toLocaleLowerCase('vi').includes(q.trim().toLocaleLowerCase('vi')))
    .sort((a, b) => {
      const text = ['line_id', 'name', 'status'].includes(sort)
      const cmp = text ? String(a[sort] || '').localeCompare(String(b[sort] || ''), 'vi', { numeric: true })
        : Number(a[sort] ?? -Infinity) - Number(b[sort] ?? -Infinity)
      return (reverse ? -1 : 1) * cmp
    }), [data, q, filter, sort, reverse])

  if (!preview) return <Notice title="Chưa chọn báo giá"><button className="button primary" onClick={onWork}>Mở công việc<ArrowRight size={16} /></button></Notice>
  return <div className="stack">
    <div className="page-head">
      <div><span className="eyebrow">Đối chiếu mua sắm</span><h1>Kết quả kiểm tra</h1>
        <p>{selectedCase?.title} <span className="inline-divider" /> <CalendarDays size={14} /> {day(preview.as_of)} <span className="inline-divider" /> {preview.policy}</p></div>
      <div className="actions report-actions">
        <label className="select-label"><span className="sr-only">Phiên bản báo giá</span><select value={preview.revision_id} onChange={e => choose(e.target.value)}>
          {selectedCase?.revisions.map(v => <option key={v.id} value={v.id}>Bản {v.number} · {v.filename}</option>)}
        </select></label>
        {data?.run_id && <><button className="button secondary" onClick={() => window.print()}><Printer size={16} />In</button>
          <a className="button secondary" href={'/api/revisions/' + preview.revision_id + '/export'}><ArrowDownToLine size={16} />Xuất XLSX</a></>}
      </div>
    </div>
    {run?.mode === 'rules' && ['running','queued'].includes(run.status) && <div className="info-bar" role="status"><span className="spinner" />{statusLabels[run.status]} · Đối chiếu bằng quy tắc</div>}
    {data?.run_id ? <>
      <div className="kpi-grid">
        <article className="metric risk"><div><ShieldAlert size={20} /><h2>Vượt giá trần</h2></div>
          <strong>{currency(data.summary.ceiling_vnd)}</strong><small>Chênh lệch hợp đồng</small></article>
        <article className="metric opportunity"><div><TrendingUp size={20} /><h2>Cơ hội thương lượng</h2></div>
          <strong>{currency(data.summary.history_vnd)}</strong><small>So với đơn mua tương đương</small></article>
        <article className="metric review"><div><CircleHelp size={20} /><h2>Cần xác minh</h2></div>
          <strong>{amount(data.summary.unresolved)} <span>/ {data.summary.count} dòng</span></strong><small>Thiếu điều khoản hoặc tham chiếu</small></article>
      </div>
      <section className="panel results-panel">
        <div className="section-head"><div><h2>Chi tiết từng dòng</h2><p>{items.length} / {data.summary.count} dòng · Giá trị đã ghi nhận {currency(data.realized_vnd)}</p></div>
          <div className="table-controls">
            <label className="search"><Search size={16} /><input value={q} onChange={e => setQ(e.target.value)} placeholder="Tìm sản phẩm, mã dòng…" aria-label="Tìm sản phẩm" /></label>
            <select value={filter} onChange={e => setFilter(e.target.value)} aria-label="Lọc kết quả">
              <option value="">Mọi kết quả</option>{['above_ceiling','history_alert','needs_review','within_reference'].map(k =>
                <option key={k} value={k}>{statusLabels[k]}</option>)}</select>
          </div></div>
        <div className="scroll-table"><table className="data-table">
          <thead><tr>{headers.map(([key, title]) => <th key={key} aria-sort={sort === key ? reverse ? 'descending' : 'ascending' : 'none'}>
            <button onClick={() => { setReverse(sort === key && !reverse); setSort(key) }}>{title}<ArrowDownUp size={12} /></button>
          </th>)}<th aria-label="Mở hồ sơ" /></tr></thead>
          <tbody>{items.map(line => <tr key={line.line_id}>
            <td><button className="row-item" onClick={() => onLine(line)}><strong>{line.name}</strong><small>{line.line_id} · {line.sku || 'Chưa xác nhận SKU'}</small></button></td>
            <td className="numbers">{amount(line.quantity)}<small>{line.unit}</small></td>
            <td className="numbers" title={currency(line.net_vnd)}>{currency(line.net_vnd)}</td>
            <td className="numbers">{currency(line.ref_vnd)}{line.ref && <small>{line.ref}</small>}</td>
            <td className={line.status === 'above_ceiling' ? 'risk-text numbers' : 'numbers'}>{percent(line.variance_pct)}</td>
            <td className="numbers"><strong>{currency(line.gap_vnd)}</strong></td>
            <td><Pill status={line.status} /><small className="reason">{reason(line.reasons[0])}</small></td>
            <td><button type="button" className="icon-button row-open" aria-label={'Mở hồ sơ ' + line.line_id} onClick={() => onLine(line)}><ArrowRight size={17} /></button></td>
          </tr>)}</tbody>
        </table></div>
        {!items.length && <Notice title="Không có dòng phù hợp">Thử đổi nội dung tìm hoặc bộ lọc.</Notice>}
        <footer className="table-foot"><FileText size={15} /> Giá thuần chưa gồm VAT · Các khoản chênh lệch được theo dõi riêng theo căn cứ.</footer>
      </section>
    </> : <section className="panel"><Notice title="Chưa có kết quả đối chiếu">
      <button className="button primary" onClick={onAudit}>Chạy đối chiếu <ArrowRight size={16} /></button></Notice></section>}
  </div>
}
