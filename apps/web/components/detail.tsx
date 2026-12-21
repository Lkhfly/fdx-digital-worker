'use client'

import { useEffect, useState } from 'react'
import { ArrowRight, Calculator, Clipboard, FileText, History, MessageSquareText, RotateCcw, ShieldCheck, Sparkles } from 'lucide-react'
import type { Capabilities, Case, Decision, Difference, Evidence, Finding, Preview, Run, Simulation } from '../lib/api'
import { api } from '../lib/api'
import { amount, currency, percent, reason, statusLabels, terms } from '../lib/format'
import { Activity, EvidenceLink, FileButton, Pill, SourceCard } from './shared'

export const WARRANTY_12 = '03_revision_12m.xlsx'
export const WARRANTY_36 = '04_revision_36m.xlsx'
const DRAFT = 'Anh/chị vui lòng xác nhận thời hạn bảo hành của sản phẩm này?'

type ReviewEvidence = {
  approved_warranty: number | null; missing_warranty: boolean
  sources: { id: string; label: string; kind: string; reason?: string }[]
}
const sourceKinds: Record<string, string> = {
  approved_warranty: 'Bảo hành', ceiling: 'Giá trần hợp đồng', history: 'Đơn mua trước',
  reference: 'Tham chiếu áp dụng', excluded: 'Tham chiếu loại trừ',
}

export type DetailProps = {
  line: Finding; preview: Preview; currentCase: Case; change: Difference | null; cap: Capabilities | null
  run: Run | null; buyer: boolean; onSource: (id: string) => void; busy: boolean
  onSimulate: (quantity: number) => Promise<Simulation | null>; onInvestigate: (question: 'explain' | 'clarify') => void
  onDecision: (value: Decision) => void; onRevision: (file: File, parent: string) => void
  loadRevision: (sample: string, parent: string) => void; onCancel: (id: string) => void; onFeedback: () => void
}

export function Detail({ line, preview, currentCase, change, cap, run, buyer, onSource, busy,
  onSimulate, onInvestigate, onDecision, onRevision, loadRevision, onCancel, onFeedback }: DetailProps) {
  const [quantity, setQuantity] = useState(Number(line.quantity || 1))
  const [scenario, setScenario] = useState<Simulation | null>(null)
  const [view, setView] = useState<'evidence' | 'simulation' | 'clarification' | 'decision' | 'revision'>('evidence')
  const [sources, setSources] = useState<Evidence[]>([])
  const [sourcesError, setSourcesError] = useState(false)
  const [evidenceSearch, setEvidenceSearch] = useState<ReviewEvidence | null>(null)
  const [evidencePreview, setEvidencePreview] = useState<Evidence | null>(null)
  const [searchingEvidence, setSearchingEvidence] = useState(false)
  const [searchError, setSearchError] = useState('')
  const [draft, setDraft] = useState(DRAFT)
  const [reviewed, setReviewed] = useState(false)
  const [copied, setCopied] = useState(false)
  const [copyFailed, setCopyFailed] = useState(false)
  const [action, setAction] = useState<Decision['action']>('request_requote')
  const [outcome, setOutcome] = useState<Decision['outcome']>('pending')
  const [justification, setJustification] = useState('')
  const [correction, setCorrection] = useState<Decision['correction']>(null)
  const [parent, setParent] = useState(preview.revision_id)
  const isCurrent = currentCase.head === preview.revision_id
  const dshEnabled = cap?.dsh_state !== 'unavailable' && !!cap?.db_ready
  const active = run?.finding_id === line.id ? run : null
  const isRunning = active && ['queued', 'running'].includes(active.status)
  const foundWarranty = evidenceSearch?.approved_warranty

  useEffect(() => {
    let active = true
    const key = line.selected_evidence_id || line.evidence_ids[1]
    Promise.all([line.evidence_ids[0], key].filter(Boolean).map(id => api.get<Evidence>('/evidence/' + id)))
      .then(records => { if (active) setSources(records) }).catch(() => { if (active) setSourcesError(true) })
    return () => { active = false }
  }, [line.evidence_ids, line.selected_evidence_id])

  const compareExplanation = line.status === 'above_ceiling' ?
    `Ở ${amount(line.quantity)} chiếc, giá trần ${line.ref} áp dụng ở mức ${currency(line.ref_vnd)}. Giá báo thuần cao hơn ${percent(line.variance_pct)}, tương ứng ${currency(line.gap_vnd)}.` :
    line.status === 'history_alert' ?
      `Giá báo thuần cao hơn ${percent(line.variance_pct)} so với đơn mua ${line.ref} cùng điều kiện.` :
      line.status === 'within_reference' ? `Giá thuần nằm trong tham chiếu ${line.ref}.` :
      `Cần xác minh trước khi tính chênh lệch. ${reason(line.reasons[0])}.`

  async function copyDraft() {
    try { await navigator.clipboard.writeText(draft); setCopied(true); setCopyFailed(false) }
    catch { setCopyFailed(true) }
  }

  async function findEvidence() {
    setSearchingEvidence(true)
    setSearchError('')
    try { setEvidenceSearch(await api.get<ReviewEvidence>('/findings/' + line.id + '/review-evidence')) }
    catch (error) { setSearchError((error as Error).message) }
    finally { setSearchingEvidence(false) }
  }

  function recordWarrantyFeedback(months: number) {
    setAction('close_review')
    setOutcome('confirmed')
    setCorrection('warranty_already_provided')
    setJustification(`Phụ lục đã duyệt ghi bảo hành ${months} tháng cho dòng ${line.line_id}. Kiểm tra phụ lục trước khi hỏi lại.`)
    setView('decision')
  }

  return <div className="stack detail">
    <div className="detail-intro"><div><Pill status={line.status} /><p>{line.sku || 'Chưa xác nhận SKU'} · {amount(line.quantity)} {line.unit}</p></div>
      <div className="detail-price"><small>Đơn giá thuần</small><strong>{currency(line.net_vnd)}</strong></div></div>
    <div className="explanation"><ShieldCheck size={21} /><div><strong>Kết luận theo quy tắc</strong><p>{compareExplanation}</p>
      {line.dat_history_pct != null && line.history_ref && <p>
        Đơn {line.history_ref.ref} ở mức {currency(line.history_ref.net_vnd)}. Thay đổi {percent(line.dat_history_pct)} theo phép tính gốc của Proterial.
        {' '}<EvidenceLink id={line.history_ref.evidence_id} onSource={onSource}>Đơn mua trước</EvidenceLink>
      </p>}</div></div>
    <div className="detail-tabs" aria-label="Thao tác hồ sơ">
      <button onClick={() => setView('evidence')} aria-pressed={view === 'evidence'}><FileText size={15} />Bằng chứng</button>
      <button onClick={() => setView('simulation')} aria-pressed={view === 'simulation'}><Calculator size={15} />Thử số lượng khác</button>
      <button onClick={() => setView('clarification')} aria-pressed={view === 'clarification'}><MessageSquareText size={15} />Soạn câu hỏi</button>
      <button onClick={() => setView('revision')} aria-pressed={view === 'revision'}><History size={15} />Bản sửa đổi</button>
      <button onClick={() => setView('decision')} aria-pressed={view === 'decision'}><ShieldCheck size={15} />Ghi nhận quyết định</button>
    </div>
    {view === 'evidence' && <>
      <div className="section-head compact"><div><h3>Căn cứ đối chiếu</h3><p>Báo giá và nguồn tham chiếu</p></div>
        {buyer && isCurrent && line.status !== 'within_reference' && <button className="button secondary" disabled={!dshEnabled || busy || !!isRunning}
          onClick={() => onInvestigate(line.status === 'needs_review' ? 'clarify' : 'explain')}><Sparkles size={16} />Giải thích</button>}</div>
      {sourcesError && <div className="error-bar" role="alert">Không tải được nguồn. Thử lại từ mã bằng chứng.</div>}
      <div className="source-grid">{sources.map(record => <SourceCard key={record.id} record={record} compact />)}</div>
      {line.exclusions.length > 0 && <div className="panel inset"><h3>Tham chiếu loại trừ</h3>
        {line.exclusions.map(ref => <p key={ref.evidence_id}><EvidenceLink id={ref.evidence_id} onSource={onSource}>{ref.ref}</EvidenceLink> · {reason(ref.reason)}</p>)}</div>}
      <section className="panel inset">
        <div className="section-head compact"><div><h3>Tìm thêm bằng chứng</h3><p>Tra trong phụ lục và nguồn được cấp quyền của dòng này.</p></div>
          <button className="button secondary" onClick={findEvidence} disabled={searchingEvidence || busy}>{searchingEvidence ? 'Đang tìm' : 'Tìm trong hồ sơ'}</button></div>
        {searchError && <p role="alert">{searchError}</p>}
        {evidenceSearch && <div aria-live="polite">
          {evidenceSearch.approved_warranty != null && <p><strong>Đã tìm thấy bảo hành {evidenceSearch.approved_warranty} tháng.</strong> Đối chiếu phụ lục, rồi ghi phản hồi nếu trợ lý đã bỏ sót nguồn này.</p>}
          {evidenceSearch.missing_warranty && evidenceSearch.approved_warranty == null && <p>Chưa thấy phụ lục xác nhận bảo hành. Dùng Soạn câu hỏi để yêu cầu nhà cung cấp xác nhận.</p>}
          {evidenceSearch.sources.map(source => <p key={source.id}>
            <EvidenceLink id={source.id} onSource={id => api.get<Evidence>('/evidence/' + id)
              .then(setEvidencePreview).catch(error => setSearchError(error.message))}>{source.label}</EvidenceLink> · {sourceKinds[source.kind]}
            {source.reason && ' · ' + reason(source.reason)}
          </p>)}
          {!evidenceSearch.sources.length && !evidenceSearch.missing_warranty && <p>Chưa có nguồn bổ sung được cấp quyền cho dòng này.</p>}
          {evidencePreview && <SourceCard record={evidencePreview} compact />}
          {buyer && isCurrent && foundWarranty != null && <button className="button secondary"
            onClick={() => recordWarrantyFeedback(foundWarranty)}>Ghi phản hồi bảo hành</button>}
        </div>}
      </section>
      {!dshEnabled && <div className="info-bar"><Sparkles size={16} />DeepSeek Harness chưa sẵn sàng. Có thể xem căn cứ và phép tính ở trên.</div>}
      {active && <section className="panel inset"><div className="section-head compact"><div><h3>Hoạt động DeepSeek Harness</h3>
        <p>{active.verified ? 'Đã kiểm chứng lượt gọi và nguồn trả về' : reason(active.error) === '—' ? statusLabels[active.status] : reason(active.error)}</p></div>
        {isRunning && <button className="button secondary" onClick={() => onCancel(active.id)}>Hủy lượt chạy</button>}</div>
        {typeof active.result?.question_vi === 'string' && <blockquote>{active.result.question_vi}</blockquote>}
        <Activity run={active} onSource={onSource} /></section>}
    </>}
    {view === 'simulation' && <section className="panel inset"><h3>Thử số lượng khác</h3><p className="subtle">Mô phỏng · Số lượng gốc {amount(line.quantity)} {line.unit}</p>
      <form className="inline-form" onSubmit={async e => { e.preventDefault(); setScenario(await onSimulate(quantity)) }}>
        <label>Số lượng thử <input type="number" min={1} max={10000000} step={1} value={quantity} onChange={e => setQuantity(Number(e.target.value))} required /></label>
        <button className="button primary" disabled={!buyer || busy}>Tính mô phỏng</button>
        <button type="button" className="button secondary" onClick={async () => {
          const original = Number(line.quantity)
          setQuantity(original); setScenario(original > 0 ? await onSimulate(original) : null)
        }} disabled={!buyer || busy}><RotateCcw size={16} />Khôi phục</button>
      </form>
      {scenario && <div className="scenario cards-mini" role="status"><Pill status={scenario.result.status} />
        <p><strong>{amount(scenario.scenario_qty)} chiếc</strong> · {scenario.result.ref || 'Chưa có tham chiếu'} · {percent(scenario.result.variance_pct)}</p>
        <p>{currency(scenario.result.gap_vnd)} · {reason(scenario.result.reasons[0])}</p>
        {scenario.result.exclusions.map(ref => <p key={ref.ref}>{ref.ref} · {reason(ref.reason)}</p>)}
        {scenario.result.history_ref && <p>Lịch sử {scenario.result.history_ref.ref} · {percent(scenario.result.dat_history_pct)}</p>}</div>}
    </section>}
    {view === 'clarification' && <section className="panel inset"><div className="section-head compact"><div><h3>Soạn câu hỏi</h3>
      <p>{line.reasons.includes('missing_warranty') ? 'Mẫu theo quy tắc · xác nhận bảo hành' : 'Câu hỏi để người mua rà soát'}</p></div>
      <button className="button secondary" disabled={!buyer || !dshEnabled || !isCurrent || !!isRunning || busy} onClick={() => onInvestigate('clarify')}><Sparkles size={16} />Điều tra DSH</button></div>
      {typeof active?.result?.question_vi === 'string' && <button className="text-button" onClick={() => {
        setDraft(String(active.result?.question_vi)); setReviewed(false)
      }}>Dùng câu hỏi đã kiểm chứng <ArrowRight size={15} /></button>}
      <label className="field">Nội dung dự thảo<textarea value={draft} onChange={e => { setDraft(e.target.value); setReviewed(false); setCopied(false) }} maxLength={500} /></label>
      <label className="check"><input type="checkbox" checked={reviewed} onChange={e => setReviewed(e.target.checked)} />Tôi đã xem lại nội dung</label>
      <button className="button primary" disabled={!reviewed || !draft.trim() || !buyer} onClick={copyDraft}><Clipboard size={16} />{copied ? 'Đã sao chép' : 'Sao chép câu hỏi'}</button>
      {copyFailed && <p role="alert">Trình duyệt chưa cấp quyền sao chép. Chọn nội dung để sao chép thủ công.</p>}
      {active && <Activity run={active} onSource={onSource} />}
    </section>}
    {view === 'revision' && <section className="panel inset">
      <div className="section-head compact"><div><h3>Tải bản sửa đổi</h3><p>Chọn bản gốc để so sánh từng trường.</p></div></div>
      <label className="field">Bản gốc để so sánh<select value={parent} onChange={e => setParent(e.target.value)}>
        {currentCase.revisions.map(v => <option key={v.id} value={v.id}>Bản {v.number} · {v.filename}</option>)}</select></label>
      <div className="actions"><FileButton label="Tải bản mới" onFile={file => onRevision(file, parent)} disabled={!buyer || busy} />
        <button className="button secondary" disabled={!buyer || busy} onClick={() => loadRevision(WARRANTY_12, parent)}>Mẫu 12 tháng</button>
        <button className="button secondary" disabled={!buyer || busy} onClick={() => loadRevision(WARRANTY_36, parent)}>Mẫu 36 tháng</button></div>
      {change?.parent_id && <div className="revision-diff"><h3>Trước và sau</h3>
        {change.changes.map(c => <div key={c.line_id + c.field} className="diff-row"><strong>{c.line_id} · {terms[c.field] || c.field}</strong>
          <EvidenceLink id={c.before_evidence_id} onSource={onSource}>{c.before || 'Chưa có'}</EvidenceLink><ArrowRight size={14} />
          <EvidenceLink id={c.after_evidence_id} onSource={onSource}>{c.after || 'Chưa có'}</EvidenceLink>{c.review && <Pill status="needs_review" />}</div>)}
        {change.added.map(item => <p key={item.line_id}>Đã thêm <EvidenceLink id={item.evidence_id} onSource={onSource}>{item.line_id}</EvidenceLink></p>)}
        {change.removed.map(item => <p key={item.line_id}>Đã xóa <EvidenceLink id={item.evidence_id} onSource={onSource}>{item.line_id}</EvidenceLink></p>)}
        {!change.changes.length && !change.added.length && !change.removed.length && <p>Không có trường thay đổi.</p>}</div>}
    </section>}
    {view === 'decision' && <section className="panel inset"><h3>Ghi nhận quyết định</h3>
      {line.decision && <p className="info-bar">Đã ghi nhận phiên bản {line.decision_version} · {String(line.decision.reason)}</p>}
      {Boolean(line.decision?.correction) && <button className="button secondary" onClick={onFeedback}>Xem phản hồi trong Cải tiến</button>}
      <form className="form-stack" onSubmit={e => { e.preventDefault(); onDecision({
        action, outcome, reason: justification, version: line.decision_version ?? 0, correction: outcome === 'confirmed' ? correction : null,
      }) }}>
        <label className="field">Hành động<select value={action} onChange={e => setAction(e.target.value as Decision['action'])}>
          <option value="request_requote">Yêu cầu báo giá lại</option><option value="ask_warranty">Xác minh bảo hành</option>
          <option value="review_history">Kiểm tra đơn mua trước</option><option value="close_review">Đóng rà soát</option></select></label>
        <label className="field">Căn cứ của người mua<textarea value={justification} onChange={e => setJustification(e.target.value)} minLength={3} maxLength={500} required /></label>
        <label className="field">Kết quả<select value={outcome} onChange={e => setOutcome(e.target.value as Decision['outcome'])}>
          <option value="pending">Đang chờ</option><option value="confirmed">Đã xác nhận</option><option value="dismissed">Bỏ qua sau khi xem</option></select></label>
        {outcome === 'confirmed' && <label className="field">Nguyên nhân sửa (nếu có)<select value={correction ?? ''} onChange={e => setCorrection((e.target.value || null) as Decision['correction'])}>
          <option value="">Chọn nguyên nhân</option><option value="warranty_already_provided">Bằng chứng bảo hành đã có</option>
          <option value="terms_conflict">Điều khoản mâu thuẫn</option><option value="reference_ineligible">Tham chiếu không phù hợp</option></select></label>}
        <button className="button primary" disabled={!buyer || !isCurrent || busy}>Lưu quyết định</button>
      </form>
    </section>}
  </div>
}
