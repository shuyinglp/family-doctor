import { useEffect, useRef, useState } from 'react'
import { useExit } from '../hooks/useExit'
import { fetchCheckupResult, getParseJob, uploadCheckupAsync, uploadRecheckAsync, type CheckupUploadResult } from '../api'

/** 「＋ 常规体检」快车道弹窗（v0.3.0）：
 *  选成员 → 拖入/选择体检报告 → 上传后服务端直接解析并自动确认入库（跳过人工校对）
 *  → 显示结果（已入库 N 项指标 / 日期 / 机构 / 警告）。
 *  用于非生病的常规体检；生病/住院期间的报告请走「＋ 增加健康记录 → 日常生病 → 报告」。 */
export default function CheckupUploadModal({
  open,
  defaultMemberId,
  members,
  onClose,
  onDone,
  mode = 'checkup',
}: {
  open: boolean
  defaultMemberId: number
  members: { id: number; name: string }[]
  onClose: () => void
  onDone: () => void
  /** v0.3.7：'recheck' = 复查管理上传复查报告（同一条体检快车道，标题按内容归类 + 解析后自动匹配待复查项） */
  mode?: 'checkup' | 'recheck'
}) {
  const isRecheck = mode === 'recheck'
  const [memberId, setMemberId] = useState(defaultMemberId)
  const [file, setFile] = useState<File | null>(null)
  const [uploading, setUploading] = useState(false)
  const [result, setResult] = useState<CheckupUploadResult | null>(null)
  const [err, setErr] = useState('')
  // 进度条：上传 → 读取文本 → 识别指标 → 确认入库（解析是同步调用，这里按阶段推进展示）
  const [progress, setProgress] = useState(0)
  const progressTimer = useRef<number | null>(null)
  const fileRef = useRef<HTMLInputElement | null>(null)

  useEffect(() => {
    if (!open) return
    setMemberId(defaultMemberId)
    setFile(null); setUploading(false); setResult(null); setErr(''); setProgress(0)
    if (progressTimer.current) { window.clearInterval(progressTimer.current); progressTimer.current = null }
  }, [open, defaultMemberId])

  // 真实 stage → 进度百分比 / 文案（由后端 ParseJob.stage 驱动，不再按时间假装推进）
  const STAGE_MAP: Record<string, { pct: number; label: string }> = {
    queued: { pct: 6, label: '排队中' },
    extracting_text: { pct: 22, label: '读取报告文本' },
    extracting_fields: { pct: 55, label: '识别指标与摘要' },
    summarizing: { pct: 78, label: '识别指标与摘要' },
    confirming: { pct: 94, label: '确认入库' },
    awaiting_review: { pct: 99, label: '确认入库' },
    failed: { pct: 99, label: '识别失败' },
  }
  function stageInfo(stage: string) {
    return STAGE_MAP[stage] || { pct: 10, label: '上传文件' }
  }
  const [stageLabel, setStageLabel] = useState('上传文件')
  // 轮询真实 stage：直到 awaiting_review / failed / indexed 结束
  function startPolling(reportId: number): Promise<void> {
    stopProgress()
    return new Promise((resolve) => {
      progressTimer.current = window.setInterval(async () => {
        try {
          const job = await getParseJob(reportId)
          const info = stageInfo(job.stage)
          setProgress((p) => Math.max(p, info.pct))
          setStageLabel(info.label)
          if (job.stage === 'awaiting_review' || job.stage === 'failed' || job.status === 'failed' || job.status === 'awaiting_review') {
            stopProgress()
            resolve()
          }
        } catch { /* 忽略单次轮询失败 */ }
      }, 600)
    })
  }
  function stopProgress() {
    if (progressTimer.current) { window.clearInterval(progressTimer.current); progressTimer.current = null }
  }

  // 退场：open=false 后先播收回动画再卸载
  const { mounted, closing } = useExit(open)
  if (!mounted) return null

  const memberName = members.find((m) => m.id === memberId)?.name ?? '成员'

  function onPick(f: File | null | undefined) {
    if (!f) return
    setErr(''); setResult(null); setFile(f)
  }

  function clearFile() {
    setFile(null); setResult(null); setErr('')
  }

  async function confirmUpload() {
    if (!file || uploading) return
    setErr(''); setResult(null); setUploading(true); setProgress(6); setStageLabel('上传文件')
    try {
      // ① 异步上传：立即拿到 report_id，解析在后台跑
      const started = isRecheck ? await uploadRecheckAsync(memberId, file) : await uploadCheckupAsync(memberId, file)
      // ② 轮询真实 stage（读取文本 → 识别指标 → 摘要 → 确认入库）
      await startPolling(started.report_id)
      // ③ 解析完成，读取最终结果
      const r = await fetchCheckupResult(started.report_id, started.record)
      setProgress(100)
      setResult(r)
      onDone()
    } catch (e) {
      setErr((e as Error).message)
    } finally {
      stopProgress()
      setStageLabel('')
      setUploading(false)
    }
  }

  const rec = result?.record
  return (
    <div className={`hr-mask${closing ? ' closing' : ''}`}>
      <div className="hr-modal ck-modal" role="dialog" aria-modal="true" aria-label="常规体检">
        <div className="hr-head">
          <div style={{ flex: 1 }}>
            <h2>{isRecheck ? '上传复查报告' : '常规体检'}<span className="hr-member">一键记录 · 跳过校对</span></h2>
            <p className="hr-hint" style={{ margin: '6px 0 0' }}>
              {isRecheck ? '上传复查报告 → 生成一条「常规体检」记录（标题按报告内容归类，如「血常规复查」）并挂上报告；解析入库后自动匹配待复查项。' : <>用于<b>非生病</b>的常规体检：上传体检报告 → 自动识别日期、机构与检查结果 → 直接记入健康记录。</>}
            </p>
          </div>
          <button className="hr-close" onClick={() => { if (!uploading) onClose() }} disabled={uploading} aria-label="关闭" title={uploading ? '正在识别并入库，请稍候' : '关闭'}>×</button>
        </div>

        <div className="hr-body">
          <div className="hr-field">
            <label>归属成员</label>
            <select className="hr-input" value={memberId} onChange={(e) => setMemberId(Number(e.target.value))} disabled={uploading}>
              {members.map((m) => <option key={m.id} value={m.id}>{m.name}</option>)}
            </select>
          </div>

          <label className={`hr-drop ck-drop ${uploading ? 'busy' : ''}`}>
            {uploading
              ? <><b>{stageLabel || '上传文件'}… {Math.round(progress)}%</b><i>解析完成前请稍候，请勿关闭弹窗</i></>
              : <><b>{file ? `已选择：${file.name}` : (isRecheck ? '拖入复查报告，或点击选择文件' : '拖入体检报告，或点击选择文件')}</b><i>{file ? 'PDF / 照片 · 选择后点右侧 ✓ 确认上传并解析' : '支持 PDF、JPG、PNG'}</i></>}
            <input ref={fileRef} type="file" accept=".pdf,.jpg,.jpeg,.png" style={{ display: 'none' }}
              disabled={uploading} onChange={(e) => { const f = e.target.files?.[0]; e.target.value = ''; onPick(f) }} />
          </label>
          {file && !uploading && !result && <div className="hr-fileops">
            <button className="hr-opbtn" title="删除" aria-label="删除" onClick={clearFile}>✕</button>
            <button className="hr-opbtn" title="重新上传" aria-label="重新上传" onClick={() => fileRef.current?.click()}>↻</button>
            <button className="hr-opbtn accent" title="确认上传" aria-label="确认上传" onClick={() => void confirmUpload()}>✓</button>
            <span className="hr-mini">确认上传后才开始解析，避免选错文件</span>
          </div>}

          {err && <p className="hr-err">上传失败：{err}</p>}

          {result && (
            <div className={`ck-result ${result.warnings.length ? 'warn' : 'ok'}`}>
              {result.warnings.length > 0 ? (
                <>
                  <b>未自动入库，需要你确认</b>
                  <ul className="ck-warns">{result.warnings.map((w, i) => <li key={i}>{w}</li>)}</ul>
                  <div className="hr-saved-actions">
                    <button className="hr-btn" onClick={onClose}>知道了</button>
                  </div>
                </>
              ) : (
                <>
                  <b>{isRecheck ? '复查报告已入库 ✅' : '已记入健康记录 ✅'}</b>
                  <ul className="ck-info">
                    {rec && <li>健康记录：<b>{rec.title}</b></li>}
                    {rec?.start_date && <li>日期：{rec.start_date}{rec.hospital ? ` · 机构：${rec.hospital}` : ''}</li>}
                    <li>入库指标：{result.inserted} 项{result.abnormal > 0 ? ` · 异常 ${result.abnormal} 项` : ''}</li>
                  </ul>
                  <div className="hr-saved-actions">
                    <button className="hr-btn" onClick={() => { setResult(null); setFile(null); setErr('') }}>继续上传一份</button>
                    <button className="hr-btn hr-btn-accent" onClick={onClose}>完成</button>
                  </div>
                </>
              )}
            </div>
          )}

          {uploading && (
            <div className="ck-progress" role="status" aria-live="polite">
              <div className="ck-progress-head">
                <span className="ck-progress-label">正在{stageLabel || '上传文件'}</span>
                <span className="ck-progress-pct num">{Math.round(progress)}%</span>
              </div>
              <div className="ck-progress-track"><i style={{ width: `${progress}%` }} /></div>
              <p className="hr-mini" style={{ margin: '6px 0 0' }}>解析完成后会自动记入健康记录，请勿关闭弹窗</p>
            </div>
          )}
          {!result && !uploading && (
            <p className="ck-tip">
              {isRecheck
                ? <>同一次复查有多份报告？上传第一份后，到这条记录的「＋ 添加报告」里继续上传即可；解析入库后系统会用里面的指标自动匹配待复查项。</>
                : <>生病/住院期间的报告（出院小结、检验单、门诊病历等）请走「<b>＋ 增加健康记录 → 生病 → 报告</b>」，不要记成常规体检。</>}
            </p>
          )}
        </div>

        <div className="hr-foot">
          <span className="hr-mini">归属：{memberName}</span>
          <span style={{ flex: 1 }} />
          <button className="hr-btn" onClick={() => { if (!uploading) onClose() }} disabled={uploading} title={uploading ? '正在识别并入库，请稍候' : '关闭'}>关闭</button>
        </div>
      </div>
    </div>
  )
}
