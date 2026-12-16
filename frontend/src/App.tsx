import { useEffect, useState } from 'react'
import type { FormEvent, ReactNode } from 'react'
import TimelineBoard from './components/timeline/TimelineBoard'
import {
  api,
  jsonInit,
  listTimeline,
  type ChatMessage,
  type Evidence,
  type ExtractedField,
  type GrowthPoint,
  type Insight,
  type Member,
  type ModelConfig,
  type ModelPreset,
  type ModelTestResult,
  type Observation,
  type ParseJob,
  type Reminder,
  type Report,
  type Stats,
  type SummaryContent,
  type TrendPoint,
  type VisitPlan,
  type WearableReading,
} from './api'

type Page = 'dashboard' | 'members' | 'reports' | 'proof' | 'observations' | 'timeline' | 'trends' | 'insights' | 'visit' | 'reminders' | 'growth' | 'wearable' | 'models' | 'settings'

const ICONS: Record<string, ReactNode> = {
  stethoscope: <><path d="M6 3v4a5 5 0 0 0 10 0V3" /><path d="M4.5 3h3M14.5 3h3" /><path d="M11 12v3" /><circle cx="11" cy="18" r="3" /></>,
  home: <><path d="M3 10.5 12 3l9 7.5" /><path d="M5.5 9.5V20h13V9.5" /></>,
  users: <><circle cx="9" cy="8" r="3" /><path d="M3 20c0-3 2.7-5 6-5s6 2 6 5" /></>,
  file: <><path d="M6 3h8l4 4v14H6z" /><path d="M14 3v5h4" /></>,
  activity: <><path d="M3 19h18" /><path d="m4 15 4.5-5 4 3.5L20 6" /></>,
  chart: <><path d="M3 19h18" /><path d="m4 15 4.5-5 4 3.5L20 6" /></>,
  clock: <><circle cx="12" cy="12" r="8.5" /><path d="M12 7v5l3.5 2" /></>,
  settings: <><circle cx="12" cy="12" r="3" /><path d="M12 3.5v2M12 18.5v2M3.5 12h2M18.5 12h2" /></>,
  spark: <><path d="M12 3l1.6 4.4L18 9l-4.4 1.6L12 15l-1.6-4.4L6 9l4.4-1.6z" /><path d="M18.5 15l.7 1.8 1.8.7-1.8.7-.7 1.8-.7-1.8-1.8-.7 1.8-.7z" /></>,
  chat: <><path d="M4 5h16v10H9l-5 4z" /><path d="M8 9h8M8 12h5" /></>,
  bag: <><path d="M5 8h14l-1 12H6z" /><path d="M9 8V6a3 3 0 0 1 6 0v2" /></>,
  bell: <><path d="M6 16V10a6 6 0 0 1 12 0v6l2 2H4z" /><path d="M10 20h4" /></>,
  growth: <><path d="M3 20h18" /><path d="m4 17 5-6 4 3 7-9" /><path d="M17 5h3v3" /></>,
  watch: <><rect x="7" y="7" width="10" height="10" rx="2" /><path d="M9 7V4h6v3M9 17v3h6v-3" /></>,
  server: <><rect x="4" y="4" width="16" height="6" rx="1.5" /><rect x="4" y="14" width="16" height="6" rx="1.5" /><path d="M7 7h.01M7 17h.01" /></>,
  plus: <path d="M12 5v14M5 12h14" />,
  upload: <><path d="M12 16V4" /><path d="m7.5 8.5 4.5-4.5 4.5 4.5" /><path d="M4 16v3.5h16V16" /></>,
  download: <><path d="M12 4v11" /><path d="m7.5 11 4.5 4.5 4.5-4.5" /><path d="M4 19h16" /></>,
  trash: <><path d="M4 7h16M6 7l1 13h10l1-13" /></>,
}

function Icon({ name }: { name: string }) {
  return <svg className="icon" viewBox="0 0 24 24" aria-hidden="true">{ICONS[name]}</svg>
}

// 完整导航：13 项 4 分组，健康时间线作为核心入口保留在一级菜单。
const NAV: { id: Page; label: string; icon: string; group: string }[] = [
  { id: 'dashboard', label: '家庭总览', icon: 'home', group: '档案' },
  { id: 'members', label: '成员管理', icon: 'users', group: '档案' },
  { id: 'timeline', label: '健康时间线', icon: 'clock', group: '档案' },
  { id: 'observations', label: '指标记录', icon: 'activity', group: '档案' },
  { id: 'reports', label: '报告导入', icon: 'upload', group: '报告与分析' },
  { id: 'trends', label: '指标趋势', icon: 'chart', group: '报告与分析' },
  { id: 'insights', label: 'AI 分析助手', icon: 'spark', group: '智能工具' },
  { id: 'visit', label: '就诊准备', icon: 'bag', group: '智能工具' },
  { id: 'reminders', label: '提醒随访', icon: 'bell', group: '智能工具' },
  { id: 'growth', label: '儿童生长曲线', icon: 'growth', group: '智能工具' },
  { id: 'wearable', label: '可穿戴导入', icon: 'watch', group: '智能工具' },
  { id: 'models', label: '模型配置', icon: 'server', group: '工具' },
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
  const [recentNodes, setRecentNodes] = useState<{ id: number; member_id: number; title: string; date: string; kind: string }[]>([])
  const [memberTab, setMemberTab] = useState<'profile' | 'timeline'>('profile')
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
  const [insights, setInsights] = useState<Insight[]>([])
  const [summary, setSummary] = useState<Insight | null>(null)
  const [summaryView, setSummaryView] = useState(false)
  const [scopeStart, setScopeStart] = useState('')
  const [scopeEnd, setScopeEnd] = useState('')
  const [analysisAll, setAnalysisAll] = useState(false)
  const [chatMessages, setChatMessages] = useState<ChatMessage[]>([])
  const [chatInput, setChatInput] = useState('')
  const [chatBusy, setChatBusy] = useState(false)
  const [visitPlan, setVisitPlan] = useState<VisitPlan | null>(null)
  const [visitDate, setVisitDate] = useState('')
  const [department, setDepartment] = useState('')
  const [visitChecked, setVisitChecked] = useState<number[]>([])
  const [reminders, setReminders] = useState<Reminder[]>([])
  const [reminderForm, setReminderForm] = useState({ type: '复查', due_date: '', content: '' })
  const [growth, setGrowth] = useState<GrowthPoint[]>([])
  const [wearableDraft, setWearableDraft] = useState<WearableReading[]>([])
  const [wearableForm, setWearableForm] = useState({ date: new Date().toISOString().slice(0, 10), item_code: 'GLU', value: '', unit: '' })
  const [modelConfigs, setModelConfigs] = useState<ModelConfig[]>([])
  const [modelPresets, setModelPresets] = useState<ModelPreset[]>([])
  const [modelForm, setModelForm] = useState({ id: 0, name: '', provider: 'deepseek', base_url: '', api_key: '', model: '', temperature: 0.2, enabled: true })
  const [modelEditing, setModelEditing] = useState(false)
  const [modelTest, setModelTest] = useState<ModelTestResult | null>(null)
  const [busy, setBusy] = useState('')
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
      if (target === 'dashboard') {
        const res = await listTimeline({ limit: 8 })
        setRecentNodes(res.nodes.map((n) => ({
          id: n.id,
          member_id: n.member_id,
          title: n.title,
          date: n.event_date || n.start_date || '',
          kind: n.node_kind,
        })))
      }
      if (target === 'insights') {
        if (selectedMember) setInsights(await api<Insight[]>(`/insights?member_id=${selectedMember}`))
        setChatMessages(await api<ChatMessage[]>('/chat/messages'))
      }
      if (target === 'reminders') setReminders(await api<Reminder[]>('/reminders'))
      if (target === 'growth' && selectedMember) setGrowth(await api<GrowthPoint[]>(`/growth?member_id=${selectedMember}`))
      if (target === 'models') {
        const [configs, presets] = await Promise.all([
          api<ModelConfig[]>('/models'),
          api<ModelPreset[]>('/models/presets'),
        ])
        setModelConfigs(configs)
        setModelPresets(presets)
      }
    } catch (e) {
      setError((e as Error).message)
    }
  }

  useEffect(() => { void load(page) }, [page, selectedMember])

  useEffect(() => {
    if (!notice) return
    const timer = window.setTimeout(() => setNotice(''), 4000)
    return () => window.clearTimeout(timer)
  }, [notice])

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

  const analysisMemberIds = () => analysisAll ? members.map((m) => m.id) : (selectedMember ? [selectedMember] : [])

  async function generateInsight() {
    const ids = analysisMemberIds()
    if (!ids.length) { setError('请先选择分析对象'); return }
    setBusy('summary')
    try {
      const body: { member_ids: number[]; start?: string; end?: string } = { member_ids: ids }
      if (scopeStart) body.start = scopeStart
      if (scopeEnd) body.end = scopeEnd
      const created = await api<Insight>('/insights', jsonInit('POST', body))
      setSummary(created)
      setSummaryView(true)
      setInsights(await api<Insight[]>(`/insights?member_id=${ids[0]}`))
      setNotice(created.model === 'local-fallback' ? '已生成摘要（本地规则，未调用模型）' : '已生成摘要')
    } catch (err) { setError((err as Error).message) }
    finally { setBusy('') }
  }

  function contentOf(insight: Insight | null): SummaryContent {
    if (!insight) return { summary: '', trends: [], attention: [], questions: [] }
    try { return JSON.parse(insight.content) as SummaryContent }
    catch { return { summary: insight.content, trends: [], attention: [], questions: [] } }
  }

  function evidenceOf(insight: Insight | null): Evidence[] {
    if (!insight) return []
    try { return JSON.parse(insight.evidence_json) as Evidence[] }
    catch { return [] }
  }

  async function sendChat(e: FormEvent) {
    e.preventDefault()
    const ids = analysisMemberIds()
    if (!chatInput.trim() || !ids.length) { setError('请输入问题并选择分析对象'); return }
    const question = chatInput
    setChatInput('')
    setChatBusy(true)
    setError('')
    try {
      await api('/chat', jsonInit('POST', { question, member_ids: ids }))
      setChatMessages(await api<ChatMessage[]>('/chat/messages'))
    } catch (err) { setError((err as Error).message); setChatInput(question) }
    finally { setChatBusy(false) }
  }

  async function prepareVisit() {
    if (!selectedMember) { setError('请先选择成员'); return }
    setBusy('visit')
    try {
      const body: { member_id: number; department?: string; visit_date?: string } = { member_id: selectedMember }
      if (department) body.department = department
      if (visitDate) body.visit_date = visitDate
      const plan = await api<VisitPlan>('/visit/prepare', jsonInit('POST', body))
      setVisitPlan(plan)
      setVisitChecked(plan.reports.map((r) => r.id))
    } catch (err) { setError((err as Error).message) }
    finally { setBusy('') }
  }

  async function addReminder(e: FormEvent) {
    e.preventDefault()
    if (!selectedMember || !reminderForm.due_date) { setError('请选择成员与到期日期'); return }
    try {
      await api('/reminders', jsonInit('POST', { ...reminderForm, member_id: selectedMember }))
      setReminderForm({ type: '复查', due_date: '', content: '' })
      setReminders(await api<Reminder[]>('/reminders'))
      setNotice('提醒已添加')
    } catch (err) { setError((err as Error).message) }
  }

  async function autoReminders() {
    if (!selectedMember) { setError('请先选择成员'); return }
    try {
      const created = await api<Reminder[]>(`/reminders/auto?member_id=${selectedMember}`, { method: 'POST' })
      setReminders(await api<Reminder[]>('/reminders'))
      setNotice(created.length ? `已根据异常指标生成 ${created.length} 条复查提醒` : '没有需要新增的复查提醒')
    } catch (err) { setError((err as Error).message) }
  }

  async function updateReminder(reminder: Reminder, patch: Partial<Reminder>) {
    try {
      await api(`/reminders/${reminder.id}`, jsonInit('PATCH', patch))
      setReminders(await api<Reminder[]>('/reminders'))
    } catch (err) { setError((err as Error).message) }
  }

  async function deleteReminder(reminder: Reminder) {
    try {
      await api(`/reminders/${reminder.id}`, { method: 'DELETE' })
      setReminders(await api<Reminder[]>('/reminders'))
    } catch (err) { setError((err as Error).message) }
  }

  function addWearableReading() {
    const value = Number(wearableForm.value)
    if (!wearableForm.value || Number.isNaN(value)) { setError('请输入有效数值'); return }
    setError('')
    setWearableDraft((rows) => [...rows, { date: wearableForm.date, item_code: wearableForm.item_code, value, unit: wearableForm.unit }])
    setWearableForm({ ...wearableForm, value: '' })
  }

  async function importWearable() {
    if (!selectedMember || !wearableDraft.length) { setError('请选择成员并添加至少一条读数'); return }
    setBusy('wearable')
    try {
      const ids = await api<number[]>('/wearable/import', jsonInit('POST', { member_id: selectedMember, readings: wearableDraft }))
      setWearableDraft([])
      setNotice(`已导入 ${ids.length} 条读数，可在指标记录中查看`)
    } catch (err) { setError((err as Error).message) }
    finally { setBusy('') }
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
          <div className="card-head"><h2>最近动态</h2><div className="spacer" /><button className="btn sm" onClick={() => setPage('timeline')}>打开时间线</button></div>
          {recentNodes.length === 0 ? <p className="muted">还没有健康事件，导入报告或新建一条记录后显示在这里</p> :
            <div className="recent-list">{recentNodes.map((n) => <button key={n.id} className="recent-row" onClick={() => { setSelectedMember(n.member_id); setPage('timeline') }}>
              <span className="tag">{n.kind === 'episode' ? '时间段' : '时间点'}</span>
              <span>{memberName(n.member_id)} · {n.title}</span>
              <span className="num muted">{n.date}</span>
            </button>)}</div>}
        </div>
      </div>
    </>
  }

  function renderMembers() {
    const current = members.find((m) => m.id === selectedMember)
    return <>
      <div className="card" style={{ marginBottom: 16 }}>
        <div className="card-head"><h2>成员</h2><div className="spacer" />
          <select value={selectedMember} onChange={(e) => setSelectedMember(Number(e.target.value))}>{members.map((m) => <option key={m.id} value={m.id}>{m.name}</option>)}</select>
        </div>
        <div className="member-tabs">
          <button className={memberTab === 'profile' ? 'active' : ''} onClick={() => setMemberTab('profile')}>档案</button>
          <button className={memberTab === 'timeline' ? 'active' : ''} onClick={() => setMemberTab('timeline')}>时间线</button>
        </div>
      </div>
      {memberTab === 'profile' ? <>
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
          <table><thead><tr><th>姓名</th><th>关系</th><th>性别</th><th>出生日期</th><th>过敏史</th><th className="r">操作</th></tr></thead>
            <tbody>{members.map((m) => <tr key={m.id}><td>{m.name}</td><td>{m.relation || '—'}</td><td>{m.gender === 'male' ? '男' : m.gender === 'female' ? '女' : '—'}</td><td className="num">{m.birth_date || '—'}</td><td>{m.allergies || '—'}</td><td className="r"><button className="btn sm" onClick={() => { setSelectedMember(m.id); setMemberTab('timeline') }}>时间线</button></td></tr>)}</tbody>
          </table>
        </div>
      </> : <>
        <div className="meta-row" style={{ marginBottom: 12 }}>
          <span><strong>{current?.name ?? '成员'}</strong></span>
          {current?.birth_date && <span className="muted">{ageText(current.birth_date)}</span>}
          {current?.allergies && <span className="muted">过敏：{current.allergies}</span>}
        </div>
        {selectedMember ? renderTimeline(selectedMember) : <p className="muted">请先添加成员</p>}
      </>}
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
        {proofJob?.source === 'local' && <span className="tag" style={{ marginLeft: 8 }}>本地规则识别</span>}
        {proofJob?.source === 'llm' && <span className="tag accent" style={{ marginLeft: 8 }}>AI 识别</span>}
        {busy && ' · 正在识别，页面将自动刷新'}
      </div>
      {proofJob?.source === 'local' && !busy && <div className="disclaimer" style={{ marginBottom: 16 }}>
        本次未调用大模型，已从报告文字中按表格规则提取指标。识别结果置信度较低并已高亮，请逐行核对后再确认入库；如需更精准识别，可在「模型配置」中设置大模型后重新导入。
      </div>}
      {proofJob?.error && <div className="error">{proofJob.error}。</div>}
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

  function renderTimeline(memberId?: number) {
    return <TimelineBoard
      members={members}
      memberId={memberId}
      onError={setError}
      onNotice={setNotice}
      onImport={() => setPage('reports')}
    />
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

  function applyPreset(presetId: string) {
    const preset = modelPresets.find((p) => p.id === presetId)
    if (!preset) return
    setModelForm((f) => ({ ...f, provider: preset.id, base_url: preset.base_url, model: preset.model, name: f.name || preset.name }))
  }

  function startNewModel() {
    setModelForm({ id: 0, name: '', provider: 'deepseek', base_url: '', api_key: '', model: '', temperature: 0.2, enabled: true })
    setModelEditing(true)
    setModelTest(null)
    setError('')
  }

  function editModel(c: ModelConfig) {
    setModelForm({ id: c.id, name: c.name, provider: c.provider, base_url: c.base_url, api_key: '', model: c.model, temperature: c.temperature, enabled: c.enabled })
    setModelEditing(true)
    setModelTest(null)
    setError('')
  }

  async function saveModel(e: FormEvent) {
    e.preventDefault()
    if (!modelForm.name || !modelForm.base_url || !modelForm.model) { setError('请填写名称、服务地址与模型名称'); return }
    const body = {
      name: modelForm.name,
      provider: modelForm.provider,
      base_url: modelForm.base_url,
      api_key: modelForm.api_key,
      model: modelForm.model,
      temperature: Number(modelForm.temperature),
      enabled: modelForm.enabled,
    }
    setBusy('model-save')
    try {
      if (modelForm.id) await api(`/models/${modelForm.id}`, jsonInit('PATCH', body))
      else await api('/models', jsonInit('POST', { ...body, is_active: modelConfigs.length === 0 }))
      setModelConfigs(await api<ModelConfig[]>('/models'))
      setModelEditing(false)
      setNotice(modelForm.id ? '模型配置已更新' : '模型配置已添加')
    } catch (err) { setError((err as Error).message) }
    finally { setBusy('') }
  }

  async function activateModel(c: ModelConfig) {
    try {
      setModelConfigs(await api<ModelConfig[]>(`/models/${c.id}/activate`, { method: 'POST' }))
      setNotice(`已将「${c.name}」设为默认模型`)
    } catch (err) { setError((err as Error).message) }
  }

  async function deleteModel(c: ModelConfig) {
    if (!window.confirm(`确认删除模型配置「${c.name}」？`)) return
    try {
      await api(`/models/${c.id}`, { method: 'DELETE' })
      setModelConfigs(await api<ModelConfig[]>('/models'))
      setNotice('模型配置已删除')
    } catch (err) { setError((err as Error).message) }
  }

  async function testModel(c?: ModelConfig) {
    setBusy('model-test')
    setModelTest(null)
    try {
      const result = c
        ? await api<ModelTestResult>(`/models/${c.id}/test`, { method: 'POST' })
        : await api<ModelTestResult>('/models/test', jsonInit('POST', {
            base_url: modelForm.base_url,
            api_key: modelForm.api_key,
            model: modelForm.model,
            provider: modelForm.provider,
          }))
      setModelTest(result)
    } catch (err) { setModelTest({ ok: false, message: (err as Error).message, latency_ms: null }) }
    finally { setBusy('') }
  }

  function evMark(evid: Evidence[], n: number, key: string) {
    const e = evid.find((x) => x.index === n)
    return <abbr key={key} className="ev" title={e ? `${e.label} · ${e.item_name} ${e.value}${e.unit}（${e.date}）${e.flag === 'high' ? '偏高' : e.flag === 'low' ? '偏低' : ''}` : '来源不可用'}>#{n}</abbr>
  }

  function renderInsights() {
    const content = contentOf(summary)
    const evid = evidenceOf(summary)
    const showList = (items: { text: string; evidence: number[] }[]) => items.map((item, i) => <li key={i}>
      <span>{item.text}</span>
      <span className="ev-list">{(item.evidence ?? []).map((n) => evMark(evid, n, `e${i}-${n}`))}</span>
    </li>)
    return <div className="two-col">
      <div className="stack">
        <div className="card">
          <div className="card-head"><h2>生成健康摘要</h2><div className="spacer" /><span className="muted">调用前已去标识化</span></div>
          <div className="form-row">
            <label>分析对象<select value={analysisAll ? 'all' : selectedMember} onChange={(e) => { if (e.target.value === 'all') setAnalysisAll(true); else { setAnalysisAll(false); setSelectedMember(Number(e.target.value)) } }}>
              <option value="all">全家成员（{members.length} 人）</option>
              {members.map((m) => <option key={m.id} value={m.id}>{m.name}</option>)}
            </select></label>
            <label>起始日期<input type="date" value={scopeStart} onChange={(e) => setScopeStart(e.target.value)} /></label>
            <label>结束日期<input type="date" value={scopeEnd} onChange={(e) => setScopeEnd(e.target.value)} /></label>
            <button className="btn accent" onClick={generateInsight} disabled={busy === 'summary'}>{busy === 'summary' ? '生成中…' : <><Icon name="spark" />生成摘要</>}</button>
          </div>
          {summary && <div className="summary-card">
            <div className="summary-title">健康摘要 <span className="tag">{summary.model === 'local-fallback' ? '本地规则' : summary.model}</span></div>
            <p className="summary-lead">{content.summary}</p>
            {content.trends.length > 0 && <><h3>趋势变化</h3><ul className="ev-ul">{showList(content.trends)}</ul></>}
            {content.attention.length > 0 && <><h3>需关注项</h3><ul className="ev-ul">{showList(content.attention)}</ul></>}
            {content.questions.length > 0 && <><h3>建议咨询医生</h3><ul>{content.questions.map((q, i) => <li key={i}>{q}</li>)}</ul></>}
            <div className="muted" style={{ fontSize: 12, marginTop: 12 }}>每条结论后的 #编号 可悬停查看来源指标；点击来源可到指标记录核对。</div>
          </div>}
          {insights.length > 0 && <div style={{ marginTop: 16 }}>
            <h3>历史摘要</h3>
            {insights.map((ins) => <button key={ins.id} className={`insight-row ${summary?.id === ins.id ? 'active' : ''}`} onClick={() => { setSummary(ins); setSummaryView(true) }}>
              <span className="num muted">{ins.created_at.slice(0, 16)}</span><span>{contentOf(ins).summary.slice(0, 48)}…</span><span className="tag">{ins.model === 'local-fallback' ? '本地' : 'AI'}</span>
            </button>)}
          </div>}
        </div>
      </div>
      <div className="card chat-card">
        <div className="card-head"><h2>健康问答</h2><div className="spacer" /><span className="muted">{analysisAll ? '全家' : selectedMember ? memberName(selectedMember) : '未选择'}</span></div>
        <div className="chat-log">
          {chatMessages.length === 0 && <p className="muted">试着问：“近一年血糖有什么变化？” 回答会标注来源，不提供诊断。</p>}
          {chatMessages.map((msg) => {
            const evid = (() => { try { return JSON.parse(msg.evidence_json) as Evidence[] } catch { return [] } })()
            const parts = msg.content.split(/(\[\d+\]|#\d+)/g)
            return <div key={msg.id} className={`bubble ${msg.role}`}>
              <div className="bubble-role">{msg.role === 'user' ? '你' : '助手'}</div>
              <div>{parts.map((part, i) => {
                const m = part.match(/\[(\d+)\]|#(\d+)/)
                return m ? evMark(evid, Number(m[1] ?? m[2]), `${msg.id}-${i}`) : <span key={i}>{part}</span>
              })}</div>
            </div>
          })}
          {chatBusy && <div className="bubble assistant"><div className="bubble-role">助手</div><div className="muted">正在整理带来源的回答…</div></div>}
        </div>
        <form className="chat-form" onSubmit={sendChat}>
          <input value={chatInput} onChange={(e) => setChatInput(e.target.value)} placeholder="输入问题，回车发送" aria-label="问答输入" />
          <button className="btn accent" type="submit" disabled={chatBusy}>发送</button>
        </form>
        <div className="disclaimer" style={{ marginTop: 12 }}>仅整理档案内已有数据，不构成医疗诊断；调用模型前姓名、医院等信息已剥离。</div>
      </div>
    </div>
  }

  function renderVisit() {
    return <div className="two-col">
      <div className="stack">
        <div className="card">
          <div className="card-head"><h2>生成就诊清单</h2></div>
          <div className="form-row">
            <label>就诊成员<select value={selectedMember} onChange={(e) => setSelectedMember(Number(e.target.value))}>{members.map((m) => <option key={m.id} value={m.id}>{m.name}</option>)}</select></label>
            <label>就诊日期<input type="date" value={visitDate} onChange={(e) => setVisitDate(e.target.value)} /></label>
            <label>科室<input value={department} onChange={(e) => setDepartment(e.target.value)} placeholder="如：内分泌科" /></label>
            <button className="btn accent" onClick={prepareVisit} disabled={busy === 'visit'}>{busy === 'visit' ? '生成中…' : '生成清单'}</button>
          </div>
        </div>
        {visitPlan && <div className="card">
          <div className="card-head"><h2>{visitPlan.member_name} · 就诊准备</h2><div className="spacer" /><button className="btn sm" onClick={() => window.print()}><Icon name="download" />打印 / 导出</button></div>
          <div className="meta-row"><span>日期 <b className="num">{visitPlan.visit_date}</b></span><span>科室 <b>{visitPlan.department || '未填写'}</b></span></div>
          <h3>需携带报告</h3>
          {visitPlan.reports.length ? visitPlan.reports.map((r) => <label key={r.id} className="check-row"><input type="checkbox" checked={visitChecked.includes(r.id)} onChange={(e) => setVisitChecked((ids) => e.target.checked ? [...ids, r.id] : ids.filter((id) => id !== r.id))} /> {r.name} <span className="muted">· {r.type} · {r.date || '日期未知'}</span></label>) : <p className="muted">该成员暂无归档报告</p>}
          <h3>建议向医生提出的问题</h3>
          {visitPlan.questions.map((q, i) => <div key={i} className="edit-row"><span className="num muted">{i + 1}</span><input value={q} onChange={(e) => setVisitPlan({ ...visitPlan, questions: visitPlan.questions.map((x, j) => j === i ? e.target.value : x) })} /></div>)}
          <h3>近期指标变化</h3>
          {visitPlan.changes.length ? <table><thead><tr><th>项目</th><th>结果</th><th>标记</th><th>日期</th></tr></thead><tbody>{visitPlan.changes.map((c, i) => <tr key={i}><td>{c.item}</td><td className="num">{c.value} {c.unit}</td><td><span className={`tag ${c.flag}`}>{c.flag === 'high' ? '偏高' : c.flag === 'low' ? '偏低' : c.flag}</span></td><td className="num muted">{c.date}</td></tr>)}</tbody></table> : <p className="muted">暂无偏高或偏低的指标</p>}
        </div>}
      </div>
      <div className="disclaimer">清单仅基于档案内真实数据生成，问题可编辑。请结合医生面诊判断，不构成诊断或治疗建议。</div>
    </div>
  }

  function renderReminders() {
    const visible = reminders.filter((r) => !selectedMember || r.member_id === selectedMember)
    return <div className="two-col">
      <div className="stack">
        <div className="card">
          <div className="card-head"><h2>新增提醒</h2><div className="spacer" /><select value={selectedMember} onChange={(e) => setSelectedMember(Number(e.target.value))}>{members.map((m) => <option key={m.id} value={m.id}>{m.name}</option>)}</select></div>
          <form className="form-row" onSubmit={addReminder}>
            <label>类型<select value={reminderForm.type} onChange={(e) => setReminderForm({ ...reminderForm, type: e.target.value })}><option>复查</option><option>体检</option><option>用药</option><option>疫苗</option><option>其他</option></select></label>
            <label>到期日期<input type="date" value={reminderForm.due_date} onChange={(e) => setReminderForm({ ...reminderForm, due_date: e.target.value })} required /></label>
            <label>内容<input value={reminderForm.content} onChange={(e) => setReminderForm({ ...reminderForm, content: e.target.value })} placeholder="如：复查空腹血糖" /></label>
            <button className="btn accent" type="submit"><Icon name="plus" />添加</button>
          </form>
          <button className="btn sm" onClick={autoReminders}>根据异常指标生成复查提醒</button>
        </div>
        <div className="card">
          <div className="card-head"><h2>提醒列表</h2><div className="spacer" /><span className="muted">{visible.length} 条</span></div>
          <table><thead><tr><th>成员</th><th>类型</th><th>到期</th><th>内容</th><th>状态</th><th className="r">操作</th></tr></thead><tbody>{visible.map((r) => <tr key={r.id} className={r.status === 'done' ? 'done-row' : ''}>
            <td>{memberName(r.member_id)}</td><td>{r.type}</td><td className="num">{r.due_date}</td><td>{r.content || '—'}</td>
            <td><span className={`tag ${r.status === 'done' ? 'accent' : ''}`}>{r.status === 'done' ? '已完成' : '待办'}</span></td>
            <td className="r"><button className="btn sm" onClick={() => updateReminder(r, { status: r.status === 'done' ? 'open' : 'done' })}>{r.status === 'done' ? '重启' : '完成'}</button> <button className="btn sm danger" onClick={() => deleteReminder(r)}>删除</button></td>
          </tr>)}</tbody></table>
          {visible.length === 0 && <p className="muted">暂无提醒</p>}
        </div>
      </div>
      <div className="disclaimer">复查提醒按异常指标日期 +90 天自动生成，到期前请留意。本站提醒不会主动推送消息。</div>
    </div>
  }

  function sparkline(values: (number | null)[], color: string) {
    const pts = values.map((v, i) => ({ v, i })).filter((p): p is { v: number; i: number } => p.v !== null)
    if (!pts.length) return <p className="muted">暂无数据</p>
    const min = Math.min(...pts.map((p) => p.v)), max = Math.max(...pts.map((p) => p.v)), span = max - min || 1
    const coords = pts.map((p) => `${20 + p.i * (560 / Math.max(pts.length - 1, 1))},${110 - ((p.v - min) / span) * 90}`).join(' ')
    return <svg className="chart" viewBox="0 0 600 130" role="img" aria-label="百分位趋势">
      <line x1="20" y1="110" x2="580" y2="110" stroke="rgba(31,27,22,.12)" />
      <line x1="20" y1="65" x2="580" y2="65" stroke="rgba(47,107,90,.18)" strokeDasharray="4 4" />
      <polyline points={coords} fill="none" stroke={color} strokeWidth="2" />
      {pts.map((p) => <circle key={p.i} cx={20 + p.i * (560 / Math.max(pts.length - 1, 1))} cy={110 - ((p.v - min) / span) * 90} r="3.5" fill={color} />)}
    </svg>
  }

  function renderGrowth() {
    const child = members.find((m) => m.id === selectedMember)
    const isChild = child?.birth_date ? ageMonths(child.birth_date) < 144 : false
    return <div className="two-col">
      <div className="stack">
        <div className="card">
          <div className="card-head"><h2>生长曲线</h2><div className="spacer" /><select value={selectedMember} onChange={(e) => setSelectedMember(Number(e.target.value))}>{members.map((m) => <option key={m.id} value={m.id}>{m.name}</option>)}</select></div>
          {!child?.birth_date && <p className="muted">该成员未填写出生日期，无法计算月龄与百分位。</p>}
          {child?.birth_date && !isChild && <p className="secondary">该成员已超过 12 岁，本页仅提供儿童生长观察，成人请参考常规体检。</p>}
          {child?.birth_date && isChild && <>
            <div className="meta-row"><span>月龄 <b className="num">{ageMonths(child.birth_date)}</b></span><span>性别 <b>{child.gender === 'female' ? '女' : child.gender === 'male' ? '男' : '未填写'}</b></span></div>
            <h3>身高百分位</h3>{sparkline(growth.map((g) => g.height_percentile), 'var(--accent)')}
            <h3>体重百分位</h3>{sparkline(growth.map((g) => g.weight_percentile), '#a2600f')}
            <h3>头围百分位</h3>{sparkline(growth.map((g) => g.head_percentile), '#6b5ca5')}
            <table style={{ marginTop: 16 }}><thead><tr><th>日期</th><th>身高</th><th>体重</th><th>头围</th></tr></thead><tbody>{growth.map((g, i) => <tr key={i}><td className="num">{g.date}</td><td className="num">{g.height ?? '—'} <span className="muted">{g.height_percentile !== null ? `P${g.height_percentile}` : ''}</span></td><td className="num">{g.weight ?? '—'} <span className="muted">{g.weight_percentile !== null ? `P${g.weight_percentile}` : ''}</span></td><td className="num">{g.head ?? '—'} <span className="muted">{g.head_percentile !== null ? `P${g.head_percentile}` : ''}</span></td></tr>)}</tbody></table>
            {growth.length === 0 && <p className="muted">暂无生长数据，可在指标记录中录入身高（HEIGHT）、体重（WEIGHT）、头围（HEAD_CIRC）。</p>}
          </>}
        </div>
      </div>
      <div className="disclaimer">百分位参考数据为近似值，仅用于家庭内部趋势观察，不作为医学诊断依据。儿童指标一律使用儿科区间，不套用成人阈值。</div>
    </div>
  }

  function renderWearable() {
    return <div className="two-col">
      <div className="stack">
        <div className="card">
          <div className="card-head"><h2>添加读数</h2><div className="spacer" /><select value={selectedMember} onChange={(e) => setSelectedMember(Number(e.target.value))}>{members.map((m) => <option key={m.id} value={m.id}>{m.name}</option>)}</select></div>
          <div className="form-row">
            <label>日期<input type="date" value={wearableForm.date} onChange={(e) => setWearableForm({ ...wearableForm, date: e.target.value })} /></label>
            <label>项目<select value={wearableForm.item_code} onChange={(e) => setWearableForm({ ...wearableForm, item_code: e.target.value })}><option value="GLU">空腹血糖 GLU</option><option value="BP_SYS">收缩压</option><option value="BP_DIA">舒张压</option><option value="HR">心率</option><option value="WEIGHT">体重</option><option value="HEIGHT">身高</option><option value="HEAD_CIRC">头围</option></select></label>
            <label>数值<input value={wearableForm.value} onChange={(e) => setWearableForm({ ...wearableForm, value: e.target.value })} inputMode="decimal" /></label>
            <label>单位<input value={wearableForm.unit} onChange={(e) => setWearableForm({ ...wearableForm, unit: e.target.value })} placeholder="mmol/L" /></label>
            <button className="btn" onClick={addWearableReading}><Icon name="plus" />加入队列</button>
          </div>
          {wearableDraft.length > 0 && <>
            <table><thead><tr><th>日期</th><th>项目</th><th>数值</th><th>单位</th><th className="r">操作</th></tr></thead><tbody>{wearableDraft.map((r, i) => <tr key={i}><td className="num">{r.date}</td><td>{r.item_code}</td><td className="num">{r.value}</td><td>{r.unit || '—'}</td><td className="r"><button className="btn sm danger" onClick={() => setWearableDraft((rows) => rows.filter((_, j) => j !== i))}>移除</button></td></tr>)}</tbody></table>
            <div style={{ display: 'flex', justifyContent: 'flex-end', marginTop: 16 }}><button className="btn accent" onClick={importWearable} disabled={busy === 'wearable'}>{busy === 'wearable' ? '导入中…' : `导入 ${wearableDraft.length} 条`}</button></div>
          </>}
          {wearableDraft.length === 0 && <p className="muted">添加读数后可一次性导入，导入后成为正式指标。</p>}
        </div>
      </div>
      <div className="disclaimer">导入时按项目、月龄与性别匹配参考区间；12 岁以下仅使用儿科区间，若无对应儿科区间则不套用成人阈值，判定标记为“无法判定”。</div>
    </div>
  }

  function renderModels() {
    return <div className="stack">
      <div className="card">
        <div className="card-head"><h2>已配置的模型</h2><div className="spacer" /><button className="btn sm accent" onClick={startNewModel}><Icon name="plus" />新增模型</button></div>
        {modelConfigs.map((c) => <div key={c.id} className={`model-row ${c.is_active ? 'active' : ''} ${c.enabled ? '' : 'disabled'}`}>
          <div className="model-main">
            <div className="model-title">{c.name} {c.is_active && <span className="tag accent">默认</span>} {!c.enabled && <span className="tag">已禁用</span>}</div>
            <div className="model-meta"><span>{c.provider}</span><span className="num">{c.model}</span><span className="muted">{c.base_url}</span></div>
            <div className="model-meta muted"><span>密钥 {c.api_key_set ? c.api_key_masked : '未设置'}</span><span>温度 {c.temperature}</span></div>
          </div>
          <div className="model-actions">
            {!c.is_active && <button className="btn sm" disabled={!c.enabled} onClick={() => activateModel(c)}>设为默认</button>}
            <button className="btn sm" onClick={() => testModel(c)} disabled={busy === 'model-test'}>测试</button>
            <button className="btn sm" onClick={() => editModel(c)}>编辑</button>
            <button className="btn sm danger" onClick={() => deleteModel(c)}>删除</button>
          </div>
        </div>)}
        {modelConfigs.length === 0 && <p className="muted">还没有模型配置，点击「新增模型」开始。</p>}
      </div>

      {modelEditing && <div className="card">
        <div className="card-head"><h2>{modelForm.id ? '编辑模型' : '新增模型'}</h2><div className="spacer" /><button className="btn sm" onClick={() => setModelEditing(false)}>收起</button></div>
        <form className="form-row" onSubmit={saveModel}>
          <label>预设服务商<select value={modelForm.provider} onChange={(e) => { setModelForm({ ...modelForm, provider: e.target.value }); applyPreset(e.target.value) }}>
            {modelPresets.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
          </select></label>
          <label>配置名称<input value={modelForm.name} onChange={(e) => setModelForm({ ...modelForm, name: e.target.value })} placeholder="如：主力模型" required /></label>
          <label className="full">服务地址 (base_url)<input value={modelForm.base_url} onChange={(e) => setModelForm({ ...modelForm, base_url: e.target.value })} placeholder="https://api.deepseek.com" required /></label>
          <label>模型名称<input value={modelForm.model} onChange={(e) => setModelForm({ ...modelForm, model: e.target.value })} placeholder="deepseek-chat" required /></label>
          <label>API Key<input type="password" value={modelForm.api_key} onChange={(e) => setModelForm({ ...modelForm, api_key: e.target.value })} placeholder={modelForm.id ? '留空表示不修改' : '本地保存，仅发送去标识化数据'} /></label>
          <label>温度<input value={modelForm.temperature} onChange={(e) => setModelForm({ ...modelForm, temperature: Number(e.target.value) })} inputMode="decimal" /></label>
          <label className="check-line"><input type="checkbox" checked={modelForm.enabled} onChange={(e) => setModelForm({ ...modelForm, enabled: e.target.checked })} /> 启用此配置</label>
          <div className="form-actions">
            <button className="btn" type="button" onClick={() => testModel()} disabled={busy === 'model-test'}>{busy === 'model-test' ? '测试中…' : '测试连接'}</button>
            <button className="btn accent" type="submit" disabled={busy === 'model-save'}>{busy === 'model-save' ? '保存中…' : '保存配置'}</button>
          </div>
        </form>
        {modelTest && <div className={modelTest.ok ? 'test-ok' : 'error'} style={{ marginTop: 12 }}>
          {modelTest.ok ? '✓ ' : '✗ '}{modelTest.message}{modelTest.latency_ms !== null && ` · ${modelTest.latency_ms} ms`}
        </div>}
      </div>}

      <div className="disclaimer">
        密钥仅保存在本机 SQLite，接口返回时脱敏；只有启用且设为默认的模型会被 AI 摘要、问答与就诊准备使用。所有服务商均为 OpenAI 兼容协议，调用前数据已去标识化。未设置密钥或连接失败时自动使用本地规则兜底。
      </div>
    </div>
  }

  function renderSettings() {
    return <div className="two-col">
      <div className="stack">
        <div className="card"><div className="card-head"><h2>大模型配置</h2></div>
          <p className="secondary">添加或切换 AI 摘要、问答、就诊准备所使用的大模型；支持任意 OpenAI 兼容服务商。</p>
          <button className="btn" onClick={() => setPage('models')}><Icon name="server" />打开模型配置</button>
        </div>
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
    insights: ['AI 分析助手', '带来源的健康摘要与自然语言问答'],
    visit: ['就诊准备', '生成需携带报告与建议问题清单'],
    reminders: ['提醒随访', '复查与随访到期提醒'],
    growth: ['儿童生长曲线', '身高、体重、头围的月龄百分位观察'],
    wearable: ['可穿戴导入', '批量导入设备读数并按儿科规则判定'],
    models: ['模型配置', '管理大模型服务商、地址与密钥（OpenAI 兼容协议）'],
    settings: ['设置', '数据导出与清理'],
  }

  return <div className="app">
    <aside className="sidebar">
      <div className="brand"><span className="brand-mark"><Icon name="stethoscope" /></span><div><div className="brand-name">家庭健康档案</div><div className="brand-sub">本机私有部署</div></div></div>
      {['档案', '报告与分析', '智能工具', '工具'].map((group) => <div key={group}>
        <div className="nav-label">{group}</div>
        <nav className="nav-group">{NAV.filter((n) => n.group === group).map((n) => <button key={n.id} className={`nav-item ${page === n.id ? 'active' : ''}`} onClick={() => setPage(n.id)}><Icon name={n.icon} />{n.label}</button>)}</nav>
      </div>)}
      <div className="sidebar-foot">数据仅保存在本机<br />调用模型前已去标识化</div>
    </aside>
    <div className="main">
      <header className="topbar"><strong>家庭医生 Agent</strong><span className="spacer" /><span className="muted">本地版本</span></header>
      <main className="page">
        <div className="page-head"><div><h1>{titles[page][0]}</h1><p className="secondary">{titles[page][1]}</p></div></div>
        {error && <div className="error">{error}</div>}
        {notice && <div className="disclaimer" style={{ marginBottom: 16 }}>{notice}</div>}
        {page === 'dashboard' && renderDashboard()}
        {page === 'members' && renderMembers()}
        {page === 'reports' && renderReports()}
        {page === 'proof' && renderProof()}
        {page === 'observations' && renderObservations()}
        {page === 'timeline' && renderTimeline()}
        {page === 'trends' && renderTrends()}
        {page === 'insights' && renderInsights()}
        {page === 'visit' && renderVisit()}
        {page === 'reminders' && renderReminders()}
        {page === 'growth' && renderGrowth()}
        {page === 'wearable' && renderWearable()}
        {page === 'models' && renderModels()}
        {page === 'settings' && renderSettings()}
      </main>
    </div>
  </div>
}

function ageMonths(birth: string) {
  const b = new Date(birth)
  const now = new Date()
  return (now.getFullYear() - b.getFullYear()) * 12 + now.getMonth() - b.getMonth()
}

function ageText(birth: string) {
  const months = ageMonths(birth)
  return months < 24 ? `${months} 个月` : `${Math.floor(months / 12)} 岁`
}
