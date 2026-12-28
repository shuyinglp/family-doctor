import { useRef, useState } from 'react'
import {
  createMedicationsBatch,
  parseMedicationPhoto,
  stopMedication,
  deleteMedication,
  type Medication,
} from '../api'

interface Draft {
  name: string
  spec: string
  form: string
  dose: string
  freq: string
  days: string
}

const EMPTY_DRAFT: Draft = { name: '', spec: '', form: '', dose: '', freq: '', days: '' }

function medStatusLabel(s: string) {
  if (s === 'finished') return '已用完'
  if (s === 'stopped') return '已停用'
  return '在吃'
}

function sourceLabel(s: string) {
  if (s === 'prescription') return '处方'
  if (s === 'pharmacy') return '药店自购'
  return '手动'
}

/** 成员主页「当前用药」区块 + 拍照/手动录入弹窗（v0.3.0 用药记录）。 */
export default function MedicationPanel({
  memberId,
  memberName,
  medications,
  onChanged,
  readOnly = false,
}: {
  memberId: number
  memberName: string
  medications: Medication[]
  onChanged: () => void
  /** v0.3.0：成员主页只读展示（录入统一走时间线「＋ 增加健康记录」） */
  readOnly?: boolean
}) {
  const [open, setOpen] = useState(false)
  const [parsing, setParsing] = useState(false)
  const [drafts, setDrafts] = useState<Draft[]>([])
  const [photoHash, setPhotoHash] = useState('')
  const [kind, setKind] = useState<'sick' | 'chronic'>('sick')
  const [courseTitle, setCourseTitle] = useState('')
  const [symptoms, setSymptoms] = useState('')
  const [startDate, setStartDate] = useState('')
  const [saving, setSaving] = useState(false)
  const [msg, setMsg] = useState('')
  const fileRef = useRef<HTMLInputElement | null>(null)

  const current = medications.filter((m) => m.status === 'ongoing')
  const recent = medications.filter((m) => m.status !== 'ongoing').slice(0, 3)

  function openModal() {
    setDrafts([{ ...EMPTY_DRAFT }])
    setPhotoHash('')
    setKind('sick')
    setCourseTitle('')
    setSymptoms('')
    setStartDate(new Date().toISOString().slice(0, 10))
    setMsg('')
    setOpen(true)
  }

  async function onPick(file: File | null) {
    if (!file) return
    setParsing(true)
    setMsg('')
    try {
      const res = await parseMedicationPhoto(memberId, file)
      setPhotoHash(res.photo_hash || '')
      const list = (res.medications || []).map((m) => ({
        name: m.name, spec: m.spec || '', form: m.form || '', dose: m.dose || '', freq: m.freq || '',
        days: m.days != null ? String(m.days) : '',
      }))
      if (list.length) setDrafts(list)
      setMsg(`识别出 ${list.length} 种药${res.warnings?.length ? `（${res.warnings.length} 项没读清，请核对）` : ''}，请确认后保存`)
    } catch (e) {
      setMsg(`识别失败：${(e as Error).message}`)
    } finally {
      setParsing(false)
    }
  }

  function updateDraft(i: number, key: keyof Draft, v: string) {
    setDrafts((prev) => prev.map((d, idx) => (idx === i ? { ...d, [key]: v } : d)))
  }

  async function save() {
    const items = drafts.filter((d) => d.name.trim())
    if (!items.length) { setMsg('至少填一个药名'); return }
    if (kind === 'sick' && !courseTitle.trim() && !symptoms.trim()) { setMsg('请填写这是一次什么生病（如 急性上呼吸道感染）或症状（如 喉咙痛）'); return }
    if (kind === 'chronic' && !courseTitle.trim()) { setMsg('请填写慢病名称（如 高血压 / 糖尿病）'); return }
    setSaving(true)
    try {
      await createMedicationsBatch({
        member_id: memberId,
        kind,
        course_title: courseTitle.trim(),
        symptoms: symptoms.trim(),
        photo_hash: photoHash,
        medications: items.map((d) => ({
          member_id: memberId,
          name: d.name.trim(),
          spec: d.spec.trim(),
          form: d.form.trim(),
          dose: d.dose.trim(),
          freq: d.freq.trim(),
          days: d.days ? Number(d.days) : null,
          start_date: startDate || null,
          source: photoHash ? 'pharmacy' : 'manual',
        })),
      })
      setOpen(false)
      onChanged()
    } catch (e) {
      setMsg(`保存失败：${(e as Error).message}`)
    } finally {
      setSaving(false)
    }
  }

  async function quickStop(m: Medication) {
    try {
      await stopMedication(m.id, '用完/停用', 'stopped')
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
      {!readOnly && <button className="btn sm accent" onClick={openModal}>+ 记录用药</button>}
    </div>
    {current.length === 0 && recent.length === 0 && <p className="muted" style={{ fontSize: 12, margin: '4px 0' }}>还没有用药记录。拍一张处方/药盒，或手动填一条；用药会归到对应的生病或慢病里。</p>}
    {readOnly && <p className="muted med-readonly-hint" style={{ fontSize: 12, margin: '0 0 4px' }}>要新增记录，请到 <button className="link-view" style={{ border: 0, background: 'none', padding: 0 }} onClick={() => { location.hash = '#timeline' }}>健康时间线</button> 点「＋ 增加健康记录」</p>}
    <ul className="ul-reset">
      {current.map((m) => <li className="list-row med-row" key={m.id}>
        <span className={`dot ${m.course_kind === 'chronic' ? 'pos' : 'warn'}`} />
        <span className="grow">
          <span className="row-title">{m.name} {m.spec && <span className="muted" style={{ fontWeight: 400 }}>· {m.spec}</span>}</span>
          <span className="row-sub">{m.dose || '—'} · {m.freq || '—'}{m.days ? ` · ${m.days} 天` : ''} · {m.course_kind === 'chronic' ? '长期' : (m.course_title || m.symptoms || '生病期间')} · {sourceLabel(m.source)}</span>
        </span>
        <span className="tag">{medStatusLabel(m.status)}</span>
        {!readOnly && <button className="btn sm" onClick={() => void quickStop(m)} title="停用/用完">停用</button>}
        {!readOnly && <button className="btn sm" onClick={() => void quickDelete(m)} title="删除">删</button>}
      </li>)}
      {recent.map((m) => <li className="list-row med-row med-done" key={m.id}>
        <span className="dot" />
        <span className="grow">
          <span className="row-title">{m.name}</span>
          <span className="row-sub">{m.dose || '—'} · {m.freq || '—'} · {m.course_title || m.symptoms || '—'} · {medStatusLabel(m.status)}</span>
        </span>
        {!readOnly && <button className="btn sm" onClick={() => void quickDelete(m)} title="删除">删</button>}
      </li>)}
    </ul>

    {open && <div className="med-mask">
      <div className="med-modal" onClick={(e) => e.stopPropagation()}>
        <div className="med-modal-head">
          <div><h2 className="card-title">记录用药 · {memberName}</h2>
            <p className="muted" style={{ fontSize: 12, margin: '2px 0 0' }}>拍照或手动填写 → 确认归属（长期 / 生病期间）→ 保存</p></div>
          <span className="spacer" />
          <button className="med-x" onClick={() => setOpen(false)} aria-label="关闭">×</button>
        </div>

        <div className="med-modal-body">
          <div className="med-photo-box">
            <input ref={fileRef} type="file" accept="image/*,application/pdf" style={{ display: 'none' }} onChange={(e) => void onPick(e.target.files?.[0] ?? null)} />
            <button className="btn accent" disabled={parsing} onClick={() => fileRef.current?.click()}>{parsing ? '识别中…' : '📷 拍照 / 选图解析'}</button>
            <span className="muted" style={{ fontSize: 12 }}>拍处方单、药盒正面或药店药袋；本机识别，图片不上云</span>
          </div>

          <div className="row" style={{ gap: 8, margin: '10px 0' }}>
            <button className={`seg-btn ${kind === 'sick' ? 'on' : ''}`} onClick={() => setKind('sick')}>生病期间</button>
            <button className={`seg-btn ${kind === 'chronic' ? 'on' : ''}`} onClick={() => setKind('chronic')}>长期用药</button>
            <span className="spacer" />
            <span className="muted" style={{ fontSize: 12 }}>{kind === 'chronic' ? '慢病 · 一直吃，直到停用' : '一次生病 · 按这次生病归组'}</span>
          </div>

          <div className="med-form-grid">
            <label>{kind === 'chronic' ? '慢病（如 高血压 / 糖尿病）' : '这一次生病（如 急性上呼吸道感染）'}
              <input className="input" value={courseTitle} onChange={(e) => setCourseTitle(e.target.value)} placeholder={kind === 'chronic' ? '高血压' : '急性上呼吸道感染'} /></label>
            {kind === 'sick' && <label>症状（如 喉咙痛 / 低烧）
              <input className="input" value={symptoms} onChange={(e) => setSymptoms(e.target.value)} placeholder="喉咙痛、低烧" /></label>}
            <label>开始日期
              <input className="input" type="date" value={startDate} onChange={(e) => setStartDate(e.target.value)} /></label>
          </div>

          <div className="med-drafts">
            {drafts.map((d, i) => <div className="med-draft" key={i}>
              <div className="row" style={{ gap: 8 }}>
                <input className="input grow" value={d.name} onChange={(e) => updateDraft(i, 'name', e.target.value)} placeholder="药名（如 头孢克洛干混悬剂）" />
                {drafts.length > 1 && <button className="btn sm" onClick={() => setDrafts((p) => p.filter((_, idx) => idx !== i))}>删</button>}
              </div>
              <div className="row" style={{ gap: 8, marginTop: 6 }}>
                <input className="input" value={d.dose} onChange={(e) => updateDraft(i, 'dose', e.target.value)} placeholder="单次剂量" />
                <input className="input" value={d.freq} onChange={(e) => updateDraft(i, 'freq', e.target.value)} placeholder="频次" />
                <input className="input" value={d.days} onChange={(e) => updateDraft(i, 'days', e.target.value)} placeholder="天数" style={{ width: 80 }} />
              </div>
            </div>)}
            <button className="btn sm" style={{ marginTop: 6 }} onClick={() => setDrafts((p) => [...p, { ...EMPTY_DRAFT }])}>+ 再加一种药</button>
          </div>
          {msg && <p className="med-msg">{msg}</p>}
        </div>

        <div className="med-modal-foot">
          <button className="btn" onClick={() => setOpen(false)}>取消</button>
          <button className="btn accent" disabled={saving} onClick={() => void save()}>{saving ? '保存中…' : '保存这几种药'}</button>
        </div>
      </div>
    </div>}
  </div>
}
