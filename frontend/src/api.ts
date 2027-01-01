export interface Member {
  id: number
  name: string
  relation: string
  gender: string
  birth_date: string | null
  blood_type: string | null
  allergies: string | null
  note: string | null
  archived: boolean
}

export interface Report {
  id: number
  member_id: number
  report_type: string
  /** FR-13：类型识别来源 auto / llm / manual / default */
  report_type_source?: string
  report_type_confidence?: number | null
  hospital: string
  report_date: string | null
  original_name: string
  parse_status: string
  /** 该报告未确认（待处理）字段数：未入库的需确认项 */
  pending_confirm?: number
  page_count?: number | null
  created_at: string
}

/** 报告校对表格行（/reports/page 返回）：在后端补齐成员名与指标数，前端不计数、不排序、不截断 */
export interface ReportListRow extends Report {
  member_name: string
  /** 指标数 = 该报告下未被修订作废（superseded_by_id IS NULL）的 observation 条数 */
  metrics_count: number
}

export interface ReportPage {
  items: ReportListRow[]
  total: number
  page: number
  page_size: number
  pages: number
}

/** 报告校对列表（后端分页 + 搜索 + 成员筛选；按 created_at DESC, id DESC 排序） */
export async function listReportsPage(params: { member_id?: number; q?: string; page?: number; page_size?: number } = {}): Promise<ReportPage> {
  const qs = new URLSearchParams()
  if (params.member_id) qs.set('member_id', String(params.member_id))
  if (params.q && params.q.trim()) qs.set('q', params.q.trim())
  qs.set('page', String(params.page ?? 1))
  qs.set('page_size', String(params.page_size ?? 8))
  return api<ReportPage>(`/reports/page?${qs.toString()}`)
}

export interface ReportSummary {
  id: number
  report_id: number
  summary_type: 'overall' | 'abnormal' | 'followup'
  text: string
  source_page: number | null
  source_quote: string
  model: string
  source: string
  confidence: number
  edited: boolean
  created_at: string
  updated_at: string
}

export interface Observation {
  id: number
  member_id: number
  report_id: number | null
  /** v0.3.7：归属健康记录 id（手动测量） */
  record_id?: number | null
  item_code: string
  item_name: string
  category: string
  value_raw: string
  value_num: number | null
  unit: string
  ref_low: number | null
  ref_high: number | null
  ref_text: string
  ref_source: string
  flag: string
  measured_at: string
  superseded_by_id: number | null
  /** FR-14：单位归一化结果（原文 value_num/unit 不变） */
  analysis_value?: number | null
  analysis_unit?: string | null
  unit_convert_note?: string
  unit_source?: string
}

export interface TrendPoint {
  date: string
  value: number
  flag: string
  observation_id: number
  report_id: number | null
  /** FR-14：趋势统一用归一值 */
  analysis_value?: number | null
  analysis_unit?: string | null
  unit_source?: string
}

export interface Stats {
  members: number
  reports: number
  observations: number
  attention: number
}

export interface ExtractedField {
  id: number
  job_id: number
  item_name: string
  value_raw: string
  unit: string
  ref_text: string
  flag: string
  confidence: number
  page_no: number | null
  confirmed: boolean
  needs_confirm: boolean
  descriptive: boolean
  confidence_label: string
  group: 'needs_confirm' | 'recognized' | 'descriptive' | 'confirmed'
  /** FR-14：换算提示 */
  analysis_unit?: string | null
  unit_convert_note?: string
  unit_source?: string
}

export interface ConfirmResult {
  report_id: number
  inserted: number
  abnormal: number
  measured_at: string | null
}

export interface ParseJob {
  id: number
  report_id: number
  stage: string
  status: string
  source: string
  error: string | null
  retry_count: number
}

export interface Insight {
  id: number
  member_id: number
  scope_start: string | null
  scope_end: string | null
  content: string
  evidence_json: string
  model: string
  created_at: string
  invalidated_at: string | null
}

export interface Evidence {
  index: number
  observation_id: number
  report_id: number | null
  page_no?: number | null
  member_id: number
  label: string
  item_name: string
  date: string
  value: string
  unit: string
  flag: string
  ref_text: string
}

export interface SummaryContent {
  summary: string
  trends: { text: string; evidence: number[] }[]
  attention: { text: string; evidence: number[] }[]
  questions: string[]
}

/** v5.1：医生回答的结构化 meta（复查建议 / 新报告识别 / 来源引用 / 成本时延） */
export interface ChatReminderSuggestion {
  member: string
  type: string
  due_date: string
  interval: string
  content: string
}

export interface ChatSource {
  date: string
  member: string
  report_id: number | null
  item: string
  value: string
  unit: string
  flag: string
}

export interface ChatCost {
  latency_ms: number | null
  cache_hit: boolean
  context_mode: 'full' | 'focused'
  observations: number | null
  history: number
  /** v5.11：实测 token 用量（prompt / completion / reasoning），用于验证提速效果 */
  prompt_tokens?: number | null
  completion_tokens?: number | null
  reasoning_tokens?: number | null
}

/** v5.15：医生从口述中整理出的测量数据（体重/身高/头围/血压/血糖…） */
export interface ChatMeasurement {
  member: string
  member_id: number
  date: string
  name: string
  item_code: string
  value: number
  unit: string
  saved: boolean
  observation_id?: number
  already?: boolean
}

/** v5.16：智能医生执行的写操作回执 */
export interface ChatActionReceipt {
  type: string
  ok: boolean
  message: string
  reminder_id?: number
  member_id?: number
  range_id?: number
  fields?: string[]
  items?: ChatMeasurement[]
  navigate?: string
  digest?: string
}

export interface ChatMeta {
  reminders?: ChatReminderSuggestion[]
  measurements?: ChatMeasurement[]
  saved_measurement_ids?: number[]
  actions?: ChatActionReceipt[]
  need_ingest?: boolean
  sources?: ChatSource[]
  cost?: ChatCost
  suggested_member?: string | null
  /** v5.2：该轮回答对应的附件（文件哈希），用于「导入到档案」 */
  attachment_file?: string
  attachment_name?: string
  /** P1：结构化待补信息（缺成员/日期等时给出，前端做成可点击补全项） */
  needed?: { field?: string; question?: string; options?: string[]; type?: string }[]
}

export interface ChatMessage {
  id: number
  role: string
  content: string
  evidence_json: string
  session_id?: number | null
  created_at: string
  /** v5.1：附件原文件名与回看地址 */
  attachment_name?: string | null
  attachment_file?: string | null
  attachment_url?: string | null
  meta?: ChatMeta
  /** v5.9：POST /chat 立刻返回用户消息时附带的后台任务标识（随后轮询该会话消息） */
  job_id?: string | null
  pending?: boolean
}

export interface ChatSession {
  id: number
  session_id: number | null
  title: string
  started_at: string
  updated_at: string
  count: number
  running_session_id?: number | null
  messages: ChatMessage[]
}

export interface VisitPlan {
  member_name: string
  visit_date: string
  department: string
  reports: { id: number; name: string; type: string; date: string | null }[]
  changes: { item: string; value: string; unit: string; flag: string; date: string }[]
  questions: string[]
  from_chat?: boolean
  /** v0.3.0：当前用药（长期 + 生病进行中） */
  medications?: { id: number; name: string; dose: string; freq: string; days: number | null; start: string | null; kind: string; course: string }[]
  /** FR-MED-12：显式分组——长期用药（慢病）/ 进行中的生病用药 */
  long_term_medications?: { id: number; name: string; dose: string; freq: string; days: number | null; start: string | null; kind: string; course: string }[]
  sick_medications?: { id: number; name: string; dose: string; freq: string; days: number | null; start: string | null; kind: string; course: string }[]
}

/** v0.3.8：就诊资料单确定性聚合（报告 = 唯一事实源，零 LLM） */
export interface VisitPack {
  member: {
    id: number
    name: string
    relation: string
    gender: string
    age: number | null
    birth_date: string | null
    allergies: string
    chronic: string[]
    surgery: string[]
  }
  default_date: string
  purpose_candidates: string[]
  purpose_basis: {
    latest_report_date: string
    latest_report_id: number | null
    abnormal: { name: string; val: string; unit: string; date: string; report_id: number | null }[]
    reminders: { text: string; due: string }[]
    findings: string[]
  }
  due: {
    id: number; text: string; due: string; src: string; baseline: string
    /** 依据标签（后端按档案事实确定性推导，如「对应 473 μmol/L ↑」「与「血清尿酸偏高复查」同指标重复」） */
    reason: string
    dup: boolean
    firstText: string
  }[]
  metrics: {
    id: string; name: string; val: string; unit: string; flag: string; ref: string
    pos: number; trend: string; shortTrend: string; date: string
    /** 偏差幅度：超上限 / 低于下限多少（如「超上限 45」）；无参考区间时为空串 */
    size?: string
    report_id: number | null; page_no: number | null
  }[]
  findings: {
    id: number; name: string; kind: string; organ: string; src: string
    date: string; report_id: number; page_no: number | null
    /** 依据标签（与指标同义 / 复查到期月份）；无则为空串，前端不显示标签 */
    reason?: string
  }[]
  reports: { id: number; name: string; date: string; hospital: string; pages: number }[]
  meds: { id: number; name: string; dose: string; freq: string; start: string; kind: string; course: string }[]
  questions: { id: string; text: string; on: boolean; from: string }[]
}

/** v5.1：从对话整理出的就诊摘要（就诊准备页可编辑/打印） */
export interface VisitDigest {
  member_name: string
  digest: string
  questions: string[]
  department: string
  from_chat: boolean
}

export interface Reminder {
  id: number
  member_id: number
  type: string
  due_date: string
  content: string
  status: string
  source_message_id?: number | null
  /** v0.3.7 复查管理：来源与复查闭环字段 */
  source_kind?: string
  source_observation_id?: number | null
  source_report_id?: number | null
  baseline_value?: string
  recheck_observation_id?: number | null
  recheck_report_id?: number | null
  recheck_value?: string
  closed_at?: string | null
}

/** v0.3.7 复查管理表格行（后端算好的展示字段） */
export interface ReminderRow extends Reminder {
  member_name: string
  due_state: 'overdue' | 'soon' | 'normal' | 'done' | 'cancelled'
  days_left: number | null
  overdue_days: number
  /** 到期展示（后端按同一个「今天」算好，前端直接显示，不再用 new Date() 重算） */
  due_class: 'neg' | 'warn' | 'accent' | 'done' | 'muted' | string
  due_text: string
  due_class_text: string
  source?: {
    kind: string
    report_id: number | null
    observation_id: number | null
    message_id: number | null
    item_code: string
    baseline_value: string
    /** 来源依据展示：来源报告日期/类型 + 来源指标（项目名/数值/单位/参考区间/异常箭头） */
    report_date?: string
    report_type?: string
    item_name?: string
    value_raw?: string
    unit?: string
    ref_text?: string
    flag?: string
  } | null
  recheck?: {
    report_id: number | null
    observation_id: number | null
    value: string
    baseline: string
  } | null
}

export type ReminderTab = 'all' | 'overdue' | 'soon' | 'open' | 'done' | 'cancelled'

export interface ReminderPage {
  items: ReminderRow[]
  total: number
  page: number
  page_size: number
  pages: number
  counts: Record<string, number>
}

/** 成员主页「关键指标」摘要：后端 SQL 取最近一次体检 + 筛选/搜索/截断，前端不 filter/sort/slice */
export interface LatestMetricItem {
  id: number
  item_code: string
  item_name: string
  value_raw: string
  value_num: number | null
  unit: string
  ref_low: number | null
  ref_high: number | null
  ref_text: string
  flag: string
  measured_at: string
}

export interface LatestMetrics {
  measured_at: string
  total: number
  abnormal: number
  counts: Record<string, number>
  total_filtered: number
  items: LatestMetricItem[]
}

export async function latestMetricsSummary(params: { member_id: number; tab?: 'all' | 'abn'; q?: string; limit?: number }): Promise<LatestMetrics> {
  const qs = new URLSearchParams()
  qs.set('member_id', String(params.member_id))
  if (params.tab) qs.set('tab', params.tab)
  if (params.q) qs.set('q', params.q)
  if (params.limit) qs.set('limit', String(params.limit))
  return api<LatestMetrics>(`/observations/latest-summary?${qs.toString()}`)
}

/** 待校对报告摘要（家庭总览「待校对」待办用）：后端 SQL 统计 + 取前 N 份，前端不截取 */
export interface PendingReportItem {
  id: number
  member_id: number
  member_name: string
  original_name: string
  created_at: string | null
}

export interface PendingReportSummary {
  total: number
  items: PendingReportItem[]
}

export async function pendingReportSummary(params: { member_id?: number; limit?: number } = {}): Promise<PendingReportSummary> {
  const qs = new URLSearchParams()
  if (params.member_id) qs.set('member_id', String(params.member_id))
  if (params.limit) qs.set('limit', String(params.limit))
  return api<PendingReportSummary>(`/reports/pending-summary?${qs.toString()}`)
}

/** 需要关注条目（家庭总览 / 成员主页卡片用）：后端 SQL 汇总，前端不计数、不截断 */
export interface AttentionItem {
  member_id: number
  member_name: string
  item_code: string
  item_name: string
  value_raw: string
  unit: string
  flag: string
  flag_text: string
  arrow: string
  ref_text: string
  measured_at: string
  severity: 'high' | 'mild'
  severity_text: string
}

export interface AttentionSummary {
  total: number
  items: AttentionItem[]
}

/** 需要关注摘要：不传 member_id = 全家（家庭总览）；传 member_id = 只看该成员（成员主页） */
export async function attentionSummary(params: { member_id?: number; limit?: number } = {}): Promise<AttentionSummary> {
  const qs = new URLSearchParams()
  if (params.member_id) qs.set('member_id', String(params.member_id))
  if (params.limit) qs.set('limit', String(params.limit))
  return api<AttentionSummary>(`/observations/attention?${qs.toString()}`)
}

/** 按成员统计需要关注项数 + 最严重一条（家庭总览成员卡「N 项需关注 / 最重要：xxx」用） */
export interface AttentionMemberCount {
  count: number
  top_item: string
  latest_report_date: string
}

export async function attentionMemberCounts(): Promise<Record<string, AttentionMemberCount>> {
  return api<Record<string, AttentionMemberCount>>('/observations/attention/member-counts')
}

/** 复查提醒摘要（家庭总览 / 成员主页卡片用）：后端 SQL 统计 + 排序取前 N 条，前端不计数、不截断 */
export interface ReminderSummary {
  total: number
  overdue: number
  soon: number
  items: ReminderRow[]
}

export async function reminderSummary(params: { member_id?: number; limit?: number } = {}): Promise<ReminderSummary> {
  const qs = new URLSearchParams()
  if (params.member_id) qs.set('member_id', String(params.member_id))
  if (params.limit) qs.set('limit', String(params.limit))
  return api<ReminderSummary>(`/reminders/summary?${qs.toString()}`)
}

/** 按成员统计提醒条数（成员管理「条复查」用，避免受分页 50 条截断） */
export async function reminderMemberCounts(): Promise<Record<string, number>> {
  return api<Record<string, number>>('/reminders/member-counts')
}

/** 复查管理列表（服务端筛选 + 排序 + 分页） */
export async function listReminderPage(params: {
  tab?: ReminderTab
  member_id?: number
  q?: string
  page?: number
  page_size?: number
}): Promise<ReminderPage> {
  const qs = new URLSearchParams()
  if (params.tab) qs.set('tab', params.tab)
  if (params.member_id) qs.set('member_id', String(params.member_id))
  if (params.q) qs.set('q', params.q)
  if (params.page) qs.set('page', String(params.page))
  if (params.page_size) qs.set('page_size', String(params.page_size))
  return api<ReminderPage>(`/reminders?${qs.toString()}`)
}

/** 按异常生成复查提醒（后端返回 created + skipped） */
export async function autoRemindersFor(memberId: number): Promise<{ created: Reminder[]; skipped: { item_name: string; reason: string }[] }> {
  return api<{ created: Reminder[]; skipped: { item_name: string; reason: string }[] }>(`/reminders/auto?member_id=${memberId}`, { method: 'POST' })
}

/** 上传复查报告（与「常规体检」同一条异步快车道，只是 mode=recheck：标题按内容归类 + 解析后自动匹配待复查项） */
export async function uploadRecheckAsync(memberId: number, file: File): Promise<{ report_id: number; record: HealthRecord | null; job_stage: string }> {
  const fd = new FormData()
  fd.append('member_id', String(memberId))
  fd.append('file', file)
  fd.append('mode', 'recheck')
  return api<{ report_id: number; record: HealthRecord | null; job_stage: string }>('/reports/checkup-async', { method: 'POST', body: fd })
}

export interface GrowthPoint {
  date: string
  month?: number | null
  height: number | null
  weight: number | null
  head: number | null
  height_percentile: number | null
  weight_percentile: number | null
  head_percentile: number | null
  height_z?: number | null
  weight_z?: number | null
  head_z?: number | null
  level?: string
  reference_note: string
  report_id?: number | null
  kind?: string | null
  value?: number | null
}

/** v5.12：WHO 百分位参考线（0–60 月龄）——lines[百分位] = [[月龄, 值], ...] */
export interface GrowthCurve {
  kind: string
  lines: Record<string, [number, number][]>
}

export interface GrowthBundle {
  member_id: number
  name?: string | null
  gender?: string | null
  birth_date?: string | null
  age_months?: number | null
  available: boolean
  source?: string
  month_max?: number
  percentile_lines?: number[]
  series: GrowthPoint[]
  curves: Record<string, GrowthCurve>
  reason?: string | null
}

export interface WearableReading {
  date: string
  item_code: string
  value: number
  unit: string
}

export interface ModelConfig {
  id: number
  name: string
  provider: string
  base_url: string
  api_key_set: boolean
  api_key_masked: string
  model: string
  temperature: number
  /** v5.11：推理强度（none/low/medium/high/""=不传）——推理型模型关闭思考可提速约 4 倍 */
  reasoning_effort?: string
  enabled: boolean
  is_active: boolean
  /** F9：真实就绪状态（base_url/model/key 齐全且 enabled）与不可用原因 */
  ready?: boolean
  ready_reason?: string
  created_at: string
  updated_at: string
}

export interface ModelPreset {
  id: string
  name: string
  base_url: string
  model: string
  needs_key: boolean
}

export interface ModelTestResult {
  ok: boolean
  message: string
  latency_ms: number | null
}

export async function api<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`/api${path}`, init)
  if (!response.ok) {
    const text = await response.text()
    throw new Error(text || `请求失败：${response.status}`)
  }
  if (response.status === 204) return undefined as T
  return response.json() as Promise<T>
}

export const jsonInit = (method: string, body: unknown): RequestInit => ({
  method,
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify(body),
})

// ---- 健康时间线 v2（沿用 design-v2.md §5 契约；类型定义在 timeline/types.ts）----
export type { TimelineNode, TimelineList, TimelineQuery, ReportBrief } from './components/timeline/types'

export async function listTimeline(params: {
  member_id?: number
  record_kind?: string
  tags?: string
  q?: string
  event_type?: string
  episode_type?: string
  node_kind?: string
  date_from?: string
  date_to?: string
  view?: string
  limit?: number
} = {}): Promise<import('./components/timeline/types').TimelineList> {
  const qs = new URLSearchParams()
  for (const [k, v] of Object.entries(params)) {
    if (v !== undefined && v !== '') qs.set(k, String(v))
  }
  const suffix = qs.toString() ? `?${qs.toString()}` : ''
  return api<import('./components/timeline/types').TimelineList>(`/timeline${suffix}`)
}

/** 成员主页「健康历程」卡片：后端 SQL 取最近 limit 条 + 总数（前端不截取） */
export async function listTimelineRecent(params: { member_id: number; limit?: number }): Promise<import('./components/timeline/types').TimelineList> {
  const qs = new URLSearchParams()
  qs.set('member_id', String(params.member_id))
  if (params.limit) qs.set('limit', String(params.limit))
  return api<import('./components/timeline/types').TimelineList>(`/timeline/recent?${qs.toString()}`)
}

// ── v0.3.0 用药记录（FR-MED）──────────────────────────────
export interface Medication {
  id: number
  member_id: number
  name: string
  spec: string
  form: string
  dose: string
  freq: string
  route: string
  days: number | null
  start_date: string | null
  end_date: string | null
  status: 'ongoing' | 'finished' | 'stopped' | string
  stop_reason: string
  source: 'prescription' | 'pharmacy' | 'manual' | string
  photo_hash: string
  note: string
  timeline_node_id: number | null
  course_kind: 'sick' | 'chronic' | string
  course_title: string
  symptoms: string
  episode_id: number | null
}

/** 用药摘要（成员主页「最近用药」卡片用）：后端统计 total / 在吃条数 + 排序取前 N 条 */
/** 「最近用药」卡片的一组：一次病程（或一组独立用药）下用的药 */
export interface MedicationEventItem {
  record_id: number | null
  kind: string
  kind_label: string
  title: string
  start_date: string | null
  end_date: string | null
  course_count: number          // 该病程总用药条数（不受 limit 截断）
  meds: Medication[]            // 最多 limit 个药
  med_names: string[]
}

export interface MedicationSummary {
  total: number
  ongoing: number
  events: MedicationEventItem[]   // 按病程分组的前 N 组
  event_total: number             // 分组总数（不受 limit 截断）
}

export async function medicationSummary(params: { member_id: number; limit?: number }): Promise<MedicationSummary> {
  const qs = new URLSearchParams()
  qs.set('member_id', String(params.member_id))
  if (params.limit) qs.set('limit', String(params.limit))
  return api<MedicationSummary>(`/medications/summary?${qs.toString()}`)
}

export interface MedicationParseResult {
  medications: { name: string; spec: string; form: string; dose: string; freq: string; days: number | null; confidence: number; raw: string }[]
  warnings: string[]
  source: string
  text_preview: string
  photo_hash: string
}

export async function parseMedicationPhoto(memberId: number, file: File): Promise<MedicationParseResult> {
  const fd = new FormData()
  fd.append('member_id', String(memberId))
  fd.append('file', file)
  return api<MedicationParseResult>('/medications/parse', { method: 'POST', body: fd })
}

export async function listMedications(params: { member_id?: number; record_id?: number; status?: string; date_from?: string; date_to?: string; q?: string } = {}): Promise<Medication[]> {
  const qs = new URLSearchParams()
  for (const [k, v] of Object.entries(params)) {
    if (v !== undefined && v !== '') qs.set(k, String(v))
  }
  const suffix = qs.toString() ? `?${qs.toString()}` : ''
  return api<Medication[]>(`/medications${suffix}`)
}

export async function createMedicationsBatch(body: {
  member_id: number
  record_id?: number | null
  report_id?: number | null
  photo_hash?: string
  medications: {
    member_id: number
    name: string
    spec?: string
    form?: string
    dose?: string
    freq?: string
    route?: string
    days?: number | null
    start_date?: string | null
    end_date?: string | null
    status?: string
    source?: string
    note?: string
  }[]
}): Promise<Medication[]> {
  return api<Medication[]>('/medications/batch', jsonInit('POST', body))
}

export async function createMedication(body: {
  member_id: number
  name: string
  spec?: string
  form?: string
  dose?: string
  freq?: string
  route?: string
  days?: number | null
  start_date?: string | null
  end_date?: string | null
  status?: string
  source?: string
  note?: string
  report_id?: number | null
  record_id?: number | null
}): Promise<Medication> {
  return api<Medication>('/medications', jsonInit('POST', body))
}

export async function updateMedication(id: number, body: Partial<Medication>): Promise<Medication> {
  return api<Medication>(`/medications/${id}`, jsonInit('PATCH', body))
}

/** 停用：把结束日期设为今天、回算实际天数（中途停 = 少吃几天）；状态由 backend 按日期推导 */
export async function stopMedication(id: number, reason = '', status: 'stopped' | 'finished' = 'stopped'): Promise<Medication> {
  return api<Medication>(`/medications/${id}/stop`, jsonInit('POST', { reason, status }))
}

export async function deleteMedication(id: number): Promise<void> {
  return api<void>(`/medications/${id}`, { method: 'DELETE' })
}

// ── v0.3.0 健康记录（HealthRecord）：一次生病 / 一次常规体检 ──
export interface HealthRecord {
  id: number
  member_id: number
  kind: 'sick' | 'checkup' | string
  title: string
  symptoms: string
  hospital: string
  start_date: string | null
  end_date: string | null
  end_status: string
  is_hospitalized: boolean
  /** 住院开始日期（勾选住院后必填） */
  hospital_start_date?: string | null
  /** 住院结束日期（为空=仍在住院） */
  hospital_end_date?: string | null
  hospital_status?: 'ongoing' | 'ended' | null
  timeline_node_id: number | null
  report_count: number
  medication_count: number
  procedure_count: number
}

export interface HealthRecordDetail extends HealthRecord {
  reports: { id: number; report_type: string; original_name: string; report_date: string | null; hospital: string; parse_status: string }[]
  /** DB-06/07 体检测量：同成员 + 同日期（=记录日期）的手动测量 */
  measurements?: { id: number; item_code: string; item_name: string; value_raw: string; value_num: number | null; unit: string; flag: string; measured_at: string | null }[]
  medications: { id: number; name: string; spec: string; dose: string; freq: string; days: number | null; start_date: string | null; end_date?: string | null; status: string; source: string; photo_hash?: string }[]
  procedures: { id: number; name: string; procedure_date: string | null; hospital: string; approach: string; doctor: string; note: string }[]
}

export interface Procedure {
  id: number
  member_id: number
  record_id: number
  name: string
  procedure_date: string | null
  hospital: string
  approach: string
  doctor: string
  note: string
  timeline_node_id?: number | null
}

export async function listHealthRecords(params: { member_id?: number; kind?: string; q?: string } = {}): Promise<HealthRecord[]> {
  const qs = new URLSearchParams()
  for (const [k, v] of Object.entries(params)) {
    if (v !== undefined && v !== '') qs.set(k, String(v))
  }
  return api<HealthRecord[]>(`/health-records${qs.toString() ? `?${qs.toString()}` : ''}`)
}

/** 健康记录表格行（/health-records/page 返回）：后端补成员名与子记录计数，前端不计数、不排序 */
export interface HealthRecordListRow extends HealthRecord {
  member_name: string
}

export interface HealthRecordPage {
  items: HealthRecordListRow[]
  total: number
  page: number
  page_size: number
  pages: number
  focus_found?: boolean
}

/** 健康记录列表（后端分页 + 搜索 + 成员/类型筛选；排序 start_date DESC, id DESC；focus_id 定位到所在页） */
export async function listHealthRecordsPage(params: { member_id?: number; kind?: string; q?: string; page?: number; page_size?: number; focus_id?: number } = {}): Promise<HealthRecordPage> {
  const qs = new URLSearchParams()
  for (const [k, v] of Object.entries(params)) {
    if (v !== undefined && v !== '' && v !== 0) qs.set(k, String(v))
  }
  qs.set('page', String(params.page ?? 1))
  qs.set('page_size', String(params.page_size ?? 8))
  return api<HealthRecordPage>(`/health-records/page?${qs.toString()}`)
}

export async function createHealthRecord(body: {
  member_id: number
  kind: 'sick' | 'checkup' | 'chronic'
  title?: string
  symptoms?: string
  hospital?: string
  start_date?: string | null
  end_date?: string | null
  end_status?: string | null
  is_hospitalized?: boolean
  hospital_start_date?: string | null
  hospital_end_date?: string | null
}): Promise<HealthRecord> {
  return api<HealthRecord>('/health-records', jsonInit('POST', body))
}

export async function getHealthRecord(id: number): Promise<HealthRecordDetail> {
  return api<HealthRecordDetail>(`/health-records/${id}`)
}

export async function updateHealthRecord(id: number, body: Partial<HealthRecord>): Promise<HealthRecord> {
  return api<HealthRecord>(`/health-records/${id}`, jsonInit('PATCH', body))
}



export async function deleteHealthRecord(id: number): Promise<void> {
  return api<void>(`/health-records/${id}`, { method: 'DELETE' })
}

export async function attachReportToRecord(recordId: number, reportId: number): Promise<HealthRecordDetail> {
  return api<HealthRecordDetail>(`/health-records/${recordId}/reports`, jsonInit('POST', { report_id: reportId }))
}

// ---- DB-06/07 体检测量（手动测量：project 固定下拉，单位随项目带出；同一次测量共用一个日期）----
/** 体检测量可选项目（与后端 _MEAS_CODE / _MEAS_UNIT 一致） */
export const MEASURE_ITEMS: { code: string; name: string; unit: string }[] = [
  { code: 'HEIGHT', name: '身高', unit: 'cm' },
  { code: 'WEIGHT', name: '体重', unit: 'kg' },
  { code: 'HEAD_CIRC', name: '头围', unit: 'cm' },
  { code: 'GLU', name: '空腹血糖', unit: 'mmol/L' },
  { code: 'BP_SYS', name: '收缩压', unit: 'mmHg' },
  { code: 'BP_DIA', name: '舒张压', unit: 'mmHg' },
  { code: 'PULSE', name: '脉搏', unit: '次/分' },
  { code: 'SPO2', name: '血氧', unit: '%' },
]
export function measureItemByCode(code: string) {
  return MEASURE_ITEMS.find((it) => it.code === code)
}

/** 一次「体检测量」：同一天的一组测量项（提交时逐项 POST /observations，同一天 = 同一组） */
export async function saveMeasurements(body: {
  member_id: number
  /** 归属健康记录（手动测量时传；不传 = 没有记录归属） */
  record_id?: number | null
  measured_at: string
  items: { item_code: string; value: string; unit: string }[]
}): Promise<Observation[]> {
  const created: Observation[] = []
  for (const it of body.items) {
    const meta = measureItemByCode(it.item_code)
    const obs = await api<Observation>('/observations', jsonInit('POST', {
      member_id: body.member_id,
      report_id: null,
      record_id: body.record_id ?? null,
      item_code: it.item_code,
      item_name: meta?.name ?? it.item_code,
      category: '',
      value_raw: it.value.trim(),
      unit: it.unit || meta?.unit || '',
      ref_source: 'reference_table',
      flag: 'unknown',
      measured_at: body.measured_at,
    }))
    created.push(obs)
  }
  return created
}

export async function updateMeasurement(id: number, value: string, unit?: string): Promise<Observation> {
  return api<Observation>(`/observations/${id}`, jsonInit('PATCH', { value_raw: value.trim(), ...(unit ? { unit } : {}) }))
}

export async function deleteMeasurement(id: number): Promise<void> {
  await api<void>(`/observations/${id}`, { method: 'DELETE' })
}

export async function createProcedure(recordId: number, body: {
  name: string
  procedure_date?: string | null
  hospital?: string
  approach?: string
  doctor?: string
  note?: string
}): Promise<Procedure> {
  return api<Procedure>(`/health-records/${recordId}/procedures`, jsonInit('POST', body))
}

export async function updateProcedure(recordId: number, procId: number, body: Partial<{
  name: string
  procedure_date: string | null
  hospital: string
  approach: string
  doctor: string
  note: string
}>): Promise<Procedure> {
  return api<Procedure>(`/health-records/${recordId}/procedures/${procId}`, jsonInit('PATCH', body))
}

/** 把某份报告从这条健康记录移出（解绑）；报告仍保留在「报告与校对」 */
export async function detachReportFromRecord(recordId: number, reportId: number): Promise<HealthRecordDetail> {
  return api<HealthRecordDetail>(`/health-records/${recordId}/reports/${reportId}`, { method: 'DELETE' })
}

export async function deleteProcedure(recordId: number, procId: number): Promise<void> {
  return api<void>(`/health-records/${recordId}/procedures/${procId}`, { method: 'DELETE' })
}

// ── v0.3.0「＋ 常规体检」快车道：上传体检报告 → 自动解析 → 自动确认入库（跳过校对）──
export interface CheckupUploadResult {
  report: Report
  record: HealthRecord | null
  inserted: number
  abnormal: number
  measured_at: string | null
  warnings: string[]
}

// ── 数据备份 / 恢复（zip） ──
export interface BackupImportResult {
  restored: Record<string, number>
  uploaded_files: number
  manifest?: { exported_at?: string; tables?: Record<string, number> }
}

export async function importBackup(file: File): Promise<BackupImportResult> {
  const fd = new FormData()
  fd.append('file', file)
  return api<BackupImportResult>('/data/import', { method: 'POST', body: fd })
}

export interface ReportPreview {
  /** 已入库的报告 id（确认上传时解析并入库；保存时只做关联，不再重复解析） */
  report_id: number | null
  parse_status: string
  report_type: string
  report_date: string | null
  hospital: string
  page_count: number
  fields: { item_name: string; value_raw: string; unit: string; ref_text: string; flag: string; needs_confirm: boolean; descriptive: boolean }[]
  summary: string[]
  warnings: string[]
  looks_like_sick: boolean
}

/** v0.3.0：「确认上传」：解析并入库（不建健康记录），返回识别内容供填进表单；保存时只关联 */
/** 查询报告解析任务进度（真实阶段：extracting_text → extracting_fields → summarizing → confirming → awaiting_review） */
export async function getParseJob(reportId: number): Promise<ParseJob> {
  return api<ParseJob>(`/reports/${reportId}/job`)
}



/** 确认上传（异步版）：立即返回 report_id，解析在后台跑；前端轮询 /reports/{id}/job 看真实阶段 */
export async function previewReportAsync(memberId: number, file: File): Promise<{ report_id: number; job_stage: string }> {
  const fd = new FormData()
  fd.append('member_id', String(memberId))
  fd.append('file', file)
  return api<{ report_id: number; job_stage: string }>('/reports/preview-async', { method: 'POST', body: fd })
}

/** 异步确认上传完成后，取识别内容（填表单） */
export async function getPreviewResult(reportId: number): Promise<ReportPreview> {
  return api<ReportPreview>(`/reports/preview/${reportId}`)
}

export async function uploadCheckupReport(memberId: number, file: File): Promise<CheckupUploadResult> {
  const fd = new FormData()
  fd.append('member_id', String(memberId))
  fd.append('file', file)
  return api<CheckupUploadResult>('/reports/checkup', { method: 'POST', body: fd })
}

/** 「＋ 常规体检」异步快车道：立即返回 report_id，解析在后台跑（前端轮询 /reports/{id}/job 看真实阶段） */
export async function uploadCheckupAsync(memberId: number, file: File): Promise<{ report_id: number; record: HealthRecord | null; job_stage: string }> {
  const fd = new FormData()
  fd.append('member_id', String(memberId))
  fd.append('file', file)
  return api<{ report_id: number; record: HealthRecord | null; job_stage: string }>('/reports/checkup-async', { method: 'POST', body: fd })
}

/** 异步快车道完成后，读取最终的体检上传结果（解析状态 / 入库指标） */
export async function fetchCheckupResult(reportId: number, record: HealthRecord | null): Promise<CheckupUploadResult> {
  const report = await api<Report>(`/reports/${reportId}`)
  let inserted = 0
  let abnormal = 0
  try {
    const fields = await api<{ confirmed: boolean; flag: string | null }[]>(`/reports/${reportId}/fields`)
    inserted = fields.filter((f) => f.confirmed).length
    abnormal = fields.filter((f) => f.confirmed && (f.flag === 'high' || f.flag === 'low')).length
  } catch { /* 字段接口失败不影响结果展示 */ }
  return { report, record, inserted, abnormal, measured_at: report.report_date || null, warnings: [] }
}

export interface ReferenceRange {
  id: number
  item_code: string
  category: string
  age_min_month: number
  age_max_month: number
  gender: string
  low: number | null
  high: number | null
  text: string
  source: string
}

// ── v4.2 健康画像（人体器官分布）───────────────────────────────
export interface OrganIssue {
  title: string
  detail: string
  severity: string
  kind: string
  date: string
  report_id: number
  source_page: number | null
  report_name: string
}

export interface OrganGroup {
  organ: string
  system?: string
  item_codes?: string[]
  issues: OrganIssue[]
  count: number
}

export interface FindingItem {
  title: string
  detail: string
  value: string
  severity: string
  organ: string
  report_id: number
  source_page: number | null
  report_date: string
}

export interface FindingGroup {
  kind: string
  label: string
  items: FindingItem[]
}

export interface NumericChange {
  item_code: string
  item_name: string
  unit: string
  first_date: string
  first: number
  last_date: string
  last: number
  delta: number
  direction: string
}

export interface HealthProfile {
  member_id: number
  member_name: string
  relation: string
  birth_date: string | null
  gender: string
  age_text: string
  report_count: number
  report_dates: string[]
  report_file_count?: number
  manual_dates?: string[]
  organs: OrganGroup[]
  findings: FindingGroup[]
  diff: {
    new: { title: string; organ: string; severity: string; date: string; report_id: number; source_page: number | null }[]
    persisted: { title: string; organ: string; severity: string; date: string; report_id: number; source_page: number | null }[]
    resolved: { title: string; organ: string; date: string }[]
  }
  numeric_changes: NumericChange[]
  key_metrics?: KeyMetrics
}

// ── v4.3 关键指标综合对比表 ─────────────────────────────────
export interface KeyCell {
  date: string
  value: number | null
  unit: string
  flag: string
  multiple: boolean
  raw?: string
  extra?: number
  raw_flag?: string
}

export interface KeyRow {
  code: string
  label: string
  item_name: string
  dim: string
  category: string
  unit: string
  cells: KeyCell[]
  direction: string
  delta: number | null
  abnormal: boolean
  kind: string
  reason: string
  reference: string
  ref_low?: number | null
  ref_high?: number | null
}

export interface KeyMetrics {
  dates: string[]
  rows: KeyRow[]
  abnormal_rows?: KeyRow[]
  grouped: { dim: string; items: KeyRow[] }[]
  summary: { total: number; attention: number; changed: number; comparable: number; incomparable: number }
}

// v0.3.6 版本更新检查（只提示 + 下载，不自动安装）
export interface UpdateStatus {
  current: string
  latest: string
  has_update: boolean
  html_url: string
  zip_url: string
  zip_name: string
  zip_size: number
  published_at: string
  notes: string[]
  checked_at: string
  error?: string
}

export function checkUpdate(refresh = false): Promise<UpdateStatus> {
  return api<UpdateStatus>(`/update/status${refresh ? '?refresh=1' : ''}`)
}
