import { useEffect, useState } from 'react'
import type { FormEvent, ReactNode } from 'react'
import {
  api,
  jsonInit,
  type ExtractedField,
  type Member,
  type Observation,
  type ParseJob,
  type Report,
  type Stats,
  type TimelineEvent,
  type TrendPoint,
} from './api'

type Page = 'dashboard' | 'members' | 'reports' | 'proof' | 'observations' | 'timeline' | 'trends' | 'settings'

const ICONS: Record<string, ReactNode> = {
  stethoscope: <><path d="M6 3v4a5 5 0 0 0 10 0V3" /><path d="M4.5 3h3M14.5 3h3" /><path d="M11 12v3" /><circle cx="11" cy="18" r="3" /></>,
  home: <><path d="M3 10.5 12 3l9 7.5" /><path d="M5.5 9.5V20h13V9.5" /></>,
  users: <><circle cx="9" cy="8" r="3" /><path d="M3 20c0-3 2.7-5 6-5s6 2 6 5" /></>,
  file: <><path d="M6 3h8l4 4v14H6z" /><path d="M14 3v5h4" /></>,
  activity: <><path d="M3 19h18" /><path d="m4 15 4.5-5 4 3.5L20 6" /></>,
  chart: <><path d="M3 19h18" /><path d="m4 15 4.5-5 4 3.5L20 6" /></>,
  clock: <><circle cx="12" cy="12" r="8.5" /><path d="M12 7v5l3.5 2" /></>,
  settings: <><circle cx="12" cy="12" r="3" /><path d="M12 3.5v2M12 18.5v2M3.5 12h2M18.5 12h2" /></>,
  plus: <path d="M12 5v14M5 12h14" />,
  upload: <><path d="M12 16V4" /><path d="m7.5 8.5 4.5-4.5 4.5 4.5" /><path d="M4 16v3.5h16V16" /></>,
  download: <><path d="M12 4v11" /><path d="m7.5 11 4.5 4.5 4.5-4.5" /><path d="M4 19h16" /></>,
  trash: <><path d="M4 7h16M6 7l1 13h10l1-13" /></>,
}

function Icon({ name }: { name: string }) {
  return <svg className="icon" viewBox="0 0 24 24" aria-hidden="true">{ICONS[name]}</svg>
}

const NAV: { id: Page; label: string; icon: string; group: string }[] = [
  { id: 'dashboard', label: '家庭总览', icon: 'home', group: '档案' },
  { id: 'members', label: '成员管理', icon: 'users', group: '档案' },
  { id: 'timeline', label: '健康时间线', icon: 'clock', group: '档案' },
  { id: 'observations', label: '指标记录', icon: 'activity', group: '档案' },
  { id: 'reports', label: '报告导入', icon: 'upload', group: '报告与分析' },
  { id: 'trends', label: '指标趋势', icon: 'chart', group: '报告与分析' },
  { id: 'settings', label: '设置', icon: 'settings', group: '工具' },
]

const emptyMember = { name: '', relation: '', gender: '', birth_date: '', blood_type: '', allergies: '' }
const emptyObservation = {
  item_code: '', item_name: '', category: '', value_raw: '', unit: '',
  ref_low: '', ref_high: '', ref_text: '', measured_at: new Date().toISOString().slice(0, 10),
}

export default function App() {
  const [page, setPage] = useState<Page>('dashboard')
  const [members, setMembers] = useState<Member[]>([])
  const [stats, setStats] = useState<Stats>({ members: 0, reports: 0, observations: 0, attention: 0 })
  const [reports, setReports] = useState<Report[]>([])
  const [observations, setObservations] = useState<Observation[]>([])
  const [events, setEvents] = useState<TimelineEvent[]>([])
  const [trend, setTrend] = useState<TrendPoint[]>([])
  const [selectedMember, setSelectedMember] = useState(0)
  const [trendItem, setTrendItem] = useState('GLU')
  const [memberForm, setMemberForm] = useState(emptyMember)
  const [reportForm, setReportForm] = useState({ member_id: 0, report_type: '体检报告', hospital: '', report_date: '', file: null as File | null })
  const [obsForm, setObsForm] = useState(emptyObservation)
  const [proofReport, setProofReport] = useState<Report | null>(null)
  const [proofFields, setProofFields] = useState<ExtractedField[]>([])
  const [proofJob, setProofJob] = useState<ParseJob | null>(null)
  const [checkedFields, setCheckedFields] = useState<number[]>([])
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')

  const memberName = (id: number) => members.find((m) => m.id === id)?.name ?? '未指定'

  async function load(target: Page = page) {
    try {
      setError('')
      const [m, s] = await Promise.all([api<Member[]>('/members'), api<Stats>('/data/stats')])
      setMembers(m)
      setStats(s)
      if (m.length && (!selectedMember || !m.some((x) => x.id === selectedMember))) setSelectedMember(m[0].id)
      if (target === 'reports') setReports(await api<Report[]>('/reports'))
      if (target === 'observations' && selectedMember) {
        setObservations(await api<Observation[]>(`/observations?member_id=${selectedMember}`))
      }
      if (target === 'timeline' && selectedMember) {
        setEvents(await api<TimelineEvent[]>(`/timeline?member_id=${selectedMember}`))
      }
    } catch (e) {
      setError((e as Error).message)
    }
  }

  useEffect(() => { void load(page) }, [page, selectedMember])

  useEffect(() => {
    const proofId = Number(new URLSearchParams(window.location.search).get('proof'))
    if (!proofId) return
    void api<Report[]>('/reports').then((list) => {
      const report = list.find((r) => r.id === proofId)
      if (report) openProof(report)
    }).catch(() => undefined)
  }, [])

  async function loadTrend() {
    if (!selectedMember || !trendItem) return
    try {
      setError('')
      setTrend(await api<TrendPoint[]>(`/trends/${encodeURIComponent(trendItem)}?member_id=${selectedMember}`))
    } catch (e) { setError((e as Error).message) }
  }

  async function loadProof(reportId: number) {
    try {
      const [fields, job] = await Promise.all([
        api<ExtractedField[]>(`/reports/${reportId}/fields`),
        api<ParseJob>(`/reports/${reportId}/job`),
      ])
      setProofFields(fields)
      setProofJob(job)
      setCheckedFields(fields.filter((f) => !f.confirmed).map((f) => f.id))
    } catch (e) { setError((e as Error).message) }
  }

  function openProof(report: Report) {
    setProofReport(report)
    setError('')
    setPage('proof')
    void loadProof(report.id)
  }

  useEffect(() => {
    if (page !== 'proof' || !proofReport) return
    const status = proofJob?.status
    if (status !== 'queued' && status !== 'running') return
    const timer = window.setInterval(() => { void loadProof(proofReport.id) }, 2000)
    return () => window.clearInterval(timer)
  }, [page, proofReport, proofJob?.status])

  function updateProofField(id: number, key: keyof ExtractedField, value: string) {
    setProofFields((fields) => fields.map((f) => f.id === id ? { ...f, [key]: value } : f))
  }

  async function confirmProof() {
    if (!proofReport) return
    const fields = proofFields
      .filter((f) => checkedFields.includes(f.id))
      .map((f) => ({ id: f.id, item_name: f.item_name, value_raw: f.value_raw, unit: f.unit, ref_text: f.ref_text, flag: f.flag }))
    if (!fields.length) { setError('请至少勾选一项指标'); return }
    try {
      await api(`/reports/${proofReport.id}/confirm`, jsonInit('POST', { fields }))
      setNotice('已确认入库，指标与时间线已更新')
      setPage('reports')
      await load('reports')
    } catch (e) { setError((e as Error).message) }
  }

  async function addMember(e: FormEvent) {
    e.preventDefault()
    try {
      await api('/members', jsonInit('POST', {
        ...memberForm,
        birth_date: memberForm.birth_date || null,
      }))
      setMemberForm(emptyMember)
      setNotice('成员已添加')
      await load()
    } catch (err) { setError((err as Error).message) }
  }

  async function uploadReport(e: FormEvent) {
    e.preventDefault()
    if (!reportForm.file) { setError('请选择文件'); return }
    const data = new FormData()
    data.append('member_id', String(reportForm.member_id || selectedMember))
    data.append('report_type', reportForm.report_type)
    data.append('hospital', reportForm.hospital)
    data.append('report_date', reportForm.report_date)
    data.append('file', reportForm.file)
    try {
      await api('/reports', { method: 'POST', body: data })
      setReportForm({ member_id: 0, report_type: '体检报告', hospital: '', report_date: '', file: null })
      setNotice('报告已上传')
      await load('reports')
    } catch (err) { setError((err as Error).message) }
  }

  async function addObservation(e: FormEvent) {
    e.preventDefault()
    try {
      await api('/observations', jsonInit('POST', {
        member_id: selectedMember,
        report_id: null,
        item_code: obsForm.item_code,
        item_name: obsForm.item_name,
        category: obsForm.category,
        value_raw: obsForm.value_raw,
        unit: obsForm.unit,
        ref_low: obsForm.ref_low ? Number(obsForm.ref_low) : null,
        ref_high: obsForm.ref_high ? Number(obsForm.ref_high) : null,
        ref_text: obsForm.ref_text,
        ref_source: obsForm.ref_low || obsForm.ref_high ? 'report' : 'none',
        measured_at: obsForm.measured_at,
      }))
      setObsForm({ ...emptyObservation })
      setNotice('指标已记录')
      await load('observations')
    } catch (err) { setError((err as Error).message) }
  }

  async function reviseObservation(obs: Observation) {
    const value = window.prompt(`修订 ${obs.item_name} 的结果`, obs.value_raw)
    if (!value || value === obs.value_raw) return
    try {
      await api(`/observations/${obs.id}`, jsonInit('PATCH', { value_raw: value, reason: '人工校对' }))
      setNotice('指标已修订，旧版本保留在历史中')
      await load('observations')
    } catch (err) { setError((err as Error).message) }
  }

  async function deleteAll() {
    if (!window.confirm('确认删除全部成员、报告与指标？此操作不可恢复。')) return
    try {
      await api('/data?confirm=true', { method: 'DELETE' })
      setSelectedMember(0)
      setNotice('全部数据已删除')
      await load()
    } catch (err) { setError((err as Error).message) }
  }

  function renderDashboard() {
    return <>
      <div className="stat-row">
        <div className="stat"><span className="stat-label">家庭成员</span><span className="stat-value num">{stats.members}</span><span className="stat-note">当前档案成员</span></div>
        <div className="stat"><span className="stat-label">已归档报告</span><span className="stat-value num">{stats.reports}</span><span className="stat-note">含待校对</span></div>
        <div className="stat"><span className="stat-label">指标记录</span><span className="stat-value num">{stats.observations}</span><span className="stat-note">已确认入库</span></div>
        <div className="stat"><span className="stat-label">需关注指标</span><span className="stat-value num">{stats.attention}</span><span className="stat-note">偏高或偏低</span></div>
      </div>
      <div className="two-col">
        <div className="card">
          <div className="card-head"><h2>家庭成员</h2><div className="spacer" /><button className="btn sm" onClick={() => setPage('members')}><Icon name="plus" />添加成员</button></div>
          <div className="grid-members">
            {members.map((m) => <button key={m.id} className="member-card" onClick={() => { setSelectedMember(m.id); setPage('observations') }}>
              <span className="avatar">{m.name.slice(0, 1)}</span>
              <span><span className="member-name">{m.name}</span><span className="member-line">{m.relation || '成员'}{m.birth_date ? ` · ${ageText(m.birth_date)}` : ''}</span></span>
            </button>)}
            {members.length === 0 && <p className="muted">还没有成员，先添加一位家庭成员</p>}
          </div>
        </div>
        <div className="card">
          <div className="card-head"><h2>最近动态</h2></div>
          <p className="muted">在时间线中查看全部事件</p>
          <button className="btn sm" onClick={() => setPage('timeline')}>打开时间线</button>
        </div>
      </div>
    </>
  }

  function renderMembers() {
    return <>
      <div className="card" style={{ marginBottom: 16 }}>
        <div className="card-head"><h2>添加成员</h2></div>
        <form className="form-row" onSubmit={addMember}>
          <label>姓名<input value={memberForm.name} onChange={(e) => setMemberForm({ ...memberForm, name: e.target.value })} required /></label>
          <label>关系<input value={memberForm.relation} onChange={(e) => setMemberForm({ ...memberForm, relation: e.target.value })} placeholder="本人 / 父亲 / 子女" /></label>
          <label>性别<select value={memberForm.gender} onChange={(e) => setMemberForm({ ...memberForm, gender: e.target.value })}><option value="">未填写</option><option value="male">男</option><option value="female">女</option></select></label>
          <label>出生日期<input type="date" value={memberForm.birth_date} onChange={(e) => setMemberForm({ ...memberForm, birth_date: e.target.value })} /></label>
          <label>过敏史<input value={memberForm.allergies} onChange={(e) => setMemberForm({ ...memberForm, allergies: e.target.value })} /></label>
          <button className="btn accent" type="submit"><Icon name="plus" />添加</button>
        </form>
      </div>
      <div className="card">
        <div className="card-head"><h2>家庭成员</h2></div>
        <table><thead><tr><th>姓名</th><th>关系</th><th>性别</th><th>出生日期</th><th>过敏史</th></tr></thead>
          <tbody>{members.map((m) => <tr key={m.id}><td>{m.name}</td><td>{m.relation || '—'}</td><td>{m.gender === 'male' ? '男' : m.gender === 'female' ? '女' : '—'}</td><td className="num">{m.birth_date || '—'}</td><td>{m.allergies || '—'}</td></tr>)}</tbody>
        </table>
      </div>
    </>
  }

  function renderReports() {
    return <>
      <div className="card" style={{ marginBottom: 16 }}>
        <div className="card-head"><h2>导入报告</h2></div>
        <form className="form-row" onSubmit={uploadReport}>
          <label>归属成员<select value={reportForm.member_id || selectedMember} onChange={(e) => setReportForm({ ...reportForm, member_id: Number(e.target.value) })}>{members.map((m) => <option key={m.id} value={m.id}>{m.name}</option>)}</select></label>
          <label>报告类型<select value={reportForm.report_type} onChange={(e) => setReportForm({ ...reportForm, report_type: e.target.value })}><option>体检报告</option><option>检验单</option><option>影像报告</option><option>门诊病历</option><option>其他</option></select></label>
          <label>医院<input value={reportForm.hospital} onChange={(e) => setReportForm({ ...reportForm, hospital: e.target.value })} /></label>
          <label>报告日期<input type="date" value={reportForm.report_date} onChange={(e) => setReportForm({ ...reportForm, report_date: e.target.value })} /></label>
          <label>文件<input type="file" accept=".pdf,.jpg,.jpeg,.png" onChange={(e) => setReportForm({ ...reportForm, file: e.target.files?.[0] ?? null })} /></label>
          <button className="btn accent" type="submit"><Icon name="upload" />上传</button>
        </form>
        <p className="muted">P0 阶段报告仅归档原件，指标请在「指标记录」中录入；识别导入将在 P1 接入。</p>
      </div>
      <div className="card">
        <div className="card-head"><h2>报告列表</h2></div>
        <table><thead><tr><th>文件</th><th>成员</th><th>类型</th><th>医院</th><th>日期</th><th>状态</th><th className="r">操作</th></tr></thead>
          <tbody>{reports.map((r) => <tr key={r.id}><td>{r.original_name}</td><td>{memberName(r.member_id)}</td><td>{r.report_type}</td><td>{r.hospital || '—'}</td><td className="num">{r.report_date || '—'}</td><td><span className="tag">{r.parse_status}</span></td><td className="r"><button className="btn sm" onClick={() => openProof(r)}>{r.parse_status === 'indexed' ? '查看' : '校对'}</button></td></tr>)}</tbody>
        </table>
        {reports.length === 0 && <p className="muted">还没有报告</p>}
      </div>
    </>
  }

  function renderProof() {
    if (!proofReport) return <p className="muted">未选择报告</p>
    const status = proofJob?.status ?? proofReport.parse_status
    const busy = status === 'queued' || status === 'running'
    const preview = `/api/reports/${proofReport.id}/file`
    return <>
      <div className="disclaimer" style={{ marginBottom: 16 }}>
        {proofReport.original_name} · {memberName(proofReport.member_id)} · 状态：{status}
        {busy && ' · 正在识别，页面将自动刷新'}
      </div>
      {proofJob?.error && <div className="error">{proofJob.error}。请检查 DEEPSEEK_API_KEY 配置后重新导入。</div>}
      <div className="proof-grid">
        <div className="card" style={{ padding: 0, overflow: 'hidden' }}>
          <div style={{ padding: '8px 16px', borderBottom: '1px solid var(--line)' }}>
            <a href={preview} target="_blank" rel="noreferrer">在新窗口打开原件</a>
          </div>
          {proofReport.original_name.toLowerCase().endsWith('.pdf')
            ? <iframe src={preview} title="报告原件" style={{ width: '100%', height: 720, border: 0 }} />
            : <img src={preview} alt="报告原件" style={{ width: '100%', display: 'block' }} />}
        </div>
        <div className="stack">
          <div className="card" style={{ padding: 16 }}>
            <div className="card-head"><h2>识别字段</h2><div className="spacer" /><span className="muted">{checkedFields.length} / {proofFields.length} 已勾选</span></div>
            <table>
              <thead><tr><th></th><th>项目</th><th>结果</th><th>单位</th><th>参考区间</th><th>置信度</th></tr></thead>
              <tbody>{proofFields.map((f) => <tr key={f.id} className={f.confidence < 0.85 ? 'needs-confirm' : ''}>
                <td><input type="checkbox" checked={checkedFields.includes(f.id)} onChange={(e) => setCheckedFields((ids) => e.target.checked ? [...ids, f.id] : ids.filter((id) => id !== f.id))} /></td>
                <td><input value={f.item_name} onChange={(e) => updateProofField(f.id, 'item_name', e.target.value)} style={{ width: 120 }} /></td>
                <td><input value={f.value_raw} onChange={(e) => updateProofField(f.id, 'value_raw', e.target.value)} style={{ width: 72 }} /></td>
                <td><input value={f.unit} onChange={(e) => updateProofField(f.id, 'unit', e.target.value)} style={{ width: 72 }} /></td>
                <td><input value={f.ref_text} onChange={(e) => updateProofField(f.id, 'ref_text', e.target.value)} style={{ width: 96 }} /></td>
                <td className="num muted">{f.confidence.toFixed(2)}{f.confidence < 0.85 && <span className="tag low">需确认</span>}</td>
              </tr>)}</tbody>
            </table>
            {proofFields.length === 0 && <p className="muted">{busy ? '正在识别报告内容' : '没有识别到字段，请检查报告或手动录入指标'}</p>}
            <div style={{ display: 'flex', gap: 8, justifyContent: 'flex-end', paddingTop: 16, borderTop: '1px solid var(--line)' }}>
              <button className="btn sm" onClick={() => setPage('reports')}>返回列表</button>
              <button className="btn sm accent" onClick={confirmProof} disabled={busy || proofFields.length === 0}>确认入库</button>
            </div>
          </div>
          <div className="disclaimer">低置信度字段已高亮。确认后生成正式指标与时间线事件。</div>
        </div>
      </div>
    </>
  }

  function renderObservations() {
    return <>
      <div className="card" style={{ marginBottom: 16 }}>
        <div className="card-head"><h2>录入指标</h2><div className="spacer" /><select value={selectedMember} onChange={(e) => setSelectedMember(Number(e.target.value))}>{members.map((m) => <option key={m.id} value={m.id}>{m.name}</option>)}</select></div>
        <form className="form-row" onSubmit={addObservation}>
          <label>项目编号<input value={obsForm.item_code} onChange={(e) => setObsForm({ ...obsForm, item_code: e.target.value })} placeholder="GLU" required /></label>
          <label>项目名称<input value={obsForm.item_name} onChange={(e) => setObsForm({ ...obsForm, item_name: e.target.value })} placeholder="空腹血糖" required /></label>
          <label>结果<input value={obsForm.value_raw} onChange={(e) => setObsForm({ ...obsForm, value_raw: e.target.value })} required /></label>
          <label>单位<input value={obsForm.unit} onChange={(e) => setObsForm({ ...obsForm, unit: e.target.value })} placeholder="mmol/L" /></label>
          <label>下限<input value={obsForm.ref_low} onChange={(e) => setObsForm({ ...obsForm, ref_low: e.target.value })} inputMode="decimal" /></label>
          <label>上限<input value={obsForm.ref_high} onChange={(e) => setObsForm({ ...obsForm, ref_high: e.target.value })} inputMode="decimal" /></label>
          <label>检查日期<input type="date" value={obsForm.measured_at} onChange={(e) => setObsForm({ ...obsForm, measured_at: e.target.value })} required /></label>
          <button className="btn accent" type="submit"><Icon name="plus" />记录</button>
        </form>
      </div>
      <div className="card">
        <div className="card-head"><h2>{selectedMember ? `${memberName(selectedMember)}的指标` : '指标'}</h2></div>
        <table><thead><tr><th>项目</th><th>结果</th><th>参考区间</th><th>判定</th><th>日期</th><th className="r">操作</th></tr></thead>
          <tbody>{observations.map((o) => <tr key={o.id}>
            <td>{o.item_name}</td>
            <td className="num">{o.value_raw} <span className="muted">{o.unit}</span></td>
            <td className="num muted">{o.ref_text || (o.ref_low !== null || o.ref_high !== null ? `${o.ref_low ?? ''}–${o.ref_high ?? ''}` : '—')}</td>
            <td>{o.flag === 'normal' ? <span className="tag accent">正常</span> : o.flag === 'unknown' ? <span className="tag">无法判定</span> : <span className={`tag ${o.flag}`}>{o.flag === 'high' ? '偏高' : '偏低'}</span>}</td>
            <td className="num">{o.measured_at}</td>
            <td className="r"><button className="btn sm" onClick={() => reviseObservation(o)}>修订</button></td>
          </tr>)}</tbody>
        </table>
        {observations.length === 0 && <p className="muted">还没有指标记录</p>}
      </div>
    </>
  }

  function renderTimeline() {
    return <div className="two-col">
      <div className="card">
        <div className="card-head"><h2>健康时间线</h2><div className="spacer" /><select value={selectedMember} onChange={(e) => setSelectedMember(Number(e.target.value))}>{members.map((m) => <option key={m.id} value={m.id}>{m.name}</option>)}</select></div>
        <div className="timeline">{events.map((ev) => <div className="tl-item" key={ev.id}>
          <div className="num muted">{ev.event_date}</div>
          <div>{ev.title}</div>
          <div className="muted">{ev.summary}</div>
        </div>)}</div>
        {events.length === 0 && <p className="muted">录入指标后会自动生成时间线事件</p>}
      </div>
      <div className="disclaimer">时间线按日期聚合展示每次检查与就诊记录</div>
    </div>
  }

  function renderTrends() {
    const min = trend.length ? Math.min(...trend.map((p) => p.value)) : 0
    const max = trend.length ? Math.max(...trend.map((p) => p.value)) : 1
    const span = max - min || 1
    const points = trend.map((p, i) => `${40 + i * (600 / Math.max(trend.length - 1, 1))},${220 - ((p.value - min) / span) * 160}`).join(' ')
    return <div className="two-col">
      <div className="card">
        <div className="card-head"><h2>指标趋势</h2></div>
        <div className="form-row">
          <label>成员<select value={selectedMember} onChange={(e) => setSelectedMember(Number(e.target.value))}>{members.map((m) => <option key={m.id} value={m.id}>{m.name}</option>)}</select></label>
          <label>项目编号<input value={trendItem} onChange={(e) => setTrendItem(e.target.value)} /></label>
          <button className="btn accent" onClick={loadTrend}>查询</button>
        </div>
        {trend.length ? <svg className="chart" viewBox="0 0 680 260" role="img" aria-label="指标趋势图">
          <line x1="40" y1="220" x2="660" y2="220" stroke="rgba(31,27,22,.12)" />
          <polyline points={points} fill="none" stroke="var(--accent)" strokeWidth="2" />
          {trend.map((p, i) => <circle key={p.observation_id} cx={40 + i * (600 / Math.max(trend.length - 1, 1))} cy={220 - ((p.value - min) / span) * 160} r="4" fill={p.flag === 'high' || p.flag === 'low' ? 'var(--negative)' : 'var(--accent)'} />)}
          <text x="40" y="248" fontSize="11" fill="var(--muted)" className="num">{trend[0].date}</text>
          <text x="600" y="248" fontSize="11" fill="var(--muted)" className="num">{trend[trend.length - 1].date}</text>
        </svg> : <p className="muted">暂无趋势数据，先录入同一指标的多次结果</p>}
      </div>
      <div className="stack">
        <div className="card"><div className="card-head"><h2>历次结果</h2></div>
          {trend.map((p) => <div key={p.observation_id} className="muted"><span className="num">{p.date}</span> — <span className="num">{p.value}</span></div>)}
        </div>
      </div>
    </div>
  }

  function renderSettings() {
    return <div className="two-col">
      <div className="stack">
        <div className="card"><div className="card-head"><h2>数据导出</h2></div>
          <p className="secondary">导出成员、报告与指标的 JSON 数据；原始报告仍保留在本机 data/uploads。</p>
          <a className="btn" href="/api/data/export"><Icon name="download" />导出数据</a>
        </div>
      </div>
      <div className="stack">
        <div className="card"><div className="card-head"><h2>删除全部数据</h2></div>
          <p className="secondary">删除所有成员、报告、指标与原始文件，不可恢复。</p>
          <button className="btn danger" onClick={deleteAll}><Icon name="trash" />删除全部</button>
        </div>
        <div className="disclaimer">仅供健康管理参考，不构成医疗诊断</div>
      </div>
    </div>
  }

  const titles: Record<Page, [string, string]> = {
    dashboard: ['家庭总览', '本机私有部署 · 家庭健康档案'],
    members: ['成员管理', '维护家庭成员基本档案'],
    reports: ['报告导入', '归档原始报告，自动识别后需人工校对'],
    proof: ['报告校对', '核对识别结果，确认后才进入健康档案'],
    observations: ['指标记录', '录入与修订家庭成员的健康指标'],
    timeline: ['健康时间线', '按时间查看检查与就诊事件'],
    trends: ['指标趋势', '同一指标的历次结果变化'],
    settings: ['设置', '数据导出与清理'],
  }

  return <div className="app">
    <aside className="sidebar">
      <div className="brand"><span className="brand-mark"><Icon name="stethoscope" /></span><div><div className="brand-name">家庭健康档案</div><div className="brand-sub">本机私有部署</div></div></div>
      {['档案', '报告与分析', '工具'].map((group) => <div key={group}>
        <div className="nav-label">{group}</div>
        <nav className="nav-group">{NAV.filter((n) => n.group === group).map((n) => <button key={n.id} className={`nav-item ${page === n.id ? 'active' : ''}`} onClick={() => setPage(n.id)}><Icon name={n.icon} />{n.label}</button>)}</nav>
      </div>)}
      <div className="sidebar-foot">数据仅保存在本机<br />调用模型前已去标识化</div>
    </aside>
    <div className="main">
      <header className="topbar"><strong>家庭医生 Agent</strong><span className="spacer" /><span className="muted">P1 本地版本</span></header>
      <main className="page">
        <div className="page-head"><div><h1>{titles[page][0]}</h1><p className="secondary">{titles[page][1]}</p></div></div>
        {error && <div className="error">{error}</div>}
        {notice && <div className="disclaimer" style={{ marginBottom: 16 }} onAnimationEnd={() => setNotice('')}>{notice}</div>}
        {page === 'dashboard' && renderDashboard()}
        {page === 'members' && renderMembers()}
        {page === 'reports' && renderReports()}
        {page === 'proof' && renderProof()}
        {page === 'observations' && renderObservations()}
        {page === 'timeline' && renderTimeline()}
        {page === 'trends' && renderTrends()}
        {page === 'settings' && renderSettings()}
      </main>
    </div>
  </div>
}

function ageText(birth: string) {
  const b = new Date(birth)
  const now = new Date()
  const months = (now.getFullYear() - b.getFullYear()) * 12 + now.getMonth() - b.getMonth()
  return months < 24 ? `${months} 个月` : `${Math.floor(months / 12)} 岁`
}
