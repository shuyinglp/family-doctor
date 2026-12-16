import { useCallback, useEffect, useMemo, useState } from 'react'
import { createNode, deleteNode, listTimeline, updateNode } from '../../api'
import type { Member } from '../../api'
import { monthKey, sortKey } from '../../utils/date'
import FilterBar from './FilterBar'
import type { TimelineFilters } from './FilterBar'
import EpisodeCard from './EpisodeCard'
import PointNodeCard from './PointNodeCard'
import NodeCreateDialog from './NodeCreateDialog'
import ReportPreviewDrawer from './ReportPreviewDrawer'
import { NODE_KIND } from './types'
import type { NodeKind, NodePayload, ReportBrief, TimelineNode, ViewMode } from './types'

interface Props {
  members: Member[]
  memberId?: number      // 成员页传入：默认只筛该成员
  compact?: boolean      // 最近动态：紧凑模式，隐藏筛选栏
  limit?: number
  onError?: (msg: string) => void
  onNotice?: (msg: string) => void
  onImport?: () => void
}

const DEFAULT_FILTERS: TimelineFilters = {
  member_id: '', event_type: '', episode_type: '', node_kind: '', date_from: '', date_to: '',
}

/** 时间线容器：一份数据、前端展示层切换聚合/平铺，不重复计数。 */
export default function TimelineBoard({ members, memberId, compact, limit, onError, onNotice, onImport }: Props) {
  const [nodes, setNodes] = useState<TimelineNode[]>([])
  const [loading, setLoading] = useState(false)
  const [filters, setFilters] = useState<TimelineFilters>({ ...DEFAULT_FILTERS, member_id: memberId ?? '' })
  const [view, setView] = useState<ViewMode>(() => (localStorage.getItem('fd_timeline_view') as ViewMode) || 'grouped')
  const [preview, setPreview] = useState<{ report: ReportBrief; page?: number | null } | null>(null)
  const [dialog, setDialog] = useState<{ kind: NodeKind; editing: TimelineNode | null } | null>(null)

  useEffect(() => {
    if (memberId !== undefined) setFilters((f) => ({ ...f, member_id: memberId }))
  }, [memberId])

  const reload = useCallback(async () => {
    setLoading(true)
    try {
      const params = {
        member_id: filters.member_id !== '' ? Number(filters.member_id) : undefined,
        event_type: filters.event_type || undefined,
        episode_type: filters.episode_type || undefined,
        node_kind: filters.node_kind || undefined,
        date_from: filters.date_from || undefined,
        date_to: filters.date_to || undefined,
        view,
        limit: limit ?? 200,
      }
      const res = await listTimeline(params)
      setNodes(res.nodes)
    } catch (e) {
      onError?.((e as Error).message)
    } finally {
      setLoading(false)
    }
  }, [filters, view, limit, onError])

  useEffect(() => { void reload() }, [reload])

  function changeView(v: ViewMode) {
    setView(v)
    localStorage.setItem('fd_timeline_view', v) // 视图记忆
    // 不重新请求：聚合/平铺纯展示差异
  }

  const openReport = (reportId: number, page?: number | null) => {
    const report =
      nodes.find((n) => n.report_id === reportId)?.report ??
      nodes.flatMap((n) => n.reports ?? []).find((r) => r.id === reportId) ??
      null
    if (report) setPreview({ report, page })
    else onError?.('原始文件信息不可用')
  }

  async function submitNode(kind: NodeKind, body: NodePayload) {
    if (dialog?.editing) await updateNode(dialog.editing.id, body)
    else await createNode(body)
    setDialog(null)
    onNotice?.(dialog?.editing ? '节点已更新' : '节点已创建')
    await reload()
  }

  async function removeNode(node: TimelineNode) {
    if (!window.confirm(`确认删除「${node.title}」？`)) return
    try {
      await deleteNode(node.id)
      onNotice?.('节点已删除，段内报告已回到零散区')
      await reload()
    } catch (e) { onError?.((e as Error).message) }
  }

  // 平铺视图：归段的报告节点也在主轴显示（带归属徽标）；聚合视图：归段的只在段卡片内出现
  const mainPoints = useMemo(
    () => nodes.filter((n) => n.node_kind === NODE_KIND.POINT &&
      (view === 'flat' || n.parent_episode_id == null)),
    [nodes, view],
  )
  const episodes = useMemo(() => nodes.filter((n) => n.node_kind === NODE_KIND.EPISODE), [nodes])

  // 年月分组：时间点按 event_date，时间段按 start_date 归入起始月
  const groups = useMemo(() => {
    const map = new Map<string, TimelineNode[]>()
    for (const n of [...mainPoints, ...episodes]) {
      const key = monthKey(sortKey(n))
      const arr = map.get(key) ?? []
      arr.push(n)
      map.set(key, arr)
    }
    for (const arr of map.values()) {
      arr.sort((a, b) => {
        const ka = sortKey(a), kb = sortKey(b)
        if (ka !== kb) return ka > kb ? -1 : 1
        return b.id - a.id
      })
    }
    return Array.from(map.entries())
  }, [mainPoints, episodes])

  return <div className={`timeline-board ${compact ? 'compact' : ''}`}>
    {!compact && <FilterBar
      members={members}
      filters={filters}
      onChange={setFilters}
      view={view}
      onViewChange={changeView}
      onAddPoint={() => setDialog({ kind: NODE_KIND.POINT, editing: null })}
      onAddEpisode={() => setDialog({ kind: NODE_KIND.EPISODE, editing: null })}
      onImport={() => onImport?.()}
    />}

    {loading && <p className="muted">加载时间线…</p>}
    {!loading && nodes.length === 0 && <div className="tl-empty card">
      暂无时间线事件。导入报告后会自动生成时间点，也可以手动新建体检或住院记录。
    </div>}

    {groups.map(([month, items]) => <div key={month} className="tl-group">
      <div className="tl-month">{month}</div>
      {items.map((node) => node.node_kind === NODE_KIND.EPISODE
        ? <EpisodeCard key={node.id} node={node} onOpenReport={openReport}
            onEdit={(n) => setDialog({ kind: NODE_KIND.EPISODE, editing: n })}
            onDelete={removeNode} />
        : <PointNodeCard key={node.id} node={node}
            onOpenReport={openReport}
            onEdit={(n) => setDialog({ kind: NODE_KIND.POINT, editing: n })}
            onDelete={removeNode} />)}
    </div>)}

    <div className="disclaimer" style={{ marginTop: 16 }}>
      健康时间线仅供家庭健康管理参考，不构成医疗诊断。所有原始报告保存在本机，可一键回溯。
    </div>

    <ReportPreviewDrawer report={preview?.report ?? null} page={preview?.page} onClose={() => setPreview(null)} />
    {dialog && <NodeCreateDialog
      members={members}
      initialKind={dialog.kind}
      editing={dialog.editing}
      defaultMemberId={filters.member_id}
      onCancel={() => setDialog(null)}
      onSubmit={submitNode}
    />}
  </div>
}
