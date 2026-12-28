import { useMemo, useState } from 'react'
import {
  stopMedication,
  deleteMedication,
  type Medication,
} from '../api'

function medStatusLabel(s: string) {
  if (s === 'finished') return '已用完'
  if (s === 'stopped') return '已停用'
  return '在吃'
}

function sourceLabel(s: string) {
  if (s === 'prescription') return '医生处方'
  if (s === 'pharmacy') return '药店自购'
  return ''
}

/** 成员主页「当前用药」区块（只读展示；新增/修改用药统一在「健康记录管理」里按生病/慢病记录）。 */
export default function MedicationPanel({
  medications,
  onChanged,
}: {
  memberId?: number
  memberName?: string
  medications: Medication[]
  onChanged: () => void
  /** 保留字段兼容旧调用 */
  readOnly?: boolean
}) {
  const current = useMemo(() => medications.filter((m) => m.status === 'ongoing'), [medications])
  const recent = useMemo(() => medications.filter((m) => m.status !== 'ongoing').slice(0, 3), [medications])

  async function quickStop(m: Medication) {
    try {
      await stopMedication(m.id, '提前结束', 'stopped')
      onChanged()
    } catch { /* ignore */ }
  }

  async function quickDelete(m: Medication) {
    if (!window.confirm(`删除「${m.name}」这条用药记录？`)) return
    try {
      await deleteMedication(m.id)
      onChanged()
    } catch { /* ignore */ }
  }

  return <div className="card med-panel">
    <div className="card-head">
      <h2 className="card-title">当前用药</h2>
      <span className="spacer" />
      <span className="muted" style={{ fontSize: 12 }}>{current.length ? `${current.length} 种在吃` : '暂无'}</span>
    </div>
    {current.length === 0 && recent.length === 0 && <p className="muted" style={{ fontSize: 12, margin: '4px 0' }}>还没有用药记录。请到「健康记录管理」里给生病 / 慢病添加用药。</p>}
    <p className="muted med-readonly-hint" style={{ fontSize: 12, margin: '0 0 4px' }}>用药在「健康记录管理」里按生病/慢病记录，请到 <button className="link-view" style={{ border: 0, background: 'none', padding: 0 }} onClick={() => { location.hash = '#healthdata' }}>健康记录管理</button></p>
    <ul className="ul-reset">
      {current.map((m) => <li className="list-row med-row" key={m.id}>
        <span className={`dot ${m.course_kind === 'chronic' ? 'pos' : 'warn'}`} />
        <span className="grow">
          <span className="row-title">{m.name}</span>
          <span className="row-sub">{m.dose || '—'} · {m.freq || '—'}{m.start_date ? ` · ${m.start_date.slice(5)}` : ''}{m.end_date ? `~${m.end_date.slice(5)}` : (m.start_date ? ' 起' : '')} · {m.course_kind === 'chronic' ? '长期' : (m.course_title || m.symptoms || '生病期间')}{sourceLabel(m.source) ? ` · ${sourceLabel(m.source)}` : ''}</span>
        </span>
        <span className="tag">{medStatusLabel(m.status)}</span>
        <button className="btn sm" onClick={() => void quickStop(m)} title="把结束日期设为今天（停药）">今天停药</button>
        <button className="btn sm" onClick={() => void quickDelete(m)} title="删除">删</button>
      </li>)}
      {recent.map((m) => <li className="list-row med-row med-done" key={m.id}>
        <span className="dot" />
        <span className="grow">
          <span className="row-title">{m.name}</span>
          <span className="row-sub">{m.dose || '—'} · {m.freq || '—'} · {m.course_title || m.symptoms || '—'} · {medStatusLabel(m.status)}</span>
        </span>
        <button className="btn sm" onClick={() => void quickDelete(m)} title="删除">删</button>
      </li>)}
    </ul>
  </div>
}
