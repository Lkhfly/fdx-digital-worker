'use client'

import { useEffect, useState } from 'react'
import { ArrowRight, ClipboardCheck, Search, Sparkles } from 'lucide-react'
import type { components } from '../lib/api.generated'
import { api } from '../lib/api'
import type { Evidence, Session } from '../lib/api'
import type { FptSource } from '../lib/fpt'
import { fptReasons, fptTerms } from '../lib/fpt'
import { reason, stamp, statusLabels } from '../lib/format'
import { PublicSource } from './fpt-review'
import { EvidenceLink, Notice, Sheet, SourceCard } from './shared'

type Schemas = components['schemas']
type ReviewItem = Schemas['Item']
type ReviewDetail = Schemas['Detail']
type Workflow = 'quote' | 'identity'
type Verdict = ReviewItem['review']['verdict']
type Filter = 'all' | Verdict
const verdicts: Record<Verdict, { label: string; theme: string }> = {
  improve: { label: 'Có thể cải thiện', theme: 'above_ceiling' },
  more_evidence: { label: 'Cần thêm căn cứ', theme: 'needs_review' },
  consistent: { label: 'Phù hợp căn cứ', theme: 'within_reference' },
}
const outcomes: Record<string, string> = { pending: 'Đang chờ', confirmed: 'Đã xác nhận', dismissed: 'Đã bỏ qua' }
const modelVerdicts: Record<string, string> = { supported: 'Có căn cứ', concern: 'Có điểm cần sửa', incomplete: 'Chưa đủ căn cứ' }
const errors: Record<string, string> = {
  invalid_assessment: 'Kết quả AI chưa đúng cấu trúc. Có thể thử lại.',
  unsupported_assessment_citation: 'AI dẫn nguồn ngoài hồ sơ. Kết quả đã bị từ chối.',
  assessment_input_changed: 'Dữ liệu đã thay đổi. Yêu cầu lại để đánh giá dữ liệu hiện tại.',
  interrupted: 'Lượt đánh giá bị gián đoạn.',
}
const PAGE_SIZE = 12

function ReviewBadge({ verdict }: { verdict: Verdict }) {
  const { label, theme } = verdicts[verdict]
  return <span className={'pill ' + theme}><i />{label}</span>
}

function Facts({ values }: { values: Schemas['Fact'][] }) {
  return <dl className="assessment-facts">{values.map(({ label, value }) =>
    <div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}</dl>
}

function ReviewPanel({ detail, onSource, onQuote, onAssess, onCancel, sending }: {
  detail: ReviewDetail; onSource: (id: string) => void; onQuote: (link: Schemas['QuoteLink']) => void
  onAssess: () => void; onCancel: () => void; sending: boolean
}) {
  const { item, ai, quote } = detail
  const run = ai.run
  const running = run?.status === 'queued' || run?.status === 'running'
  const sources = new Map(detail.sources.map((source, i) => [`N${i + 1}`, source]))
  return <section className="panel assessment-detail" aria-label="Chi tiết đánh giá">
    <div className="section-head"><div><h2>{item.code} · {item.name}</h2>
      <p>{item.origin}{quote?.historical && ' · Phiên bản trước'}</p></div><ReviewBadge verdict={item.review.verdict} /></div>
    <div className="assessment-body">
      <div className="assessment-trace">
        <section><h3>Dữ liệu đầu vào</h3><Facts values={detail.input} /></section>
        <section><h3>Kết quả FDX đã đưa ra</h3><p className="assessment-verdict">{item.result}</p>
          <Facts values={detail.output} />
          {!!detail.reasons.length && <p className="subtle">{detail.reasons.map(code => fptReasons[code] || reason(code)).join(' · ')}</p>}
          {detail.prior && <div className="assessment-prior">
            <strong>Đề xuất AI trước đó</strong>
            <p>{detail.prior.action}{detail.prior.value && ' · ' + detail.prior.value}</p>
            <small>{detail.prior.model || (detail.prior.provider === 'qwen' ? 'Qwen' : 'DeepSeek')} · {stamp(detail.prior.at)}</small>
            <div className="actions">{detail.sources.filter(entry => detail.prior?.evidence_ids.includes(entry.id))
              .map(entry => <EvidenceLink key={entry.id} id={entry.id} onSource={onSource}>{entry.label}</EvidenceLink>)}</div>
          </div>}
        </section>
      </div>
      <section className="assessment-review">
        <ClipboardCheck size={20} aria-hidden="true" />
        <div><h3>Đánh giá theo quy tắc</h3><strong>{item.review.title}</strong>
          <p>{item.review.reason}</p>
          <p><strong>Việc nên làm</strong> · {item.review.next_step}</p></div>
      </section>
      <details className="details assessment-sources">
        <summary>Nguồn dùng để đánh giá ({detail.sources.length})</summary>
        {detail.sources.map((entry, index) => <div key={entry.id}>
          <EvidenceLink id={entry.id} onSource={onSource}>N{index + 1} · {entry.label}</EvidenceLink>
          <small>{entry.document}{entry.reason && ' · ' + reason(entry.reason)}
            {!!entry.conflicts.length && ' · Khác ' + entry.conflicts.map(field => fptTerms[field] || field).join(', ')}</small>
        </div>)}
      </details>
      <section className="assessment-feedback">
        <div className="section-head compact"><h3>{quote ? 'Phản hồi của người mua' : 'Xác nhận của chuyên viên'}</h3>
          {quote && <button type="button" className="button secondary" onClick={() => onQuote(quote)}>
            Mở dòng báo giá <ArrowRight size={15} />
          </button>}
        </div>
        {!detail.feedback.length && <p className="subtle">{quote ? 'Chưa có phản hồi. Có thể ghi quyết định từ dòng báo giá.' : 'Chưa có xác nhận của chuyên viên.'}</p>}
        {detail.feedback.map((feedback, index) => <div className="assessment-note" key={feedback.at + index}>
          <small>{outcomes[feedback.outcome] || feedback.outcome}{feedback.code && feedback.code !== 'identity_confirmed' && ' · ' + reason(feedback.code)} · {stamp(feedback.at)}</small>
          <p>{feedback.note}</p>
        </div>)}
      </section>
      <section className="assessment-ai" aria-label="Đánh giá thêm bằng DeepSeek">
        <div className="section-head compact"><div><h3>Đánh giá thêm bằng DeepSeek</h3>
          <p>AI nhận dữ kiện, kết quả và mã phản hồi bên dưới, rồi trả về nhận xét, đề xuất và nguồn dẫn.</p></div>
          {running && run.can_cancel ? <button className="button secondary" disabled={sending} onClick={onCancel}>Hủy đánh giá</button> :
            <button className="button secondary" disabled={!ai.enabled || sending || running || run?.status === 'completed'} onClick={onAssess}>
              <Sparkles size={16} />{run && !running && run.status !== 'completed' ? 'Thử lại đánh giá AI' : 'Đánh giá bằng AI'}
            </button>}
        </div>
        {ai.blocker ? <p className="subtle">{ai.blocker}</p> : <p className="subtle">Tối đa {ai.budget_usd} USD/lượt. Ghi chú tự do của người mua chỉ hiển thị trong FDX.</p>}
        {ai.input && <details className="details"><summary>Xem dữ liệu gửi cho AI</summary>
          <pre className="assessment-json">{JSON.stringify(ai.input, null, 2)}</pre>
        </details>}
        {running && <p role="status" className="subtle">{statusLabels[run.status]} · {run.model}</p>}
        {run?.error && <p role="status" className="subtle">{errors[run.error] || 'Chưa nhận được đánh giá hợp lệ từ DeepSeek.'}</p>}
        {run?.status === 'cancelled' && <p role="status" className="subtle">Đã hủy đánh giá AI.</p>}
        {run?.result && <div className="assessment-ai-result">
          <strong>Nhận xét AI · {modelVerdicts[run.result.verdict]}</strong>
          <p>{run.result.finding}</p><p><strong>Đề xuất</strong> · {run.result.next_step}</p>
          <div className="actions">{run.result.evidence.map(reference => {
            const evidence = sources.get(reference)
            return evidence && <EvidenceLink key={reference} id={evidence.id} onSource={onSource}>{reference} · {evidence.label}</EvidenceLink>
          })}</div>
        </div>}
      </section>
    </div>
  </section>
}

export function Improvement({ session, finding, onQuote, onWork, onAnalyst }: {
  session: Session; finding: string | null; onQuote: (link: Schemas['QuoteLink']) => void
  onWork: () => void; onAnalyst: () => void
}) {
  const [workflow, setWorkflow] = useState<Workflow>(session.role === 'analyst' && !finding ? 'identity' : 'quote')
  const [listing, setListing] = useState<{ workflow: Workflow; items: ReviewItem[] } | null>(null)
  const [selected, setSelected] = useState<string | null>(finding)
  const [detail, setDetail] = useState<ReviewDetail | null>(null)
  const [source, setSource] = useState<{ quote: Evidence } | { product: FptSource } | null>(null)
  const [filter, setFilter] = useState<Filter>('all')
  const [search, setSearch] = useState('')
  const [limit, setLimit] = useState(PAGE_SIZE)
  const [revision, setRevision] = useState(0)
  const [error, setError] = useState('')
  const [sending, setSending] = useState(false)
  const allowed = workflow === 'quote' || session.role === 'analyst'
  const items = listing?.workflow === workflow ? listing.items : null
  const visible = items?.filter(item => (filter === 'all' || item.review.verdict === filter) &&
    [item.code, item.name, item.origin].join(' ').toLocaleLowerCase('vi').includes(search.trim().toLocaleLowerCase('vi'))) || []
  const selectedId = selected || visible[0]?.id
  const path = '/improvement/' + workflow
  const current = detail?.item.id === selectedId ? detail : null

  useEffect(() => {
    if (!allowed) return
    const ctl = new AbortController()
    api.get<ReviewItem[]>(path, { signal: ctl.signal })
      .then(result => { if (!ctl.signal.aborted) setListing({ workflow, items: result }) })
      .catch(e => { if (!ctl.signal.aborted) setError(e.message) })
    return () => ctl.abort()
  }, [allowed, path, workflow])

  useEffect(() => {
    if (!allowed || !selectedId) return
    const ctl = new AbortController()
    let timer: ReturnType<typeof setTimeout>
    async function read() {
      try {
        const data = await api.get<ReviewDetail>(path + '/' + selectedId, { signal: ctl.signal })
        if (ctl.signal.aborted) return
        setDetail(data)
        if (data.ai.run?.status === 'queued' || data.ai.run?.status === 'running') timer = setTimeout(read, 1100)
      } catch (e) { if (!ctl.signal.aborted) setError((e as Error).message) }
    }
    void read()
    return () => { ctl.abort(); clearTimeout(timer) }
  }, [allowed, path, selectedId, revision])

  function choose(next: Workflow) {
    setWorkflow(next); setSelected(null); setFilter('all'); setSearch(''); setLimit(PAGE_SIZE); setError('')
  }

  async function openSource(id: string) {
    setError('')
    try {
      if (workflow === 'quote') setSource({ quote: await api.get<Evidence>('/evidence/' + id) })
      else setSource({ product: await api.get<FptSource>('/fpt/sources/' + id) })
    } catch (e) { setError((e as Error).message) }
  }

  async function assess(cancel = false) {
    setError(''); setSending(true)
    try {
      if (cancel && current?.ai.run) await api.post('/runs/' + current.ai.run.id + '/cancel', {}, session.csrf_token)
      else await api.post(path + '/' + selectedId + '/assess', { consent: true, retry: !!current?.ai.run }, session.csrf_token)
      setRevision(n => n + 1)
    } catch (e) { setError((e as Error).message) }
    finally { setSending(false) }
  }

  return <div className="stack"><div className="page-head"><div><h1>Cải tiến</h1>
    <p>Rà lại kết quả FDX đã đưa ra, tìm điểm cần sửa và xem căn cứ trước khi thay đổi quy trình.</p></div></div>
    <div className="segmented" aria-label="Loại kết quả">
      <button aria-pressed={workflow === 'quote'} onClick={() => choose('quote')}>Báo giá</button>
      <button aria-pressed={workflow === 'identity'} onClick={() => choose('identity')}>Định danh sản phẩm</button>
    </div>
    {error && <div className="error-bar" role="alert">{error}</div>}
    {!allowed ? <Notice title="Định danh sản phẩm dành cho chuyên viên phân tích">
      <button className="button secondary" onClick={onAnalyst}>Chuyển sang Quang Minh</button>
    </Notice> : items?.length === 0 && !current ? <Notice title="Chưa có kết quả báo giá để đánh giá">
      Chạy đối chiếu một báo giá trong Công việc. <button className="text-button" onClick={onWork}>Mở Công việc</button>
    </Notice> : <div className="assessment-layout">
      <section className="panel assessment-list" aria-label="Danh sách kết quả">
        <div className="section-head"><div><h2>Kết quả để xem lại</h2><p>{items ? `${items.length} dòng trong phạm vi được phép` : 'Đang đọc kết quả'}</p></div></div>
        <div className="assessment-filters">
          <label className="search"><Search size={16} aria-hidden="true" /><input aria-label="Tìm kết quả" placeholder="Tìm mã, tên, chứng từ…" value={search}
            onChange={e => { setSearch(e.target.value); setSelected(null); setLimit(PAGE_SIZE) }} /></label>
          <select aria-label="Lọc theo đánh giá" value={filter} onChange={e => { setFilter(e.target.value as Filter); setSelected(null); setLimit(PAGE_SIZE) }}>
            <option value="all">Mọi đánh giá</option>
            {Object.entries(verdicts).map(([value, entry]) =>
              <option key={value} value={value}>{entry.label}{items ? ` (${items.filter(i => i.review.verdict === value).length})` : ''}</option>)}
          </select>
        </div>
        <div className="assessment-items">{visible.slice(0, limit).map(item => <button type="button" key={item.id} className="assessment-item"
          aria-pressed={item.id === selectedId} onClick={() => { setSelected(item.id); setError('') }}>
          <span><strong>{item.code} · {item.name}</strong><small>{item.origin}</small></span>
          <ReviewBadge verdict={item.review.verdict} />
        </button>)}</div>
        {items && !visible.length && <Notice title="Chưa có kết quả phù hợp" />}
        {visible.length > limit && <button className="button secondary assessment-more" onClick={() => setLimit(n => n + PAGE_SIZE)}>Xem thêm kết quả</button>}
      </section>
      {current ? <ReviewPanel detail={current} onSource={openSource} onQuote={onQuote}
        onAssess={() => { void assess() }} onCancel={() => { void assess(true) }} sending={sending} /> :
        <Notice title={selectedId ? 'Đang đọc dữ liệu và kết quả' : 'Chọn một kết quả để xem căn cứ'} />}
    </div>}
    {source && <Sheet title="Nguồn trong lượt đánh giá" onClose={() => setSource(null)}>
      {'quote' in source ? <SourceCard record={source.quote} /> : <PublicSource source={source.product} />}
    </Sheet>}
  </div>
}
