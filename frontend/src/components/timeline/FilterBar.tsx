import type { Member } from '../../api'
import { EVENT_TYPE, EPISODE_TYPE } from './types'
import type { ViewMode } from './types'

export interface TimelineFilters {
  member_id: number | ''
  event_type: string
  episode_type: string
  node_kind: string
  date_from: string
  date_to: string
}

interface Props {
  members: Member[]
  filters: TimelineFilters
  onChange: (f: TimelineFilters) => void
  view: ViewMode
  onViewChange: (v: ViewMode) => void
  onAddPoint: () => void
  onAddEpisode: () => void
  onImport: () => void
}

/** 筛选栏：成员/类型/日期范围/节点类型/视图，加三个新建入口。 */
export default function FilterBar({
  members, filters, onChange, view, onViewChange, onAddPoint, onAddEpisode, onImport,
}: Props) {
  const set = (patch: Partial<TimelineFilters>) => onChange({ ...filters, ...patch })
  return <div className="tl-filter card">
    <div className="form-row">
      <label>成员<select value={filters.member_id} onChange={(e) => set({ member_id: e.target.value ? Number(e.target.value) : '' })}>
        <option value="">全部成员</option>
        {members.map((m) => <option key={m.id} value={m.id}>{m.name}</option>)}
      </select></label>
      <label>事件类型<select value={filters.event_type} onChange={(e) => set({ event_type: e.target.value })}>
        <option value="">全部</option>
        {Object.entries(EVENT_TYPE).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
      </select></label>
      <label>时间段类型<select value={filters.episode_type} onChange={(e) => set({ episode_type: e.target.value })}>
        <option value="">全部</option>
        {Object.entries(EPISODE_TYPE).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
      </select></label>
      <label>节点<select value={filters.node_kind} onChange={(e) => set({ node_kind: e.target.value })}>
        <option value="">全部</option>
        <option value="point">仅时间点</option>
        <option value="episode">仅时间段</option>
      </select></label>
      <label>起<input type="date" value={filters.date_from} onChange={(e) => set({ date_from: e.target.value })} /></label>
      <label>止<input type="date" value={filters.date_to} onChange={(e) => set({ date_to: e.target.value })} /></label>
      <label>展示<select value={view} onChange={(e) => onViewChange(e.target.value as ViewMode)}>
        <option value="grouped">聚合</option>
        <option value="flat">平铺</option>
      </select></label>
    </div>
    <div className="tl-filter-actions">
      <button className="btn sm" onClick={onAddPoint}>＋ 时间点事件</button>
      <button className="btn sm" onClick={onAddEpisode}>＋ 时间段事件</button>
      <button className="btn sm" onClick={onImport}>导入报告</button>
    </div>
  </div>
}
