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
  hospital: string
  report_date: string | null
  original_name: string
  parse_status: string
  created_at: string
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
}

export interface ParseJob {
  id: number
  report_id: number
  stage: string
  status: string
  error: string | null
  retry_count: number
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
