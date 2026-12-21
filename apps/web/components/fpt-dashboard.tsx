'use client'

import { useCallback, useEffect, useState } from 'react'
import { Activity as ActivityIcon, ChevronDown, CircleHelp, Menu, ScanLine, Sparkles, Tag, TrendingUp, Workflow } from 'lucide-react'
import Link from 'next/link'
import type { Capabilities, Identity, IdentityProvider, Run, Session } from '../lib/api'
import { ApiError, api, fileForm } from '../lib/api'
import type { Benchmark, FptSource, Identities, ProductRecord, QuantityBand } from '../lib/fpt'
import { roleLabels } from '../lib/format'
import { FptPrices } from './fpt-prices'
import { IdentityDetail, IdentityTable, PublicSource } from './fpt-review'
import { Notice, Sheet } from './shared'
import { SystemStatus } from './review'
import { WorkspaceNav } from './workspace-nav'
import { ProductMaster } from './product-master'
import { ProductBrand } from './product-brand'

const nav = [
  { key: 'identity', label: 'Định danh sản phẩm', icon: ScanLine },
  { key: 'internal', label: 'Giá mua nội bộ', icon: TrendingUp },
  { key: 'market', label: 'Giá thị trường', icon: Tag },
] as const
type Page = (typeof nav)[number]['key'] | 'system'
const terminal = ['completed', 'failed', 'manual_review', 'cancelled']

export function FptDashboard() {
  const [page, setPage] = useState<Page>('identity')
  const [masterOpen, setMasterOpen] = useState(false)
  const [session, setSession] = useState<Session | null>(null)
  const [cap, setCap] = useState<Capabilities | null>(null)
  const [identity, setIdentity] = useState<Identities | null>(null)
  const [benchmark, setBenchmark] = useState<Benchmark | null>(null)
  const [product, setProduct] = useState('M185-GREY')
  const [period, setPeriod] = useState('2026-Q4')
  const [quantityBand, setQuantityBand] = useState<QuantityBand>('single')
  const [query, setQuery] = useState('')
  const [status, setStatus] = useState('')
  const [kind, setKind] = useState('')
  const [focused, setFocused] = useState<ProductRecord | null>(null)
  const [source, setSource] = useState<FptSource | null>(null)
  const [run, setRun] = useState<Run | null>(null)
  const [runId, setRunId] = useState<string | null>(null)
  const [menu, setMenu] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [feedback, setFeedback] = useState('')
  const [changed, setChanged] = useState(0)
  const analyst = session?.role === 'analyst'

  const report = useCallback((cause: unknown) => {
    const failure = cause as ApiError
    setError(failure.message + (failure.requestId ? ' · Mã yêu cầu ' + failure.requestId.slice(0, 8) : ''))
  }, [])

  const start = useCallback(async () => {
    try {
      let persona: Session
      try { persona = await api.get('/session') }
      catch (cause) {
        if (!(cause instanceof ApiError) || cause.status !== 401) throw cause
        persona = await api.post('/session', { identity: 'analyst' })
      }
      const capabilities = await api.get<Capabilities>('/capabilities')
      setSession(persona); setCap(capabilities); setError('')
    } catch (cause) { report(cause) }
  }, [report])

  useEffect(() => {
    const timer = setTimeout(() => { void start() }, 0)
    return () => clearTimeout(timer)
  }, [start])

  useEffect(() => {
    if (!session) return
    let live = true
    const timer = setTimeout(() => {
      api.get<Identities>('/fpt/identities?' + new URLSearchParams({q: query, status, kind}))
        .then(result => { if (live) setIdentity(result) }).catch(err => { if (live) report(err) })
    }, 180)
    return () => { live = false; clearTimeout(timer) }
  }, [session, query, status, kind, changed, report])

  useEffect(() => {
    if (!session || (page !== 'internal' && page !== 'market') || !identity?.products.length) return
    let live = true
    api.get<Benchmark>('/fpt/benchmarks?' + new URLSearchParams({product, period, quantity_band: quantityBand}))
      .then(result => { if (live) setBenchmark(result) }).catch(err => { if (live) report(err) })
    return () => { live = false }
  }, [session, page, identity?.products.length, product, period, quantityBand, changed, report])

  useEffect(() => {
    if (!runId) return
    let live = true
    const events = new EventSource('/api/runs/' + runId + '/events')
    let timer: ReturnType<typeof setTimeout>
    async function poll() {
      if (!live) return
      try {
        const record = await api.get<Run>('/runs/' + runId)
        if (!live) return
        setRun(record)
        if (terminal.includes(record.status)) {
          events.close()
          const capabilities = await api.get<Capabilities>('/capabilities')
          if (live) setCap(capabilities)
          return
        }
      } catch (cause) { if (live) report(cause) }
      if (live) timer = setTimeout(poll, 900)
    }
    events.addEventListener('run', (event: MessageEvent<string>) => {
      if (!live) return
      const observed = JSON.parse(event.data)
      setRun(old => old?.id === runId && !old.events?.some(e => e.seq === observed.seq)
        ? { ...old, events: [...(old.events || []), observed] } : old)
    })
    void poll()
    return () => { live = false; clearTimeout(timer); events.close() }
  }, [runId, report])

  async function perform<T>(task: () => Promise<T>, notice?: string) {
    setError(''); setFeedback(''); setBusy(true)
    try {
      const result = await task()
      if (notice) setFeedback(notice)
      return result
    } catch (cause) { report(cause); return null }
    finally { setBusy(false) }
  }

  function navigate(key: Page) {
    setPage(key); setMenu(false); setFeedback(''); setError('')
    if (key === 'identity') setMasterOpen(false)
    setFocused(null); setSource(null)
  }
  function chooseProduct(key: string) {
    setBenchmark(null)
    setProduct(key)
    setQuantityBand(identity?.products.find(p => p.id === key)?.default_quantity_band || 'single')
  }
  function choosePeriod(key: string) { setBenchmark(null); setPeriod(key) }
  function chooseQuantityBand(band: QuantityBand) { setBenchmark(null); setQuantityBand(band) }
  function openSource(id: string) { void perform(async () => setSource(await api.get<FptSource>('/fpt/sources/' + id))) }
  function openRecord(record: ProductRecord) {
    setFocused(record); setSource(null); setError(''); setFeedback('')
    setRun(null); setRunId(null)
  }
  async function changeRole(handle: Identity) {
    await perform(async () => {
      const next = await api.post<Session>('/session', { identity: handle }, session?.csrf_token)
      setIdentity(null); setBenchmark(null); setSource(null); setFocused(null); setRun(null); setRunId(null)
      setSession(next)
      setCap(await api.get<Capabilities>('/capabilities'))
      setPage('identity'); setMasterOpen(false)
    })
  }
  function importFile(file: File, kind: 'internal'|'market') {
    void perform(async () => {
      const result = await api.post<{ inserted: number; reused: number }>('/fpt/imports/' + kind, fileForm(file), session?.csrf_token)
      setChanged(n => n + 1)
      setFeedback(`Đã nhập ${result.inserted} quan sát · Dùng lại ${result.reused} nguồn đã có`)
    })
  }
  async function investigate(provider: IdentityProvider) {
    if (!focused) return
    await perform(async () => {
      const result = await api.post<{run_id: string}>('/fpt/observations/' + focused.id + '/investigate',
        {provider, rerun: !!run && terminal.includes(run.status) && (run.provider || 'deepseek') === provider}, session?.csrf_token)
      setRun(await api.get<Run>('/runs/' + result.run_id)); setRunId(result.run_id)
    })
  }

  const notices = <>
    {busy && <div className="info-bar" role="status"><span className="spinner" />Đang đọc dữ liệu</div>}
    {error && <div className="error-bar" role="alert"><CircleHelp size={17} />{error}<button className="text-button" onClick={() => setError('')}>Đóng</button></div>}
    {feedback && <div className="success-bar" role="status"><ScanLine size={17} />{feedback}</div>}
  </>
  const modal = !!(focused || source)
  const crumb = nav.find(item => item.key === page)?.label || 'Trạng thái hệ thống'
  return <div className="app-shell fpt-shell">
    <a className="skip-link" href="#fpt-content">Đến nội dung</a>
    <aside className={'sidebar fpt-rail' + (menu ? ' sidebar-open' : '')}>
      <ProductBrand onHome={() => navigate('identity')} />
      <p className="nav-caption">PHÂN TÍCH MUA SẮM</p>
      <nav aria-label="Điều hướng FPT">{nav.map(({key, label, icon: Icon}) =>
        <button key={key} className={page === key ? 'active' : ''} aria-current={page === key ? 'page' : undefined} onClick={() => navigate(key)}>
          <Icon size={19} strokeWidth={1.75} /><span>{label}</span>{page === key && <i />}</button>)}</nav>
      <footer className="rail-foot">
        <Link className="rail-page-link" href="/procurement#cai-tien"><Sparkles size={18} />Cải tiến</Link>
        <button className={page === 'system' ? 'active' : ''} onClick={() => navigate('system')}><ActivityIcon size={18} />Trạng thái hệ thống</button>
        <div className="rail-state"><span className={cap?.db_ready ? 'healthy' : ''} /><div><strong>{cap?.db_ready ? 'Kho dữ liệu sẵn sàng' : 'Đang kiểm tra kho dữ liệu'}</strong>
          <small>{cap?.dsh_state === 'verified' ? 'DSH đã kiểm chứng' : cap?.dsh_state === 'configured' ? 'DSH đã cấu hình' : 'Định danh theo căn cứ'}</small></div></div>
      </footer>
    </aside>
    <div className="app-main">
      <header className="topbar"><div className="breadcrumbs">
        <button className="icon-button mobile-toggle" onClick={() => setMenu(!menu)} aria-label="Mở điều hướng"><Menu size={21} /></button>
        <Workflow size={18} /><span>FPT Corporation</span><span className="slash">/</span><strong>{crumb}</strong></div>
        <div className="top-actions"><span className="demo-label"><i />Đơn mua nội bộ mô phỏng</span>
          <Link className="button secondary help-link" href="/help" aria-label="Trợ giúp"><CircleHelp size={17} /><span>Trợ giúp</span></Link>
          {session && <label className="persona"><span className="avatar">{session.name.split(' ').map(s => s[0]).join('')}</span>
            <span className="persona-name"><strong>{session.name}</strong><small>{roleLabels[session.role]}</small></span><ChevronDown size={15} />
            <select aria-label="Chuyển vai trò mô phỏng" value={session.handle} onChange={e => changeRole(e.target.value as Identity)}>
              <option value="analyst">Chuyên viên phân tích · Quang Minh</option><option value="buyer">Người mua · Minh Anh</option>
              <option value="reviewer">Người duyệt · Lan Phương</option></select></label>}
        </div></header>
      <WorkspaceNav active="analysis" />
      <main className="content" id="fpt-content">
        {!modal && notices}
        {session && page === 'identity' && <div className="segmented master-tabs" aria-label="Chế độ định danh">
          <button aria-pressed={!masterOpen} onClick={() => setMasterOpen(false)}>Quan sát đơn mua</button>
          <button aria-pressed={masterOpen} onClick={() => setMasterOpen(true)}>Danh mục sản phẩm chuẩn</button>
        </div>}
        {!session ? <Notice title={error ? 'Chưa mở được phiên FPT' : 'Đang mở phiên FPT'}>
          {error && <button className="button primary" onClick={start}>Thử lại</button>}</Notice> :
          page === 'identity' ? masterOpen ? <ProductMaster key={session.handle} analyst={analyst} csrf={session.csrf_token}
            changed={changed} onChanged={() => setChanged(n => n + 1)} onOrder={openRecord} onSource={openSource} /> :
            <IdentityTable data={identity} query={query} status={status} kind={kind} onQuery={setQuery} onStatus={setStatus}
              onKind={setKind} onRecord={openRecord} onFile={importFile} buyer={analyst} busy={busy} /> :
          page === 'system' ? <SystemStatus cap={cap} /> :
          <FptPrices data={benchmark?.period === period && benchmark.product_id === product && benchmark.quantity_band === quantityBand ? benchmark : null}
            product={product} period={period} quantityBand={quantityBand} onQuantityBand={chooseQuantityBand}
            products={identity?.products || []} onSource={openSource} onProduct={chooseProduct} onPeriod={choosePeriod}
            market={page === 'market'} onFile={importFile} analyst={analyst} busy={busy || identity === null} />}
      </main>
      {source ? <Sheet title="Bằng chứng nguồn" onClose={() => setSource(null)}>{notices}<PublicSource source={source} /></Sheet> :
        focused && <Sheet title={focused.payload.name} onClose={() => { setFocused(null); setError('') }}>
          {notices}<IdentityDetail key={focused.id} record={focused} run={run} busy={busy} analyst={analyst}
            providers={cap?.identity_providers || []}
            onSource={openSource} onInvestigate={investigate} onCancel={id => perform(async () => {
              await api.post('/runs/' + id + '/cancel', {}, session?.csrf_token)
              setRun(await api.get<Run>('/runs/' + id))
            })}
            onConfirm={(key, part, reason) => perform(async () => {
              const updated = await api.post<ProductRecord>('/fpt/observations/' + focused.id + '/confirm',
                {product_id: key, part_number: part, reason, version: focused.review_version}, session?.csrf_token)
              setFocused(updated); setChanged(n => n+1)
            }, 'Đã ghi nhận xác nhận định danh.')}
            onMapping={(key, reason) => perform(async () => {
              const updated = await api.post<ProductRecord>('/fpt/observations/' + focused.id + '/mapping',
                { product_id: key, reason, version: focused.review_version }, session?.csrf_token)
              setFocused(updated); setChanged(n => n+1)
            }, 'Đã lưu liên kết mã hàng nội bộ.')} /></Sheet>}
    </div>
  </div>
}
