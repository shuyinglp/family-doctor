import { useState } from 'react'
import { formatDate, formatSpan } from '../../utils/date'
import { EPISODE_TYPE, END_STATUS } from './types'
import type { TimelineNode } from './types'
import PointNodeCard from './PointNodeCard'

interface Props {
  node: TimelineNode
  onOpenReport: (reportId: number, page?: number | null) => void
  onEdit?: (node: TimelineNode) => void
  onDelete?: (node: TimelineNode) => void
}

/** 时间段卡片：跨度带 + end_status 三态文案 + 段内报告清单/段时间轴 + 空状态。 */
export default function EpisodeCard({ node, onOpenReport, onEdit, onDelete }: Props) {
  const [expanded, setExpanded] = useState(false)
  const typeLabel = node.episode_type ? EPISODE_TYPE[node.episode_type] ?? node.episode_type : '时间段'
  const statusLabel = node.end_status ? END_STATUS[node.end_status] ?? node.end_status : ''
  const isOngoing = node.end_status === 'ongoing'
  const span = formatSpan(node.start_date, node.end_date, node.start_precision, node.end_precision, node.end_status)

  return <div className={`tl-episode ${isOngoing ? 'ongoing' : ''}`}>
    <div className="tl-episode-band" />
    <div className="tl-episode-body">
      <div className="tl-episode-head">
        <span className="tag accent">{typeLabel}</span>
        <span className="num tl-span">{span}</span>
        {node.span_days !== null && <span className="muted" style={{ fontSize: 12 }}>{node.span_days} 天</span>}
        {isOngoing && <span className="tag warn">进行中</span>}
        <span className="spacer" />
        <button className="btn sm" onClick={() => setExpanded((v) => !v)}>{expanded ? '收起' : '展开'}</button>
        {node.source === 'manual' && onEdit && <button className="btn sm" onClick={() => onEdit(node)}>编辑</button>}
        {node.source === 'manual' && onDelete && <button className="btn sm danger" onClick={() => onDelete(node)}>删除</button>}
      </div>
      <div className="tl-title">{node.title}</div>
      <div className="muted" style={{ fontSize: 12 }}>
        {statusLabel} · {node.report_count} 份报告
        {node.abnormal_count > 0 && <> · <span className="negative">{node.abnormal_count} 项异常</span></>}
      </div>

      {expanded && <div className="tl-episode-detail">
        {node.reports.length === 0 ? (
          <div className="tl-empty">该时间段暂无报告。可在下方导入报告并关联到本段。</div>
        ) : <>
          <div className="tl-subhead">段内时间轴</div>
          {(node.medications || []).map((m) => <div key={`med-${m.id}`} className="tl-inline-report">
            <span className="num muted">{(m.start_date || '').slice(5)}</span>
            <span>用药 · {m.name}{m.spec ? ` ${m.spec}` : ''}</span>
            <span className="muted">{m.dose || '—'} · {m.freq || '—'}{m.days ? ` · ${m.days} 天` : ''}</span>
            <span className="spacer" />
            <span className="tag">{m.status === 'ongoing' ? '在吃' : m.status === 'finished' ? '已用完' : '已停用'}</span>
          </div>)}
          {node.reports.map((r) => <div key={r.node_id} className="tl-inline-report">
            <span className="num muted">{formatDate(r.node_event_date, r.node_date_precision)}</span>
            <span>{r.report_type} · {r.original_name}</span>
            {r.abnormal_count > 0 && <span className="negative">{r.abnormal_count} 项异常</span>}
            <span className="spacer" />
            <button
              className="btn sm"
              onClick={() => onOpenReport(r.id, r.page_count ? 1 : null)}
            >查看原件</button>
          </div>)}
        </>}
      </div>}
    </div>
  </div>
}
