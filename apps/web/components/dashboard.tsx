'use client'

import { useCallback, useEffect, useState } from 'react'
import {
  Activity as ActivityIcon, ArrowRight, ChartNoAxesCombined, ChevronDown, CircleHelp, ClipboardList,
  FileCheck2, GitCompareArrows, LayoutGrid, Menu, ShieldCheck, Sparkles,
} from 'lucide-react'
import Link from 'next/link'
import type { Capabilities, Case, Comparison, Difference, Evidence, Finding, Findings, Identity, Preview, Run, RunEvent, Session, Simulation } from '../lib/api'
import { ApiError, api, fileForm, sampleFile } from '../lib/api'
import { roleLabels } from '../lib/format'
import { Detail } from './detail'
import { Differences, Insights, Suppliers, SystemStatus } from './review'
import { Results } from './results'
import { Activity, Notice, Pill, Sheet, SourceCard } from './shared'
import { EVIDENCE_SAMPLE, SAMPLE, Work } from './work'
import { WorkspaceNav } from './workspace-nav'
import { Improvement } from './improvement'
import { ProductBrand } from './product-brand'

const nav = [
  { key: 'work', label: 'Công việc', icon: LayoutGrid },
  { key: 'results', label: 'Kết quả kiểm tra', icon: FileCheck2 },
  { key: 'suppliers', label: 'So sánh nhà cung cấp', icon: GitCompareArrows },
  { key: 'insights', label: 'Phân tích tập đoàn', icon: ChartNoAxesCombined },
  { key: 'improvement', label: 'Cải tiến', icon: Sparkles },
  { key: 'system', label: 'Trạng thái hệ thống', icon: ActivityIcon },
] as const
type Page = (typeof nav)[number]['key']
const terminal = new Set(['completed', 'manual_review', 'failed', 'cancelled'])

export function Dashboard() {
  const [page, setPage] = useState<Page>('work')
  const [menuOpen, setMenuOpen] = useState(false)
  const [session, setSession] = useState<Session | null>(null)
  const [cap, setCap] = useState<Capabilities | null>(null)
  const [cases, setCases] = useState<Case[]>([])
  const [runs, setRuns] = useState<Run[]>([])
  const [selectedCase, setSelectedCase] = useState<Case | null>(null)
  const [preview, setPreview] = useState<Preview | null>(null)
  const [findings, setFindings] = useState<Findings | null>(null)
  const [diff, setDiff] = useState<Difference | null>(null)
  const [comparison, setComparison] = useState<Comparison | null>(null)
  const [lineId, setLineId] = useState<string | null>(null)
  const [reviewFinding, setReviewFinding] = useState<string | null>(null)
  const [source, setSource] = useState<Evidence | null>(null)
  const [openRun, setOpenRun] = useState<Run | null>(null)
  const [runId, setRunId] = useState<string | null>(null)
  const [run, setRun] = useState<Run | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')
  const buyer = session?.role === 'buyer'
  const activeLine = findings?.items.find(line => line.id === lineId)

  const report = useCallback((failure: unknown) => {
    setError(failure instanceof ApiError ? failure.message + (failure.requestId ? ' · Mã yêu cầu ' + failure.requestId.slice(0, 8) : '')
      : failure instanceof Error ? failure.message : 'Có lỗi khi kết nối. Vui lòng thử lại.')
  }, [])
  const refresh = useCallback(async () => {
    const [list, recent, capabilities] = await Promise.all([
      api.get<Case[]>('/cases'), api.get<Run[]>('/runs'), api.get<Capabilities>('/capabilities'),
    ])
    setCases(list); setRuns(recent); setCap(capabilities)
  }, [])
  const start = useCallback(async () => {
    if (window.location.hash === '#cai-tien') setPage('improvement')
    try {
      let value: Session
      try { value = await api.get<Session>('/session') }
      catch (failure) {
        if (!(failure instanceof ApiError) || failure.status !== 401) throw failure
        value = await api.post<Session>('/session', { identity: 'buyer' })
      }
      setSession(value)
      await refresh()
      setError('')
    } catch (failure) { report(failure) }
  }, [refresh, report])
  useEffect(() => {
    const timer = setTimeout(() => { void start() }, 0)
    return () => clearTimeout(timer)
  }, [start])

  const readRevision = useCallback(async (id: string) => {
    const [revision, output, changes] = await Promise.all([
      api.get<Preview>('/revisions/' + id),
      api.get<Findings>('/revisions/' + id + '/findings'),
      api.get<Difference>('/revisions/' + id + '/diff'),
    ])
    setPreview(revision); setFindings(output); setDiff(changes)
    return output
  }, [])

  useEffect(() => {
    if (!runId) return
    let stopped = false
    const source = new EventSource('/api/runs/' + runId + '/events')
    let timer: ReturnType<typeof setTimeout>
    async function read() {
      if (stopped) return
      try {
        const current = await api.get<Run>('/runs/' + runId)
        if (stopped) return
        setRun(current)
        if (terminal.has(current.status)) {
          stopped = true
          source.close()
          if (current.mode === 'rules') {
            if (current.status === 'completed') {
              await readRevision(current.revision_id)
              setPage('results')
            } else if (current.status === 'failed') setError('Đối chiếu gặp lỗi. Hãy thử chạy lại.')
          }
          await refresh()
          return
        }
      } catch (failure) {
        if (!stopped) report(failure)
      }
      if (!stopped) timer = setTimeout(read, 950)
    }
    source.addEventListener('run', (message: MessageEvent<string>) => {
      if (stopped) return
      const event = JSON.parse(message.data) as RunEvent
      setRun(old => old?.id === runId && !old.events?.some(item => item.seq === event.seq)
        ? { ...old, events: [...(old.events || []), event] } : old)
    })
    void read()
    return () => { stopped = true; clearTimeout(timer); source.close() }
  }, [runId, readRevision, refresh, report])

  async function perform<T>(work: () => Promise<T>, ok?: string) {
    setBusy(true); setError(''); setSuccess('')
    try {
      const result = await work()
      if (ok) setSuccess(ok)
      return result
    } catch (failure) { report(failure); return null }
    finally { setBusy(false) }
  }
  async function navigate(next: Page) {
    setPage(next); setMenuOpen(false); setSuccess('')
    if (next === 'suppliers' && selectedCase) {
      await perform(async () => setComparison(await api.get<Comparison>('/cases/' + selectedCase.id + '/comparison')))
    }
  }
  async function loadCase(id: string, revision?: string) {
    const item = await api.get<Case>('/cases/' + id)
    setSelectedCase(item)
    setLineId(null); setComparison(null)
    return readRevision(revision || item.head)
  }
  async function changeIdentity(handle: Identity, destination?: Page) {
    await perform(async () => {
      const next = await api.post<Session>('/session', { identity: handle }, session?.csrf_token)
      setSession(next); setRunId(null); setRun(null); setOpenRun(null); setSource(null); setLineId(null); setReviewFinding(null)
      setPreview(null); setFindings(null); setDiff(null); setSelectedCase(null); setComparison(null)
      setCases([]); setRuns([])
      await refresh()
      setPage(current => current === page ? destination ?? (handle === 'analyst' ? 'insights' : 'work') : current)
    })
  }
  async function upload(file: File) {
    const next = await api.post<Preview>('/cases', fileForm(file), session?.csrf_token)
    await loadCase(next.case_id, next.revision_id)
    await refresh()
    setPage('work')
  }
  async function startAudit(revision: Preview, rerun = false) {
    const result = await api.post<{run_id: string}>('/revisions/' + revision.revision_id + '/audit', { rerun }, session?.csrf_token)
    setRun(await api.get<Run>('/runs/' + result.run_id)); setRunId(result.run_id)
    setPage('results')
  }
  async function revise(file: File, parent: string) {
    if (!selectedCase) return
    const next = await api.post<Preview>('/cases/' + selectedCase.id + '/revisions',
      fileForm(file, { parent_id: parent, expected_head: selectedCase.head }), session?.csrf_token)
    await loadCase(next.case_id, next.revision_id)
    setLineId(null)
    await startAudit(next)
  }
  async function addBids(file: File) {
    if (!selectedCase) return
    await api.post('/cases/' + selectedCase.id + '/bids', fileForm(file), session?.csrf_token)
    setComparison(await api.get<Comparison>('/cases/' + selectedCase.id + '/comparison'))
  }
  const sourceLink = (id: string) => { void perform(async () => setSource(await api.get<Evidence>('/evidence/' + id))) }
  function openFinding(item: Finding) { setLineId(item.id || null); setSource(null); setError(''); setSuccess('') }
  async function investigate(question: 'explain' | 'clarify') {
    if (!activeLine?.id) return
    await perform(async () => {
      const result = await api.post<{run_id: string}>('/findings/' + activeLine.id + '/investigate',
        { question, rerun: !!run && run.finding_id === activeLine.id && terminal.has(run.status) }, session?.csrf_token)
      setRun(await api.get<Run>('/runs/' + result.run_id)); setRunId(result.run_id)
    })
  }

  const notices = <>
    {busy && <div className="info-bar" role="status"><span className="spinner" />Đang xử lý yêu cầu</div>}
    {error && <div className="error-bar" role="alert"><CircleHelp size={18} /><span>{error}</span><button className="text-button" onClick={() => setError('')}>Đóng</button></div>}
    {success && <div className="success-bar" role="status"><ShieldCheck size={17} />{success}</div>}
  </>
  const hasDialog = !!(source || activeLine || openRun)
  const crumb = nav.find(n => n.key === page)?.label
  return <div className="app-shell">
    <a className="skip-link" href="#work-content">Đến nội dung</a>
    <aside className={'sidebar' + (menuOpen ? ' sidebar-open' : '')}>
      <ProductBrand onHome={() => navigate('work')} />
      <p className="nav-caption">KHÔNG GIAN LÀM VIỆC</p>
      <nav aria-label="Điều hướng chính">{nav.slice(0, 5).map(({key, label, icon: Icon}) =>
        <button key={key} className={page === key ? 'active' : ''} aria-current={page === key ? 'page' : undefined} onClick={() => navigate(key)}>
          <Icon size={19} strokeWidth={1.75} /><span>{label}</span>{page === key && <i />}</button>)}</nav>
      <footer className="rail-foot"><button className={page === 'system' ? 'active' : ''} onClick={() => navigate('system')}>
        <ActivityIcon size={18} /><span>Trạng thái hệ thống</span></button>
        <div className="rail-state"><span className={cap?.db_ready ? 'healthy' : ''} /><div><strong>{cap?.db_ready ? 'Kho dữ liệu sẵn sàng' : 'Kho dữ liệu chưa sẵn sàng'}</strong>
          <small>{cap?.dsh_state === 'verified' ? 'DSH đã kiểm chứng' : cap?.dsh_state === 'configured' ? 'DSH đã cấu hình' : 'Chế độ theo quy tắc'}</small></div></div></footer>
    </aside>
    <div className="app-main">
      <header className="topbar">
        <div className="breadcrumbs"><button className="icon-button mobile-toggle" onClick={() => setMenuOpen(!menuOpen)} aria-label="Mở điều hướng"><Menu size={21} /></button>
          <ClipboardList size={18} /><span>Mua sắm</span><span className="slash">/</span><strong>{crumb}</strong></div>
        <div className="top-actions"><span className="demo-label"><i />Dữ liệu mô phỏng</span>
          <Link className="button secondary help-link" href="/help#ho-so-mua-sam" aria-label="Trợ giúp"><CircleHelp size={17} /><span>Trợ giúp</span></Link>
          {session && <label className="persona"><span className="avatar">{session.name.split(' ').map(s => s[0]).join('')}</span><span className="persona-name">
            <strong>{session.name}</strong><small>{roleLabels[session.role]}</small></span>
            <ChevronDown size={15} /><select aria-label="Chuyển vai trò mô phỏng" value={session.handle} onChange={e => {
              const handle = e.target.value as Identity
              void changeIdentity(handle, page === 'improvement' ? 'improvement' : undefined)
            }}>
              <option value="buyer">Người mua · Minh Anh</option><option value="reviewer">Người duyệt · Lan Phương</option>
              <option value="analyst">Chuyên viên phân tích · Quang Minh</option>
            </select></label>}
        </div>
      </header>
      <WorkspaceNav active="procurement" />
      <main id="work-content" className="content">
        {!hasDialog && notices}
        {!session ? <Notice title={error ? 'Chưa kết nối được phiên làm việc' : 'Đang mở phiên mô phỏng'}>
          {error ? <button className="button primary" onClick={start}>Thử lại<ArrowRight size={16} /></button> : 'Đang kiểm tra dịch vụ FDX.'}
        </Notice> : <>
          {page === 'work' && !buyer && <div className="info-bar workspace-role">
            <span>Dùng vai trò người mua để tải báo giá hoặc chạy đối chiếu.</span>
            <button className="button secondary" disabled={busy} onClick={() => changeIdentity('buyer')}>Chuyển sang Minh Anh</button>
          </div>}
          {page === 'work' && <Work cases={cases} runs={runs} current={preview} cap={cap} busy={busy || !buyer}
            upload={file => perform(() => upload(file))} useSample={() => perform(async () => upload(await sampleFile(SAMPLE)))}
            useEvidenceSample={() => perform(async () => upload(await sampleFile(EVIDENCE_SAMPLE)))}
            audit={rerun => preview && perform(() => startAudit(preview, rerun))} showResults={() => navigate('results')}
            openCase={id => perform(async () => setPage((await loadCase(id)).run_id ? 'results' : 'work'))}
            onRun={record => perform(async () => setOpenRun(await api.get<Run>('/runs/' + record.id)))} />}
          {page === 'results' && <div className="stack"><Results preview={preview} data={findings} selectedCase={selectedCase} run={run}
            onLine={openFinding} choose={id => perform(async () => { setLineId(null); await readRevision(id) })}
            onAudit={() => preview && perform(() => startAudit(preview))} onWork={() => navigate('work')} />
            <Differences data={diff} onSource={sourceLink} /></div>}
          {page === 'suppliers' && <Suppliers data={comparison} selectedCase={selectedCase} buyer={buyer} busy={busy}
            onFile={file => perform(() => addBids(file), 'Đã cập nhật báo giá nhà cung cấp.')}
            onSample={file => perform(async () => addBids(await sampleFile(file)), 'Đã cập nhật báo giá nhà cung cấp.')} onSource={sourceLink} />}
          {page === 'insights' && <Insights key={session.handle} analyst={session.role === 'analyst'} />}
          {page === 'improvement' && <Improvement key={session.handle} session={session} finding={reviewFinding}
            onWork={() => navigate('work')} onAnalyst={() => changeIdentity('analyst', 'improvement')}
            onQuote={link => perform(async () => {
              const result = await loadCase(link.case_id, link.revision_id)
              setPage('results')
              setLineId(result.items.find(item => item.line_id === link.line)?.id || null)
            })} />}
          {page === 'system' && <SystemStatus cap={cap} />}
        </>}
      </main>
      {source ? <Sheet title="Chứng từ nguồn" onClose={() => setSource(null)}>{notices}<SourceCard record={source} /></Sheet> :
        activeLine && preview && selectedCase ? <Sheet title={activeLine.line_id + ' · ' + activeLine.name} onClose={() => { setLineId(null); setError('') }}>
          {notices}<Detail key={activeLine.id} line={activeLine} preview={preview} currentCase={selectedCase} change={diff} cap={cap}
            run={run} buyer={buyer} busy={busy} onSource={sourceLink}
            onFeedback={() => { setReviewFinding(activeLine.id || null); setLineId(null); void navigate('improvement') }}
            onSimulate={quantity => perform(() => api.post<Simulation>('/revisions/' + preview.revision_id + '/simulate', { line_id: activeLine.line_id, quantity }, session?.csrf_token))}
            onInvestigate={investigate} onDecision={value => perform(async () => {
              await api.post('/findings/' + activeLine.id + '/decision', value, session?.csrf_token)
              await readRevision(preview.revision_id)
            }, 'Đã lưu quyết định người mua.')}
            onRevision={(file, parent) => perform(() => revise(file, parent))}
            loadRevision={(file, parent) => perform(async () => revise(await sampleFile(file), parent))}
            onCancel={id => perform(async () => { await api.post('/runs/' + id + '/cancel', {}, session?.csrf_token); setRun(await api.get<Run>('/runs/' + id)) })} />
        </Sheet> : openRun ? <Sheet title="Hoạt động lượt chạy" onClose={() => setOpenRun(null)}>
          {notices}<Pill status={openRun.status} /><Activity run={openRun} onSource={sourceLink} />
          <button className="button primary" onClick={() => perform(async () => {
            await loadCase(openRun.case_id, openRun.revision_id); setOpenRun(null); setPage('results')
          })}>Mở kết quả <ArrowRight size={16} /></button></Sheet> : null}
    </div>
  </div>
}
