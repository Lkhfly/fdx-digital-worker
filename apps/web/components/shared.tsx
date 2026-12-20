'use client'

import { useEffect, useRef } from 'react'
import type { ReactNode } from 'react'
import { ArrowUpRight, CircleHelp, FileSpreadsheet, Upload, X } from 'lucide-react'
import type { Evidence, Run, RunEvent } from '../lib/api'
import { amount, reason, stamp, statusLabels, terms, toolLabels } from '../lib/format'

export function Pill({ status }: { status: string }) {
  return <span className={'pill ' + status}><i />{statusLabels[status] || status}</span>
}

export function Notice({ children, title }: { children?: ReactNode; title: string }) {
  return <div className="notice"><CircleHelp size={22} aria-hidden /><strong>{title}</strong>{children && <p>{children}</p>}</div>
}

export function FileButton({ onFile, label, disabled }: { onFile: (file: File) => void; label: string; disabled?: boolean }) {
  const input = useRef<HTMLInputElement>(null)
  return <>
    <input aria-label={label} type="file" className="sr-only" ref={input} accept=".xlsx,.csv"
      onChange={e => { const file = e.currentTarget.files?.[0]; e.currentTarget.value = ''; if (file) onFile(file) }} />
    <button type="button" className="button primary" onClick={() => input.current?.click()} disabled={disabled}><Upload size={16} />{label}</button>
  </>
}

export function Sheet({ title, onClose, children }: { title: string; onClose: () => void; children: ReactNode }) {
  const ref = useRef<HTMLDialogElement>(null)
  useEffect(() => {
    const dialog = ref.current
    if (!dialog?.open) dialog?.showModal()
    return () => { if (dialog?.open) dialog.close() }
  }, [])
  return <dialog ref={ref} className="sheet" aria-labelledby="sheet-title" onCancel={e => { e.preventDefault(); onClose() }}>
    <header className="sheet-head"><div><span className="eyebrow">Hồ sơ đối chiếu</span><h2 id="sheet-title">{title}</h2></div>
      <button type="button" className="icon-button" aria-label="Đóng hồ sơ" onClick={onClose}><X size={20} /></button>
    </header>
    <div className="sheet-body">{children}</div>
  </dialog>
}

export function SourceCard({ record, compact = false }: { record: Evidence; compact?: boolean }) {
  const keyFields = ['line_id', 'sku', 'name', 'qty', 'unit_vnd', 'net_vnd', 'tax_basis', 'warranty_months', 'valid_to', 'eligible_suppliers']
  const entries = Object.entries(record.excerpt).filter(([key]) => !compact || keyFields.includes(key))
  return <div className="source-card">
    <div className="source-title"><FileSpreadsheet size={19} /><div><strong>{record.source}</strong><small>{record.sheet} · Dòng {record.row_number}</small></div></div>
    <dl>{entries.map(([key, value]) => <div key={key}><dt>{record.columns[key]?.label || terms[key] || key}
      {record.columns[key] && <small>{record.columns[key].column}{record.row_number}</small>}</dt><dd>{value === '' || value == null ? 'Chưa có' :
        Array.isArray(value) ? value.join(', ') : typeof value === 'number' ? amount(value) : String(value)}</dd></div>)}</dl>
    {!compact && <details className="details"><summary>Mã xác thực nguồn</summary><code className="hash">{record.hash}</code></details>}
  </div>
}

export function EvidenceLink({ id, onSource, children }: { id: string; onSource: (id: string) => void; children: ReactNode }) {
  return <button type="button" className="text-button" onClick={() => onSource(id)}>{children}<ArrowUpRight size={13} /></button>
}

function eventLabel(event: RunEvent) {
  if (event.kind === 'tool') return (toolLabels[String(event.payload.tool)] || 'Tra cứu được kiểm soát')
    + (event.payload.code === 'ok' ? '' : ' · ' + reason(String(event.payload.code)))
  if (event.kind === 'queued') return 'Tiếp nhận yêu cầu'
  if (event.kind === 'started') return 'Bắt đầu xử lý'
  if (event.kind === 'completed' && event.payload.validation === 'passed') return 'Đã kiểm chứng căn cứ'
  if (event.kind === 'interrupted') return 'Tiến trình gián đoạn'
  return statusLabels[event.kind] || event.kind
}

export function Activity({ run, onSource }: { run: Run; onSource: (id: string) => void }) {
  return <ol className="activity">{(run.events || []).map(event => <li key={event.seq}>
    <div className="event-dot" /><div><strong>{eventLabel(event)}</strong><small>{stamp(event.created_at)}
      {typeof event.payload.duration_ms === 'number' && ' · ' + amount(event.payload.duration_ms) + ' ms'}</small>
      {Array.isArray(event.payload.evidence_ids) && event.payload.evidence_ids.map((key, index) =>
        <EvidenceLink key={String(key)} id={String(key)} onSource={onSource}>Nguồn {index + 1}</EvidenceLink>)}
    </div>
  </li>)}</ol>
}
