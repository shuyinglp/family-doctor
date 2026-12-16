import { useEffect, useState } from 'react'
import { episodeCandidates } from '../../api'
import type { Member } from '../../api'
import { EVENT_TYPE, EPISODE_TYPE, END_STATUS, PRECISION } from './types'
import type { EpisodeCandidate, EndStatus, EpisodeType, EventType, NodeKind, NodePayload, Precision, TimelineNode } from './types'

interface Props {
  members: Member[]
  initialKind: NodeKind
  editing: TimelineNode | null
  defaultMemberId: number | ''
  onCancel: () => void
  onSubmit: (kind: NodeKind, body: NodePayload) => Promise<void>
}

type Form = {
  member_id: number | ''
  title: string
  summary: string
  // point
  event_date: string
  date_precision: Precision
  event_type: EventType
  parent_episode_id: number | ''
  // episode
  start_date: string
  end_date: string
  start_precision: Precision
  end_precision: Precision
  end_status: EndStatus
  episode_type: EpisodeType
}

function initialForm(kind: NodeKind, memberId: number | '', node: TimelineNode | null): Form {
  return {
    member_id: node?.member_id ?? memberId,
    title: node?.title ?? '',
    summary: node?.summary ?? '',
    event_date: node?.event_date ?? '',
    date_precision: node?.date_precision ?? 'day',
    event_type: (node?.event_type as EventType) ?? 'checkup',
    parent_episode_id: node?.parent_episode_id ?? '',
    start_date: node?.start_date ?? '',
    end_date: node?.end_date ?? '',
    start_precision: node?.start_precision ?? 'day',
    end_precision: node?.end_precision ?? 'day',
    end_status: (node?.end_status as EndStatus) ?? 'ongoing',
    episode_type: (node?.episode_type as EpisodeType) ?? 'hospitalization',
  }
}

/** 时间点/时间段创建编辑表单。end_status 三态动态控制 end_date 是否必填。 */
export default function NodeCreateDialog({ members, initialKind, editing, defaultMemberId, onCancel, onSubmit }: Props) {
  const [kind, setKind] = useState<NodeKind>(editing?.node_kind ?? initialKind)
  const [form, setForm] = useState<Form>(() => initialForm(editing?.node_kind ?? initialKind, defaultMemberId, editing))
  const [candidates, setCandidates] = useState<EpisodeCandidate[]>([])
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const set = (patch: Partial<Form>) => setForm((f) => ({ ...f, ...patch }))

  // 归段推荐：按时间点日期查覆盖它的时间段（含 ongoing / ended_unknown）
  useEffect(() => {
    if (kind !== 'point' || !form.member_id || !form.event_date) { setCandidates([]); return }
    let cancelled = false
    episodeCandidates(Number(form.member_id), form.event_date)
      .then((list) => { if (!cancelled) setCandidates(list) })
      .catch(() => { if (!cancelled) setCandidates([]) })
    return () => { cancelled = true }
  }, [kind, form.member_id, form.event_date])

  async function submit() {
    setError('')
    if (!form.member_id) { setError('请选择成员'); return }
    if (!form.title.trim()) { setError('请填写标题'); return }
    const body: NodePayload = kind === 'point'
      ? {
          member_id: Number(form.member_id), node_kind: 'point', title: form.title, summary: form.summary,
          event_date: form.event_date || null, date_precision: form.date_precision, event_type: form.event_type,
          parent_episode_id: form.parent_episode_id ? Number(form.parent_episode_id) : null,
        }
      : {
          member_id: Number(form.member_id), node_kind: 'episode', title: form.title, summary: form.summary,
          start_date: form.start_date || null, end_date: form.end_date || null,
          start_precision: form.start_precision, end_precision: form.end_precision,
          end_status: form.end_status, episode_type: form.episode_type,
        }
    if (kind === 'point' && !form.event_date) { setError('请选择发生日期'); return }
    if (kind === 'episode' && form.end_status === 'ended_dated' && !form.end_date) {
      setError('end_status 为已结束时必须填写结束日期'); return
    }
    setBusy(true)
    try { await onSubmit(kind, body) }
    catch (e) { setError((e as Error).message) }
    finally { setBusy(false) }
  }

  return <div className="drawer-backdrop" onClick={onCancel}>
    <div className="dialog" onClick={(e) => e.stopPropagation()}>
      <div className="drawer-head">
        <strong>{editing ? '编辑节点' : kind === 'point' ? '新建时间点事件' : '新建时间段事件'}</strong>
        <button className="btn sm" onClick={onCancel}>关闭</button>
      </div>
      <div className="dialog-body">
        {!editing && <div className="form-row">
          <label>节点类型<select value={kind} onChange={(e) => setKind(e.target.value as NodeKind)}>
            <option value="point">时间点（体检/检验/单次就诊）</option>
            <option value="episode">时间段（住院/病程/康复）</option>
          </select></label>
          <label>成员<select value={form.member_id} onChange={(e) => set({ member_id: e.target.value ? Number(e.target.value) : '' })}>
            <option value="">请选择</option>
            {members.map((m) => <option key={m.id} value={m.id}>{m.name}</option>)}
          </select></label>
        </div>}
        <div className="form-row">
          <label>标题<input value={form.title} onChange={(e) => set({ title: e.target.value })} placeholder={kind === 'point' ? '如：年度体检' : '如：肺炎住院'} /></label>
          <label>备注<input value={form.summary} onChange={(e) => set({ summary: e.target.value })} /></label>
        </div>

        {kind === 'point' ? <div className="form-row">
          <label>发生日期<input type="date" value={form.event_date} onChange={(e) => set({ event_date: e.target.value })} /></label>
          <label>日期精度<select value={form.date_precision} onChange={(e) => set({ date_precision: e.target.value as Precision })}>
            {Object.entries(PRECISION).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </select></label>
          <label>事件类型<select value={form.event_type} onChange={(e) => set({ event_type: e.target.value as EventType })}>
            {Object.entries(EVENT_TYPE).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </select></label>
          <label>归入时间段<select value={form.parent_episode_id} onChange={(e) => set({ parent_episode_id: e.target.value ? Number(e.target.value) : '' })}>
            <option value="">不归入（零散）</option>
            {candidates.map((c) => <option key={c.id} value={c.id}>{c.title} · {c.start_date || '起始未知'}</option>)}
          </select></label>
          {candidates.length > 0 && <p className="muted" style={{ fontSize: 12 }}>已按日期推荐覆盖该时间点的时间段，可改用或选"不归入"。</p>}
        </div> : <div className="form-row">
          <label>开始日期<input type="date" value={form.start_date} onChange={(e) => set({ start_date: e.target.value })} /></label>
          <label>开始精度<select value={form.start_precision} onChange={(e) => set({ start_precision: e.target.value as Precision })}>
            {Object.entries(PRECISION).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </select></label>
          <label>结束状态<select value={form.end_status} onChange={(e) => set({ end_status: e.target.value as EndStatus, end_date: e.target.value === 'ended_dated' ? form.end_date : '' })}>
            {Object.entries(END_STATUS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </select></label>
          {form.end_status === 'ended_dated' && <>
            <label>结束日期<input type="date" value={form.end_date} onChange={(e) => set({ end_date: e.target.value })} /></label>
            <label>结束精度<select value={form.end_precision} onChange={(e) => set({ end_precision: e.target.value as Precision })}>
              {Object.entries(PRECISION).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
            </select></label>
          </>}
          <label>段类型<select value={form.episode_type} onChange={(e) => set({ episode_type: e.target.value as EpisodeType })}>
            {Object.entries(EPISODE_TYPE).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </select></label>
        </div>}
        {error && <div className="error">{error}</div>}
        <div className="form-actions">
          <button className="btn" onClick={onCancel}>取消</button>
          <button className="btn accent" onClick={submit} disabled={busy}>{busy ? '保存中…' : '保存'}</button>
        </div>
      </div>
    </div>
  </div>
}
