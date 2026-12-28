import { useEffect, useMemo, useRef, useState } from 'react'
import {
  api,
  createHealthRecord,
  createMedication,
  createProcedure,
  deleteHealthRecord,
  deleteMedication,
  deleteProcedure,
  detachReportFromRecord,
  getHealthRecord,
  listHealthRecords,
  stopMedication,
  updateHealthRecord,
  updateMedication,
  updateProcedure,
  type HealthRecord,
  type HealthRecordDetail,
} from '../api'

type Kind = 'sick' | 'checkup' | 'chronic'

interface Props {
  members: { id: number; name: string }[]
  /** 从其它页跳转来时定位到某条记录（如时间线点「在数据管理打开」） */
  focusRecordId?: number | null
  onChanged: () => void
  onGoReports: () => void
  onGoProof: (reportId: number) => void
  onViewReport: (reportId: number) => void
}

const KIND_LABEL: Record<string, string> = { sick: '日常生病', checkup: '常规体检', chronic: '长期性疾病' }

/** 健康记录管理：集中查看和管理每次生病、体检的资料（报告 / 用药 / 手术）。
 *  档案区（总览/成员主页/时间线/综合报告）只读；这里负责 增/删/改。 */
export default function HealthDataManage({ members, focusRecordId, onChanged, onGoReports, onGoProof, onViewReport }: Props) {
  const [records, setRecords] = useState<HealthRecord[]>([])
  const [loading, setLoading] = useState(false)
  const [err, setErr] = useState('')
  const [notice, setNotice] = useState('')
  const [filterMember, setFilterMember] = useState<number>(0)
  const [filterKind, setFilterKind] = useState<string>('')
  const [q, setQ] = useState('')
  const [selectedId, setSelectedId] = useState<number | null>(null)
  const [detail, setDetail] = useState<HealthRecordDetail | null>(null)
  const [dLoading, setDLoading] = useState(false)

  // 主表编辑草稿
  const [mTitle, setMTitle] = useState('')
  const [mStart, setMStart] = useState('')
  const [mEnd, setMEnd] = useState('')
  const [mEnded, setMEnded] = useState(false)
  const [mHospital, setMHospital] = useState('')
  const [mSickSym, setMSickSym] = useState('')
  const [mHosp, setMHosp] = useState(false)
  const [savingMeta, setSavingMeta] = useState(false)

  // 新建记录
  const [creating, setCreating] = useState(false)
  const [newKind, setNewKind] = useState<Kind>('sick')
  const [newTitle, setNewTitle] = useState('')
  const [newDate, setNewDate] = useState(new Date().toISOString().slice(0, 10))
  const [newMember, setNewMember] = useState<number>(members[0]?.id ?? 0)

  // 子记录编辑
  const [editingMed, setEditingMed] = useState<number | null>(null)
  const [medDraft, setMedDraft] = useState({ name: '', spec: '', dose: '', freq: '', days: '', status: 'ongoing', stop_reason: '' })
  const [addingMed, setAddingMed] = useState(false)
  const [medNew, setMedNew] = useState({ name: '', dose: '', freq: '', days: '' })
  const [editingProc, setEditingProc] = useState<number | null>(null)
  const [procDraft, setProcDraft] = useState({ name: '', procedure_date: '', hospital: '', approach: '', doctor: '', note: '' })
  const [addingProc, setAddingProc] = useState(false)
  const [procNew, setProcNew] = useState({ name: '', procedure_date: new Date().toISOString().slice(0, 10), hospital: '', approach: '', note: '' })
  const [busy, setBusy] = useState(false)
  // FR-MED-5：用药出处照片预览
  const [photoUrl, setPhotoUrl] = useState<string | null>(null)
  // v0.3.0：给这条健康记录补一份检测报告（上传时带 record_id + kind）
  const reportFileRef = useRef<HTMLInputElement | null>(null)
  const [uploadingReport, setUploadingReport] = useState(false)

  useEffect(() => { void refresh() }, [filterMember, filterKind, q])

  async function refresh() {
    setLoading(true); setErr('')
    try {
      const rows = await listHealthRecords({ member_id: filterMember || undefined, kind: filterKind || undefined, q: q.trim() || undefined })
      setRecords(rows)
      if (focusRecordId && rows.some((r) => r.id === focusRecordId)) setSelectedId(focusRecordId)
      else if (selectedId && rows.some((r) => r.id === selectedId)) { /* keep */ }
      else if (rows.length && !selectedId) setSelectedId(rows[0].id)
    } catch (e) { setErr((e as Error).message) } finally { setLoading(false) }
  }

  // 选中 → 载入详情 + 填充主表草稿
  useEffect(() => {
    if (!selectedId) { setDetail(null); return }
    void loadDetail(selectedId)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selectedId])

  useEffect(() => { if (focusRecordId) setSelectedId(focusRecordId) }, [focusRecordId])

  async function loadDetail(id: number) {
    setDLoading(true); setErr('')
    try {
      const d = await getHealthRecord(id)
      setDetail(d)
      fillMeta(d)
    } catch (e) { setErr((e as Error).message) } finally { setDLoading(false) }
  }

  function fillMeta(d: HealthRecordDetail) {
    setMTitle(d.title || ''); setMStart(d.start_date || ''); setMEnd(d.end_date || '')
    setMEnded(d.end_status !== 'ongoing'); setMHospital(d.hospital || '')
    setMSickSym(d.symptoms || ''); setMHosp(!!d.is_hospitalized)
    setEditingMed(null); setAddingMed(false); setEditingProc(null); setAddingProc(false)
  }

  async function reload() {
    if (!selectedId) return
    await loadDetail(selectedId)
    await refresh()
    onChanged()
  }

  async function saveMeta() {
    if (!detail) return
    setSavingMeta(true); setErr(''); setNotice('')
    try {
      await updateHealthRecord(detail.id, {
        title: mTitle.trim() || (detail.kind === 'sick' ? '日常生病' : detail.kind === 'checkup' ? '常规体检' : ''),
        symptoms: detail.kind === 'checkup' ? '' : mSickSym.trim(),
        hospital: mHospital.trim(),
        start_date: mStart || null,
        end_date: detail.kind === 'sick' ? (mEnded ? (mEnd || null) : null) : detail.kind === 'checkup' ? (mStart || null) : null,
        end_status: detail.kind === 'sick' ? (mEnded ? 'ended_dated' : 'ongoing') : detail.kind === 'chronic' ? 'ongoing' : 'ended_dated',
        is_hospitalized: detail.kind === 'sick' ? mHosp : false,
      } as never)
      setNotice('已保存修改')
      await reload()
    } catch (e) { setErr((e as Error).message) } finally { setSavingMeta(false) }
  }

  async function createRecord() {
    setBusy(true); setErr(''); setNotice('')
    try {
      if (newKind === 'sick' && !newTitle.trim()) { setErr('请填写生病名称'); return }
      if (newKind === 'chronic' && !newTitle.trim()) { setErr('请填写长期性疾病名称（如 高血压 / 糖尿病）'); return }
      const rec = await createHealthRecord({
        member_id: newMember, kind: newKind,
        title: newTitle.trim() || (newKind === 'sick' ? '日常生病' : newKind === 'checkup' ? '常规体检' : ''),
        start_date: newDate || null,
        end_date: newKind === 'checkup' ? (newDate || null) : null,
        end_status: newKind === 'checkup' ? 'ended_dated' : 'ongoing',
      })
      setCreating(false); setNewTitle('')
      await refresh(); setSelectedId(rec.id)
      setNotice('已新建健康记录'); onChanged()
    } catch (e) { setErr((e as Error).message) } finally { setBusy(false) }
  }

  async function removeRecord(id: number) {
    if (!confirm('确认删除这条健康记录？\n它的用药/手术会一并删除；报告会保留在「报告与校对」但解绑。此操作不可恢复。')) return
    setBusy(true); setErr('')
    try {
      await deleteHealthRecord(id)
      setNotice('健康记录已删除'); setSelectedId(null); setDetail(null)
      await refresh(); onChanged()
    } catch (e) { setErr((e as Error).message) } finally { setBusy(false) }
  }

  // ── 用药 ──
  function startEditMed(m: { id: number; name: string; spec: string; dose: string; freq: string; days: number | null; status: string; stop_reason?: string }) {
    setEditingProc(null); setAddingMed(false); setEditingMed(m.id)
    setMedDraft({ name: m.name, spec: m.spec || '', dose: m.dose || '', freq: m.freq || '', days: m.days != null ? String(m.days) : '', status: m.status || 'ongoing', stop_reason: m.stop_reason || '' })
  }
  async function saveMedEdit(id: number) {
    setBusy(true); setErr('')
    try {
      await updateMedication(id, {
        name: medDraft.name.trim(), spec: medDraft.spec.trim(), dose: medDraft.dose.trim(),
        freq: medDraft.freq.trim(), days: medDraft.days ? Number(medDraft.days) : null,
        status: medDraft.status, stop_reason: medDraft.stop_reason.trim(),
      } as never)
      setEditingMed(null); setNotice('用药已更新'); await reload()
    } catch (e) { setErr((e as Error).message) } finally { setBusy(false) }
  }
  async function addMed() {
    if (!detail) return
    if (!medNew.name.trim()) { setErr('请填写药名'); return }
    setBusy(true); setErr('')
    try {
      await createMedication({
        member_id: detail.member_id, name: medNew.name.trim(), dose: medNew.dose.trim(),
        freq: medNew.freq.trim(), days: medNew.days ? Number(medNew.days) : null,
        start_date: detail.start_date || null,
        kind: detail.kind === 'sick' ? 'sick' : 'sick', course_title: detail.title,
        record_id: detail.id,
      } as never)
      setAddingMed(false); setMedNew({ name: '', dose: '', freq: '', days: '' }); setNotice('用药已添加'); await reload()
    } catch (e) { setErr((e as Error).message) } finally { setBusy(false) }
  }
  async function uploadReportToRecord(file: File | null) {
    if (!file || !detail) return
    setBusy(true); setErr(''); setNotice('')
    try {
      const fd = new FormData()
      fd.append('member_id', String(detail.member_id))
      fd.append('file', file)
      fd.append('report_type', detail.kind === 'checkup' ? '体检报告' : '')
      fd.append('hospital', detail.hospital || '')
      if (detail.start_date) fd.append('report_date', detail.start_date)
      // 带上归属：直接挂到这条健康记录下（生病报告不会落成常规体检）
      fd.append('record_id', String(detail.id))
      fd.append('kind', detail.kind === 'checkup' ? 'checkup' : 'sick')
      await api<{ id: number }>('/reports', { method: 'POST', body: fd })
      setNotice('报告已上传并归到这条健康记录（识别完成后请到「报告与校对」确认）')
      await reload()
      onChanged()
    } catch (e) { setErr((e as Error).message) } finally { setBusy(false) }
  }

  async function delMed(id: number) {
    if (!confirm('确认删除这条用药记录？')) return
    setBusy(true); setErr('')
    try { await deleteMedication(id); setNotice('用药已删除'); await reload() }
    catch (e) { setErr((e as Error).message) } finally { setBusy(false) }
  }
  async function stopMed(id: number) {
    setBusy(true); setErr('')
    try { await stopMedication(id, '', 'stopped'); setNotice('已标记为停用'); await reload() }
    catch (e) { setErr((e as Error).message) } finally { setBusy(false) }
  }

  // ── 手术 ──
  function startEditProc(p: { id: number; name: string; procedure_date: string | null; hospital: string; approach: string; doctor: string; note: string }) {
    setEditingMed(null); setAddingProc(false); setEditingProc(p.id)
    setProcDraft({ name: p.name, procedure_date: p.procedure_date || '', hospital: p.hospital || '', approach: p.approach || '', doctor: p.doctor || '', note: p.note || '' })
  }
  async function saveProcEdit(id: number) {
    if (!detail) return
    setBusy(true); setErr('')
    try {
      await updateProcedure(detail.id, id, {
        name: procDraft.name.trim(), procedure_date: procDraft.procedure_date || null,
        hospital: procDraft.hospital.trim(), approach: procDraft.approach.trim(),
        doctor: procDraft.doctor.trim(), note: procDraft.note.trim(),
      } as never)
      setEditingProc(null); setNotice('手术记录已更新'); await reload()
    } catch (e) { setErr((e as Error).message) } finally { setBusy(false) }
  }
  async function addProc() {
    if (!detail) return
    if (!procNew.name.trim()) { setErr('请填写手术名称'); return }
    setBusy(true); setErr('')
    try {
      await createProcedure(detail.id, {
        name: procNew.name.trim(), procedure_date: procNew.procedure_date || null,
        hospital: procNew.hospital.trim(), approach: procNew.approach.trim(), note: procNew.note.trim(),
      })
      setAddingProc(false); setProcNew({ name: '', procedure_date: new Date().toISOString().slice(0, 10), hospital: '', approach: '', note: '' })
      setNotice('手术记录已添加'); await reload()
    } catch (e) { setErr((e as Error).message) } finally { setBusy(false) }
  }
  async function delProc(id: number) {
    if (!detail) return
    if (!confirm('确认删除这条手术记录？')) return
    setBusy(true); setErr('')
    try { await deleteProcedure(detail.id, id); setNotice('手术记录已删除'); await reload() }
    catch (e) { setErr((e as Error).message) } finally { setBusy(false) }
  }

  // ── 报告：只查看/解绑，不在这里删 ──
  async function detach(repId: number) {
    if (!detail) return
    if (!confirm('把这份报告从这条健康记录移出？\n报告本身仍保留在「报告与校对」，可以再挂到其它记录。')) return
    setBusy(true); setErr('')
    try { await detachReportFromRecord(detail.id, repId); setNotice('报告已解绑，仍保留在报告与校对'); await reload() }
    catch (e) { setErr((e as Error).message) } finally { setBusy(false) }
  }

  const memberName = useMemo(() => {
    const map = new Map(members.map((m) => [m.id, m.name]))
    return (id: number) => map.get(id) ?? `成员 ${id}`
  }, [members])

  return <>
    <div className="page-head">
      <div><h1 className="page-title">健康记录管理</h1><p className="page-sub">集中查看和管理每次生病、体检的资料（报告 / 用药 / 手术），可新增、修改、删除</p></div>
      <span className="spacer" />
      <button className="btn sm accent" onClick={() => { setCreating(true); setNewTitle(''); setNewKind('sick'); setNewMember(filterMember || members[0]?.id || 0) }}>＋ 增加健康记录</button>
    </div>
    {notice && <div className="notice-ok">{notice}</div>}
    {err && <div className="error">{err}</div>}

    <div className="two-col hdm">
      <div className="stack">
        <div className="card">
          <div className="card-head"><h2 className="card-title">记录列表</h2><span className="spacer" /><span className="muted" style={{ fontSize: 12 }}>{loading ? '加载中…' : `${records.length} 条`}</span></div>
          <div className="hdm-filter">
            <select className="field" value={filterMember} onChange={(e) => setFilterMember(Number(e.target.value))} aria-label="成员筛选">
              <option value={0}>全部成员</option>
              {members.map((m) => <option key={m.id} value={m.id}>{m.name}</option>)}
            </select>
            <select className="field" value={filterKind} onChange={(e) => setFilterKind(e.target.value)} aria-label="类型筛选">
              <option value="">全部类型</option>
              <option value="sick">日常生病</option>
              <option value="checkup">常规体检</option>
              <option value="chronic">长期性疾病</option>
            </select>
            <input className="field" value={q} onChange={(e) => setQ(e.target.value)} placeholder="搜索名称 / 医院 / 症状" aria-label="搜索健康记录" />
          </div>
          {records.length === 0 && !loading && <p className="muted" style={{ margin: 0 }}>暂无健康记录。可以点右上角「＋ 增加健康记录」新建。</p>}
          {records.map((r) => <button key={r.id} className={`hdm-row ${selectedId === r.id ? 'on' : ''}`} onClick={() => { setSelectedId(r.id); setNotice('') }}>
            <span className="hdm-tag">{KIND_LABEL[r.kind] || r.kind}</span>
            <span className="hdm-row-main">
              <b>{r.title || (r.kind === 'sick' ? '日常生病' : r.kind === 'checkup' ? '常规体检' : '长期性疾病')}</b>
              <i>{memberName(r.member_id)} · {r.start_date || '—'}{r.kind === 'sick' ? (r.end_status === 'ongoing' ? ' ～ 至今' : r.end_date ? ` ～ ${r.end_date}` : '') : r.kind === 'chronic' ? ' 起 · 长期' : ''}{r.is_hospitalized ? ' · 住院' : ''}{r.hospital ? ` · ${r.hospital}` : ''}</i>
            </span>
            <span className="hdm-count">报告 {r.report_count} · 用药 {r.medication_count} · 手术 {r.procedure_count}</span>
          </button>)}
        </div>
      </div>

      <div className="stack">
        {!selectedId && <div className="card"><p className="muted" style={{ margin: 0 }}>在左侧选一条健康记录开始编辑。</p></div>}
        {selectedId && detail && dLoading && <div className="card"><p className="muted" style={{ margin: 0 }}>加载中…</p></div>}
        {selectedId && detail && !dLoading && <>
          <div className="card">
            <div className="card-head">
              <h2 className="card-title"><span className="hdm-tag">{KIND_LABEL[detail.kind] || detail.kind}</span> {detail.title}</h2>
              <span className="spacer" />
              <span className="muted" style={{ fontSize: 12 }}>{memberName(detail.member_id)}</span>
            </div>
            <div className="hdm-meta">
              <div className="hr-row">
                <div className="hr-field hr-grow"><label>名称</label><input className="hr-input" value={mTitle} onChange={(e) => setMTitle(e.target.value)} /></div>
                <div className="hr-field" style={{ width: 150 }}><label>{detail.kind === 'sick' ? '开始日期' : detail.kind === 'checkup' ? '体检日期' : '开始管理日'}</label><input className="hr-input" type="date" value={mStart} onChange={(e) => setMStart(e.target.value)} /></div>
              </div>
              {detail.kind === 'chronic' && <div className="hr-row"><div className="hr-field hr-grow"><p className="hr-mini" style={{ margin: 0 }}>长期性疾病不设结束日期，一直显示在时间线顶部「长期 / 持续中」区；长期用药挂在下面。</p></div></div>}
              {detail.kind === 'sick' && <div className="hr-row">
                <div className="hr-field" style={{ width: 150 }}><label>结束日期</label><input className="hr-input" type="date" value={mEnd} onChange={(e) => setMEnd(e.target.value)} disabled={!mEnded} /></div>
                <label className="hr-hosp" style={{ margin: 0, flex: 1 }}><input type="checkbox" checked={mEnded} onChange={(e) => setMEnded(e.target.checked)} /><span><b>已结束</b><small>不勾为进行中</small></span></label>
                <label className="hr-hosp" style={{ margin: 0, flex: 1 }}><input type="checkbox" checked={mHosp} onChange={(e) => setMHosp(e.target.checked)} /><span><b>住院</b><small>住院标签</small></span></label>
              </div>}
              <div className="hr-row">
                <div className="hr-field hr-grow"><label>{detail.kind === 'sick' ? '医院（选填）' : '机构（选填）'}</label><input className="hr-input" value={mHospital} onChange={(e) => setMHospital(e.target.value)} /></div>
                {detail.kind !== 'checkup' && <div className="hr-field hr-grow"><label>备注 / 症状（选填）</label><input className="hr-input" value={mSickSym} onChange={(e) => setMSickSym(e.target.value)} /></div>}
              </div>
            </div>
            <div className="hdm-actions">
              <button className="btn sm accent" disabled={savingMeta} onClick={() => void saveMeta()}>{savingMeta ? '保存中…' : '保存修改'}</button>
              <button className="btn sm danger" disabled={busy} onClick={() => void removeRecord(detail.id)}>删除这条健康记录</button>
            </div>
          </div>

          <div className="card">
            <div className="card-head"><h2 className="card-title">检测报告</h2><span className="spacer" /><span className="muted" style={{ fontSize: 12 }}>{(detail.reports || []).length} 份</span>
              <input ref={reportFileRef} type="file" accept="image/*,application/pdf" style={{ display: 'none' }}
                onChange={(e) => { const f = e.target.files?.[0] ?? null; e.target.value = ''; void uploadReportToRecord(f) }} />
              <button className="btn sm" disabled={busy} onClick={() => reportFileRef.current?.click()}>{busy ? '上传中…' : '＋ 添加报告'}</button>
            </div>
            {(detail.reports || []).length === 0 && <p className="muted" style={{ margin: 0 }}>这条记录下没有报告。点右上角「＋ 添加报告」上传这份检测报告（PDF / 照片）。</p>}
            {(detail.reports || []).map((r) => <div className="hdm-sub" key={r.id}>
              <span className="grow"><span className="row-title">{r.report_type} · {r.original_name}</span><span className="row-sub">{r.report_date || '日期待确认'} · {r.hospital || '机构未填'}</span></span>
              <button className="btn sm" onClick={() => onViewReport(r.id)}>查看原件</button>
              {r.parse_status !== 'indexed' && <button className="btn sm" onClick={() => onGoProof(r.id)}>去校对</button>}
              <button className="btn sm" disabled={busy} onClick={() => void detach(r.id)} title="移出这条记录，报告仍保留在报告与校对">解绑</button>
            </div>)}
            <p className="hr-mini" style={{ margin: '8px 0 0' }}>报告若不需再算这条记录，可「解绑」；删单份报告请到「报告与校对」。</p>
          </div>

          <div className="card">
            <div className="card-head"><h2 className="card-title">用药</h2><span className="spacer" /><button className="btn sm" onClick={() => { setAddingMed(!addingMed); setEditingMed(null) }}>＋ 添加用药</button></div>
            {(detail.medications || []).length === 0 && !addingMed && <p className="muted" style={{ margin: 0 }}>这条记录下没有用药。</p>}
            {(detail.medications || []).map((m) => editingMed === m.id
              ? <div className="hdm-edit" key={m.id}>
                  <div className="hr-row">
                    <div className="hr-field hr-grow"><label>药名</label><input className="hr-input" value={medDraft.name} onChange={(e) => setMedDraft({ ...medDraft, name: e.target.value })} /></div>
                    <div className="hr-field" style={{ width: 100 }}><label>规格</label><input className="hr-input" value={medDraft.spec} onChange={(e) => setMedDraft({ ...medDraft, spec: e.target.value })} /></div>
                    <div className="hr-field" style={{ width: 80 }}><label>剂量</label><input className="hr-input" value={medDraft.dose} onChange={(e) => setMedDraft({ ...medDraft, dose: e.target.value })} /></div>
                    <div className="hr-field" style={{ width: 100 }}><label>频次</label><input className="hr-input" value={medDraft.freq} onChange={(e) => setMedDraft({ ...medDraft, freq: e.target.value })} /></div>
                    <div className="hr-field" style={{ width: 60 }}><label>天数</label><input className="hr-input" value={medDraft.days} onChange={(e) => setMedDraft({ ...medDraft, days: e.target.value })} /></div>
                    <div className="hr-field" style={{ width: 90 }}><label>状态</label><select className="hr-input" value={medDraft.status} onChange={(e) => setMedDraft({ ...medDraft, status: e.target.value })}><option value="ongoing">在吃</option><option value="finished">已用完</option><option value="stopped">已停用</option></select></div>
                  </div>
                  <div className="hdm-actions">
                    <button className="btn sm accent" disabled={busy} onClick={() => void saveMedEdit(m.id)}>保存</button>
                    <button className="btn sm" onClick={() => setEditingMed(null)}>取消</button>
                  </div>
                </div>
              : <div className="hdm-sub" key={m.id}>
                  <span className="grow"><span className="row-title">{m.name}{m.spec ? ` · ${m.spec}` : ''}</span><span className="row-sub">{m.dose || '—'} · {m.freq || '—'}{m.days ? ` · ${m.days} 天` : ''} · {m.status === 'ongoing' ? '在吃' : m.status === 'finished' ? '已用完' : '已停用'} · {m.source === 'prescription' ? '处方' : m.source === 'pharmacy' ? '药店自购' : '手动'}</span></span>
                  {m.photo_hash && <button className="btn sm" onClick={() => setPhotoUrl(`/api/medications/${m.id}/photo`)}>看出处照片</button>}
                  <button className="btn sm" onClick={() => startEditMed(m)}>编辑</button>
                  {m.status === 'ongoing' && <button className="btn sm" disabled={busy} onClick={() => void stopMed(m.id)}>停用</button>}
                  <button className="btn sm danger" disabled={busy} onClick={() => void delMed(m.id)}>删除</button>
                </div>)}
            {addingMed && <div className="hdm-edit">
              <div className="hr-row">
                <div className="hr-field hr-grow"><label>药名</label><input className="hr-input" value={medNew.name} onChange={(e) => setMedNew({ ...medNew, name: e.target.value })} placeholder="如 头孢克洛干混悬剂" autoFocus /></div>
                <div className="hr-field" style={{ width: 80 }}><label>剂量</label><input className="hr-input" value={medNew.dose} onChange={(e) => setMedNew({ ...medNew, dose: e.target.value })} /></div>
                <div className="hr-field" style={{ width: 100 }}><label>频次</label><input className="hr-input" value={medNew.freq} onChange={(e) => setMedNew({ ...medNew, freq: e.target.value })} /></div>
                <div className="hr-field" style={{ width: 60 }}><label>天数</label><input className="hr-input" value={medNew.days} onChange={(e) => setMedNew({ ...medNew, days: e.target.value })} /></div>
              </div>
              <div className="hdm-actions"><button className="btn sm accent" disabled={busy} onClick={() => void addMed()}>确定添加</button><button className="btn sm" onClick={() => setAddingMed(false)}>取消</button></div>
            </div>}
          </div>

          <div className="card">
            <div className="card-head"><h2 className="card-title">手术</h2><span className="spacer" /><button className="btn sm" onClick={() => { setAddingProc(!addingProc); setEditingProc(null) }}>＋ 添加手术</button></div>
            {(detail.procedures || []).length === 0 && !addingProc && <p className="muted" style={{ margin: 0 }}>这条记录下没有手术。</p>}
            {(detail.procedures || []).map((p) => editingProc === p.id
              ? <div className="hdm-edit" key={p.id}>
                  <div className="hr-row">
                    <div className="hr-field hr-grow"><label>手术名称</label><input className="hr-input" value={procDraft.name} onChange={(e) => setProcDraft({ ...procDraft, name: e.target.value })} /></div>
                    <div className="hr-field" style={{ width: 150 }}><label>日期</label><input className="hr-input" type="date" value={procDraft.procedure_date} onChange={(e) => setProcDraft({ ...procDraft, procedure_date: e.target.value })} /></div>
                  </div>
                  <div className="hr-row">
                    <div className="hr-field hr-grow"><label>医院</label><input className="hr-input" value={procDraft.hospital} onChange={(e) => setProcDraft({ ...procDraft, hospital: e.target.value })} /></div>
                    <div className="hr-field hr-grow"><label>术式</label><input className="hr-input" value={procDraft.approach} onChange={(e) => setProcDraft({ ...procDraft, approach: e.target.value })} /></div>
                  </div>
                  <div className="hr-field"><label>备注</label><input className="hr-input" value={procDraft.note} onChange={(e) => setProcDraft({ ...procDraft, note: e.target.value })} /></div>
                  <div className="hdm-actions"><button className="btn sm accent" disabled={busy} onClick={() => void saveProcEdit(p.id)}>保存</button><button className="btn sm" onClick={() => setEditingProc(null)}>取消</button></div>
                </div>
              : <div className="hdm-sub" key={p.id}>
                  <span className="grow"><span className="row-title">{p.name}</span><span className="row-sub">{[p.procedure_date, p.approach, p.hospital].filter(Boolean).join(' · ') || '手术'}</span></span>
                  <button className="btn sm" onClick={() => startEditProc(p)}>编辑</button>
                  <button className="btn sm danger" disabled={busy} onClick={() => void delProc(p.id)}>删除</button>
                </div>)}
            {addingProc && <div className="hdm-edit">
              <div className="hr-row">
                <div className="hr-field hr-grow"><label>手术名称</label><input className="hr-input" value={procNew.name} onChange={(e) => setProcNew({ ...procNew, name: e.target.value })} placeholder="如 阑尾切除术" autoFocus /></div>
                <div className="hr-field" style={{ width: 150 }}><label>日期</label><input className="hr-input" type="date" value={procNew.procedure_date} onChange={(e) => setProcNew({ ...procNew, procedure_date: e.target.value })} /></div>
              </div>
              <div className="hr-row">
                <div className="hr-field hr-grow"><label>医院</label><input className="hr-input" value={procNew.hospital} onChange={(e) => setProcNew({ ...procNew, hospital: e.target.value })} /></div>
                <div className="hr-field hr-grow"><label>术式</label><input className="hr-input" value={procNew.approach} onChange={(e) => setProcNew({ ...procNew, approach: e.target.value })} /></div>
              </div>
              <div className="hdm-actions"><button className="btn sm accent" disabled={busy} onClick={() => void addProc()}>确定添加</button><button className="btn sm" onClick={() => setAddingProc(false)}>取消</button></div>
            </div>}
          </div>
        </>}

        {creating && <div className="card">
          <div className="card-head"><h2 className="card-title">新建健康记录</h2><span className="spacer" /><button className="btn sm" onClick={() => setCreating(false)}>取消</button></div>
          <div className="hr-row" style={{ marginBottom: 8 }}>
            <button className={`seg-btn ${newKind === 'sick' ? 'on' : ''}`} onClick={() => setNewKind('sick')}>日常生病</button>
            <button className={`seg-btn ${newKind === 'checkup' ? 'on' : ''}`} onClick={() => setNewKind('checkup')}>常规体检</button>
            <button className={`seg-btn ${newKind === 'chronic' ? 'on' : ''}`} onClick={() => setNewKind('chronic')}>长期性疾病</button>
          </div>
          <div className="hr-row">
            <div className="hr-field hr-grow"><label>名称</label><input className="hr-input" value={newTitle} onChange={(e) => setNewTitle(e.target.value)} placeholder={newKind === 'sick' ? '如 急性咽炎' : newKind === 'checkup' ? '如 年度体检' : '如 高血压 / 糖尿病'} autoFocus /></div>
            <div className="hr-field" style={{ width: 150 }}><label>{newKind === 'checkup' ? '体检日期' : newKind === 'chronic' ? '开始管理日' : '开始日期'}</label><input className="hr-input" type="date" value={newDate} onChange={(e) => setNewDate(e.target.value)} /></div>
            <div className="hr-field" style={{ width: 120 }}><label>成员</label><select className="hr-input" value={newMember} onChange={(e) => setNewMember(Number(e.target.value))}>{members.map((m) => <option key={m.id} value={m.id}>{m.name}</option>)}</select></div>
          </div>
          <div className="hdm-actions"><button className="btn sm accent" disabled={busy} onClick={() => void createRecord()}>创建</button><button className="btn sm" onClick={() => setCreating(false)}>取消</button></div>
        </div>}
      </div>
    </div>
    {photoUrl && <div className="med-mask" role="dialog" aria-label="用药出处照片">
      <div className="med-modal" style={{ width: 'min(820px, 92vw)' }}>
        <div className="med-modal-head">
          <div><h2 className="card-title">用药出处照片</h2><p className="muted" style={{ fontSize: 12, margin: '2px 0 0' }}>拍照识别时保留的原图（FR-MED-5）</p></div>
          <button className="med-x" onClick={() => setPhotoUrl(null)} aria-label="关闭">×</button>
        </div>
        <div style={{ padding: '12px 18px 18px', overflow: 'auto' }}>
          <img src={photoUrl} alt="用药出处照片" style={{ maxWidth: '100%', maxHeight: '70vh', display: 'block', margin: '0 auto', borderRadius: 8 }} onError={(e) => { (e.target as HTMLImageElement).style.display = 'none' }} />
        </div>
      </div>
    </div>}
  </>
}
