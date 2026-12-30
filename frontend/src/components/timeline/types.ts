// 健康时间线前端枚举与类型（与后端 services/timeline.py 常量、design-v2.md §7.1 保持一致）

export const NODE_KIND = { POINT: 'point', EPISODE: 'episode' } as const
export type NodeKind = (typeof NODE_KIND)[keyof typeof NODE_KIND]

export const EVENT_TYPE = {
  checkup: '体检',
  visit: '门诊',
  lab: '检验',
  imaging: '影像',
  medication: '用药',
  vaccine: '疫苗',
  surgery: '手术',
} as const
export type EventType = keyof typeof EVENT_TYPE

export const EPISODE_TYPE = {
  hospitalization: '住院',
  illness: '病程',
  rehab: '康复',
  other: '自定义',
} as const
export type EpisodeType = keyof typeof EPISODE_TYPE

export const END_STATUS = {
  ongoing: '进行中',
  ended_unknown: '结束未知',
  ended_dated: '已结束',
} as const
export type EndStatus = keyof typeof END_STATUS

export const PRECISION = { day: '日', month: '月', year: '年' } as const
export type Precision = keyof typeof PRECISION

export type ViewMode = 'grouped' | 'flat'

// 与后端 ReportBriefOut 一一对应
export interface ReportBrief {
  id: number
  report_type: string
  original_name: string
  report_date: string | null
  hospital: string
  page_count: number
  node_id: number
  abnormal_count: number
  observation_count: number
  file_url: string
  /** 用户体验5：该报告的指标名清单（时间线关键字搜索用） */
  item_names?: string[]
  /** v0.3.3 时间线异常胶囊：高/低异常指标清单（最多 6 条） */
  abnormal_items?: { name: string; value: string; unit: string; flag: string }[]
  summaries: {
    id: number
    summary_type: 'overall' | 'abnormal' | 'followup'
    text: string
    source_page: number | null
    source_quote: string
    model: string
    source: string
    confidence: number
    edited: boolean
  }[]
  node_event_date: string | null
  node_date_precision: Precision | null
}

// 与后端 TimelineNodeOut 一一对应
export interface TimelineNode {
  id: number
  node_kind: NodeKind
  member_id: number
  title: string
  summary: string
  /** v5.18：体检机构/地点（手动录入的测量节点用） */
  location?: string
  source: 'auto' | 'manual'
  created_at: string
  // point 专有
  event_date: string | null
  date_precision: Precision | null
  event_type: EventType | null
  report_id: number | null
  parent_episode_id: number | null
  report: ReportBrief | null
  observation_count: number
  abnormal_count: number
  // episode 专有
  start_date: string | null
  end_date: string | null
  start_precision: Precision | null
  end_precision: Precision | null
  end_status: EndStatus | null
  episode_type: EpisodeType | null
  span_days: number | null
  report_count: number
  reports: ReportBrief[]
  // U3 日期待确认
  date_uncertain: boolean
  /** v0.3.0：用药节点明细（用药不单独存在，挂在生病段/长期名下） */
  medications?: MedicationSummary[]
  med_names?: string[]
  /** v0.3.0：健康记录（一次生病/一次体检） */
  record_id?: number | null
  /** 统一记录类型：sick=日常生病 / checkup=常规体检 / chronic=长期性疾病 */
  record_kind?: 'sick' | 'checkup' | 'chronic' | null
  /** 子类标签：hospitalized / medication / procedure / report */
  tags?: string[]
  is_hospitalized?: boolean
  /** v0.3.1：住院起止日期（住院名称=标题，医院=hospital；结束为空=仍在住院） */
  hospital?: string
  hospital_start_date?: string | null
  hospital_end_date?: string | null
  procedures?: ProcedureSummary[]
  /** DB-06/07：体检测量（手动测量：checkup=同日期，sick=start_date~end_date 区间） */
  measurements?: MeasurementSummary[]
}

export interface MeasurementSummary {
  id: number
  item_code: string
  item_name: string
  value_raw: string
  value_num: number | null
  unit: string
  flag: string
  measured_at: string | null
}

export interface ProcedureSummary {
  id: number
  name: string
  procedure_date: string | null
  hospital: string
  approach: string
}

export interface MedicationSummary {
  id: number
  name: string
  spec: string
  form: string
  dose: string
  freq: string
  days: number | null
  start_date: string | null
  end_date: string | null
  status: string
  source: string
  record_id: number | null
}

export interface TimelineList {
  total: number
  nodes: TimelineNode[]
}

export interface TimelineQuery {
  member_id?: number
  /** 统一记录类型筛选：sick / checkup（不传=全部健康记录） */
  record_kind?: string
  /** 子类标签筛选：hospitalized / medication / procedure / report（逗号分隔） */
  tags?: string
  event_type?: string
  episode_type?: string
  node_kind?: string
  date_from?: string
  date_to?: string
  view?: ViewMode
  limit?: number
}

export interface EpisodeCandidate {
  id: number
  title: string
  episode_type: EpisodeType | null
  start_date: string | null
  end_date: string | null
  end_status: EndStatus | null
}

// 创建/编辑节点请求体（与后端 TimelineNodeCreate/Update 对齐）
export interface NodePayload {
  member_id?: number
  node_kind: NodeKind
  title?: string
  summary?: string
  event_date?: string | null
  date_precision?: Precision
  event_type?: EventType | null
  parent_episode_id?: number | null
  start_date?: string | null
  end_date?: string | null
  start_precision?: Precision
  end_precision?: Precision
  end_status?: EndStatus | null
  episode_type?: EpisodeType | null
}
