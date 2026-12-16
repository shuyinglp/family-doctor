// 三级精度日期格式化：后端只返回原值 + 精度，文案全在这里生成，杜绝虚假"1日"。
import type { Precision } from '../components/timeline/types'

/** 按精度格式化单个日期。day→2026-10-02 / month→2026年10月 / year→2026年 */
export function formatDate(value: string | null | undefined, precision: Precision | null | undefined): string {
  if (!value) return '日期未知'
  const [y, m, d] = value.split('-')
  const p = precision || 'day'
  if (p === 'year') return `${y}年`
  if (p === 'month') return `${y}年${Number(m)}月`
  return value // day：原样 YYYY-MM-DD
}

/** 格式化时间段：区分 end_status 三态，起止可用不同精度。 */
export function formatSpan(
  start: string | null | undefined,
  end: string | null | undefined,
  startPrecision: Precision | null | undefined,
  endPrecision: Precision | null | undefined,
  status: string | null | undefined,
): string {
  const left = start ? formatDate(start, startPrecision) : '起始未知'
  if (status === 'ongoing') return `${left} ～ 至今`
  if (status === 'ended_unknown') return `${left} ～ 结束未知`
  if (status === 'ended_dated' && end) return `${left} ～ ${formatDate(end, endPrecision)}`
  return left
}

/** 年月分组键；时间点用 event_date，时间段用 start_date（由调用方传 sortKey 结果）。 */
export function monthKey(value: string | null | undefined): string {
  if (!value) return '日期未知'
  const parts = value.split('-')
  return `${parts[0]}年${Number(parts[1] ?? 1)}月`
}

/** 排序键：event_date(point) / start_date(episode)。 */
export function sortKey(node: { event_date: string | null; start_date: string | null }): string {
  return node.event_date || node.start_date || ''
}
