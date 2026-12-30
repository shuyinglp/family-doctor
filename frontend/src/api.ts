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
  measured_at: string
  items: { item_code: string; value: string; unit: string }[]
}): Promise<Observation[]> {
  const created: Observation[] = []
  for (const it of body.items) {
    const meta = measureItemByCode(it.item_code)
    const obs = await api<Observation>('/observations', jsonInit('POST', {
      member_id: body.member_id,
      report_id: null,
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
