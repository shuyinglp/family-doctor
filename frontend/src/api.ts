export interface Member {
  id: number
  name: string
  relation: string
  gender: string
  birth_date: string | null
  blood_type: string | null
  allergies: string | null
  chronic_conditions: string | null
  past_surgeries: string | null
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
  page_count?: number | null
  created_at: string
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

export interface TimelineEvent {
  id: number
  member_id: number
  event_type: string
  event_date: string
  title: string
  summary: string
  report_id: number | null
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
  region: string | null
  confirmed: boolean
  needs_confirm: boolean
  descriptive: boolean
  confidence_label: string
  group: 'needs_confirm' | 'recognized' | 'descriptive'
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
export type { TimelineNode, TimelineList, TimelineQuery, EpisodeCandidate, NodePayload, ReportBrief } from './components/timeline/types'

export async function listTimeline(params: {
  member_id?: number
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

export async function createNode(body: import('./components/timeline/types').NodePayload): Promise<import('./components/timeline/types').TimelineNode> {
  return api<import('./components/timeline/types').TimelineNode>('/timeline/nodes', jsonInit('POST', body))
}

export async function updateNode(id: number, body: Partial<import('./components/timeline/types').NodePayload>): Promise<import('./components/timeline/types').TimelineNode> {
  return api<import('./components/timeline/types').TimelineNode>(`/timeline/nodes/${id}`, jsonInit('PATCH', body))
}

export async function deleteNode(id: number): Promise<void> {
  return api<void>(`/timeline/nodes/${id}`, { method: 'DELETE' })
}

export async function episodeCandidates(member_id: number, report_date: string): Promise<import('./components/timeline/types').EpisodeCandidate[]> {
  return api<import('./components/timeline/types').EpisodeCandidate[]>(
    `/timeline/episode-candidates?member_id=${member_id}&report_date=${report_date}`,
  )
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
