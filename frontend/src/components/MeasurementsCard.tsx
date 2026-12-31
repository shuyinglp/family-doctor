import { useState } from 'react'
import ConfirmModal, { type SystemModalSpec } from './ConfirmModal'
import {
  MEASURE_ITEMS,
  measureItemByCode,
} from '../api'

/** 体检测量（DB-06/07）：常规体检记录下的子卡。
 *  规则：一次体检测量 = 同一天的一组测量项；不同日期 = 多次。
 *  项目下拉固定、单位随项目自动带出（不可改），用户只填数值；同一次测量共用一个日期。
 *  两个入口共用本组件：健康记录管理详情 + 增加健康记录弹窗（新建常规体检）。 */

export interface MeasurementItem {
  id?: number
  item_code: string
  item_name: string
  value_raw?: string
  value_num?: number | null
  unit: string
  measured_at?: string | null
}

export interface MeasureDraftItem {
  item_code: string
  value: string
}

export interface MeasureSubmitData {
  measured_at: string
  items: { item_code: string; value: string; unit: string }[]
}

interface Props {
  /** 已保存的测量（来自健康记录详情；新建弹窗里没有） */
  measurements?: MeasurementItem[]
  /** 测量日期（默认 = 记录日期）；编辑时不允许改（归属靠它） */
  date: string
  /** 记录日期是否可改（新建时可改；已有记录锁定） */
  dateEditable?: boolean
  /** 保存一次体检测量（record 已建好时传；弹窗里没有 record 时由外部收集这次测量，返回 true 表示成功） */
  onSave?: (data: MeasureSubmitData) => Promise<boolean> | boolean
  /** 修改单条数值 */
  onUpdate?: (obsId: number, value: string) => Promise<boolean> | boolean
  /** 删除单条 */
  onDelete?: (obsId: number) => Promise<boolean> | boolean
  /** 只读（列表展示用） */
  readOnly?: boolean
  /** checkup 模式：测量日期固定 = 记录日期（一天一次），不显示日期编辑；sick 可多日期 */
  fixedDate?: boolean
}

function groupByDate(list: MeasurementItem[]) {
  const map = new Map<string, MeasurementItem[]>()
  for (const m of list) {
    const d = (m.measured_at || '').slice(0, 10) || '—'
    const arr = map.get(d) || []
    arr.push(m)
    map.set(d, arr)
  }
  return [...map.entries()].sort((a, b) => b[0].localeCompare(a[0]))
}

export default function MeasurementsCard({
  measurements = [],
  date,
  dateEditable = true,
  onSave,
  onUpdate,
  onDelete,
  readOnly = false,
  fixedDate = false,
}: Props) {
  const groups = groupByDate(measurements)
  // 两个维度：addMode = null(关闭) | 'new'(新日期，右上角按钮) | 'YYYY-MM-DD'(已有日期下继续加项)
  const [addMode, setAddMode] = useState<string | null>(null)
  const [newDate, setNewDate] = useState(date || '')
  const [rows, setRows] = useState<MeasureDraftItem[]>([{ item_code: 'HEIGHT', value: '' }])
  const [editingId, setEditingId] = useState<number | null>(null)
  const [editValue, setEditValue] = useState('')
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')
  const [sysModal, setSysModal] = useState<SystemModalSpec | null>(null)

  /** ① 新日期：右上角「＋ 添加测量」 */
  function openAdd() {
    setNewDate(fixedDate ? (date || '') : '')
    setRows([{ item_code: nextFreeCode([]), value: '' }])
    setErr('')
    setAddMode('new')
  }

  /** ② 已有日期下继续加一项：某日期组的「＋ 添加一项」 */
  function openAddItem(day: string) {
    const existing = groups.find(([d]) => d === day)?.[1] || []
    setNewDate(day)
    setRows([{ item_code: nextFreeCode(existing), value: '' }])
    setErr('')
    setAddMode(day)
  }

  function nextFreeCode(existing: MeasurementItem[]): string {
    const used = new Set(existing.map((m) => m.item_code))
    return MEASURE_ITEMS.find((it) => !used.has(it.code))?.code || MEASURE_ITEMS[0].code
  }

  function closeAdd() {
    setAddMode(null)
    setErr('')
  }

  function currentGroupItems(): MeasurementItem[] {
    if (!addMode || addMode === 'new') return []
    return groups.find(([d]) => d === addMode)?.[1] || []
  }

  function setRow(i: number, patch: Partial<MeasureDraftItem>) {
    setRows((cur) => cur.map((r, idx) => (idx === i ? { ...r, ...patch } : r)))
  }

  function addRow() {
    const existing = currentGroupItems()
    const used = new Set([...existing.map((m) => m.item_code), ...rows.map((r) => r.item_code)])
    const next = MEASURE_ITEMS.find((it) => !used.has(it.code))?.code || MEASURE_ITEMS[0].code
    setRows((cur) => [...cur, { item_code: next, value: '' }])
  }

  function removeRow(i: number) {
    setRows((cur) => (cur.length > 1 ? cur.filter((_, idx) => idx !== i) : cur))
  }

  async function submitAdd() {
    setErr('')
    const day = addMode && addMode !== 'new' ? addMode : (fixedDate ? (date || '') : newDate)
    if (!day) { setErr('请选择测量日期'); return }
    const filled = rows.filter((r) => r.value.trim() !== '')
    if (!filled.length) { setErr('至少填写一项测量数值'); return }
    // 已有日期下继续加：同一日期 + 同一项目不允许重复
    const existing = addMode && addMode !== 'new' ? currentGroupItems() : []
    const dup = filled.find((r) => existing.some((m) => m.item_code === r.item_code))
    if (dup) {
      const meta = measureItemByCode(dup.item_code)
      setErr(`「${day}」已有「${meta?.name || dup.item_code}」这项，请直接改那项的数值或换个项目`)
      return
    }
    const items = filled.map((r) => {
      const meta = measureItemByCode(r.item_code)
      return { item_code: r.item_code, value: r.value.trim(), unit: meta?.unit || '' }
    })
    if (!onSave) return
    setBusy(true)
    try {
      const ok = await onSave({ measured_at: day, items })
      if (ok) {
        setAddMode(null)
        setRows([{ item_code: nextFreeCode([]), value: '' }])
      }
    } finally {
      setBusy(false)
    }
  }

  async function submitEdit(obsId: number) {
    if (!editValue.trim() || !onUpdate) return
    setBusy(true); setErr('')
    try {
      const ok = await onUpdate(obsId, editValue.trim())
      if (ok) setEditingId(null)
    } finally {
      setBusy(false)
    }
  }

  async function removeOne(obsId: number) {
    if (!onDelete) return
    const m = measurements.find((x) => x.id === obsId)
    const label = m ? `${m.item_name} ${m.value_raw ?? ''}${m.unit || ''}（${(m.measured_at || '').slice(0, 10)}）` : '这条测量'
    setSysModal({
      kind: 'confirm', title: '删除测量记录', danger: true, confirmText: '删除',
      message: `确认删除这条测量记录？\n${label}\n此操作不可恢复。`,
      onConfirm: () => { void removeOneConfirmed(obsId) },
    })
  }

  async function removeOneConfirmed(obsId: number) {
    if (!onDelete) return
    setBusy(true); setErr('')
    try { await onDelete(obsId) } finally { setBusy(false) }
  }

  return (
    <div className="card meas-card">
      <div className="card-head">
        <h2 className="card-title">测量</h2>
        <span className="hdm-num">{groups.length} 次</span>
        <span className="spacer" />
        {!readOnly && !addMode && (
          <button className="btn sm" onClick={openAdd}>＋ 添加测量</button>
        )}
      </div>

      {groups.length === 0 && !addMode && (
        <div className="meas-none">{fixedDate
          ? '这条体检记录还没有测量数据。点右上角「＋ 添加测量」录入这次体检的身高 / 体重 / 头围 / 血压 / 血糖等。'
          : '这条记录还没有测量数据。点右上角「＋ 添加测量」录入同一天的身高 / 体重 / 头围 / 血压 / 血糖等；不同日期就再添加一次。'}</div>
      )}

      {groups.map(([day, items]) => (
        <div className="meas-group" key={day}>
          <div className="meas-group-head">
            <span className="meas-date">{day}</span>
            <span className="meas-count">{items.length} 项</span>
            <span className="spacer" />
            {!readOnly && !addMode && <button className="meas-op add" onClick={() => openAddItem(day)}>＋ 添加一项</button>}
          </div>
          <div className="meas-items">
            {items.map((m) => {
              const meta = measureItemByCode(m.item_code)
              const unit = m.unit || meta?.unit || ''
              if (editingId === m.id) {
                return (
                  <span className="meas-chip" key={m.id}>
                    <span className="mn">{m.item_name || meta?.name || m.item_code}</span>
                    <input className="hr-input meas-edit-input" value={editValue} onChange={(e) => setEditValue(e.target.value)} autoFocus />
                    <i>{unit}</i>
                    <button className="btn sm accent" disabled={busy} onClick={() => void submitEdit(m.id!)}>保存</button>
                    <button className="btn sm" onClick={() => setEditingId(null)}>取消</button>
                  </span>
                )
              }
              return (
                <span className="meas-chip" key={m.id}>
                  <span className="mn">{m.item_name || meta?.name || m.item_code}</span>
                  <b>{m.value_raw ?? (m.value_num != null ? String(m.value_num) : '—')}</b>
                  <i>{unit}</i>
                  {!readOnly && onUpdate && (
                    <button className="meas-op" onClick={() => { setEditingId(m.id!); setEditValue(m.value_raw ?? (m.value_num != null ? String(m.value_num) : '')) }}>编辑</button>
                  )}
                  {!readOnly && onDelete && (
                    <button className="meas-op danger" disabled={busy} onClick={() => void removeOne(m.id!)}>删除</button>
                  )}
                </span>
              )
            })}
          </div>
        </div>
      ))}

      {addMode && (
        <div className="hdm-edit meas-add">
          {addMode === 'new'
            ? <div className="meas-add-head">添加测量 <span className="muted">{fixedDate ? `— 测量日期 = 体检日期 ${date || '—'}` : '— 同一次测量所有项目共用同一个日期'}</span></div>
            : <div className="meas-add-head">在 <b>{addMode}</b> 下添加一项 <span className="muted">— 日期固定为该日，项目不要与已有重复</span></div>}
          {!fixedDate && addMode === 'new' && <div className="hr-field" style={{ maxWidth: 220 }}>
            <label>测量日期（必填）</label>
            <input className="hr-input" type="date" value={newDate} disabled={!dateEditable} onChange={(e) => setNewDate(e.target.value)} />
          </div>}
          <div>
            {rows.map((r, i) => {
              const meta = measureItemByCode(r.item_code)
              return (
                <div className="meas-row" key={i}>
                  <div className="hr-field"><label>项目</label>
                    <select className="hr-input" value={r.item_code} onChange={(e) => setRow(i, { item_code: e.target.value })}>
                      {MEASURE_ITEMS.map((it) => {
                        const taken = addMode !== 'new' && currentGroupItems().some((m) => m.item_code === it.code)
                        return <option key={it.code} value={it.code} disabled={taken}>{it.name}{taken ? '（已有）' : ''}</option>
                      })}
                    </select>
                  </div>
                  <div className="hr-field"><label>数值</label>
                    <input className="hr-input" value={r.value} onChange={(e) => setRow(i, { value: e.target.value })} placeholder="如 88.5" />
                  </div>
                  <div className="hr-field"><label>单位（自动）</label>
                    <div className="unit-ro">{meta?.unit || '—'}</div>
                  </div>
                </div>
              )
            })}
          </div>
          <div className="meas-foot">
            <button className="btn sm" onClick={addRow}>＋ 再加一项</button>
            {rows.length > 1 && <button className="btn sm" onClick={() => removeRow(rows.length - 1)}>－ 删一项</button>}
            <span className="spacer" style={{ flex: 1 }} />
            <button className="btn sm accent" disabled={busy} onClick={() => void submitAdd()}>{busy ? '保存中…' : '确定添加'}</button>
            <button className="btn sm" onClick={closeAdd}>取消</button>
          </div>
        </div>
      )}
      {err && <p className="hr-err">{err}</p>}
      <ConfirmModal spec={sysModal} onClose={() => setSysModal(null)} />
    </div>
  )
}
