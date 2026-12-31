import { useEffect, useRef, useState } from 'react'
import { useExit } from '../hooks/useExit'

/** 系统统一模态弹窗（v0.3.7）：替代 window.confirm / window.prompt / window.alert。

- kind="confirm"：确认弹窗（标题 + 说明文字 + 取消 / 确认）
- kind="prompt"：输入弹窗（标题 + 说明 + 输入框 + 取消 / 确认）
- kind="alert"：提示弹窗（标题 + 说明 + 知道了）
属性：danger 时确认按钮用红色（删除类操作）。
 */

export type SystemModalSpec =
  | { kind: 'confirm'; title: string; message?: string; confirmText?: string; danger?: boolean; onConfirm: () => void; onCancel?: () => void }
  | { kind: 'prompt'; title: string; message?: string; defaultValue?: string; placeholder?: string; confirmText?: string; onConfirm: (value: string) => void; onCancel?: () => void }
  | { kind: 'alert'; title: string; message?: string; confirmText?: string }

export default function ConfirmModal({ spec, onClose }: { spec: SystemModalSpec | null; onClose: () => void }) {
  const { mounted, closing } = useExit(!!spec)
  const [value, setValue] = useState('')
  const inputRef = useRef<HTMLInputElement | null>(null)
  const lastSpec = useRef<SystemModalSpec | null>(null)
  if (spec) lastSpec.current = spec
  const cur = spec ?? lastSpec.current

  useEffect(() => {
    if (!spec) return
    if (spec.kind === 'prompt') {
      setValue(spec.defaultValue ?? '')
      // 自动聚焦输入框
      const t = window.setTimeout(() => inputRef.current?.select(), 30)
      return () => window.clearTimeout(t)
    }
  }, [spec])

  useEffect(() => {
    if (!spec) return
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') { onCancel(); return }
      if (e.key === 'Enter' && spec.kind !== 'alert') {
        // 输入框里 Enter = 确认
        e.preventDefault()
        accept()
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [spec])

  if (!mounted || !cur) return null

  function onCancel() {
    if (cur && cur.kind !== 'alert') cur.onCancel?.()
    onClose()
  }
  function accept() {
    if (!cur) return
    if (cur.kind === 'confirm') { cur.onConfirm(); onClose() }
    else if (cur.kind === 'prompt') { const v = value.trim(); if (!v) return; cur.onConfirm(v); onClose() }
    else onClose()
  }

  const danger = cur.kind === 'confirm' && cur.danger
  return (
    <div className={`sys-mask${closing ? ' closing' : ''}`} onClick={(e) => { if (e.target === e.currentTarget) onCancel() }}>
      <div className="sys-modal" role="dialog" aria-modal="true" aria-label={cur.title} onClick={(e) => e.stopPropagation()}>
        <div className="sys-modal-head">
          <h3>{cur.title}</h3>
          <button className="sys-x" onClick={onCancel} aria-label="关闭">×</button>
        </div>
        <div className="sys-modal-body">
          {cur.message && <p className="sys-msg" style={{ whiteSpace: 'pre-wrap' }}>{cur.message}</p>}
          {cur.kind === 'prompt' && (
            <input
              ref={inputRef}
              className="sys-input"
              value={value}
              placeholder={cur.placeholder}
              onChange={(e) => setValue(e.target.value)}
            />
          )}
        </div>
        <div className="sys-modal-foot">
          {cur.kind !== 'alert' && <button className="sys-btn" onClick={onCancel}>取消</button>}
          <button className={`sys-btn ${danger ? 'danger' : 'accent'}`} onClick={accept}>
            {cur.confirmText || (cur.kind === 'alert' ? '知道了' : cur.kind === 'prompt' ? '确定' : '确认')}
          </button>
        </div>
      </div>
    </div>
  )
}
