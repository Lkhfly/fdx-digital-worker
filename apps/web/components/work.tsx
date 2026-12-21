'use client'

import { ArrowDownToLine, ArrowRight, ChevronRight, ClipboardCheck, FileCheck2, FileSpreadsheet, Plus, Upload } from 'lucide-react'
import type { Capabilities, Case, Preview, Run } from '../lib/api'
import { day, stamp } from '../lib/format'
import { FileButton, Pill, Notice } from './shared'

export const SAMPLE = '01_quote_v1.xlsx'
export const EVIDENCE_SAMPLE = '11_evidence_walkthrough.xlsx'
const sampleNames = [
  [SAMPLE, 'Báo giá gốc', '4 mặt hàng'],
  ['02_references.xlsx', 'Nguồn tham chiếu', 'Hợp đồng và đơn mua'],
  ['03_revision_12m.xlsx', 'Bản sửa bảo hành', '12 tháng'],
  ['04_revision_36m.xlsx', 'Bản sửa bảo hành', '36 tháng'],
  ['05_bids.xlsx', 'Báo giá cạnh tranh', '3 nhà cung cấp'],
  ['06_peer_orders.xlsx', 'Đơn mua theo vùng', '6 đơn mô phỏng'],
]

type WorkProps = {
  cases: Case[]; runs: Run[]; current: Preview | null; cap: Capabilities | null; busy: boolean
  upload: (file: File) => void; useSample: () => void; useEvidenceSample: () => void; audit: (rerun?: boolean) => void
  openCase: (id: string) => void; onRun: (run: Run) => void; showResults: () => void
}

export function Work({ cases, runs, current, cap, busy, upload, useSample, useEvidenceSample, audit, openCase, onRun, showResults }: WorkProps) {
  return <div className="stack work">
    <section className="work-hero">
      <div className="hero-lines" aria-hidden />
      <div className="work-hero-content">
        <span className="hero-kicker"><span /> QUY TRÌNH MUA SẮM</span>
        <h1>Kiểm tra báo giá</h1>
        <p>Đối chiếu giá trần, đơn mua trước và điều kiện thương mại trên từng dòng báo giá.</p>
        <div className="actions">
          <FileButton onFile={upload} label="Tải báo giá" disabled={busy} />
          <button className="button hero-secondary" onClick={useSample} disabled={busy}><FileSpreadsheet size={17} />Dùng tệp mẫu<ArrowRight size={15} /></button>
          <button className="button hero-secondary" onClick={useEvidenceSample} disabled={busy}>Dùng mẫu tìm bằng chứng</button>
        </div>
        <small>XLSX hoặc CSV UTF-8 · 5 MB · Tối đa 2.000 dòng</small>
      </div>
      <div className="hero-mark" aria-hidden><ClipboardCheck size={90} strokeWidth={1.05} /></div>
    </section>
    {current && <section className="panel import-preview">
      <div className="section-head"><div className="heading-with-icon"><div className="feature-icon"><FileCheck2 size={19} /></div>
        <div><h2>Xem trước dữ liệu</h2><p>{current.filename} · Bản {current.number} · {day(current.as_of)}</p></div>
      </div><div className="actions"><button className="button secondary" onClick={showResults}>Mở kết quả</button>
        <button className="button primary" onClick={() => audit()} disabled={busy}>Chạy đối chiếu<ArrowRight size={16} /></button></div></div>
      <div className="preview-cells">{current.lines.slice(0, 6).map(line =>
        <div className="preview-line" key={line.line_id}><span className="mono">{line.line_id}</span><span>{line.name}</span>
          <span className="subtle">{line.qty || '—'} chiếc</span>{line.issues.length > 0 && <Pill status="needs_review" />}</div>)}
        {current.lines.length > 6 && <small className="subtle">Và {current.lines.length - 6} dòng khác</small>}
      </div>
      <details className="details"><summary>Ánh xạ {Object.keys(current.columns).length} cột và tiêu đề</summary>
        <div className="mapping">{Object.entries(current.columns).map(([key, col]) =>
          <div key={key}><code>{col.column}</code><strong>{col.label}</strong><small>{col.heading}</small></div>)}</div>
      </details>
    </section>}
    <section className="panel samples">
      <div className="section-head"><div><h2>Tệp mẫu</h2><p>Dữ liệu phục vụ trình diễn</p></div><FileSpreadsheet size={20} className="subtle" /></div>
      <div className="sample-grid">{sampleNames.map(([name, title, detail]) =>
        <article className="sample" key={name}><div className="file-icon"><FileSpreadsheet size={19} /></div>
          <div><strong>{title}</strong><small>{detail}</small></div>
          <div className="sample-links"><a className="icon-button" href={'/api/samples/' + name} aria-label={'Tải XLSX ' + title + ' ' + detail}><ArrowDownToLine size={18} /></a>
            <a className="tiny-link" href={'/api/samples/' + name.replace('.xlsx', '.csv')} aria-label={'Tải CSV ' + title + ' ' + detail}>CSV</a></div>
        </article>)}</div>
    </section>
    <div className="work-grid">
      <section className="panel"><div className="section-head"><div><h2>Hồ sơ gần đây</h2><p>{cases.length} hồ sơ trong không gian này</p></div><Plus size={20} className="subtle" /></div>
        {cases.length ? <div className="list">{cases.slice(0, 6).map(c => <button key={c.id} onClick={() => openCase(c.id)} className="list-row">
          <FileSpreadsheet size={18} /><span><strong>{c.title}</strong><small>{stamp(c.created_at)} · {c.supplier || 'Chưa có NCC'}</small></span><ChevronRight size={16} />
        </button>)}</div> : <Notice title="Chưa có hồ sơ">Tải báo giá hoặc dùng tệp mẫu để bắt đầu.</Notice>}
      </section>
      <section className="panel"><div className="section-head"><div><h2>Lượt chạy gần đây</h2><p>{cap?.dsh_state === 'verified' ? 'DSH đã kiểm chứng' : 'Đối chiếu bằng quy tắc'}</p></div><Upload size={19} className="subtle" /></div>
        {runs.length ? <div className="list">{runs.slice(0, 5).map(run => <button key={run.id} className="list-row" onClick={() => onRun(run)}>
          <span><strong>{run.mode === 'rules' ? 'Đối chiếu báo giá' : run.mode === 'dsh' ? 'Điều tra DSH' : 'Đánh giá kỹ năng'}</strong><small>{stamp(run.created_at)}</small></span><Pill status={run.status} />
        </button>)}</div> : <Notice title="Chưa có lượt chạy" />}
      </section>
    </div>
  </div>
}
