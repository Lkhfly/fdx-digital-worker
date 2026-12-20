'use client'

import { useCallback, useEffect, useState } from 'react'
import { Check, ClipboardList, FlaskConical, GitCompareArrows, ShieldCheck, Sparkles } from 'lucide-react'
import type { Capabilities, Session } from '../lib/api'
import { api } from '../lib/api'
import { amount, reason, stamp } from '../lib/format'
import { Notice } from './shared'

type Score = {
  observed: number; failures: number; correct: number; accuracy_pct: number | null
  unnecessary_questions: number; missed_ceiling: number; unauthorized_disclosures: number
  unsupported_accepted_citations: number; median_latency_ms: number | null; cost_usd: string | null
}
type Replay = {
  id: string; mode: string; status: string; created_at: string
  metrics: { sample_count: number; observed_runs: number; expected_runs: number; validated_examples: number
    variants: { baseline: Score; candidate: Score } }
}
type Version = {
  id: string; label: string; hash: string; state: string; origin: string; parent_id: string | null
  correction_cases: string[]; diff: string; replays: Replay[]
  decisions: { id: string; action: string; reason: string; created_at: string }[]
}
type Learning = {
  versions: Version[]
  feedback: { cause: string; outcome: string; seeded: boolean; case_id: string; case_label: string }[]
  counts: Record<string, number>
  heldout: { count: number; conditions: Record<string, number> }
}
const scoreLabels: [keyof Score, string][] = [
  ['observed', 'Lượt mô hình hoàn tất'], ['failures', 'Lượt lỗi'], ['accuracy_pct', 'Độ chính xác (%)'],
  ['unnecessary_questions', 'Câu hỏi bảo hành thừa'], ['missed_ceiling', 'Bỏ sót vượt giá trần'],
  ['unauthorized_disclosures', 'Tiết lộ vượt quyền'], ['unsupported_accepted_citations', 'Trích dẫn sai được chấp nhận'],
  ['median_latency_ms', 'Trung vị thời gian (ms)'], ['cost_usd', 'Chi phí ước tính (USD)'],
]
const states: Record<string, string> = {
  active: 'Đang áp dụng', draft: 'Bản nháp', retired: 'Đã thay thế', rejected: 'Đã từ chối', rolled_back: 'Đã hoàn tác',
  approve: 'Phê duyệt', rollback: 'Hoàn tác', reject: 'Từ chối',
  pass: 'Đạt yêu cầu', no_gain: 'Chưa đạt mục tiêu cải tiến', inconclusive: 'Chưa đủ dữ liệu để kết luận',
  running: 'Đang chạy', queued: 'Đang chờ',
}

export function Skills({ session, cap, track }: { session: Session; cap: Capabilities | null; track: (id: string) => void }) {
  const [data, setData] = useState<Learning | null>(null)
  const [error, setError] = useState('')
  const [note, setNote] = useState('')
  const [busy, setBusy] = useState(false)
  const [selected, setSelected] = useState<string | null>(null)
  const [reasonText, setReasonText] = useState('')
  const [reps, setReps] = useState(1)
  const allowed = session.role !== 'analyst'
  const refresh = useCallback(async () => {
    if (allowed) setData(await api.get<Learning>('/skills'))
  }, [allowed])
  useEffect(() => {
    const load = async () => { try { await refresh() } catch (e) { setError((e as Error).message) } }
    void load()
    const check = setInterval(load, 3500)
    return () => clearInterval(check)
  }, [refresh])
  const versions = data?.versions || []
  const candidate = versions.find(v => v.id === selected) || [...versions].reverse().find(v => v.parent_id)
  const replay = candidate?.replays[0]
  const feedback = data?.feedback || []
  const configured = cap?.dsh_state === 'verified' || cap?.dsh_state === 'configured'

  async function submit(path: string, payload: object, message: string) {
    setBusy(true); setError(''); setNote('')
    try {
      const result = await api.post<{ skill_id?: string; run_id?: string }>('/skills' + path, payload, session.csrf_token)
      if (result.skill_id) setSelected(result.skill_id)
      if (result.run_id) track(result.run_id)
      await refresh()
      setNote(message)
    } catch (e) { setError((e as Error).message) }
    finally { setBusy(false) }
  }

  return <div className="stack"><div className="page-head"><div><span className="eyebrow">Giám sát quy trình</span><h1>Cải tiến</h1>
    <p>Phản hồi đã xác nhận, kiểm định và phê duyệt kỹ năng</p></div></div>
    {!allowed ? <Notice title="Phản hồi dành cho người mua và người duyệt" /> : <>
      {error && <div className="error-bar" role="alert">{error}</div>}
      {note && <div className="success-bar" role="status"><ShieldCheck size={17} />{note}</div>}
      <div className="kpi-grid">
        <article className="metric opportunity"><div><ClipboardList size={19} /><h2>Hồ sơ đã xác nhận</h2></div>
          <strong>{amount(data?.counts.warranty_already_provided ?? 0)}</strong><small>Nguyên nhân · Bằng chứng bảo hành đã có</small></article>
        <article className="metric review"><div><FlaskConical size={19} /><h2>Tập kiểm định giữ lại</h2></div>
          <strong>{amount(data?.heldout.count ?? 0)}</strong><small>4 nhóm điều kiện mua sắm</small></article>
        <article className="metric opportunity"><div><Check size={19} /><h2>Phiên bản đang dùng</h2></div>
          <strong>{versions.find(v => v.state === 'active')?.label || '—'}</strong>
          <small>Cho lượt điều tra mới</small></article>
      </div>
      <section className="panel"><div className="section-head"><div><h2>Phản hồi dẫn đến đề xuất</h2><p>Bằng chứng bảo hành cần được kiểm tra trước khi đặt câu hỏi</p></div>
        <div className="actions"><button className="button secondary" disabled={busy || feedback.length < 3}
          onClick={() => submit('/proposals', { mode: 'manual' }, 'Đã tạo bản nháp thủ công.')}><GitCompareArrows size={16} />Mở bản nháp</button>
          <button className="button primary" disabled={busy || !configured || feedback.length < 3}
            onClick={() => submit('/proposals', { mode: 'live' }, 'Đã xếp hàng đề xuất DSH.')}><Sparkles size={16} />Đề xuất bằng DSH</button></div></div>
        {feedback.map((f, i) => <div className="excluded-row" key={f.case_id + f.cause + i}><strong>{f.case_label}</strong>
          <span>{f.outcome}</span><span className="soft-label">{f.seeded ? 'Lịch sử mô phỏng' : reason(f.cause)}</span></div>)}
      </section>
      {candidate && <section className="panel">
        <div className="section-head"><div><h2>{candidate.label} · {states[candidate.state]}</h2>
          <p>{candidate.origin === 'manual' ? 'Soạn thủ công' : 'Đề xuất DSH'} · {candidate.correction_cases.length} hồ sơ phản hồi · Mã {candidate.hash.slice(0, 10)}</p></div>
          <div className="actions"><button className="button secondary" disabled={busy} onClick={() =>
            submit('/' + candidate.id + '/replay', { mode: 'offline' }, 'Đã kiểm tra cấu trúc và bằng chứng của tập giữ lại.')}>Kiểm tra ngoại tuyến</button>
            <label className="select-label"><span className="sr-only">Số lần chạy mỗi ca</span><select value={reps} onChange={e => setReps(Number(e.target.value))}>
              <option value={1}>1 lượt mỗi ca</option><option value={3}>3 lượt mỗi ca</option>
            </select></label><button className="button primary" disabled={busy || !configured} onClick={() =>
              submit('/' + candidate.id + '/replay', { mode: 'live', repetitions: reps }, 'Đã xếp hàng kiểm định trực tiếp.')}><FlaskConical size={16} />Kiểm định trực tiếp</button></div></div>
        <div className="skill-body"><details className="details"><summary>Thay đổi nội dung hướng dẫn</summary><pre className="skill-diff">{candidate.diff}</pre></details>
          {replay ? <div className="replay-summary"><h3>{states[replay.status] || replay.status}</h3><p>
            {replay.mode === 'offline' ? `Kiểm tra ngoại tuyến · ${replay.metrics.validated_examples}/${replay.metrics.sample_count} đáp án mẫu qua kiểm tra căn cứ`
              : 'Kiểm định trực tiếp'} · {stamp(replay.created_at)}</p>
            <p>{replay.metrics.observed_runs}/{replay.metrics.expected_runs} lượt chạy mô hình</p>
            {replay.metrics.observed_runs > 0 && <table className="data-table"><thead><tr><th>Chỉ số</th><th>Phiên bản gốc</th><th>Bản nháp</th></tr></thead>
              <tbody>{scoreLabels.map(([key, label]) => <tr key={key}><td>{label}</td>
                <td>{replay.metrics.variants.baseline[key] ?? '—'}</td><td>{replay.metrics.variants.candidate[key] ?? '—'}</td></tr>)}</tbody></table>}
          </div> : <Notice title="Chưa chạy kiểm định" />}
          <details className="details"><summary>Lịch sử lượt kiểm định ({candidate.replays.length})</summary>
            {candidate.replays.map(result => <p key={result.id}>{stamp(result.created_at)} · {result.mode === 'offline' ? 'Ngoại tuyến' : 'Trực tiếp'} · {states[result.status]} · {result.metrics.observed_runs}/{result.metrics.expected_runs} lượt</p>)}</details>
          {session.role === 'reviewer' && <div className="form-stack"><label className="field">Căn cứ phê duyệt<textarea value={reasonText} onChange={e => setReasonText(e.target.value)} maxLength={350} /></label>
            <div className="actions">
              {candidate.state === 'draft' && <><button className="button primary" disabled={busy || reasonText.trim().length < 3 || replay?.status !== 'pass'} onClick={() =>
                submit('/' + candidate.id + '/decision', { action: 'approve', reason: reasonText }, 'Đã phát hành cho lượt điều tra mới.')}>Phê duyệt phát hành</button>
              <button className="button secondary" disabled={busy || reasonText.trim().length < 3} onClick={() =>
                submit('/' + candidate.id + '/decision', { action: 'reject', reason: reasonText }, 'Đã từ chối bản nháp.')}>Từ chối</button></>}
              {candidate.state === 'active' && <button className="button secondary" disabled={busy || reasonText.trim().length < 3} onClick={() =>
                submit('/' + candidate.id + '/decision', { action: 'rollback', reason: reasonText }, 'Đã khôi phục phiên bản trước.')}>Hoàn tác</button>}
            </div></div>}
          {candidate.decisions.map(d => <div className="excluded-row" key={d.id}><strong>{states[d.action]}</strong><span>{d.reason}</span><small>{stamp(d.created_at)}</small></div>)}
        </div>
      </section>}
    </>}
  </div>
}
