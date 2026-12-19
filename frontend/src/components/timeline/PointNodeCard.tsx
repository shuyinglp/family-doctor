import { formatDate } from '../../utils/date'
import { EVENT_TYPE } from './types'
import type { TimelineNode } from './types'

interface Props {
  node: TimelineNode
  embedded?: boolean
  onOpenReport: (reportId: number, page?: number | null) => void
  onEdit?: (node: TimelineNode) => void
  onDelete?: (node: TimelineNode) => void
}

/** 时间点卡片：体检/门诊/检验等单点事件，可展开指标摘要，带原件入口与归属徽标。 */
export default function PointNodeCard({ node, embedded, onOpenReport, onEdit, onDelete }: Props) {
  const typeLabel = node.event_type ? EVENT_TYPE[node.event_type] ?? node.event_type : '事件'
  const isReport = node.report_id != null && node.report != null
  return <div className={`tl-point ${embedded ? 'embedded' : ''}`}>
    <div className="tl-dot" />
    <div className="tl-point-body">
      <div className="tl-point-head">
        <span className="tag">{typeLabel}</span>
        <span className="num tl-date">{formatDate(node.event_date, node.date_precision)}</span>
        {node.date_uncertain && <span className="tag warn" title="报告缺少检查日期，系统取导入日期">日期待确认</span>}
        {node.parent_episode_id != null && <span className="tag accent" title="该报告归属于一个时间段">住院/病程期间</span>}
        {node.source === 'manual' && <span className="tag">手动</span>}
        <span className="spacer" />
        {isReport && <button className="btn sm" onClick={() => onOpenReport(node.report_id as number)}>查看原件</button>}
        {node.source === 'manual' && onEdit && <button className="btn sm" onClick={() => onEdit(node)}>编辑</button>}
        {node.source === 'manual' && onDelete && <button className="btn sm danger" onClick={() => onDelete(node)}>删除</button>}
      </div>
      <div className="tl-title">{node.title}</div>
      <div className="muted" style={{ fontSize: 12 }}>
        {node.summary}
        {isReport && <> · {node.report?.hospital || '医院未填'}</>}
        {!isReport && node.location ? <> · {node.location}</> : null}
        {node.abnormal_count > 0 && <> · <span className="negative">{node.abnormal_count} 项异常</span></>}
      </div>
    </div>
  </div>
}
