import { useEffect, useRef, useState } from 'react'

/** 退场收尾时长（ms）：与 CSS 里的收回动画对齐（drawer 320ms / 弹窗 240ms），统一留 300ms 余量。
 *  抽屉、弹窗的退场都 ≤ 320ms，所以 300ms 足够播完；播完后节点才从 DOM 移除，避免「啪」地瞬断。 */
export const EXIT_MS = 300

/** 弹窗/抽屉退场：show=false 后先挂 closing 播收回动画，EXIT_MS 后再卸载。
 *  mounted=true 时渲染；closing=true 时挂 .closing 类触发退场动画。 */
export function useExit(show: boolean, duration: number = EXIT_MS): { mounted: boolean; closing: boolean } {
  const [mounted, setMounted] = useState(show)
  const [closing, setClosing] = useState(false)
  // 用 ref 记录「当前是否挂着」，不放进依赖：避免 show 变化时因旧闭包里 mounted=false 而漏播退场
  const mountedRef = useRef(show)
  useEffect(() => {
    if (show) {
      mountedRef.current = true
      setClosing(false)
      setMounted(true)
      return
    }
    if (!mountedRef.current) return
    // 等一帧再挂 .closing：保证入场动画/首帧布局已完成，退场 transition/animation 能正常接上（不会点关闭时闪断）
    let timer = 0
    const raf = requestAnimationFrame(() => {
      setClosing(true)
      timer = window.setTimeout(() => {
        mountedRef.current = false
        setMounted(false)
        setClosing(false)
      }, duration)
    })
    return () => { cancelAnimationFrame(raf); window.clearTimeout(timer) }
  }, [show, duration])
  return { mounted, closing }
}
