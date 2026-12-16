import { useEffect } from 'react'
import type { ReportBrief } from './types'

interface Props {
  report: ReportBrief | null
  page?: number | null
  onClose: () => void
}

/** 原生文件预览抽屉：PDF 用 iframe 跳 #page=N，图片用 img；文件缺失不阻塞。 */
export default function ReportPreviewDrawer({ report, page, onClose }: Props) {
  useEffect(() => {
    if (!report) return
    const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape') onClose() }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [report, onClose])

  if (!report) return null
  const isPdf = report.original_name.toLowerCase().endsWith('.pdf')
  const src = isPdf
    ? `${report.file_url}${page ? `#page=${page}` : ''}`
    : report.file_url

  return <div className="drawer-backdrop" onClick={onClose}>
    <div className="drawer" onClick={(e) => e.stopPropagation()}>
      <div className="drawer-head">
        <div>
          <strong>{report.original_name}</strong>
          <div className="muted" style={{ fontSize: 12 }}>
            {report.report_type} · {report.hospital || '医院未填'} · {report.report_date || '日期待确认'}
            {page ? ` · 第 ${page} 页` : report.page_count ? ` · 共 ${report.page_count} 页` : ''}
          </div>
        </div>
        <div className="drawer-actions">
          <a className="btn sm" href={report.file_url} target="_blank" rel="noreferrer">新窗口打开</a>
          <button className="btn sm" onClick={onClose}>关闭</button>
        </div>
      </div>
      <div className="drawer-body">
        {isPdf
          ? <iframe src={src} title="报告原件" style={{ width: '100%', height: '100%', border: 0 }} />
          : <img src={src} alt="报告原件" style={{ maxWidth: '100%', display: 'block', margin: '0 auto' }} />}
      </div>
      <div className="disclaimer" style={{ margin: 0 }}>
        原件保存在本机；PDF 可翻页缩放。指标带页码时直接定位到对应页，无页码时展示整份。
      </div>
    </div>
  </div>
}
