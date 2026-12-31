import { useEffect, useRef, useState } from 'react'
import { useExit } from '../hooks/useExit'
import ConfirmModal, { type SystemModalSpec } from './ConfirmModal'
import {
  attachReportToRecord,
  createHealthRecord,
  createMedicationsBatch,
  createMedication,
  createProcedure,
  listHealthRecords,
  updateHealthRecord,
  saveMeasurements,
  parseMedicationPhoto,
  previewReportAsync,
  getPreviewResult,
  getParseJob,
  type HealthRecord,
  type Member,
  type ReportPreview,
} from '../api'
import MeasurementsCard, { type MeasureSubmitData, type MeasurementItem } from './MeasurementsCard'
import { MEASURE_ITEMS } from '../api'

const MEASURE_ITEMS_LOOKUP: Record<string, { code: string; name: string; unit: string }> = Object.fromEntries(MEASURE_ITEMS.map((it) => [it.code, it]))

type Kind = 'sick' | 'checkup' | 'chronic'
type SubType = 'report' | 'medication' | 'surgery'

interface DraftMed {
  name: string
  dose: string
  freq: string
  start_date: string
  end_date: string
  status: string
  source: string
}

const EMPTY_MED: DraftMed = { name: '', dose: '', freq: '', start_date: '', end_date: '', status: 'ongoing', source: '' }

function todayStr() {
  return new Date().toISOString().slice(0, 10)
}

/** 「＋ 增加健康记录」总入口弹窗（v0.3.0 健康记录）：
 * 三步：① 选大类（生病 / 常规体检）→ ② 选或建这次健康记录 → ③ 添加子记录（检测报告 / 用药 / 手术）
 * 支持「保存并继续添加」与保存后「＋ 继续添加记录」，同一次健康记录可反复补充。 */
export default function HealthRecordModal({
  open,
  memberId,
  memberName,
  onClose,
  onDone,
  preselectRecordId,
  editRecordId,
}: {
  open: boolean
  memberId: number
  memberName: string
  onClose: () => void
  onDone: () => void
  /** 从时间线卡片「继续添加」进来时，直接锁定到这条健康记录 */
  preselectRecordId?: number | null
  /** v0.3.0：编辑模式——直接打开这条健康记录的编辑（名称/日期/症状/机构/住院标签） */
  editRecordId?: number | null
  members?: Member[]
}) {
  const [step, setStep] = useState(1)
  const [kind, setKind] = useState<Kind>('sick')
  const [records, setRecords] = useState<HealthRecord[]>([])
  const [recordId, setRecordId] = useState<number | null>(null)
  const [newTitle, setNewTitle] = useState('')
  const [newSymptoms, setNewSymptoms] = useState('')
  const [newDate, setNewDate] = useState(todayStr())
  const [hospital, setHospital] = useState('')
  const [hospitalized, setHospitalized] = useState(false)
  const [hospStart, setHospStart] = useState('')
  const [hospEnd, setHospEnd] = useState('')
  const [subType, setSubType] = useState<SubType>('medication')
  const [savedTip, setSavedTip] = useState('')
  const [busy, setBusy] = useState(false)
  const [sysModal, setSysModal] = useState<SystemModalSpec | null>(null)
  const [err, setErr] = useState('')
  const [createdRecord, setCreatedRecord] = useState<HealthRecord | null>(null)
  const [editingId, setEditingId] = useState<number | null>(null)
  const [newEndDate, setNewEndDate] = useState('')

  // 子记录表单
  const [medDrafts, setMedDrafts] = useState<DraftMed[]>([{ ...EMPTY_MED }])
  const [photoHash, setPhotoHash] = useState('')
  const [parsing, setParsing] = useState(false)
  // DB-06/07：新建常规体检时填的体检测量（点「保存」时才真正写入；先暂存在这里）
  const [measDrafts, setMeasDrafts] = useState<MeasurementItem[]>([])
  const [proc, setProc] = useState({ name: '', procedure_date: todayStr(), hospital: '', approach: '', doctor: '', note: '' })
  const [uploadFile, setUploadFile] = useState<File | null>(null)
  const [uploadProgress, setUploadProgress] = useState('')
  // v0.3.0：报告上传改为「选文件 → 确认上传 → 解析锁定弹窗 → 识别结果填入表单 → 保存」
  const [preview, setPreview] = useState<ReportPreview | null>(null)
  const [parsingReport, setParsingReport] = useState(false)
  // 解析进度条（确认上传解析时展示）
  const [reportProgress, setReportProgress] = useState(0)
  const reportProgressTimer = useRef<number | null>(null)
  // 确认上传后：报告已解析入库（记下 report_id），文件区锁定不可再删/重传；保存时只做关联
  const [uploadedReportId, setUploadedReportId] = useState<number | null>(null)
  const fileRef = useRef<HTMLInputElement | null>(null)
  const medFileRef = useRef<HTMLInputElement | null>(null)
  const locked = busy || parsingReport
  // 真实 stage → 进度 / 文案（由后端 ParseJob.stage 驱动）
  const STAGE_MAP: Record<string, { pct: number; label: string }> = {
    queued: { pct: 6, label: '排队中' },
    extracting_text: { pct: 22, label: '读取报告文本' },
    extracting_fields: { pct: 55, label: '识别指标与摘要' },
    summarizing: { pct: 78, label: '识别指标与摘要' },
    confirming: { pct: 94, label: '确认入库' },
    awaiting_review: { pct: 99, label: '确认入库' },
    failed: { pct: 99, label: '识别失败' },
  }
  const [reportStageLabel, setReportStageLabel] = useState('上传文件')
  function reportStageInfo(stage: string) {
    return STAGE_MAP[stage] || { pct: 10, label: '上传文件' }
  }
  function stopReportProgress() {
    if (reportProgressTimer.current) { window.clearInterval(reportProgressTimer.current); reportProgressTimer.current = null }
  }
  function pollRealStage(reportId: number): Promise<void> {
    stopReportProgress()
    return new Promise((resolve) => {
      reportProgressTimer.current = window.setInterval(async () => {
        try {
          const job = await getParseJob(reportId)
          const info = reportStageInfo(job.stage)
          setReportProgress((p) => Math.max(p, info.pct))
          setReportStageLabel(info.label)
          if (job.stage === 'awaiting_review' || job.stage === 'failed' || job.status === 'failed' || job.status === 'awaiting_review') {
            stopReportProgress()
            resolve()
          }
        } catch { /* 忽略单次轮询失败 */ }
      }, 600)
    })
  }
  /** 识别结果填入上方输入框（只补空字段，不覆盖用户已填写的内容） */
  const reportAppliedRef = useRef(false)

  function applyPreview(p: ReportPreview) {
    const date = p.report_date || ''
    if (date && (!newDate || newDate === todayStr())) setNewDate(date)
    if (p.hospital && (!hospital || !hospital.trim())) setHospital(p.hospital)
    const typeLabel = (p.report_type || '').trim()
    if (typeLabel && typeLabel !== '其他' && (!newTitle || !newTitle.trim())) setNewTitle(typeLabel)
    // 指标摘要（识别到几项，供用户确认后再保存）
    setPreview(p)
  }

  /** 确认上传：解析完成后返回 report_id（失败返回 null）——不依赖 state 回读，避免闭包取到旧值 */
  async function confirmUpload(): Promise<number | null> {
    if (!uploadFile || parsingReport) return null
    setParsingReport(true); setErr(''); setUploadProgress(''); setReportProgress(6); setReportStageLabel('上传文件')
    try {
      // ① 异步确认上传：立即拿到 report_id，解析在后台跑
      const started = await previewReportAsync(memberId, uploadFile)
      // ② 轮询真实 stage（读取文本 → 识别指标 → 摘要 → 确认入库）
      await pollRealStage(started.report_id)
      // ③ 取识别内容填进表单
      const p = await getPreviewResult(started.report_id)
      setReportProgress(100)
      applyPreview(p)
      reportAppliedRef.current = true
      const rid = p.report_id ?? started.report_id
      setUploadedReportId(rid)
      setUploadProgress(
        `已解析并入库：${p.fields.length} 项指标${p.report_date ? ` · 日期 ${p.report_date}` : ''}${p.hospital ? ` · ${p.hospital}` : ''}，核对后点「保存」完成`
      )
      return rid
    } catch (e) {
      setErr(`解析失败：${(e as Error).message}`)
      return null
    } finally {
      stopReportProgress()
      setReportStageLabel('')
      setParsingReport(false)
    }
  }

  function clearUpload() {
    setUploadFile(null); setPreview(null); setUploadedReportId(null); setUploadProgress(''); setErr(''); reportAppliedRef.current = false
  }

  useEffect(() => {
    if (!open) return
    setStep(1); setKind('sick'); setRecordId(null); setNewTitle(''); setNewSymptoms('')
    setNewDate(todayStr()); setNewEndDate(''); setHospital(''); setHospitalized(false)
    setHospStart(''); setHospEnd(''); setSubType('medication')
    setSavedTip(''); setErr(''); setBusy(false); setCreatedRecord(null)
    setMedDrafts([{ ...EMPTY_MED }]); setPhotoHash(''); setProc({ name: '', procedure_date: todayStr(), hospital: '', approach: '', doctor: '', note: '' })
    setUploadFile(null); setUploadProgress(''); setPreview(null); setParsingReport(false); setUploadedReportId(null)
    setMeasDrafts([])
    reportAppliedRef.current = false
    if (editRecordId) {
      // 编辑这条健康记录：直接打开「编辑」表单，锁定记录
      setEditingId(editRecordId); setRecordId(editRecordId); setStep(3)
      void listHealthRecords({ member_id: memberId }).then((rows) => {
        setRecords(rows)
        const r = rows.find((x) => x.id === editRecordId)
        if (r) {
          setKind(r.kind === 'checkup' ? 'checkup' : r.kind === 'chronic' ? 'chronic' : 'sick')
          setNewTitle(r.title); setNewSymptoms(r.symptoms || ''); setHospital(r.hospital || '')
          setNewDate(r.start_date || todayStr()); setNewEndDate(r.end_date || '')
          setHospitalized(!!r.is_hospitalized); setHospStart(r.hospital_start_date || ''); setHospEnd(r.hospital_end_date || '')
        }
      })
      return
    }
    if (preselectRecordId) {
      // 从时间线卡片「继续添加」进入：直接到第 3 步，锁定这次健康记录
      setRecordId(preselectRecordId)
      setStep(3)
      void listHealthRecords({ member_id: memberId }).then((rows) => {
        setRecords(rows)
        const r = rows.find((x) => x.id === preselectRecordId)
        if (r) {
          setKind(r.kind === 'checkup' ? 'checkup' : r.kind === 'chronic' ? 'chronic' : 'sick')
          setNewTitle(r.title)
        }
      })
    } else {
      void listHealthRecords({ member_id: memberId }).then(setRecords).catch(() => undefined)
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, preselectRecordId, memberId])

  // 退场：open=false 后先播收回动画再卸载
  const { mounted, closing } = useExit(open)
  if (!mounted) return null

  const sickRecords = records.filter((r) => r.kind === 'sick')
  const checkinRecords = records.filter((r) => r.kind === 'checkup')
  const chronicRecords = records.filter((r) => r.kind === 'chronic')
  const listForKind = kind === 'sick' ? sickRecords : kind === 'checkup' ? checkinRecords : chronicRecords

  function pickKind(k: Kind) {
    setKind(k)
    setRecordId(null)
    setNewTitle(''); setNewSymptoms(''); setHospitalized(false); setHospital('')
    setStep(2)
  }

  function pickRecord(r: HealthRecord) {
    setEditingId(null)
    setRecordId(r.id)
    setNewTitle(r.title)
    setNewSymptoms(r.symptoms)
    setHospital(r.hospital || '')
    setHospitalized(!!r.is_hospitalized); setHospStart(r.hospital_start_date || ''); setHospEnd(r.hospital_end_date || '')
    setStep(3)
  }

  function pickNew() {
    setEditingId(null)
    setRecordId(null)
    setNewTitle(''); setNewSymptoms(''); setHospital(''); setHospitalized(false); setNewDate(todayStr()); setNewEndDate(''); setHospStart(''); setHospEnd('')
    setStep(3)
  }

  function validateHospital(): string {
    if (kind !== 'sick' || !hospitalized) return ''
    const today = todayStr()
    if (!hospital.trim()) return '勾选了住院，请填写医院名称'
    if (!hospStart) return '勾选了住院，请填写住院开始日期'
    if (hospStart > today) return '住院开始日期不能晚于今天'
    if (hospEnd && hospEnd > today) return '住院结束日期不能晚于今天'
    if (hospEnd && hospEnd < hospStart) return '住院结束日期不能早于住院开始日期'
    return ''
  }

  async function ensureRecord(): Promise<HealthRecord | null> {
    if (recordId) {
      const r = records.find((x) => x.id === recordId)
      return r ?? createdRecord ?? null
    }
    const title = newTitle.trim() || newSymptoms.trim() || (kind === 'sick' ? '日常生病' : kind === 'checkup' ? '常规体检' : '')
    if (kind === 'sick' && !newTitle.trim() && !newSymptoms.trim()) {
      setErr('请填写这次生病的名称（或症状）'); return null
    }
    if (kind === 'chronic' && !title) {
      setErr('请填写长期性疾病名称（如 高血压 / 糖尿病）'); return null
    }
    if (newDate && newDate > todayStr()) { setErr('开始日期不能晚于今天'); return null }
    if (kind === 'sick' && newEndDate && newEndDate > todayStr()) { setErr('结束日期不能晚于今天'); return null }
    if (kind === 'sick' && newEndDate && newDate && newEndDate < newDate) { setErr('结束日期不能早于开始日期'); return null }
    const hospErr = validateHospital()
    if (hospErr) { setErr(hospErr); return null }
    const rec = await createHealthRecord({
      member_id: memberId, kind, title,
      symptoms: kind === 'checkup' ? '' : newSymptoms.trim(), hospital: hospital.trim(),
      start_date: newDate || null,
      // 与详情编辑表单对齐：生病填了结束日期=已结束，留空=进行中
      end_date: kind === 'sick' ? (newEndDate || null) : kind === 'checkup' ? (newDate || null) : null,
      end_status: kind === 'sick' ? (newEndDate ? 'ended_dated' : 'ongoing') : kind === 'checkup' ? 'ended_dated' : 'ongoing',
      is_hospitalized: kind === 'sick' ? hospitalized : false,
      hospital_start_date: kind === 'sick' && hospitalized ? (hospStart || null) : null,
      hospital_end_date: kind === 'sick' && hospitalized ? (hospEnd || null) : null,
    })
    setCreatedRecord(rec); setRecordId(rec.id); setRecords((p) => [rec, ...p])
    return rec
  }

  async function saveMed(rec: HealthRecord): Promise<boolean> {
    const items = medDrafts.filter((d) => d.name.trim())
    if (!items.length) { setErr('至少填一个药名'); return false }
    const today = todayStr()
    if (items.some((d) => (d.start_date || newDate) && (d.start_date || newDate) > today)) { setErr('吃药开始日期不能晚于今天'); return false }
    if (items.some((d) => d.end_date && d.end_date > today)) { setErr('结束日期不能晚于今天'); return false }
    if (items.some((d) => d.end_date && (d.start_date || newDate) && d.end_date < (d.start_date || newDate))) { setErr('结束日期不能早于开始日期'); return false }
    if (rec.kind === 'sick' || rec.kind === 'chronic') {
      await createMedicationsBatch({
        member_id: memberId, record_id: rec.id, photo_hash: photoHash,
        medications: items.map((d) => ({
          member_id: memberId, name: d.name.trim(), dose: d.dose.trim(),
          freq: d.freq.trim(),
          start_date: d.start_date || newDate || null,
          end_date: d.end_date || null,
          source: d.source || (photoHash ? 'pharmacy' : 'manual'),
        })),
      } as never)
    } else {
      // 体检记录：用药作为子记录
      for (const d of items) {
        await createMedication({
          member_id: memberId, name: d.name.trim(), dose: d.dose.trim(),
          freq: d.freq.trim(),
          start_date: d.start_date || newDate || null,
          end_date: d.end_date || null,
          source: d.source || (photoHash ? 'pharmacy' : 'manual'),
          record_id: rec.id,
        } as never)
      }
    }
    return true
  }

  async function saveSurgery(rec: HealthRecord): Promise<boolean> {
    if (!proc.name.trim()) { setErr('请填写手术名称'); return false }
    await createProcedure(rec.id, {
      name: proc.name.trim(), procedure_date: proc.procedure_date || null,
      hospital: proc.hospital.trim(), approach: proc.approach.trim(),
      doctor: proc.doctor.trim(), note: proc.note.trim(),
    })
    return true
  }

  /** 确认上传时报告已解析入库 → 保存时只做关联（不重新上传/解析） */
  async function attachUploadedReport(rec: HealthRecord, reportId?: number | null): Promise<boolean> {
    const rid = reportId ?? uploadedReportId
    if (!rid) return true
    try {
      await attachReportToRecord(rec.id, rid)
      setUploadProgress(`报告已归到「${rec.title}」`)
      return true
    } catch (e) {
      setErr(`报告关联失败：${(e as Error).message}`); return false
    }
  }

  /** 是否处于「选了报告但未点 ✓ 确认上传」的状态（常规体检 / 日常生病·报告 统一拦截） */
  function hasUnconfirmedReport(): boolean {
    return !!uploadFile && !uploadedReportId && (kind === 'checkup' || (kind === 'sick' && subType === 'report'))
  }

  async function doSave(): Promise<HealthRecord | null> {
    setErr('')
    // 选了报告但未点 ✓ 确认上传 → 提示用户先确认上传，不创建记录、不保存
    if (hasUnconfirmedReport()) {
      setSysModal({ kind: 'alert', title: '报告尚未确认上传', message: '已选择的报告未确认上传，请先点 ✓ 确认上传。' })
      return null
    }
    setBusy(true)
    try {
      const rec = await ensureRecord()
      if (!rec) return null
      let ok = true
      if (kind === 'checkup') {
        if (uploadedReportId) { ok = await attachUploadedReport(rec, uploadedReportId); if (!ok) return null }
        // DB-06/07：弹窗里暂存的体检测量 → 随记录一起写入 observations（同一天 = 同一组）
        if (measDrafts.length) {
          await saveMeasurements({
            member_id: rec.member_id, record_id: rec.id, measured_at: (rec.start_date || newDate || todayStr()),
            items: measDrafts.map((m) => ({ item_code: m.item_code, value: (m.value_raw || '').trim(), unit: m.unit })),
          })
        }
        return rec
      }
      if (subType === 'medication') ok = await saveMed(rec)
      else if (subType === 'surgery') ok = await saveSurgery(rec)
      else if (subType === 'report') ok = await attachUploadedReport(rec, uploadedReportId)
      return ok ? rec : null
    } catch (e) {
      setErr(`保存失败：${(e as Error).message}`); return null
    } finally {
      setBusy(false)
    }
  }

  async function saveEdit(): Promise<boolean> {
    if (!editingId) return false
    const today = todayStr()
    if (newDate && newDate > today) { setErr('开始日期不能晚于今天'); return false }
    if (kind === 'sick' && newEndDate && newEndDate > today) { setErr('结束日期不能晚于今天'); return false }
    if (kind === 'sick' && newEndDate && newDate && newEndDate < newDate) { setErr('结束日期不能早于开始日期'); return false }
    const hospErr = validateHospital()
    if (hospErr) { setErr(hospErr); return false }
    setBusy(true); setErr('')
    try {
      await updateHealthRecord(editingId, {
        title: newTitle.trim() || (kind === 'sick' ? '日常生病' : kind === 'checkup' ? '常规体检' : ''),
        symptoms: kind === 'checkup' ? '' : newSymptoms.trim(),
        hospital: hospital.trim(),
        start_date: newDate || null,
        // 生病：填了结束日期 = 已结束，留空 = 进行中（不再单独勾选「已结束」）
        end_date: kind === 'sick' ? (newEndDate || null) : kind === 'checkup' ? (newDate || null) : null,
        end_status: kind === 'sick' ? (newEndDate ? 'ended_dated' : 'ongoing') : kind === 'chronic' ? 'ongoing' : 'ended_dated',
        is_hospitalized: kind === 'sick' ? hospitalized : false,
        hospital_start_date: kind === 'sick' && hospitalized ? (hospStart || null) : null,
        hospital_end_date: kind === 'sick' && hospitalized ? (hospEnd || null) : null,
      } as never)
      setSavedTip('已更新这条健康记录')
      return true
    } catch (e) {
      setErr(`保存失败：${(e as Error).message}`); return false
    } finally {
      setBusy(false)
    }
  }

  async function onSaveEdit() {
    const ok = await saveEdit()
    if (ok) {
      onDone()
      // 编辑保存后直接关闭（与删除一样，不用再点一次）
      onClose()
    }
  }

  async function onSave() {
    const rec = await doSave()
    if (!rec) return
    onDone()
    // 标题可能已被报告解析回填（如「机构 日期 体检」）：按最新记录重新取一次标题
    let savedTitle = rec.title
    try {
      const fresh = (await listHealthRecords({ member_id: memberId })).find((r) => r.id === rec.id)
      if (fresh?.title) savedTitle = fresh.title
    } catch { /* 失败就用原标题 */ }
    setSavedTip(`已保存到「${savedTitle}」`)
    // 保存后清空子记录表单（避免再点保存重复入库），只保留“继续添加”区
    setMedDrafts([{ ...EMPTY_MED }]); setPhotoHash(''); setUploadFile(null); setUploadProgress(''); setPreview(null); setUploadedReportId(null)
    setProc({ name: '', procedure_date: todayStr(), hospital: '', approach: '', doctor: '', note: '' })
    setMeasDrafts([])
    setStep(3)
  }

  function resetSubForm() {
    setSavedTip(''); setErr('')
    setMedDrafts([{ ...EMPTY_MED }]); setPhotoHash(''); setUploadFile(null); setUploadProgress(''); setPreview(null); setUploadedReportId(null)
    setProc({ name: '', procedure_date: todayStr(), hospital: '', approach: '', doctor: '', note: '' })
  }

  async function onMedPhoto(file: File | null) {
    if (!file) return
    setParsing(true); setErr('')
    try {
      const res = await parseMedicationPhoto(memberId, file)
      setPhotoHash(res.photo_hash || '')
      const list = (res.medications || []).map((m) => ({
        name: m.name, dose: m.dose || '', freq: m.freq || '', start_date: '', end_date: '', status: 'ongoing', source: '',
      }))
      if (list.length) setMedDrafts(list)
      if (res.warnings?.length) setErr(`有 ${res.warnings.length} 项没读清，请核对`)
    } catch (e) {
      setErr(`识别失败：${(e as Error).message}`)
    } finally { setParsing(false) }
  }

  const previewTitle = newTitle.trim() || newSymptoms.trim() || (kind === 'sick' ? '（未命名生病）' : kind === 'checkup' ? '（未命名体检）' : '（未命名长期性疾病）')

  return <div className={`hr-mask${closing ? ' closing' : ''}`}>
    <div className="hr-modal" onClick={(e) => e.stopPropagation()}>
      <div className="hr-head">
        <div>
          <h2>{editingId != null ? '编辑健康记录' : '增加健康记录'} <span className="hr-member">{memberName}</span></h2>
          <div className="hr-steps">
            <span className={`hr-step ${step === 1 ? 'on' : step > 1 ? 'done' : ''}`}><i>1</i>选大类</span>
            <em>›</em>
            <span className={`hr-step ${step === 2 ? 'on' : step > 2 ? 'done' : ''}`}><i>2</i>选 / 建健康记录</span>
            <em>›</em>
            <span className={`hr-step ${step === 3 ? 'on' : ''}`}><i>3</i>添加记录</span>
          </div>
        </div>
        <button className="hr-close" onClick={() => { if (!locked) onClose() }} disabled={locked} aria-label="关闭" title={locked ? '正在解析，请稍候' : '关闭'}>×</button>
      </div>

      <div className="hr-body">
        {/* ① 选大类 */}
        {step === 1 && <div>
          <p className="hr-hint">这次要记录的是哪一类？</p>
          <div className="hr-bigcards">
            <button className={`hr-bigcard ${kind === 'sick' ? 'on' : ''}`} onClick={() => pickKind('sick')}>
              <span className="hr-big-ic">🤒</span>
              <span className="hr-big-t">日常生病</span>
              <span className="hr-big-d">一次日常生病过程中的所有事：检测、用药、手术；住院只是这次日常生病的一个标签。</span>
              <span className="hr-big-ex">例：感冒发烧 · 急性咽炎 · 肺炎住院</span>
            </button>
            <button className={`hr-bigcard ${kind === 'checkup' ? 'on' : ''}`} onClick={() => pickKind('checkup')}>
              <span className="hr-big-ic">🩺</span>
              <span className="hr-big-t">常规体检</span>
              <span className="hr-big-d">非生病的常规体检，周期性的。体检报告相关的记录都归这里。</span>
              <span className="hr-big-ex">例：年度体检 · 入职体检 · 儿童儿保</span>
            </button>
            <button className={`hr-bigcard ${kind === 'chronic' ? 'on' : ''}`} onClick={() => pickKind('chronic')}>
              <span className="hr-big-ic">💊</span>
              <span className="hr-big-t">长期性疾病</span>
              <span className="hr-big-d">慢性病，一直跟着人走，不设结束日期：长期吃的药都挂在它下面。健康记录顶部固定展示。</span>
              <span className="hr-big-ex">例：高血压 · 糖尿病 · 高血脂 · 甲减</span>
            </button>
          </div>
        </div>}

        {/* ② 选/建 健康记录 */}
        {step === 2 && <div>
          <p className="hr-hint">{kind === 'chronic' ? '记录到哪一项长期性疾病？' : `记录到哪一次${kind === 'sick' ? '日常生病' : '常规体检'}？`}</p>
          <div className="hr-epcards">
            {listForKind.map((r) => <button key={r.id} className={`hr-epcard ${recordId === r.id ? 'on' : ''}`} onClick={() => pickRecord(r)}>
              {kind !== 'checkup' && <span className="hr-ep-tag">{kind === 'chronic' ? '长期 · 进行中' : (r.end_status === 'ongoing' ? '进行中' : '已结束')}</span>}
              <span className="hr-ep-main">
                <b>{r.title}</b>
                <i>{r.start_date || '—'}{kind === 'chronic' ? ' 起 · 长期' : (kind === 'sick' && r.end_status === 'ongoing' ? ' ～ 至今' : '')}{r.report_count + r.medication_count + r.procedure_count > 0 ? ` · 已有 ${r.report_count} 报告 + ${r.medication_count} 用药 + ${r.procedure_count} 手术` : ' · 暂无记录'}</i>
              </span>
              <span className="hr-ep-pick">选这次 →</span>
            </button>)}
            <button className="hr-epcard hr-ep-new" onClick={pickNew}>
              <span className="hr-ep-main"><b>{kind === 'chronic' ? '＋ 新建一项长期性疾病' : `＋ 新建一次${kind === 'sick' ? '日常生病' : '常规体检'}`}</b><i>没有对应记录就新建一个</i></span>
            </button>
          </div>
        </div>}

        {/* ③ 填内容 + 加子记录 */}
        {step === 3 && <div>
          {!recordId && <div className="hr-newblock">
            <div className="hr-newblock-head">
              <span className="hr-big-t">新建一条{kind === 'sick' ? '日常生病' : kind === 'checkup' ? '常规体检' : '长期性疾病'}</span>
              <span className="hr-mini">字段与下方「健康记录 → 编辑」完全一致，一次填完整</span>
            </div>
            <div className="hr-form-grid2">
              <div className="hr-field"><label>{kind === 'sick' ? '生病名称' : kind === 'checkup' ? '体检名称' : '长期性疾病名称'}</label>
                <input className="hr-input" value={newTitle} onChange={(e) => setNewTitle(e.target.value)}
                  placeholder={kind === 'sick' ? '如 急性上呼吸道感染 / 发烧 / 腹痛' : kind === 'checkup' ? '如 年度体检 / 入职体检 / 儿童儿保' : '如 高血压 / 糖尿病'} autoFocus /></div>
              <div className="hr-field"><label>{kind === 'checkup' ? '体检日期' : kind === 'chronic' ? '开始管理日' : '开始日期'}</label>
                <input className="hr-input" type="date" value={newDate} onChange={(e) => setNewDate(e.target.value)} /></div>
            </div>
            {kind === 'sick' && <div className="hr-form-grid2">
              <div className="hr-field"><label>结束日期（选填）</label>
                <input className="hr-input" type="date" value={newEndDate} onChange={(e) => setNewEndDate(e.target.value)} /></div>
              <div className="hr-field"><label>备注 / 症状（选填）</label>
                <input className="hr-input" value={newSymptoms} onChange={(e) => setNewSymptoms(e.target.value)} placeholder="喉咙痛、低烧" /></div>
            </div>}
            {kind === 'sick' && <div className="hr-hosp-inline-row">
              <div className="hr-field"><label>{hospitalized ? '医院（必填）' : '医院（选填）'}</label>
                <input className="hr-input" value={hospital} onChange={(e) => setHospital(e.target.value)} placeholder={hospitalized ? '如 武汉协和医院' : ''} /></div>
              <label className="hr-hosp-inline">
                <input type="checkbox" checked={hospitalized} onChange={(e) => setHospitalized(e.target.checked)} />
                <b>住院</b>
              </label>
            </div>}
            {kind === 'sick' && hospitalized && <div className="hr-form-grid2 hr-hosp-panel">
              <div className="hr-field"><label>住院开始日期（必填）</label>
                <input className="hr-input" type="date" value={hospStart} onChange={(e) => setHospStart(e.target.value)} /></div>
              <div className="hr-field"><label>住院结束日期（选填）</label>
                <input className="hr-input" type="date" value={hospEnd} onChange={(e) => setHospEnd(e.target.value)} /></div>
            </div>}
            {kind === 'checkup' && <div className="hr-form-grid2">
              <div className="hr-field"><label>机构（选填）</label>
                <input className="hr-input" value={hospital} onChange={(e) => setHospital(e.target.value)} placeholder="如 仁和体检中心" /></div>
            </div>}
            {kind === 'chronic' && <div className="hr-form-grid2">
              <div className="hr-field"><label>医院（选填）</label>
                <input className="hr-input" value={hospital} onChange={(e) => setHospital(e.target.value)} /></div>
              <div className="hr-field"><label>备注 / 症状（选填）</label>
                <input className="hr-input" value={newSymptoms} onChange={(e) => setNewSymptoms(e.target.value)} /></div>
            </div>}
            <hr className="hr-sep" />
          </div>}
          {editingId != null ? <div className="hr-editblock">
            <p className="hr-hint">编辑这条{kind === 'sick' ? '日常生病' : kind === 'checkup' ? '常规体检' : '长期性疾病'}记录：</p>
            <div className="hr-form-grid2">
              <div className="hr-field"><label>{kind === 'sick' ? '生病名称' : kind === 'checkup' ? '体检名称' : '长期性疾病名称'}</label>
                <input className="hr-input" value={newTitle} onChange={(e) => setNewTitle(e.target.value)} autoFocus /></div>
              <div className="hr-field"><label>{kind === 'checkup' ? '体检日期' : kind === 'chronic' ? '开始管理日' : '开始日期'}</label>
                <input className="hr-input" type="date" value={newDate} onChange={(e) => setNewDate(e.target.value)} /></div>
            </div>
            {kind === 'sick' && <div className="hr-form-grid2">
              <div className="hr-field"><label>结束日期（选填）</label>
                <input className="hr-input" type="date" value={newEndDate} onChange={(e) => setNewEndDate(e.target.value)} /></div>
              <div className="hr-field"><label>备注 / 症状（选填）</label>
                <input className="hr-input" value={newSymptoms} onChange={(e) => setNewSymptoms(e.target.value)} /></div>
            </div>}
            {kind === 'sick' && <div className="hr-hosp-inline-row">
              <div className="hr-field"><label>{hospitalized ? '医院（必填）' : '医院（选填）'}</label>
                <input className="hr-input" value={hospital} onChange={(e) => setHospital(e.target.value)} placeholder={hospitalized ? '如 武汉协和医院' : ''} /></div>
              <label className="hr-hosp-inline">
                <input type="checkbox" checked={hospitalized} onChange={(e) => setHospitalized(e.target.checked)} />
                <b>住院</b>
              </label>
            </div>}
            {kind === 'sick' && hospitalized && <div className="hr-form-grid2 hr-hosp-panel">
              <div className="hr-field"><label>住院开始日期（必填）</label>
                <input className="hr-input" type="date" value={hospStart} onChange={(e) => setHospStart(e.target.value)} /></div>
              <div className="hr-field"><label>住院结束日期（选填）</label>
                <input className="hr-input" type="date" value={hospEnd} onChange={(e) => setHospEnd(e.target.value)} /></div>
            </div>}
            {kind === 'checkup' && <div className="hr-form-grid2">
              <div className="hr-field"><label>机构（选填）</label>
                <input className="hr-input" value={hospital} onChange={(e) => setHospital(e.target.value)} placeholder="如 仁和体检中心" /></div>
            </div>}
            {kind === 'chronic' && <div className="hr-form-grid2">
              <div className="hr-field"><label>医院（选填）</label>
                <input className="hr-input" value={hospital} onChange={(e) => setHospital(e.target.value)} /></div>
              <div className="hr-field"><label>备注 / 症状（选填）</label>
                <input className="hr-input" value={newSymptoms} onChange={(e) => setNewSymptoms(e.target.value)} /></div>
            </div>}
          </div> : recordId && <div className="hr-picked">
            <span className="dot accent" />
            <span>记录到 <b>{previewTitle}</b>{kind === 'sick' ? (hospitalized ? ' · 住院' : '') : kind === 'chronic' ? ' · 长期性疾病' : ' · 常规体检'}</span>
          </div>}

          {editingId == null && kind === 'sick' && <div>
            <p className="hr-hint" style={{ marginTop: 2 }}>给这次生病加一条记录：</p>
            <div className="hr-types">
              <button className={`hr-type ${subType === 'report' ? 'on' : ''}`} onClick={() => { setSubType('report'); setSavedTip('') }}><span>🧪</span><b>报告</b><i>检验单 / 检查报告</i></button>
              <button className={`hr-type ${subType === 'medication' ? 'on' : ''}`} onClick={() => { setSubType('medication'); setSavedTip('') }}><span>💊</span><b>用药</b><i>处方 / 药店自购 / 手动</i></button>
              <button className={`hr-type ${subType === 'surgery' ? 'on' : ''}`} onClick={() => { setSubType('surgery'); setSavedTip('') }}><span>🔪</span><b>手术</b><i>手术名称、日期、医院</i></button>
            </div>
          </div>}

          {editingId == null && kind === 'chronic' && <div>
            <p className="hr-hint" style={{ marginTop: 2 }}>给这项长期性疾病加长期用药（长期吃的药都挂在这里）：</p>
          </div>}

          {editingId == null && (kind === 'sick' || kind === 'chronic') && subType === 'medication' && <div>
            <div className="hr-row" style={{ marginBottom: 8 }}>
              <input ref={medFileRef} type="file" accept="image/*" style={{ display: 'none' }} onChange={(e) => void onMedPhoto(e.target.files?.[0] ?? null)} />
              <button className="hr-btn" disabled={parsing} onClick={() => medFileRef.current?.click()}>{parsing ? '识别中…' : '📷 拍照解析'}</button>
              <span className="hr-mini">拍处方/药盒，自动读药名剂量；或直接手填</span>
            </div>
            {medDrafts.map((d, i) => <div className="hr-medcard" key={i}>
              <div className="hr-medcard-head">
                <input className="hr-input hr-grow" value={d.name} onChange={(e) => setMedDrafts((p) => p.map((x, xi) => xi === i ? { ...x, name: e.target.value } : x))} placeholder="药名（如 头孢克洛干混悬剂）" />
                <input className="hr-input" style={{ width: 84 }} value={d.dose} onChange={(e) => setMedDrafts((p) => p.map((x, xi) => xi === i ? { ...x, dose: e.target.value } : x))} placeholder="剂量" />
                <input className="hr-input" style={{ width: 96 }} value={d.freq} onChange={(e) => setMedDrafts((p) => p.map((x, xi) => xi === i ? { ...x, freq: e.target.value } : x))} placeholder="频次" />
                {medDrafts.length > 1 && <button className="hr-iconbtn" onClick={() => setMedDrafts((p) => p.filter((_, xi) => xi !== i))} aria-label="删除这种药">×</button>}
              </div>
              <div className="hr-medcard-dates">
                <label className="hr-datefield"><span>吃药开始</span>
                  <input className="hr-input" type="date" value={d.start_date || newDate} onChange={(e) => setMedDrafts((p) => p.map((x, xi) => xi === i ? { ...x, start_date: e.target.value } : x))} aria-label="吃药开始日期" /></label>
                <label className="hr-datefield"><span>结束日期</span>
                  <input className="hr-input" type="date" value={d.end_date} onChange={(e) => setMedDrafts((p) => p.map((x, xi) => xi === i ? { ...x, end_date: e.target.value } : x))} aria-label="结束日期" /></label>
                <label className="hr-datefield"><span>来源</span>
                  <select className="hr-input" value={d.source} onChange={(e) => setMedDrafts((p) => p.map((x, xi) => xi === i ? { ...x, source: e.target.value } : x))} aria-label="来源">
                    <option value="">未填</option>
                    <option value="pharmacy">药店自购</option>
                    <option value="prescription">医生处方</option>
                  </select></label>
              </div>
            </div>)}
            <button className="hr-linkbtn" onClick={() => setMedDrafts((p) => [...p, { ...EMPTY_MED }])}>＋ 再加一种药</button>
          </div>}

          {editingId == null && kind === 'sick' && subType === 'surgery' && <div className="hr-proccard">
            <div className="hr-procgrid2">
              <div className="hr-field"><label>手术名称</label><input className="hr-input" value={proc.name} onChange={(e) => setProc({ ...proc, name: e.target.value })} placeholder="如 阑尾切除术" /></div>
              <div className="hr-field"><label>手术日期</label><input className="hr-input" type="date" value={proc.procedure_date} onChange={(e) => setProc({ ...proc, procedure_date: e.target.value })} /></div>
              <div className="hr-field"><label>医院</label><input className="hr-input" value={proc.hospital} onChange={(e) => setProc({ ...proc, hospital: e.target.value })} placeholder="如 市第一人民医院" /></div>
              <div className="hr-field"><label>术式</label><input className="hr-input" value={proc.approach} onChange={(e) => setProc({ ...proc, approach: e.target.value })} placeholder="如 腹腔镜" /></div>
              <div className="hr-field"><label>医生（选填）</label><input className="hr-input" value={proc.doctor} onChange={(e) => setProc({ ...proc, doctor: e.target.value })} placeholder="如 张医生" /></div>
              <div className="hr-field"><label>备注（选填）</label><input className="hr-input" value={proc.note} onChange={(e) => setProc({ ...proc, note: e.target.value })} placeholder="麻醉方式 / 恢复情况…" /></div>
            </div>
          </div>}

          {editingId == null && kind === 'sick' && subType === 'report' && <div>
            <label className={`hr-drop ${uploadedReportId ? 'locked' : ''}`}>
              <input ref={fileRef} type="file" accept="image/*,application/pdf" style={{ display: 'none' }} disabled={locked || !!uploadedReportId} onChange={(e) => setUploadFile(e.target.files?.[0] ?? null)} />
              <b>{uploadFile ? uploadFile.name : '上传这份报告'}</b>
              <i>{uploadedReportId ? '已确认上传，解析完成 · 核对后点「保存」即可' : uploadFile ? 'PDF / 照片 · 选择后点右侧 ✓ 确认上传并解析' : 'PDF / 照片 · 选择文件 → 确认上传 → 解析结果自动填入上方'}</i>
            </label>
            {uploadFile && !uploadedReportId && <div className="hr-fileops">
              <button className="hr-opbtn" title="删除" aria-label="删除" disabled={locked} onClick={clearUpload}>✕</button>
              <button className="hr-opbtn" title="重新上传" aria-label="重新上传" disabled={locked} onClick={() => fileRef.current?.click()}>↻</button>
              <button className="hr-opbtn accent" title="确认上传" aria-label="确认上传" disabled={locked} onClick={() => void confirmUpload()}>✓</button>
              <span className="hr-mini">{parsingReport ? '正在解析，请稍候…' : '确认上传后开始解析'}</span>
            </div>}
            {parsingReport && <div className="ck-progress" role="status" aria-live="polite">
              <div className="ck-progress-head">
                <span className="ck-progress-label">正在{reportStageLabel || '上传文件'}</span>
                <span className="ck-progress-pct num">{Math.round(reportProgress)}%</span>
              </div>
              <div className="ck-progress-track"><i style={{ width: `${reportProgress}%` }} /></div>
              <p className="hr-mini" style={{ margin: '6px 0 0' }}>解析完成后会自动填入上方，请勿关闭弹窗</p>
            </div>}
            {uploadedReportId && <div className="hr-fileops"><span className="hr-tag-ok">✓ 已解析并入库{preview ? ` ${preview.fields.length} 项指标` : ''}</span></div>}
          </div>}

          {editingId == null && kind === 'checkup' && <div>
            <label className={`hr-drop ${uploadedReportId ? 'locked' : ''}`}>
              <input ref={fileRef} type="file" accept="image/*,application/pdf" style={{ display: 'none' }} disabled={locked || !!uploadedReportId} onChange={(e) => setUploadFile(e.target.files?.[0] ?? null)} />
              <b>{uploadFile ? uploadFile.name : '上传体检报告（可不传）'}</b>
              <i>{uploadedReportId ? '已确认上传，解析完成 · 核对后点「保存」即可' : uploadFile ? 'PDF / 照片 · 选择后点右侧 ✓ 确认上传并解析' : 'PDF / 照片 → 选择文件 → 确认上传 → 解析结果自动填入上方'}</i>
            </label>
            {uploadFile && !uploadedReportId && <div className="hr-fileops">
              <button className="hr-opbtn" title="删除" aria-label="删除" disabled={locked} onClick={clearUpload}>✕</button>
              <button className="hr-opbtn" title="重新上传" aria-label="重新上传" disabled={locked} onClick={() => fileRef.current?.click()}>↻</button>
              <button className="hr-opbtn accent" title="确认上传" aria-label="确认上传" disabled={locked} onClick={() => void confirmUpload()}>✓</button>
              <span className="hr-mini">{parsingReport ? '正在解析，请稍候…' : '确认上传后开始解析'}</span>
            </div>}
            {parsingReport && <div className="ck-progress" role="status" aria-live="polite">
              <div className="ck-progress-head">
                <span className="ck-progress-label">正在{reportStageLabel || '上传文件'}</span>
                <span className="ck-progress-pct num">{Math.round(reportProgress)}%</span>
              </div>
              <div className="ck-progress-track"><i style={{ width: `${reportProgress}%` }} /></div>
              <p className="hr-mini" style={{ margin: '6px 0 0' }}>解析完成后会自动填入上方，请勿关闭弹窗</p>
            </div>}
            {uploadedReportId && <div className="hr-fileops"><span className="hr-tag-ok">✓ 已解析并入库{preview ? ` ${preview.fields.length} 项指标` : ''}</span></div>}
            <p className="hr-mini" style={{ margin: '6px 0 0' }}>只建一条「常规体检」记录也可以不传报告；传了报告会自动归到这条体检下，识别完自动确认入库。</p>
          </div>}

          {/* DB-06/07：新建常规体检时同一张「体检测量」卡（与健康记录管理一致；记录保存时一并写入） */}
          {editingId == null && kind === 'checkup' && !savedTip && <div style={{ marginTop: 10 }}>
            <MeasurementsCard
              measurements={measDrafts}
              date={newDate || todayStr()}
              dateEditable={false}
              fixedDate
              onSave={(data: MeasureSubmitData) => {
                setMeasDrafts((cur) => [
                  ...cur,
                  ...data.items.map((it) => {
                    const meta = MEASURE_ITEMS_LOOKUP[it.item_code]
                    return { item_code: it.item_code, item_name: meta?.name || it.item_code, value_raw: it.value, value_num: null, unit: it.unit, measured_at: data.measured_at }
                  }),
                ])
                return true
              }}
            />
          </div>}

          {savedTip && <div className="hr-saved">✅ {savedTip}
            <div className="hr-saved-actions">
              <span>还要给这次{kind === 'sick' ? '日常生病' : kind === 'checkup' ? '常规体检' : '长期性疾病'}再加一条吗？</span>
              {(kind === 'sick' || kind === 'chronic') && <button className="hr-btn hr-btn-accent" onClick={() => { resetSubForm(); setStep(3) }}>＋ 继续添加记录</button>}
              <button className="hr-linkbtn" onClick={() => { onDone(); onClose() }}>完成，关闭</button>
            </div>
          </div>}
          {err && <p className="hr-err">{err}</p>}
          {uploadProgress && <p className="hr-mini" style={{ color: 'var(--accent-ink)' }}>{uploadProgress}</p>}
        </div>}
      </div>

      <div className="hr-foot">
        {step > 1 && <button className="hr-btn" disabled={locked} onClick={() => { if (locked) return; setErr(''); setStep(step - 1) }}>上一步</button>}
        <span style={{ flex: 1 }} />
        <button className="hr-btn" disabled={locked} onClick={() => { if (!locked) onClose() }}>{parsingReport ? '解析中…' : '取消'}</button>
        {editingId != null
          ? <button className="hr-btn hr-btn-accent" disabled={locked} onClick={() => void onSaveEdit()}>{busy ? '保存中…' : '保存修改'}</button>
          : (step < 3
            ? <button className="hr-btn hr-btn-accent" disabled={locked} onClick={() => { setErr(''); setStep(step + 1) }}>下一步 →</button>
            : (!savedTip
              ? <button className="hr-btn hr-btn-accent" disabled={locked} onClick={() => void onSave()}>{busy ? '保存中…' : parsingReport ? '解析中…' : '保存'}</button>
              : <button className="hr-btn hr-btn-accent" disabled={locked} onClick={() => { onDone(); onClose() }}>完成</button>))}
      </div>
    </div>
    <ConfirmModal spec={sysModal} onClose={() => setSysModal(null)} />
  </div>
}
