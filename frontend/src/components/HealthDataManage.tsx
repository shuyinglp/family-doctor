import { useEffect, useMemo, useRef, useState } from 'react'
import type { ReactNode } from 'react'
import { useExit } from '../hooks/useExit'
import {
  createHealthRecord,
  createMedication,
  createProcedure,
  deleteHealthRecord,
  deleteMedication,
  deleteMeasurement,
  deleteProcedure,
  detachReportFromRecord,
  getHealthRecord,
  getParseJob,
  attachReportToRecord,
  previewReportAsync,
  listHealthRecords,
  listHealthRecordsPage,
  type HealthRecordListRow,
  type HealthRecordPage,
  stopMedication,
  updateHealthRecord,
  updateMeasurement,
  updateMedication,
  updateProcedure,
  saveMeasurements,
  type HealthRecord,
  type HealthRecordDetail,
} from '../api'
import MeasurementsCard, { type MeasureSubmitData } from './MeasurementsCard'
import ConfirmModal, { type SystemModalSpec } from './ConfirmModal'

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

// v0.3.1：用药状态由日期推导（开始日期+天数），不再手动选
function medStatusLabel(s: string) {
  if (s === 'finished') return '已用完'
  if (s === 'stopped') return '已停用'
  return '在吃'
}
const KIND_LABEL: Record<string, string> = { sick: '日常生病', checkup: '常规体检', chronic: '长期性疾病' }

// 本地时区的今天（YYYY-MM-DD）；toISOString 是 UTC，中国时区凌晨会差一天
function localTodayStr() {
  const d = new Date()
  const p = (n: number) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}`
}

/** 健康记录管理：集中查看和管理每次生病、体检的资料（报告 / 用药 / 手术）。
 *  档案区（总览/成员主页/时间线/综合报告）只读；这里负责 增/删/改。 */
export default function HealthDataManage({ members, focusRecordId, onChanged, onGoReports, onGoProof, onViewReport }: Props) {
  const [records, setRecords] = useState<HealthRecordListRow[]>([])
  const [page, setPage] = useState<HealthRecordPage | null>(null)
  const [pageNo, setPageNo] = useState(1)
  const [pageSize, setPageSize] = useState(8)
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
  const [mHospital, setMHospital] = useState('')
  const [mSickSym, setMSickSym] = useState('')
  const [mHosp, setMHosp] = useState(false)
  const [mHospStart, setMHospStart] = useState('')
  const [mHospEnd, setMHospEnd] = useState('')
  const [savingMeta, setSavingMeta] = useState(false)

  // 新建记录（v0.3.1：字段与详情编辑表单完全对齐：名称/开始日期/结束日期/备注·症状/医院/住院勾选+起止/成员/类型）
  const [creating, setCreating] = useState(false)
  const [newKind, setNewKind] = useState<Kind>('sick')
  const [newTitle, setNewTitle] = useState('')
  const [newDate, setNewDate] = useState(new Date().toISOString().slice(0, 10))
  const [newEnd, setNewEnd] = useState('')
  const [newSym, setNewSym] = useState('')
  const [newHospital, setNewHospital] = useState('')
  const [newHosp, setNewHosp] = useState(false)
  const [newHospStart, setNewHospStart] = useState('')
  const [newHospEnd, setNewHospEnd] = useState('')
  const [newMember, setNewMember] = useState<number>(members[0]?.id ?? 0)

  // 子记录编辑
  const [editingMed, setEditingMed] = useState<number | null>(null)
  const [medDraft, setMedDraft] = useState({ name: '', dose: '', freq: '', start_date: '', end_date: '', status: 'ongoing', stop_reason: '', source: '' })
  const [addingMed, setAddingMed] = useState(false)
  const [medNew, setMedNew] = useState({ name: '', dose: '', freq: '', start_date: '', end_date: '', status: 'ongoing', source: '' })
  const [editingProc, setEditingProc] = useState<number | null>(null)
  const [procDraft, setProcDraft] = useState({ name: '', procedure_date: '', hospital: '', approach: '', doctor: '', note: '' })
  const [addingProc, setAddingProc] = useState(false)
  const [procNew, setProcNew] = useState({ name: '', procedure_date: new Date().toISOString().slice(0, 10), hospital: '', approach: '', doctor: '', note: '' })
  const [busy, setBusy] = useState(false)
  const [sysModal, setSysModal] = useState<SystemModalSpec | null>(null)
  // FR-MED-5：用药出处照片预览
  const [photoUrl, setPhotoUrl] = useState<string | null>(null)
  const photoExit = useExit(!!photoUrl)
  const [photoLast, setPhotoLast] = useState<string | null>(null)
  useEffect(() => { if (photoUrl) setPhotoLast(photoUrl) }, [photoUrl])
  // 添加报告：与「增加健康记录」弹窗一致 —— 选文件 → ✕删除 / ↻重选 / ✓确认上传 → 进度条 → 解析 → 关联到本条记录
  const reportFileRef = useRef<HTMLInputElement | null>(null)
  const [reportFile, setReportFile] = useState<File | null>(null)
  const [uploadingReport, setUploadingReport] = useState(false)   // 确认上传/解析中
  const [reportProgress, setReportProgress] = useState(0)
  const [reportStageLabel, setReportStageLabel] = useState('上传文件')
  const reportProgressTimer = useRef<number | null>(null)
  const REPORT_STAGE_MAP: Record<string, { pct: number; label: string }> = {
    queued: { pct: 6, label: '排队中' },
    extracting_text: { pct: 22, label: '读取报告文本' },
    extracting_fields: { pct: 55, label: '识别指标与摘要' },
    summarizing: { pct: 78, label: '识别指标与摘要' },
    confirming: { pct: 94, label: '确认入库' },
    awaiting_review: { pct: 99, label: '确认入库' },
    failed: { pct: 99, label: '识别失败' },
  }
  function stopReportProgress2() {
    if (reportProgressTimer.current) { window.clearInterval(reportProgressTimer.current); reportProgressTimer.current = null }
  }
  function pollRealStage2(reportId: number): Promise<void> {
    stopReportProgress2()
    return new Promise((resolve) => {
      reportProgressTimer.current = window.setInterval(async () => {
        try {
          const job = await getParseJob(reportId)
          const info = REPORT_STAGE_MAP[job.stage] || { pct: 10, label: '上传文件' }
          setReportProgress((p) => Math.max(p, info.pct))
          setReportStageLabel(info.label)
          if (job.stage === 'awaiting_review' || job.stage === 'failed' || job.status === 'failed' || job.status === 'awaiting_review') {
            stopReportProgress2()
            resolve()
          }
        } catch { /* 忽略单次轮询失败 */ }
      }, 600)
    })
  }

  // 从外部跳转进来的定位（如时间线「去健康记录管理」）：只在「首次/新 focus」时生效一次。
  // 用 ref 追踪当前选中（避免 refresh 里闭包拿到旧 state 把选中覆盖回第一条）；之后用户点了别的记录，
  // 保存后的 reload/refresh 不得再把选中拉回 focus（之前的 bug）。
  const appliedFocusRef = useRef<number | null>(null)
  const selectedIdRef = useRef<number | null>(null)
  const reqSeqRef = useRef(0)
  const filtersRef = useRef({ member: 0, kind: '', q: '' })
  filtersRef.current = { member: filterMember, kind: filterKind, q }
  useEffect(() => { selectedIdRef.current = selectedId }, [selectedId])

  async function refresh() {
    const mySeq = ++reqSeqRef.current
    setLoading(true); setErr('')
    try {
      // 外部跳转定位：带着 focus_id 请求，后端按同一排序算好所在页并直接返回该页
      // 定位后列表仍按原排序/筛选返回，只是 page 以 focus 所在页为准
      const fid = focusRecordId
      const focus = !creating && fid && appliedFocusRef.current !== fid ? fid : null
      const f = filtersRef.current
      const res = await listHealthRecordsPage({
        member_id: f.member || undefined,
        kind: f.kind || undefined,
        q: f.q.trim() || undefined,
        page: pageNo,
        page_size: pageSize,
        focus_id: focus ?? undefined,
      })
      if (mySeq !== reqSeqRef.current) return  // 已有更新的请求发出，丢弃过期响应（避免定位被并发请求覆盖）
      setPage(res)
      const rows = res.items
      setRecords(rows)
      if (focus != null) appliedFocusRef.current = focus
      // 页码以接口返回为准（focus 定位所在页 / 越界被 clamp）
      setPageNo(res.page)
      const cur = selectedIdRef.current
      if (focus != null && res.focus_found && rows.some((r) => r.id === focus)) {
        // 外部跳转定位：只消费一次（之后用户自己点的记录不受影响）
        selectedIdRef.current = focus
        setSelectedId(focus)
      } else if (cur != null && rows.some((r) => r.id === cur)) { /* keep */ }
      else if (cur != null && !rows.some((r) => r.id === cur)) {
        // 选中记录不在当前页（翻页/筛选后）：清空右栏，避免左右不一致
        selectedIdRef.current = null
        setSelectedId(null)
        setDetail(null)
      } else if (rows.length && cur == null) {
        selectedIdRef.current = rows[0].id
        setSelectedId(rows[0].id)
      }
    } catch (e) { if (mySeq === reqSeqRef.current) setErr((e as Error).message) } finally { if (mySeq === reqSeqRef.current) setLoading(false) }
  }

  // 筛选条件变化 → 回到第 1 页重新查询（后端分页，前端只渲染）
  const filterKey = `${filterMember}|${filterKind}|${q}`
  const lastFilterKeyRef = useRef(filterKey)
  useEffect(() => {
    if (lastFilterKeyRef.current === filterKey) return
    lastFilterKeyRef.current = filterKey
    setPageNo(1)
  }, [filterKey])
  // pageNo 由 refresh 按接口返回同步：翻页/筛选/focus 变化触发一次刷新（refresh 内部统一发请求）
  useEffect(() => { void refresh() }, [pageNo, pageSize, filterKey, focusRecordId])

  // 选中 → 载入详情 + 填充主表草稿
  useEffect(() => {
    if (!selectedId) { setDetail(null); return }
    void loadDetail(selectedId)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selectedId])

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
    setMHospital(d.hospital || '')
    setMSickSym(d.symptoms || ''); setMHosp(!!d.is_hospitalized)
    setMHospStart(d.hospital_start_date || ''); setMHospEnd(d.hospital_end_date || '')
    setEditingMed(null); setAddingMed(false); setEditingProc(null); setAddingProc(false)
  }

  async function reload() {
    if (!selectedId) return
    await loadDetail(selectedId)
    await refresh()
    onChanged()
  }

  async function saveMeasure(data: MeasureSubmitData): Promise<boolean> {
    if (!detail) return false
    setErr(''); setBusy(true)
    try {
      await saveMeasurements({ member_id: detail.member_id, record_id: detail.id, measured_at: data.measured_at, items: data.items })
      await reload()
      setNotice('已保存体检测量')
      return true
    } catch (e) { setErr((e as Error).message); return false } finally { setBusy(false) }
  }

  async function changeMeasureValue(obsId: number, value: string): Promise<boolean> {
    setErr(''); setBusy(true)
    try {
      await updateMeasurement(obsId, value)
      await reload()
      setNotice('已修改测量数值')
      return true
    } catch (e) { setErr((e as Error).message); return false } finally { setBusy(false) }
  }

  async function removeMeasure(obsId: number): Promise<boolean> {
    setErr(''); setBusy(true)
    try {
      await deleteMeasurement(obsId)
      await reload()
      setNotice('已删除测量项')
      return true
    } catch (e) { setErr((e as Error).message); return false } finally { setBusy(false) }
  }

  async function saveMeta() {
    if (!detail) return
    // 前端先校验：开始/结束日期都不能晚于今天，结束日期不能早于开始日期
    const today = localTodayStr()
    if (mStart && mStart > today) { setErr('开始日期不能晚于今天'); return }
    if (detail.kind === 'sick' && mEnd && mEnd > today) { setErr('结束日期不能晚于今天'); return }
    if (detail.kind === 'sick' && mEnd && mStart && mEnd < mStart) { setErr('结束日期不能早于开始日期'); return }
    // 勾选住院：医院 + 住院开始日期必填；住院结束日期选填（空=仍在住院），且不能晚于今天、不能早于住院开始
    if (detail.kind === 'sick' && mHosp) {
      if (!mHospital.trim()) { setErr('勾选了住院，请填写医院名称'); return }
      if (!mHospStart) { setErr('勾选了住院，请填写住院开始日期'); return }
      if (mHospStart > today) { setErr('住院开始日期不能晚于今天'); return }
      if (mHospEnd && mHospEnd > today) { setErr('住院结束日期不能晚于今天'); return }
      if (mHospEnd && mHospEnd < mHospStart) { setErr('住院结束日期不能早于住院开始日期'); return }
    }
    setSavingMeta(true); setErr(''); setNotice('')
    try {
      await updateHealthRecord(detail.id, {
        title: mTitle.trim() || (detail.kind === 'sick' ? '日常生病' : detail.kind === 'checkup' ? '常规体检' : ''),
        symptoms: detail.kind === 'checkup' ? '' : mSickSym.trim(),
        hospital: mHospital.trim(),
        start_date: mStart || null,
        // 生病：填了结束日期 = 已结束，留空 = 进行中（不再单独勾选「已结束」）；体检固定为体检日期，长期性疾病不设结束日期
        end_date: detail.kind === 'sick' ? (mEnd || null) : detail.kind === 'checkup' ? (mStart || null) : null,
        end_status: detail.kind === 'sick' ? (mEnd ? 'ended_dated' : 'ongoing') : detail.kind === 'chronic' ? 'ongoing' : 'ended_dated',
        is_hospitalized: detail.kind === 'sick' ? mHosp : false,
        hospital_start_date: detail.kind === 'sick' && mHosp ? (mHospStart || null) : null,
        hospital_end_date: detail.kind === 'sick' && mHosp ? (mHospEnd || null) : null,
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
      const _t = localTodayStr()
      if (newDate && newDate > _t) { setErr('日期不能晚于今天'); return }
      if (newKind !== 'chronic' && newEnd && newEnd > _t) { setErr('结束日期不能晚于今天'); return }
      if (newKind !== 'chronic' && newEnd && newDate && newEnd < newDate) { setErr('结束日期不能早于开始日期'); return }
      if (newKind === 'sick' && newHosp) {
        if (!newHospital.trim()) { setErr('勾选了住院，请填写医院名称'); return }
        if (!newHospStart) { setErr('勾选了住院，请填写住院开始日期'); return }
        if (newHospStart > _t) { setErr('住院开始日期不能晚于今天'); return }
        if (newHospEnd && newHospEnd > _t) { setErr('住院结束日期不能晚于今天'); return }
        if (newHospEnd && newHospEnd < newHospStart) { setErr('住院结束日期不能早于住院开始日期'); return }
      }
      const rec = await createHealthRecord({
        member_id: newMember, kind: newKind,
        title: newTitle.trim() || (newKind === 'sick' ? '日常生病' : newKind === 'checkup' ? '常规体检' : ''),
        symptoms: newKind === 'checkup' ? '' : newSym.trim(),
        hospital: newHospital.trim(),
        start_date: newDate || null,
        end_date: newKind === 'sick' ? (newEnd || null) : newKind === 'checkup' ? (newDate || null) : null,
        end_status: newKind === 'sick' ? (newEnd ? 'ended_dated' : 'ongoing') : newKind === 'checkup' ? 'ended_dated' : 'ongoing',
        is_hospitalized: newKind === 'sick' ? newHosp : false,
        hospital_start_date: newKind === 'sick' && newHosp ? (newHospStart || null) : null,
        hospital_end_date: newKind === 'sick' && newHosp ? (newHospEnd || null) : null,
      })
      setCreating(false)
      resetNewForm()
      await refresh(); setSelectedId(rec.id)
      setNotice('已新建健康记录'); onChanged()
    } catch (e) { setErr((e as Error).message) } finally { setBusy(false) }
  }

  async function removeRecord(id: number) {
    setSysModal({
      kind: 'confirm', title: '删除健康记录', danger: true, confirmText: '删除',
      message: '确认删除这条健康记录？\n它的用药/手术会一并删除；报告会保留在「报告校对」但解绑；这条记录下的体检测量也会一并删除。此操作不可恢复。',
      onConfirm: () => { void removeRecordConfirmed(id) },
    })
  }

  async function removeRecordConfirmed(id: number) {
    setBusy(true); setErr('')
    try {
      await deleteHealthRecord(id)
      setNotice('健康记录已删除'); setSelectedId(null); setDetail(null)
      await refresh(); onChanged()
    } catch (e) { setErr((e as Error).message) } finally { setBusy(false) }
  }

  // ── 用药 ──
  function startEditMed(m: { id: number; name: string; dose: string; freq: string; days?: number | null; start_date?: string | null; end_date?: string | null; status: string; stop_reason?: string; source?: string }) {
    setEditingProc(null); setAddingMed(false); setEditingMed(m.id)
    setMedDraft({ name: m.name, dose: m.dose || '', freq: m.freq || '', start_date: m.start_date || '', end_date: m.end_date || '', status: m.status || 'ongoing', stop_reason: m.stop_reason || '', source: m.source || '' })
  }
  async function saveMedEdit(id: number) {
    const _t = localTodayStr()
    if (medDraft.start_date && medDraft.start_date > _t) { setErr('吃药开始日期不能晚于今天'); return }
    if (medDraft.end_date && medDraft.end_date > _t) { setErr('结束日期不能晚于今天'); return }
    if (medDraft.start_date && medDraft.end_date && medDraft.end_date < medDraft.start_date) { setErr('结束日期不能早于开始日期'); return }
    setBusy(true); setErr('')
    try {
      await updateMedication(id, {
        name: medDraft.name.trim(), dose: medDraft.dose.trim(),
        freq: medDraft.freq.trim(),
        start_date: medDraft.start_date || null,
        end_date: medDraft.end_date || null,
        source: medDraft.source || 'manual',
        // v0.3.1：状态不手改（由日期推导）；要提前结束用列表上的按钮
      } as never)
      setEditingMed(null); setNotice('用药已更新'); await reload()
    } catch (e) { setErr((e as Error).message) } finally { setBusy(false) }
  }
  async function addMed() {
    if (!detail) return
    if (!medNew.name.trim()) { setErr('请填写药名'); return }
    const _mt = localTodayStr()
    if (medNew.start_date && medNew.start_date > _mt) { setErr('吃药开始日期不能晚于今天'); return }
    if (medNew.end_date && medNew.end_date > _mt) { setErr('结束日期不能晚于今天'); return }
    if (medNew.start_date && medNew.end_date && medNew.end_date < medNew.start_date) { setErr('结束日期不能早于开始日期'); return }
    setBusy(true); setErr('')
    try {
      await createMedication({
        member_id: detail.member_id, name: medNew.name.trim(), dose: medNew.dose.trim(),
        freq: medNew.freq.trim(),
        // v0.3.1：用药自己的起止日期（开始默认带出健康记录开始日期，可单独改；结束留空=还在吃）
        start_date: medNew.start_date || detail.start_date || null,
        end_date: medNew.end_date || null,
        source: medNew.source || undefined,
        record_id: detail.id,
      } as never)
      setAddingMed(false); setMedNew({ name: '', dose: '', freq: '', start_date: '', end_date: '', status: 'ongoing', source: '' }); setNotice('用药已添加'); await reload()
    } catch (e) { setErr((e as Error).message) } finally { setBusy(false) }
  }
  /** ① 选择文件（只暂存，不上传）——避免选完就自动上传误操作 */
  function pickReportFile(f: File | null) {
    if (!f) return
    setErr(''); setNotice('')
    setReportFile(f)
  }
  function clearReportFile() {
    if (uploadingReport) return
    setReportFile(null); setErr(''); setReportProgress(0); setReportStageLabel('上传文件')
  }
  /** ② 确认上传：异步解析（进度条 + 真实 stage）→ 解析完成 → 关联到当前健康记录 */
  async function confirmUploadReport() {
    if (!reportFile || !detail || uploadingReport) return
    setUploadingReport(true); setErr(''); setNotice(''); setReportProgress(6); setReportStageLabel('上传文件')
    try {
      const started = await previewReportAsync(detail.member_id, reportFile)
      await pollRealStage2(started.report_id)
      setReportProgress(100)
      // 解析（并自动确认默认可信字段）后，把报告挂到这条健康记录下
      await attachReportToRecord(detail.id, started.report_id)
      setNotice('报告已上传并归到这条健康记录（可到「报告校对」查看或校对）')
      setReportFile(null); setReportProgress(0); setReportStageLabel('上传文件')
      await reload()
      onChanged()
    } catch (e) {
      setErr(`解析失败：${(e as Error).message}`)
    } finally {
      stopReportProgress2(); setReportStageLabel(''); setUploadingReport(false)
    }
  }

  async function delMed(id: number) {
    setSysModal({
      kind: 'confirm', title: '删除用药记录', danger: true, confirmText: '删除',
      message: '确认删除这条用药记录？',
      onConfirm: () => { void delMedConfirmed(id) },
    })
  }

  async function delMedConfirmed(id: number) {
    setBusy(true); setErr('')
    try { await deleteMedication(id); setNotice('用药已删除'); await reload() }
    catch (e) { setErr((e as Error).message) } finally { setBusy(false) }
  }
  async function stopMed(id: number) {
    setBusy(true); setErr('')
    try { await stopMedication(id, '提前停药', 'stopped'); setNotice('已停药，结束日期设为今天'); await reload() }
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
        hospital: procNew.hospital.trim(), approach: procNew.approach.trim(),
        doctor: procNew.doctor.trim(), note: procNew.note.trim(),
      })
      setAddingProc(false); setProcNew({ name: '', procedure_date: new Date().toISOString().slice(0, 10), hospital: '', approach: '', doctor: '', note: '' })
      setNotice('手术记录已添加'); await reload()
    } catch (e) { setErr((e as Error).message) } finally { setBusy(false) }
  }
  async function delProc(id: number) {
    if (!detail) return
    setSysModal({
      kind: 'confirm', title: '删除手术记录', danger: true, confirmText: '删除',
      message: '确认删除这条手术记录？',
      onConfirm: () => { void delProcConfirmed(id) },
    })
  }

  async function delProcConfirmed(id: number) {
    if (!detail) return
    setBusy(true); setErr('')
    try { await deleteProcedure(detail.id, id); setNotice('手术记录已删除'); await reload() }
    catch (e) { setErr((e as Error).message) } finally { setBusy(false) }
  }

  /** 打开新建表单时重置全部字段（默认带今天；名称留空聚焦） */
  function resetNewForm() {
    setNewTitle(''); setNewEnd(''); setNewSym(''); setNewHospital('')
    setNewHosp(false); setNewHospStart(''); setNewHospEnd('')
    setNewDate(localTodayStr())
  }

  // ── 报告：只查看/解绑，不在这里删 ──
  async function detach(repId: number) {
    if (!detail) return
    setSysModal({
      kind: 'confirm', title: '移出报告',
      message: '把这份报告从这条健康记录移出？\n报告本身仍保留在「报告校对」，可以再挂到其它记录。',
      onConfirm: () => { void detachConfirmed(repId) },
    })
  }

  async function detachConfirmed(repId: number) {
    if (!detail) return
    setBusy(true); setErr('')
    try { await detachReportFromRecord(detail.id, repId); setNotice('报告已解绑，仍保留在报告校对'); await reload() }
    catch (e) { setErr((e as Error).message) } finally { setBusy(false) }
  }

  // 表格时间列：时间段两行上下对齐（起 / 止），单日期一行
  function whenCell(r: HealthRecord): ReactNode {
    const start = r.start_date || ''
    if (r.kind === 'chronic') return <><span className="hr-when-l">{start || '—'}</span><span className="hr-when-s">起 · 长期</span></>
    if (r.kind === 'sick') {
      if (r.end_date && r.end_date !== start) return <><span className="hr-when-l">{start}</span><span className="hr-when-s">{r.end_date}</span></>
      if (r.end_status === 'ongoing') return <><span className="hr-when-l">{start || '—'}</span><span className="hr-when-s">至今</span></>
      return <><span className="hr-when-l">{start || '—'}</span><span className="hr-when-s">起</span></>
    }
    return <span className="hr-when-l">{start || '—'}</span>
  }

  const memberName = useMemo(() => {
    const map = new Map(members.map((m) => [m.id, m.name]))
    return (id: number) => map.get(id) ?? `成员 ${id}`
  }, [members])

  return <>
    <div className="page-head">
      <div><h1 className="page-title">健康记录</h1><p className="page-sub">集中查看和管理每次生病、体检的资料（报告 / 用药 / 手术），可新增、修改、删除</p></div>
      <span className="spacer" />
      <button className="btn sm accent" onClick={() => {
        resetNewForm(); setNewKind('sick'); setNewMember(filterMember || members[0]?.id || 0)
        setCreating(true); setSelectedId(null); setDetail(null)
      }}>＋ 增加健康记录</button>
    </div>
    {notice && <div className="notice-ok">{notice}</div>}
    {err && <div className="error">{err}</div>}

    <div className="fu-toolbar">
      <div className="fm-search" style={{ minWidth: 280 }}>
        <span className="ic"><svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round"><circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/></svg></span>
        <input className="field" value={q} onChange={(e) => setQ(e.target.value)} placeholder="搜索名称 / 医院 / 症状" aria-label="搜索健康记录" />
      </div>
      <select className="field" style={{ minWidth: 130 }} value={filterMember} onChange={(e) => setFilterMember(Number(e.target.value))} aria-label="成员筛选">
        <option value={0}>全部成员</option>
        {members.map((m) => <option key={m.id} value={m.id}>{m.name}</option>)}
      </select>
      <select className="field" style={{ minWidth: 130 }} value={filterKind} onChange={(e) => setFilterKind(e.target.value)} aria-label="类型筛选">
        <option value="">全部类型</option>
        <option value="sick">日常生病</option>
        <option value="checkup">常规体检</option>
        <option value="chronic">长期疾病</option>
      </select>
      <span className="spacer" />
      <span className="fu-tab-count">共 <b>{page?.total ?? 0}</b> 条</span>
    </div>

    <div className="hdm-layout">
      {/* ── 左：记录表格（后端分页；整页滚动时吸顶） ── */}
      <div className="hdm-left">
        <div className="card fu-table-card">
          <div className="table-scroll">
            <table className="fu-table hdm-table" id="hdm-table">
              <colgroup>
                <col style={{ width: 102 }} />
                <col style={{ width: 'auto' }} />
                <col style={{ width: 76 }} />
                <col style={{ width: 60 }} />
                <col style={{ width: 56 }} />
              </colgroup>
              <thead>
                <tr><th>时间</th><th>名称</th><th>类型</th><th>成员</th><th>操作</th></tr>
              </thead>
              <tbody>
                {records.map((r) => <tr key={r.id} className={selectedId === r.id ? 'sel' : ''} onClick={() => { selectedIdRef.current = r.id; setSelectedId(r.id); setNotice('') }}>
                  <td><span className="hr-when">{whenCell(r)}</span></td>
                  <td><span className="hr-title">{r.title || KIND_LABEL[r.kind] || '健康记录'}</span><span className="hr-sub">{[r.hospital, r.symptoms].filter(Boolean).join(' · ') || '—'}</span></td>
                  <td><span className={`tag ${r.kind === 'checkup' ? 'accent' : r.kind === 'chronic' ? 'warn' : ''}`}>{KIND_LABEL[r.kind] || r.kind}</span></td>
                  <td><span className="hr-who">{r.member_name || memberName(r.member_id)}</span></td>
                  <td><div className="fu-ops"><button className="btn xs danger" disabled={busy} onClick={(e) => { e.stopPropagation(); void removeRecord(r.id) }}>删除</button></div></td>
                </tr>)}
                {loading && records.length === 0 && <tr><td colSpan={5}><div className="fu-empty">加载中…</div></td></tr>}
                {!loading && page && records.length === 0 && <tr><td colSpan={5}><div className="fu-empty"><b>没有符合条件的健康记录</b>换一个成员 / 类型 / 关键词，或点右上角「增加健康记录」</div></td></tr>}
              </tbody>
            </table>
          </div>
          <div className="fu-pager">
            <span className="fu-total">共 <b>{page?.total ?? 0}</b> 条 · 第 {page?.page ?? 1} / {page?.pages ?? 1} 页</span>
            <span className="spacer" />
            <div className="fu-pages">
              <span className="fu-size">每页 <select value={pageSize} onChange={(e) => { setPageSize(Number(e.target.value)); setPageNo(1) }}>{[8, 20, 50].map((n) => <option key={n} value={n}>{n}</option>)}</select> 条</span>
              <button className="pg" onClick={() => setPageNo((p) => Math.max(1, p - 1))} disabled={(page?.page ?? 1) <= 1} aria-label="上一页">‹</button>
              {(() => {
                const pages = page?.pages ?? 1
                const pg = page?.page ?? 1
                const nums: (number | '…')[] = []
                if (pages <= 7) { for (let i = 1; i <= pages; i++) nums.push(i) }
                else {
                  nums.push(1)
                  if (pg > 3) nums.push('…')
                  for (let i = Math.max(2, pg - 1); i <= Math.min(pages - 1, pg + 1); i++) nums.push(i)
                  if (pg < pages - 2) nums.push('…')
                  nums.push(pages)
                }
                return nums.map((n, i) => n === '…'
                  ? <span key={`d-${i}`} className="pg-dots">…</span>
                  : <button key={n} className={`pg ${n === pg ? 'on' : ''}`} onClick={() => setPageNo(n)}>{n}</button>)
              })()}
              <button className="pg" onClick={() => setPageNo((p) => Math.min(page?.pages ?? 1, p + 1))} disabled={(page?.page ?? 1) >= (page?.pages ?? 1)} aria-label="下一页">›</button>
            </div>
          </div>
        </div>
      </div>

      {/* ── 右：详情工作区 ── */}
      <section className="hdm-main">
        {!selectedId && !creating && <div className="card"><p className="muted" style={{ margin: 0 }}>在左侧选一条健康记录开始编辑。</p></div>}
        {selectedId && detail && dLoading && <div className="card"><p className="muted" style={{ margin: 0 }}>加载中…</p></div>}
        {selectedId && detail && !dLoading && <>
          <div className="card hdm-hero">
            <div className="hdm-hero-head">
              <div className="hdm-hero-title">
                <span className={`hdm-tag k-${detail.kind}`}>{KIND_LABEL[detail.kind] || detail.kind}</span>
                <h2>{detail.title}</h2>
                <span className="hdm-hero-member">{memberName(detail.member_id)}</span>
              </div>
              <div className="hdm-hero-tags">
                {detail.kind === 'sick' && <span className={`tag ${detail.end_status === 'ongoing' ? 'warn' : ''}`}>{detail.end_date ? `已结束 ${detail.end_date}` : '进行中'}</span>}
                {detail.kind === 'chronic' && <span className="tag accent">长期 · 持续中</span>}
                {detail.kind === 'checkup' && <span className="tag">体检</span>}
                {detail.is_hospitalized && <span className="tag neg">住院{detail.hospital_start_date ? ` ${detail.hospital_start_date}${detail.hospital_end_date ? `~${detail.hospital_end_date}` : ' 起'}` : ''}</span>}
              </div>
            </div>
            <div className="hdm-meta">
              {detail.kind === 'sick' && <div className="hdm-grid2">
                <div className="hr-field"><label>名称</label><input className="hr-input" value={mTitle} onChange={(e) => setMTitle(e.target.value)} /></div>
                <div className="hr-field"><label>开始日期</label><input className="hr-input" type="date" value={mStart} onChange={(e) => setMStart(e.target.value)} /></div>
                <div className="hr-field"><label>结束日期（选填）</label><input className="hr-input" type="date" value={mEnd} onChange={(e) => setMEnd(e.target.value)} /></div>
                <div className="hr-field"><label>备注 / 症状（选填）</label><input className="hr-input" value={mSickSym} onChange={(e) => setMSickSym(e.target.value)} /></div>
              </div>}
              {detail.kind !== 'sick' && <div className="hdm-grid2">
                <div className="hr-field"><label>名称</label><input className="hr-input" value={mTitle} onChange={(e) => setMTitle(e.target.value)} /></div>
                <div className="hr-field"><label>{detail.kind === 'checkup' ? '体检日期' : '开始管理日'}</label><input className="hr-input" type="date" value={mStart} onChange={(e) => setMStart(e.target.value)} /></div>
                <div className="hr-field"><label>{detail.kind === 'checkup' ? '机构（选填）' : '医院（选填）'}</label><input className="hr-input" value={mHospital} onChange={(e) => setMHospital(e.target.value)} /></div>
                {detail.kind === 'chronic' && <div className="hr-field"><label>备注 / 症状（选填）</label><input className="hr-input" value={mSickSym} onChange={(e) => setMSickSym(e.target.value)} /></div>}
              </div>}
              {detail.kind === 'sick' && <div className="hdm-hosp-row">
                <div className="hr-field"><label>{mHosp ? '医院（必填）' : '医院（选填）'}</label><input className="hr-input" value={mHospital} onChange={(e) => setMHospital(e.target.value)} placeholder={mHosp ? '如 武汉协和医院' : ''} /></div>
                <label className="hdm-hosp-inline">
                  <input type="checkbox" checked={mHosp} onChange={(e) => setMHosp(e.target.checked)} />
                  <b>住院</b>
                </label>
              </div>}
              {detail.kind === 'sick' && mHosp && <div className="hdm-hosp-panel">
                <div className="hdm-grid2">
                  <div className="hr-field"><label>住院开始日期（必填）</label><input className="hr-input" type="date" value={mHospStart} onChange={(e) => setMHospStart(e.target.value)} /></div>
                  <div className="hr-field"><label>住院结束日期（选填）</label><input className="hr-input" type="date" value={mHospEnd} onChange={(e) => setMHospEnd(e.target.value)} /></div>
                </div>
              </div>}

            </div>
            <div className="hdm-actions">
              <button className="btn sm accent" disabled={savingMeta} onClick={() => void saveMeta()}>{savingMeta ? '保存中…' : '保存修改'}</button>
            </div>
          </div>

          <div className="card">
            <div className="card-head"><h2 className="card-title">报告</h2><span className="hdm-num">{(detail.reports || []).length}</span><span className="spacer" />
              <input ref={reportFileRef} type="file" accept="image/*,application/pdf" style={{ display: 'none' }}
                onChange={(e) => { const f = e.target.files?.[0] ?? null; e.target.value = ''; pickReportFile(f) }} />
              {!reportFile && <button className="btn sm" disabled={busy || uploadingReport} onClick={() => reportFileRef.current?.click()}>＋ 添加报告</button>}
            </div>
            {(detail.reports || []).length === 0 && !reportFile && <p className="muted" style={{ margin: 0 }}>这条记录下没有报告。点右上角「＋ 添加报告」上传这份报告（PDF / 照片）。</p>}
            {reportFile && <div className="hdm-sub">
              <span className="grow"><span className="row-title">{reportFile.name}</span><span className="row-sub">PDF / 照片 · 选择后点 ✓ 确认上传并解析</span></span>
              <div className="hr-fileops" style={{ margin: 0 }}>
                <button className="hr-opbtn" title="删除" aria-label="删除" disabled={uploadingReport} onClick={clearReportFile}>✕</button>
                <button className="hr-opbtn" title="重新上传" aria-label="重新上传" disabled={uploadingReport} onClick={() => reportFileRef.current?.click()}>↻</button>
                <button className="hr-opbtn accent" title="确认上传" aria-label="确认上传" disabled={uploadingReport} onClick={() => void confirmUploadReport()}>✓</button>
                <span className="hr-mini">{uploadingReport ? '正在解析，请稍候…' : '确认上传后开始解析'}</span>
              </div>
            </div>}
            {uploadingReport && <div className="ck-progress" role="status" aria-live="polite">
              <div className="ck-progress-head">
                <span className="ck-progress-label">正在{reportStageLabel || '上传文件'}</span>
                <span className="ck-progress-pct num">{Math.round(reportProgress)}%</span>
              </div>
              <div className="ck-progress-track"><i style={{ width: `${reportProgress}%` }} /></div>
              <p className="hr-mini" style={{ margin: '6px 0 0' }}>解析完成后会自动归到这条健康记录</p>
            </div>}
            {(detail.reports || []).map((r) => <div className="hdm-sub" key={r.id}>
              <span className="grow"><span className="row-title">{r.report_type} · {r.original_name}</span><span className="row-sub">{r.report_date || '日期待确认'} · {r.hospital || '机构未填'}</span></span>
              <button className="btn sm" onClick={() => onViewReport(r.id)}>查看原件</button>
              {r.parse_status !== 'indexed' && <button className="btn sm accent" onClick={() => onGoProof(r.id)}>去校对</button>}
              <button className="btn sm" disabled={busy} onClick={() => void detach(r.id)} title="移出这条记录，报告仍保留在报告校对">解绑</button>
            </div>)}
            <p className="hr-mini" style={{ margin: '8px 0 0' }}>报告若不需再算这条记录，可「解绑」；删单份报告请到「报告校对」。</p>
          </div>

          {(detail.kind === 'checkup' || detail.kind === 'sick') && <MeasurementsCard
            measurements={(detail.measurements || []).map((m) => ({
              id: m.id, item_code: m.item_code, item_name: m.item_name,
              value_raw: m.value_raw, value_num: m.value_num, unit: m.unit, measured_at: m.measured_at,
            }))}
            date={detail.start_date || ''}
            dateEditable={detail.kind === 'sick'}
            fixedDate={detail.kind === 'checkup'}
            onSave={saveMeasure}
            onUpdate={changeMeasureValue}
            onDelete={removeMeasure}
          />}

          {detail.kind !== 'checkup' && <div className="card">
            <div className="card-head"><h2 className="card-title">用药</h2><span className="hdm-num">{(detail.medications || []).length}</span><span className="spacer" /><button className="btn sm" onClick={() => { setAddingMed(!addingMed); setEditingMed(null); if (!addingMed) setMedNew({ name: '', dose: '', freq: '', start_date: detail.start_date || localTodayStr(), end_date: '', status: 'ongoing', source: '' }) }}>＋ 添加用药</button></div>
            {(detail.medications || []).length === 0 && !addingMed && <p className="muted" style={{ margin: 0 }}>这条记录下没有用药。</p>}
            {(detail.medications || []).map((m) => editingMed === m.id
              ? <div className="hdm-edit" key={m.id}>
                  <div className="hdm-grid6">
                    <div className="hr-field g2"><label>药名</label><input className="hr-input" value={medDraft.name} onChange={(e) => setMedDraft({ ...medDraft, name: e.target.value })} /></div>
                    <div className="hr-field"><label>剂量</label><input className="hr-input" value={medDraft.dose} onChange={(e) => setMedDraft({ ...medDraft, dose: e.target.value })} /></div>
                    <div className="hr-field"><label>频次</label><input className="hr-input" value={medDraft.freq} onChange={(e) => setMedDraft({ ...medDraft, freq: e.target.value })} /></div>
                    <div className="hr-field"><label>吃药开始日期</label><input className="hr-input" type="date" value={medDraft.start_date} onChange={(e) => setMedDraft({ ...medDraft, start_date: e.target.value })} /></div>
                    <div className="hr-field"><label>结束日期（选填）</label><input className="hr-input" type="date" value={medDraft.end_date} onChange={(e) => setMedDraft({ ...medDraft, end_date: e.target.value })} /></div>
                    <div className="hr-field"><label>来源</label><select className="hr-input" value={medDraft.source} onChange={(e) => setMedDraft({ ...medDraft, source: e.target.value })}><option value="">未填</option><option value="pharmacy">药店自购</option><option value="prescription">医生处方</option></select></div>
                  </div>
                  <div className="hdm-actions">
                    <button className="btn sm accent" disabled={busy} onClick={() => void saveMedEdit(m.id)}>保存</button>
                    <button className="btn sm" onClick={() => setEditingMed(null)}>取消</button>
                  </div>
                </div>
              : <div className="hdm-sub" key={m.id}>
                  <span className="grow"><span className="row-title">{m.name}</span><span className="row-sub">{m.dose || '—'} · {m.freq || '—'}{m.start_date ? ` · ${m.start_date.slice(5)}` : ''}{m.end_date ? `~${m.end_date.slice(5)}` : (m.start_date ? ' 起' : '')} · {medStatusLabel(m.status)}{m.source === 'prescription' ? ' · 医生处方' : m.source === 'pharmacy' ? ' · 药店自购' : ''}</span></span>
                  {m.photo_hash && <button className="btn sm" onClick={() => setPhotoUrl(`/api/medications/${m.id}/photo`)}>看出处照片</button>}
                  <button className="btn sm" onClick={() => startEditMed(m)}>编辑</button>
                  {m.status === 'ongoing' && <button className="btn sm" disabled={busy} onClick={() => void stopMed(m.id)} title="把结束日期设为今天（停药）">今天停药</button>}
                  <button className="btn sm danger" disabled={busy} onClick={() => void delMed(m.id)}>删除</button>
                </div>)}
            {addingMed && <div className="hdm-edit">
              <div className="hdm-grid6">
                <div className="hr-field g2"><label>药名</label><input className="hr-input" value={medNew.name} onChange={(e) => setMedNew({ ...medNew, name: e.target.value })} placeholder="如 头孢克洛干混悬剂" autoFocus /></div>
                <div className="hr-field"><label>剂量</label><input className="hr-input" value={medNew.dose} onChange={(e) => setMedNew({ ...medNew, dose: e.target.value })} /></div>
                <div className="hr-field"><label>频次</label><input className="hr-input" value={medNew.freq} onChange={(e) => setMedNew({ ...medNew, freq: e.target.value })} /></div>
                <div className="hr-field"><label>吃药开始日期</label><input className="hr-input" type="date" value={medNew.start_date} onChange={(e) => setMedNew({ ...medNew, start_date: e.target.value })} /></div>
                <div className="hr-field"><label>结束日期（选填）</label><input className="hr-input" type="date" value={medNew.end_date} onChange={(e) => setMedNew({ ...medNew, end_date: e.target.value })} /></div>
                <div className="hr-field"><label>来源</label><select className="hr-input" value={medNew.source} onChange={(e) => setMedNew({ ...medNew, source: e.target.value })}><option value="">未填</option><option value="pharmacy">药店自购</option><option value="prescription">医生处方</option></select></div>
              </div>
              <div className="hdm-actions"><button className="btn sm accent" disabled={busy} onClick={() => void addMed()}>确定添加</button><button className="btn sm" onClick={() => setAddingMed(false)}>取消</button></div>
            </div>}
          </div>}

          {detail.kind !== 'checkup' && <div className="card">
            <div className="card-head"><h2 className="card-title">手术</h2><span className="hdm-num">{(detail.procedures || []).length}</span><span className="spacer" /><button className="btn sm" onClick={() => { setAddingProc(!addingProc); setEditingProc(null) }}>＋ 添加手术</button></div>
            {(detail.procedures || []).length === 0 && !addingProc && <p className="muted" style={{ margin: 0 }}>这条记录下没有手术。</p>}
            {(detail.procedures || []).map((p) => editingProc === p.id
              ? <div className="hdm-edit" key={p.id}>
                  <div className="hdm-grid2">
                    <div className="hr-field"><label>手术名称</label><input className="hr-input" value={procDraft.name} onChange={(e) => setProcDraft({ ...procDraft, name: e.target.value })} /></div>
                    <div className="hr-field"><label>手术日期</label><input className="hr-input" type="date" value={procDraft.procedure_date} onChange={(e) => setProcDraft({ ...procDraft, procedure_date: e.target.value })} /></div>
                  </div>
                  <div className="hdm-grid2">
                    <div className="hr-field"><label>医院</label><input className="hr-input" value={procDraft.hospital} onChange={(e) => setProcDraft({ ...procDraft, hospital: e.target.value })} /></div>
                    <div className="hr-field"><label>术式</label><input className="hr-input" value={procDraft.approach} onChange={(e) => setProcDraft({ ...procDraft, approach: e.target.value })} /></div>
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
              <div className="hdm-grid2">
                <div className="hr-field"><label>手术名称</label><input className="hr-input" value={procNew.name} onChange={(e) => setProcNew({ ...procNew, name: e.target.value })} placeholder="如 阑尾切除术" autoFocus /></div>
                <div className="hr-field"><label>手术日期</label><input className="hr-input" type="date" value={procNew.procedure_date} onChange={(e) => setProcNew({ ...procNew, procedure_date: e.target.value })} /></div>
              </div>
              <div className="hdm-grid2">
                <div className="hr-field"><label>医院</label><input className="hr-input" value={procNew.hospital} onChange={(e) => setProcNew({ ...procNew, hospital: e.target.value })} placeholder="如 市第一人民医院" /></div>
                <div className="hr-field"><label>术式</label><input className="hr-input" value={procNew.approach} onChange={(e) => setProcNew({ ...procNew, approach: e.target.value })} placeholder="如 腹腔镜" /></div>
                <div className="hr-field"><label>医生（选填）</label><input className="hr-input" value={procNew.doctor} onChange={(e) => setProcNew({ ...procNew, doctor: e.target.value })} placeholder="如 张医生" /></div>
                <div className="hr-field"><label>备注（选填）</label><input className="hr-input" value={procNew.note} onChange={(e) => setProcNew({ ...procNew, note: e.target.value })} placeholder="麻醉方式 / 恢复情况…" /></div>
              </div>
              <div className="hdm-actions"><button className="btn sm accent" disabled={busy} onClick={() => void addProc()}>确定添加</button><button className="btn sm" onClick={() => setAddingProc(false)}>取消</button></div>
            </div>}
          </div>}
        </>}

        {creating && <div className="card hdm-new">
          <div className="card-head"><h2 className="card-title">新建健康记录</h2><span className="muted" style={{ fontSize: 12 }}>字段与编辑表单一致</span><span className="spacer" /><button className="btn sm" onClick={() => setCreating(false)}>取消</button></div>
          <div className="hdm-kinds">
            <button className={`hdm-kind ${newKind === 'sick' ? 'on' : ''}`} onClick={() => setNewKind('sick')}><b>日常生病</b><i>感冒发烧、肠胃不适…</i></button>
            <button className={`hdm-kind ${newKind === 'checkup' ? 'on' : ''}`} onClick={() => setNewKind('checkup')}><b>常规体检</b><i>年度体检、入职体检…</i></button>
            <button className={`hdm-kind ${newKind === 'chronic' ? 'on' : ''}`} onClick={() => setNewKind('chronic')}><b>长期性疾病</b><i>高血压、糖尿病…</i></button>
          </div>
          {newKind === 'sick' && <>
            <div className="hdm-grid2">
              <div className="hr-field"><label>名称</label><input className="hr-input" value={newTitle} onChange={(e) => setNewTitle(e.target.value)} placeholder="如 急性咽炎 / 发烧 / 腹痛" autoFocus /></div>
              <div className="hr-field"><label>开始日期</label><input className="hr-input" type="date" value={newDate} onChange={(e) => setNewDate(e.target.value)} /></div>
              <div className="hr-field"><label>结束日期（选填）</label><input className="hr-input" type="date" value={newEnd} onChange={(e) => setNewEnd(e.target.value)} /></div>
              <div className="hr-field"><label>备注 / 症状（选填）</label><input className="hr-input" value={newSym} onChange={(e) => setNewSym(e.target.value)} placeholder="喉咙痛、低烧" /></div>
            </div>
            <div className="hdm-hosp-row">
              <div className="hr-field"><label>{newHosp ? '医院（必填）' : '医院（选填）'}</label><input className="hr-input" value={newHospital} onChange={(e) => setNewHospital(e.target.value)} placeholder={newHosp ? '如 武汉协和医院' : ''} /></div>
              <label className="hdm-hosp-inline">
                <input type="checkbox" checked={newHosp} onChange={(e) => setNewHosp(e.target.checked)} />
                <b>住院</b>
              </label>
            </div>
            {newHosp && <div className="hdm-hosp-panel">
              <div className="hdm-grid2">
                <div className="hr-field"><label>住院开始日期（必填）</label><input className="hr-input" type="date" value={newHospStart} onChange={(e) => setNewHospStart(e.target.value)} /></div>
                <div className="hr-field"><label>住院结束日期（选填）</label><input className="hr-input" type="date" value={newHospEnd} onChange={(e) => setNewHospEnd(e.target.value)} /></div>
              </div>
            </div>}
          </>}
          {newKind !== 'sick' && <div className="hdm-grid2">
            <div className="hr-field"><label>{newKind === 'checkup' ? '体检名称' : '长期性疾病名称'}</label><input className="hr-input" value={newTitle} onChange={(e) => setNewTitle(e.target.value)} placeholder={newKind === 'checkup' ? '如 年度体检 / 入职体检' : '如 高血压 / 糖尿病'} autoFocus /></div>
            <div className="hr-field"><label>{newKind === 'checkup' ? '体检日期' : '开始管理日'}</label><input className="hr-input" type="date" value={newDate} onChange={(e) => setNewDate(e.target.value)} /></div>
            <div className="hr-field"><label>{newKind === 'checkup' ? '机构（选填）' : '医院（选填）'}</label><input className="hr-input" value={newHospital} onChange={(e) => setNewHospital(e.target.value)} placeholder={newKind === 'checkup' ? '如 仁和体检中心' : ''} /></div>
            {newKind === 'chronic' && <div className="hr-field"><label>备注 / 症状（选填）</label><input className="hr-input" value={newSym} onChange={(e) => setNewSym(e.target.value)} /></div>}
          </div>}
          <div className="hr-field" style={{ maxWidth: 220 }}><label>成员</label><select className="hr-input" value={newMember} onChange={(e) => setNewMember(Number(e.target.value))}>{members.map((m) => <option key={m.id} value={m.id}>{m.name}</option>)}</select></div>
          <div className="hdm-actions"><button className="btn sm accent" disabled={busy} onClick={() => void createRecord()}>创建</button><button className="btn sm" onClick={() => setCreating(false)}>取消</button></div>
        </div>}
      </section>
    </div>

    {photoExit.mounted && (photoUrl || photoLast) && <div className={`med-mask${photoExit.closing ? ' closing' : ''}`} role="dialog" aria-label="用药出处照片">
      <div className="med-modal" style={{ width: 'min(820px, 92vw)' }}>
        <div className="med-modal-head">
          <div><h2 className="card-title">用药出处照片</h2><p className="muted" style={{ fontSize: 12, margin: '2px 0 0' }}>拍照识别时保留的原图（FR-MED-5）</p></div>
          <button className="med-x" onClick={() => setPhotoUrl(null)} aria-label="关闭">×</button>
        </div>
        <div style={{ padding: '12px 18px 18px', overflow: 'auto' }}>
          <img src={photoUrl || photoLast || undefined} alt="用药出处照片" style={{ maxWidth: '100%', maxHeight: '70vh', display: 'block', margin: '0 auto', borderRadius: 8 }} onError={(e) => { (e.target as HTMLImageElement).style.display = 'none' }} />
        </div>
      </div>
    </div>}
    <ConfirmModal spec={sysModal} onClose={() => setSysModal(null)} />
  </>
}
