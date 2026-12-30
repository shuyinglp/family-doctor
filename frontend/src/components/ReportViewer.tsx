import { useEffect, useState } from 'react'
import { useExit } from '../hooks/useExit'

export interface ViewDoc {
  name: string
  url: string
  isPdf: boolean
  reportId?: number | null
  page?: number | null
  pageCount?: number | null
  hospital?: string
  reportDate?: string
  reportType?: string
}

interface Props {
  doc: ViewDoc | null
  onClose: () => void
  onGotoProof?: (reportId: number) => void
  showGotoProof?: boolean
}

/** 全站统一原件查看器（FR-06 / HR-1）：系统内内嵌预览，禁止下载与新窗口。 */
export default function ReportViewer({ doc, onClose, onGotoProof, showGotoProof = false }: Props) {
  const [page, setPage] = useState<number | null>(doc?.page ?? null)
  const [zoom, setZoom] = useState(1)

  useEffect(() => {
    setPage(doc?.page ?? null)
    setZoom(1)
  }, [doc?.url, doc?.page])

  useEffect(() => {
    if (!doc) return
    const onKey = (e: KeyboardEvent) => {
      // v0.3.0：ESC 不再关闭弹窗（只能点关闭按钮）
      if (doc.isPdf && e.key === 'ArrowRight') setPage((p) => Math.min((p ?? 0) + 1, doc.pageCount ?? 1))
      if (doc.isPdf && e.key === 'ArrowLeft') setPage((p) => Math.max((p ?? 1) - 1, 1))
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [doc, onClose])

  // 退场：doc=null 后先播收回动画 300ms 再卸载（期间保留最后一份 doc 内容）
  const { mounted, closing } = useExit(!!doc)
  const [lastDoc, setLastDoc] = useState(doc)
  useEffect(() => { if (doc) setLastDoc(doc) }, [doc])
  if (!mounted) return null
  const cur = doc ?? lastDoc
  if (!cur) return null
  // PDF 翻页靠切换 iframe src 的 #page 锚点（浏览器原生 PDF 查看器据此跳页）
  const src = cur.isPdf
    ? `${cur.url}${page ? `#page=${page}` : ''}`
    : cur.url

  return <div className={`drawer-backdrop${closing ? ' closing' : ''}`}>
    <div className="drawer report-viewer" onClick={(e) => e.stopPropagation()}>
      <div className="drawer-head">
        <div>
          <strong>{cur.name}</strong>
          <div className="muted" style={{ fontSize: 12 }}>
            {cur.reportType || '报告原件'} · {cur.hospital || '医院未填'} · {cur.reportDate || '日期待确认'}
            {cur.pageCount ? ` · 共 ${cur.pageCount} 页` : ''}
          </div>
        </div>
        <div className="drawer-actions">
          {cur.isPdf && <>
            <button className="btn sm" disabled={!page || page <= 1} onClick={() => setPage((p) => Math.max((p ?? 1) - 1, 1))}>上一页</button>
            <span className="muted" style={{ fontSize: 12, alignSelf: 'center' }}>{page ?? '—'} / {cur.pageCount ?? '—'}</span>
            <button className="btn sm" disabled={page != null && cur.pageCount != null && page >= cur.pageCount} onClick={() => setPage((p) => Math.min((p ?? 0) + 1, cur.pageCount ?? 1))}>下一页</button>
            <button className="btn sm" onClick={() => setZoom((z) => Math.max(0.6, +(z - 0.2).toFixed(1)))}>−</button>
            <button className="btn sm" onClick={() => setZoom((z) => Math.min(2, +(z + 0.2).toFixed(1)))}>＋</button>
          </>}
          <span className="tag">系统内查看</span>
        </div>
        <button className="drawer-x" onClick={onClose} aria-label="关闭">×</button>
      </div>
      <div className="drawer-body" style={{ background: '#2b2b2b' }}>
        {cur.isPdf
          ? <iframe src={src} title="报告原件" style={{ width: `${zoom * 100}%`, height: '100%', border: 0, display: 'block', margin: '0 auto' }} />
          : <img src={src} alt="报告原件" style={{ maxWidth: '100%', maxHeight: '100%', display: 'block', margin: '0 auto', transform: `scale(${zoom})`, transformOrigin: 'top center' }} />}
      </div>
      <div className="drawer-foot">
        <span className="muted" style={{ fontSize: 12 }}>原件仅在本机解密显示，查看记录不上传。点右上角 × 关闭。</span>
        {showGotoProof && cur.reportId && onGotoProof && (
          <button className="btn sm accent" onClick={() => onGotoProof(cur.reportId!)}>去校对这份报告</button>
        )}
      </div>
    </div>
  </div>
}
