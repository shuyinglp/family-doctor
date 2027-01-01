import { Fragment, useEffect, useLayoutEffect, useRef, useState } from 'react'
import * as echarts from 'echarts'
import type { CSSProperties, FormEvent, ReactNode } from 'react'
import ReportViewer from './components/ReportViewer'
import HealthRecordModal from './components/HealthRecordModal'
import CheckupUploadModal from './components/CheckupUploadModal'
import ConfirmModal, { type SystemModalSpec } from './components/ConfirmModal'
import HealthDataManage from './components/HealthDataManage'
import { useExit } from './hooks/useExit'
import maleBodyImg from './assets/body-male.png'
import femaleBodyImg from './assets/body-female.png'
import type { ViewDoc } from './components/ReportViewer'
import {
  api,
  jsonInit,
  listTimeline,
  listTimelineRecent,
  type ChatMessage,
  type ChatMeasurement,
  type ChatMeta,
  type ChatSession,
  type ChatSource,
  type ConfirmResult,
  type Evidence,
  type ExtractedField,
  type GrowthBundle,
  type GrowthPoint,
  type Insight,
  type Member,
  type Medication,
  uploadCheckupReport,
  importBackup,
  listMedications,
  type ModelConfig,
  type ModelPreset,
  type ModelTestResult,
  type Observation,
  type ParseJob,
  type ReferenceRange,
  type Reminder,
  type Report,
  type ReportSummary,
  type TimelineNode,
  type Stats,
  type HealthProfile,
  type KeyMetrics,
  type KeyRow,
  type OrganIssue,
  type SummaryContent,
  type TrendPoint,
  type VisitDigest,
  type VisitPack,
  type WearableReading,
  type UpdateStatus,
  checkUpdate,
  type ReminderPage,
  type ReminderRow,
  type ReminderTab,
  type ReportListRow,
  type ReportPage,
  listReminderPage,
  listReportsPage,
  reminderSummary,
  type ReminderSummary,
  attentionSummary,
  type AttentionSummary,
  type AttentionItem,
  type AttentionMemberCount,
  attentionMemberCounts,
  pendingReportSummary,
  type PendingReportSummary,
  medicationSummary,
  type MedicationSummary,
  latestMetricsSummary,
  type LatestMetrics,
  reminderMemberCounts,
  autoRemindersFor,
  type CheckupUploadResult,
  uploadRecheckAsync,
  fetchCheckupResult,
  getParseJob,
} from './api'

// 9 项导航对齐最新原型；'proof' 为报告与校对页面的内部校对态，不在导航中显示。
type Page = 'dashboard' | 'member' | 'timeline' | 'trend' | 'report' | 'reports' | 'proof' | 'ai' | 'visit' | 'settings' | 'healthdata' | 'followup' | 'members'

const ICONS: Record<string, ReactNode> = {
  stethoscope: <><path d="M6 3v4a5 5 0 0 0 10 0V3" /><path d="M4.5 3h3M14.5 3h3" /><path d="M11 12v3" /><circle cx="11" cy="18" r="3" /></>,
  home: <><path d="M3 10.5 12 3l9 7.5" /><path d="M5.5 9.5V20h13V9.5" /><path d="M9.5 20v-6h5v6" /></>,
  users: <><circle cx="9" cy="8" r="3" /><path d="M3 20c0-3 2.7-5 6-5s6 2 6 5" /><path d="M16 5.5a3 3 0 0 1 0 5" /><path d="M18 15c2 .7 3 2.3 3 5" /></>,
  upload: <><path d="M12 16V4" /><path d="m7.5 8.5 4.5-4.5 4.5 4.5" /><path d="M4 16v3.5h16V16" /></>,
  file: <><path d="M6 3h8l4 4v14H6z" /><path d="M14 3v5h4" /><path d="M9 12h6M9 16h6" /></>,
  clock: <><circle cx="12" cy="12" r="8.5" /><path d="M12 7v5l3.5 2" /></>,
  chart: <><path d="M3 19h18" /><path d="m4 15 4.5-5 4 3.5L20 6" /></>,
  message: <><path d="M4 5h16v11H9l-5 4z" /></>,
  calendar: <><rect x="3.5" y="5" width="17" height="15" rx="2" /><path d="M3.5 10h17M8 3.5v3M16 3.5v3" /></>,
  settings: <><circle cx="12" cy="12" r="3" /><path d="M12 3.5v2M12 18.5v2M3.5 12h2M18.5 12h2M5.7 5.7l1.4 1.4M16.9 16.9l1.4 1.4M18.3 5.7l-1.4 1.4M7.1 16.9l-1.4 1.4" /></>,
  plus: <path d="M12 5v14M5 12h14" />,
  edit: <><path d="M4 20h4L19 9l-4-4L4 16z" /><path d="m14 6 4 4" /></>,
  database: <><ellipse cx="12" cy="6" rx="7.5" ry="3" /><path d="M4.5 6v6c0 1.7 3.4 3 7.5 3s7.5-1.3 7.5-3V6" /><path d="M4.5 12v6c0 1.7 3.4 3 7.5 3s7.5-1.3 7.5-3v-6" /></>,
  download: <><path d="M12 4v11" /><path d="m7.5 11 4.5 4.5 4.5-4.5" /><path d="M4 19h16" /></>,
  trash: <><path d="M4 7h16M9 7V5h6v2M6 7l1 13h10l1-13" /><path d="M10 11v5M14 11v5" /></>,
  alert: <><path d="M12 4 2.5 20h19z" /><path d="M12 10v4.5M12 17.5v.5" /></>,
  check: <path d="m5 12.5 4.5 4.5L19 7.5" />,
  down: <path d="m6 9 6 6 6-6" />,
  chevronLeft: <path d="m14 6-6 6 6 6" />,
  search: <><circle cx="10.5" cy="10.5" r="6.5" /><path d="m15.5 15.5 5 5" /></>,
  server: <><rect x="4" y="4" width="16" height="6" rx="1.5" /><rect x="4" y="14" width="16" height="6" rx="1.5" /><path d="M7 7h.01M7 17h.01" /></>,
  send: <><path d="M12 19V5" /><path d="m5.5 11.5 6.5-6.5 6.5 6.5" /></>,
  help: <><circle cx="12" cy="12" r="9" /><path d="M9.2 9.2a2.8 2.8 0 0 1 5.5.8c0 1.9-2.7 2.3-2.7 4" /><path d="M12 17v.01" /></>,
}

function Icon({ name, style }: { name: string; style?: CSSProperties }) {
  return <svg className="icon" viewBox="0 0 24 24" aria-hidden="true" style={style}>{ICONS[name]}</svg>
}

/** 家庭智能医生小图标（v10 · 心形脉搏）——已保留的简洁版，不拟人
 *  心形 = 关怀，交叉的脉搏折线 = 健康监测；常态呼吸/心跳/脉搏流动，思考时心跳加速 */
function DocIconPulse({ thinking }: { thinking?: boolean }) {
  return <>
    <span className="doc-mascot-glow" />
    <svg className="doc-mascot-svg" viewBox="0 0 48 48" role="img" aria-label="家庭智能医生">
      <defs>
        <linearGradient id="dmHeart" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0%" stopColor="#3f8f78" />
          <stop offset="100%" stopColor="#245a4a" />
        </linearGradient>
      </defs>
      <g className="dm-body">
        <path className="dm-heart" d="M24 41.6c-.6 0-1.1-.2-1.6-.6C14.4 35 6 28.4 6 19.8 6 14.3 10.2 10 15.7 10c3.5 0 6.4 1.6 8.3 4.2 1.9-2.6 4.8-4.2 8.3-4.2 5.5 0 9.7 4.3 9.7 9.8 0 8.6-8.4 15.2-16.4 21.2-.5.4-1 .6-1.6.6Z" fill="url(#dmHeart)" />
        <path className="dm-pulse" d="M13 23h5.6l2.2-5 3.2 9.8 2.4-5.6 1.4 2.8h5.4" fill="none" stroke="#fdfbf7" strokeWidth="2.1" strokeLinecap="round" strokeLinejoin="round" />
      </g>
    </svg>
  </>
}

/** 家庭智能医生拟人小形象（v11 · 「小医生」）——用极简圆角图形拼出一个医生：
 *  圆脑袋 + 头发 + 白大褂（领口 V 形）+ 听诊器 + 胸前红十字 + 笑眼 + 腮红。
 *  不做写实五官（避免走形）：眼睛用「弧线」、嘴用「弧线」，全部圆头粗线条，整体 88px。 */
function DocIconDoctor({ thinking }: { thinking?: boolean }) {
  return <div className={`doc-mascot doc-doctor ${thinking ? 'thinking' : ''}`} aria-hidden="true">
    <span className="doc-mascot-glow" />
    <svg className="doc-mascot-svg" viewBox="0 0 96 96" role="img" aria-label="家庭智能医生">
      <defs>
        <radialGradient id="ddSkin" cx="42%" cy="32%" r="75%">
          <stop offset="0%" stopColor="#fdeee2" />
          <stop offset="100%" stopColor="#f0cdb4" />
        </radialGradient>
        <linearGradient id="ddCoat" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor="#ffffff" />
          <stop offset="100%" stopColor="#efeae1" />
        </linearGradient>
        <linearGradient id="ddHair" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor="#4a3a32" />
          <stop offset="100%" stopColor="#2e211b" />
        </linearGradient>
      </defs>
      <g className="dd-body">
        {/* 白大褂：圆润肩膀 */}
        <path d="M20 92 C20 71, 32 61, 48 59 C64 61, 76 71, 76 92 C76 93.2, 74.6 94, 66 94 L30 94 C21.4 94, 20 93.2, 20 92 Z" fill="url(#ddCoat)" stroke="#ded7ca" strokeWidth="1.4" />
        {/* 领口 V 形翻领 + 红领带 */}
        <path d="M38 60 L48 74 L58 60 L53 56 L48 64 L43 56 Z" fill="#fff" stroke="#ddd6c9" strokeWidth="1.2" />
        <path d="M48 72 l-2.4 5 l2.4 3.4 l2.4 -3.4 z" fill="#e0707c" />
        {/* 听诊器：两根管 + 圆头 */}
        <path className="dd-steth" d="M40 62 C38 72, 41 78, 46 82" fill="none" stroke="#3f5a53" strokeWidth="2.2" strokeLinecap="round" />
        <path className="dd-steth" d="M56 62 C58 72, 55 78, 50 82" fill="none" stroke="#3f5a53" strokeWidth="2.2" strokeLinecap="round" />
        <circle className="dd-steth" cx="48" cy="84" r="4.2" fill="#2f443f" />
        <circle cx="48" cy="84" r="1.6" fill="#b7c8c2" />
        {/* 颈 */}
        <path d="M45 52 L45 62 C46 64, 50 64, 51 62 L51 52 Z" fill="#f1cfb6" />
        {/* 脑袋：圆润 */}
        <circle cx="48" cy="36" r="21" fill="url(#ddSkin)" />
        {/* 头发：圆弧发盖 + 两侧鬓发 */}
        <path d="M26 40 C24 20, 35 10, 48 10 C61 10, 72 20, 70 40 C70 50, 66 56, 61 58 C64 48, 64 32, 48 24 C32 32, 32 48, 35 58 C30 56, 26 50, 26 40 Z" fill="url(#ddHair)" />
        {/* 护士帽 / 医生帽：小小白帽 + 红十字 */}
        <path d="M36 22 C40 15, 56 15, 60 22 L58 26 C54 22, 42 22, 38 26 Z" fill="#fff" stroke="#e6ded1" strokeWidth="1.1" />
        <path d="M48 17v5M45.6 19.5h4.8" stroke="#e0707c" strokeWidth="1.9" strokeLinecap="round" />
        {/* 笑眼（弯弯的两条弧） */}
        <g className="dd-eyes">
          <path className="dd-eye" d="M39 34 C41 31.6, 44.4 31.6, 46.4 34" fill="none" stroke="#3a2b24" strokeWidth="2" strokeLinecap="round" />
          <path className="dd-eye" d="M49.6 34 C51.6 31.6, 55 31.6, 57 34" fill="none" stroke="#3a2b24" strokeWidth="2" strokeLinecap="round" />
        </g>
        {/* 腮红 */}
        <ellipse cx="36" cy="41" rx="3.6" ry="2.2" fill="#f0a892" opacity=".42" />
        <ellipse cx="60" cy="41" rx="3.6" ry="2.2" fill="#f0a892" opacity=".42" />
        {/* 笑嘴 */}
        <path className="dd-mouth" d="M43 43 C45 45.6, 51 45.6, 53 43" fill="none" stroke="#c9787a" strokeWidth="1.8" strokeLinecap="round" />
      </g>
    </svg>
  </div>
}

/** 家庭智能医生机器人形象（v12 · 「小机器人医生」）
 *  - 圆角机器人脑袋 + 圆角方身 + 两只圆眼睛 + 小天线 + 胸口心电屏 + 两侧小手臂；
 *  - 常态：呼吸浮动 + 眨眼（眼睛变细）+ 天线顶端灯闪烁 + 胸口心电屏脉搏流动；
 *  - 思考中：眼睛变大一圈、天线灯快闪、身体轻摆、头顶冒两粒小气泡。 */
function DocIconRobot({ thinking }: { thinking?: boolean }) {
  return <div className={`doc-mascot doc-robot ${thinking ? 'thinking' : ''}`} aria-hidden="true">
    <span className="doc-mascot-glow" />
    <svg className="doc-mascot-svg" viewBox="0 0 96 96" role="img" aria-label="家庭智能医生">
      <defs>
        <linearGradient id="rbHead" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor="#ffffff" />
          <stop offset="100%" stopColor="#eae5db" />
        </linearGradient>
        <linearGradient id="rbBody" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor="#f7f4ee" />
          <stop offset="100%" stopColor="#e6e0d4" />
        </linearGradient>
        <linearGradient id="rbScreen" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0%" stopColor="#3f8f78" />
          <stop offset="100%" stopColor="#245a4a" />
        </linearGradient>
      </defs>
      <g className="rb-body">
        {/* 天线 */}
        <g className="rb-antenna">
          <path d="M48 14 V22" fill="none" stroke="#3f5a53" strokeWidth="2.4" strokeLinecap="round" />
          <circle className="rb-tip" cx="48" cy="11" r="3.2" fill="#e0707c" />
          <circle className="rb-tip-glow" cx="48" cy="11" r="6" fill="#e0707c" opacity=".18" />
        </g>
        {/* 两侧小手臂 */}
        <g className="rb-arms">
          <path d="M20 52 C12 54, 10 62, 14 68" fill="none" stroke="#cfc8ba" strokeWidth="5" strokeLinecap="round" />
          <path d="M76 52 C84 54, 86 62, 82 68" fill="none" stroke="#cfc8ba" strokeWidth="5" strokeLinecap="round" />
          <circle cx="14" cy="69" r="4.4" fill="#f0ece3" stroke="#cfc8ba" strokeWidth="1.6" />
          <circle cx="82" cy="69" r="4.4" fill="#f0ece3" stroke="#cfc8ba" strokeWidth="1.6" />
        </g>
        {/* 身体（圆角梯形） */}
        <path d="M26 88 C26 78, 32 70, 42 68 L54 68 C64 70, 70 78, 70 88 C70 90, 68 91, 64 91 L32 91 C28 91, 26 90, 26 88 Z" fill="url(#rbBody)" stroke="#d6cfc2" strokeWidth="1.4" />
        {/* 胸口心电屏 */}
        <rect x="35" y="73" width="26" height="14" rx="5" fill="url(#rbScreen)" />
        <path className="rb-pulse" d="M38 80 h4.6 l1.8-3.4 2.8 7 2-4.2 h3.2 l1-2 1.6 3.4 h3.4" fill="none" stroke="#fdfbf7" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" />
        {/* 脖子 */}
        <rect x="43" y="60" width="10" height="9" rx="3" fill="#d9d1c3" />
        {/* 脑袋 */}
        <rect x="20" y="22" width="56" height="42" rx="15" fill="url(#rbHead)" stroke="#d6cfc2" strokeWidth="1.6" />
        {/* 耳侧圆片 */}
        <rect x="14" y="36" width="8" height="14" rx="4" fill="#d9d1c3" />
        <rect x="74" y="36" width="8" height="14" rx="4" fill="#d9d1c3" />
        {/* 面罩（双眼） */}
        <rect x="28" y="32" width="40" height="22" rx="10" fill="#2f443f" />
        {/* 眼睛 */}
        <g className="rb-eyes">
          <ellipse className="rb-eye" cx="40" cy="43" rx="4.8" ry="5.8" fill="#fdfbf7" />
          <ellipse className="rb-eye" cx="56" cy="43" rx="4.8" ry="5.8" fill="#fdfbf7" />
          <circle className="rb-pupil" cx="41.2" cy="42" r="1.8" fill="#3f8f78" />
          <circle className="rb-pupil" cx="57.2" cy="42" r="1.8" fill="#3f8f78" />
        </g>
        {/* 小嘴：屏幕下方一条弧，像在笑 */}
        <path className="rb-mouth" d="M44 49.4 C46 51, 50 51, 52 49.4" fill="none" stroke="#7fb3a4" strokeWidth="1.6" strokeLinecap="round" />
      </g>
    </svg>
  </div>
}

/** 智能医生「思考中」气泡（参考 ChatGPT 式思考态）
 *  - 左侧小机器人头像 + 动态状态文字（按阶段轮播）+ 计时器 mm:ss
 *  - 让用户在看第一条回答前就知道「医生在干活」，而不是干等一片空白
 *  - thinkingStep 由调用方按耗时推进（0 刚开始 → 后续） */
const THINK_STEPS = ['正在读取你的健康档案…', '正在翻看历史体检报告…', '正在核对指标与趋势…', '正在组织回答…']
function DocThinkingBubble({ step, seconds, label }: { step: number; seconds: number; label?: string }) {
  const mm = String(Math.floor(seconds / 60)).padStart(2, '0')
  const ss = String(seconds % 60).padStart(2, '0')
  const text = label || THINK_STEPS[Math.min(step, THINK_STEPS.length - 1)]
  return <div className="doc-thinking-card" aria-live="polite">
    <div className="doc-thinking-avatar">
      <svg viewBox="0 0 96 96" width="22" height="22" aria-hidden="true">
        <rect x="20" y="22" width="56" height="42" rx="15" fill="#f7f4ee" stroke="#d6cfc2" strokeWidth="2" />
        <rect x="28" y="32" width="40" height="22" rx="10" fill="#2f443f" />
        <ellipse cx="40" cy="43" rx="4.6" ry="5.6" fill="#fdfbf7" />
        <ellipse cx="56" cy="43" rx="4.6" ry="5.6" fill="#fdfbf7" />
        <circle cx="41.2" cy="42" r="1.8" fill="#3f8f78" />
        <circle cx="57.2" cy="42" r="1.8" fill="#3f8f78" />
        <path d="M48 14 V22" stroke="#3f5a53" strokeWidth="2.6" strokeLinecap="round" />
        <circle cx="48" cy="11" r="3.2" fill="#e0707c" />
      </svg>
    </div>
    <div className="doc-thinking-main">
      <span className="doc-thinking-name">家庭智能医生</span>
      <div className="doc-thinking-pill">
        <span className="doc-thinking-spinner" aria-hidden="true" />
        <span className="doc-thinking-text">{text}</span>
        <span className="doc-thinking-dots" aria-hidden="true"><i /><i /><i /></span>
        <span className="doc-thinking-timer">{mm}:{ss}</span>
      </div>
    </div>
  </div>
}

/** 目前的 DocMascot：默认用「拟人小医生」，需要时可切回心形脉搏图标（DocIconPulse） */
function DocMascot({ thinking }: { thinking?: boolean }) {
  return <DocIconRobot thinking={thinking} />
}


// 需要「当前查看成员」的页面（顶栏成员切换只在这几个页面显示）
const TOP_MEMBER_PAGES: Page[] = ['member', 'timeline', 'report', 'trend', 'visit']

const NAV_GROUPS: { label: string; items: { id: Page; label: string; icon: string }[] }[] = [
  { label: '智能医生', items: [
    { id: 'ai', label: '问医生', icon: 'message' },
  ] },
  { label: '健康档案', items: [
    { id: 'dashboard', label: '家庭总览', icon: 'home' },
    { id: 'member', label: '成员主页', icon: 'users' },
    { id: 'timeline', label: '健康历程', icon: 'clock' },
    { id: 'report', label: '综合报告', icon: 'chart' },
    { id: 'visit', label: '就诊准备', icon: 'calendar' },
  ] },
  { label: '数据管理', items: [
    { id: 'members', label: '家庭成员', icon: 'users' },
    { id: 'healthdata', label: '健康记录', icon: 'database' },
    { id: 'followup', label: '复查管理', icon: 'calendar' },
    { id: 'reports', label: '报告校对', icon: 'file' },
    { id: 'settings', label: '系统设置', icon: 'settings' },
  ] },
]

const PAGE_META: Record<Page, [string, string]> = {
  dashboard: ['家庭总览', '一屏看清全家健康状况'],
  member: ['成员主页', '个人健康档案 · 由报告自动汇聚，无手动录入'],
  timeline: ['健康历程', '全量节点 · 按事件类型与日期筛选'],
  trend: ['指标趋势', '同一指标的历次结果变化 · 儿科使用独立区间'],
  report: ['综合健康报告', '异常提醒 + 关键指标变化 + 人体健康画像 · 由历史报告自动汇总'],
  healthdata: ['健康记录', '集中查看和管理每次生病、体检的资料（报告 / 用药 / 手术）'],
  reports: ['报告校对', '核对识别结果，未确认的字段不会进入健康记录'],
  proof: ['报告校对', '检查日期、异常项与低置信度字段需人工确认'],
  ai: ['问医生', '基于个人健康记录的历史报告做对比 · 结论均附来源，可点击回到指标或报告'],
  visit: ['就诊准备', '携带报告与建议问题清单，可导出一页 A4'],
  settings: ['系统设置', '参考区间、数据备份、模型配置'],
  followup: ['复查管理', '全家复查一览 · 按状态与成员筛选，上传复查报告后自动匹配完成'],
  members: ['家庭成员', '家庭成员档案 · 查看、编辑与删除'],
}

const SUMMARY_LABEL: Record<string, string> = { overall: '总体结论', abnormal: '异常项解读', followup: '复查/就诊建议' }
const EVENT_LABEL: Record<string, string> = { checkup: '体检', lab: '检验', visit: '就诊', imaging: '影像', medication: '用药', vaccine: '疫苗', surgery: '手术', hospitalization: '住院', illness: '病程', rehab: '康复', other: '其他' }
// FR-13：7 大类报告类型（与后端 report_type.REPORT_TYPES 一致；旧文案「影像报告」已统一为「检查影像」）
const REPORT_TYPE_OPTIONS = ['体检报告', '检验单', '检查影像', '病理报告', '出院小结', '门诊病历', '其他']

const emptyMember = { name: '', relation: '', gender: '', birth_date: '', blood_type: '', allergies: '', note: '' }
const emptyObservation = {
  item_code: '', item_name: '', category: '', value_raw: '', unit: '',
  ref_low: '', ref_high: '', ref_text: '', measured_at: new Date().toISOString().slice(0, 10),
}

interface RecentNode {
  id: number; member_id: number; title: string; date: string; end_date: string; eventType: string
  report_id: number | null; hospital: string; reportCount: number
  // v5.25：与时间线卡片结构对齐（摘要/机构/指标数/异常数），手动录入的体检也有
  summary: string; location: string; observation_count: number; abnormal_count: number
  /** v0.3.0：统一记录类型 sick / checkup / chronic（长期性疾病）—— 前端判断记录类型只用它，不用 node_kind */
  record_kind?: string | null
  /** 节点的日期形态（point=单日 / episode=时间段）：只决定「是单日还是区间」这类形态问题 */
  node_kind?: string | null
}


// ── v4.2 人体健康画像卡：器官分布（对应体检报告“健康警示灯”）───────────

// ══════════════════════════════════════════════════════════════════
// v4.4 图文结合：人体健康画像（SVG 人体图）+ 异常指标历史提醒（时间轴图）
// 取代原「关键指标综合对比表」的表格视图（表格 → 图形 + 卡片，少数据堆砌）
// ══════════════════════════════════════════════════════════════════

// 前端兜底映射：如果报告器官归类和人体器官槽位名称不完全一致
const ORGAN_SLOT_KEYS: Record<string, string[]> = {
  '眼': ['eye'], '耳鼻喉': ['ent'], '口腔': ['mouth'], '甲状腺': ['thyroid'],
  '胸腔/肺': ['lung'], '心脏': ['heart'],
  '肝': ['liver'], '胆': ['gallbladder'], '胰': ['pancreas'], '脾': ['spleen'],
  '肾': ['kidney'], '胃肠': ['stomach'], '脊柱/颈椎': ['spine'],
  '泌尿/前列腺': ['urinary'], '头颈/血管': ['vessels'], '内分泌/代谢': ['metabolic'],
  '血液': ['blood'], '肿瘤标志物': ['tumor'], '一般检查': ['general'], '其他': [],
}
// v5.24：推荐问题不再写死——由后端 /chat/suggestions 按当前家庭档案动态生成（成员/体检/异常/提醒变化即更新）
const QUICK_QUESTIONS = [
  '最近一次体检有什么异常？',
  '我的尿酸变化怎么样？',
  '体重超了该怎么减？',
  '复查该挂什么科？',
]
const SLOT_LABEL: Record<string, string> = {
  brain: '脑 / 头颈', eye: '眼', ent: '耳鼻喉', mouth: '口腔', thyroid: '甲状腺',
  lung: '胸腔 / 肺', heart: '心脏', liver: '肝', stomach: '胃肠', pancreas: '胰',
  spleen: '脾', kidney: '肾', gallbladder: '胆', spine: '脊柱 / 颈椎', urinary: '泌尿 / 前列腺',
  vessels: '血管 / 血脂', metabolic: '代谢', blood: '血液', tumor: '肿瘤标志物', general: '其他检查',
}
// 器官数据（来自 healthProfile.organs 的 organ 字段，如「胸腔/肺」「肝」「胆」…）→ 人体 svg 槽位
function slotForOrgan(organ: string): string[] {
  const direct = ORGAN_SLOT_KEYS[organ]
  if (direct) return direct
  const hits = Object.keys(ORGAN_SLOT_KEYS).filter((k) => organ.includes(k) || k.includes(organ))
  return hits.length ? ORGAN_SLOT_KEYS[hits[0]] : []
}
// 发现详情清洗：去掉 PDF 抽文本带来的多余空格、审签/审核尾巴
function cleanDetail(text: string): string {
  let t = (text || '').replace(/[\u4e00-\u9fa5A-Za-z0-9%.,，。；;、：:（()）～~<>≤≥+\-\/*× ]+[\n\r]?[\u4e00-\u9fa5A-Za-z0-9%.,，。；;、：:（()）～~<>≤≥+\-\/*× ]*/g, m => m)
  t = t.replace(/([\u4e00-\u9fa5])\s+(?=[\u4e00-\u9fa5])/g, '$1')
  t = t.replace(/[\s\u3000]+/g, ' ').trim()
  t = t.replace(/\s*(初审|终审|审核|复核)?(医师|医生|时间|日期)?\s*[:：]?\s*(\d{4}-\d{2}-\d{2})?\s*[，。]?\s*$/, '')
  t = t.replace(/\s*(初审|终审)(医师|时间|日期)?\s*[:：]\s*\d{4}-\d{2}-\d{2}\s*[，。]?/g, '')
  t = t.replace(/\s*(初审|终审)(医师|时间|日期)?\s*[:：]\s*/g, '')
  return t.trim()
}

// 颜色：异常 / 待关注 / 正常
const SLOT_STATUS = (issues: OrganIssue[] | undefined) => {
  if (!issues || !issues.length) return 'normal'
  if (issues.some((i) => i.severity === 'important')) return 'danger'
  if (issues.some((i) => i.severity === 'attention')) return 'warn'
  return 'info'
}

// ── 人体图（正面示意图，非医学绘图；只表示部位相关性） ──────────────
// v4.5 人体示意图：参考体检报告「健康警示灯」页的版式
// 蓝色扁平人体剪影 + 深蓝器官 + 左右两列中文器官名（带圆形图标）+ 异常留（橙色 ★）
// v0.3.6 健康警示灯：男 / 女两张原图（人体+器官+连线+器官小图标），标签文字由代码渲染
// 行坐标 = 原图 2030×2898（男）/ 1998×2866（女）上的图标行中心 y；无图标的标签按行距排在末尾
const WARN_ROWS: {
  male: { w: number; h: number; left: [number, string][]; right: [number, string][] }
  female: { w: number; h: number; left: [number, string][]; right: [number, string][] }
} = {
  male: {
    w: 2030, h: 2898,
    left: [[203, '头部'], [382, '眼'], [569, '耳鼻喉'], [755, '口腔'], [934, '颈部'], [1121, '胸腔'], [1299, '心脏'], [1486, '颈椎/腰椎'], [1671, '其他部位']],
    right: [[203, '甲状腺'], [382, '肝'], [569, '胆'], [755, '胰'], [934, '脾'], [1121, '肾'], [1299, '胃肠'], [1486, '输尿管/前列腺/膀胱'], [1671, '其他检查']],
  },
  female: {
    w: 1998, h: 2866,
    left: [[197, '头部'], [373, '眼'], [559, '耳鼻喉'], [745, '口腔'], [923, '颈部'], [1109, '胸腔'], [1287, '心脏'], [1473, '颈椎/腰椎'], [1653, '其他部位']],
    right: [[197, '甲状腺'], [373, '乳房'], [559, '肝'], [745, '胆'], [923, '胰'], [1109, '脾'], [1286, '肾'], [1473, '胃肠'], [1650, '子宫附件'], [1828, '输尿管/膀胱'], [2008, '其他检查']],
  },
}
// 标签名 → 画像槽位（多个槽位用数组；null = 该标签不参与异常高亮）
const WARN_LABEL_SLOTS: Record<string, string[] | null> = {
  '头部': ['head'], '眼': ['eye'], '耳鼻喉': ['ent'], '口腔': ['mouth'], '颈部': ['spine'], '胸腔': ['lung'], '心脏': ['heart'],
  '颈椎/腰椎': ['spine'], '其他部位': null,
  '甲状腺': ['thyroid'], '乳房': null, '肝': ['liver'], '胆': ['gallbladder'], '胰': ['pancreas'], '脾': ['spleen'],
  '肾': ['kidney'], '胃肠': ['stomach'], '子宫附件': null, '输尿管/前列腺/膀胱': ['urinary'], '输尿管/膀胱': ['urinary'], '其他检查': ['general'],
}

/** v5.14：儿童生长曲线 —— WHO 0–5 岁 LMS 参考百分位带（P3/P15/P50/P85/P97）+ 测量点；身高/体重/头围三张图并排平铺。 */
/** v0.3.6 版本更新检查卡片（设置页）：显示当前版本 / 最新版本 / 上次检查；有新版本时展示下载区。
 *  只做提示 + 下载，不自动安装（用户手动解压，保留 data/ 与 .venv/）。 */
function bytesText(n: number): string {
  if (!n) return ''
  if (n >= 1024 * 1024) return `${(n / 1024 / 1024).toFixed(1)} MB`
  return `${Math.max(1, Math.round(n / 1024))} KB`
}

function UpdateCard({ status, checking, onCheck, onOpenNotes }: { status: UpdateStatus | null; checking: boolean; onCheck: () => void; onOpenNotes: () => void }) {
  const s = status
  const has = !!s?.has_update
  const err = s?.error || ''
  const stateText = has ? '有新版本' : err ? '无法检查' : s ? '已是最新' : '检查中…'
  const stateCls = has ? 'neg' : err ? 'warn' : 'accent'
  return <div className="card up-card">
    <div className="card-head"><h2 className="card-title">检查更新</h2><span className="spacer" /><span className={`tag ${stateCls}`}>{stateText}</span></div>
    <div className="up-row"><span className="up-k">当前版本</span><span className="up-v"><span className="mono">{s?.current || '—'}</span><span className="muted">本地已安装</span></span></div>
    <div className="up-row"><span className="up-k">最新版本</span><span className="up-v">
      {s?.latest ? <span className="mono">{s.latest}</span> : null}
      {has ? <span className="up-status new"><span className="d" />有新版本</span>
        : err ? <span className="up-status err"><span className="d" />无法连接 GitHub（网络不可用或超时）</span>
        : <span className="up-status ok"><span className="d" />已是最新</span>}
    </span></div>
    <div className="up-row"><span className="up-k">上次检查</span><span className="up-v muted">{s?.checked_at ? s.checked_at.replace('T', ' ').slice(0, 16) + ' · 来源 GitHub Releases' : '—'}</span></div>
    <div className="up-row"><span className="up-k" /><span className="up-v"><button className="btn sm accent" onClick={onCheck} disabled={checking}>{checking ? '正在检查…' : '检查更新'}</button>{has && <button className="btn sm" onClick={onOpenNotes}>查看更新说明</button>}</span></div>
    {has && <div className="up-dl">
      <h4>新版本 {s.latest} 已发布 <span className="tag neg">有新版本</span></h4>
      <div className="file"><span className="name">{s.zip_name || `family-doctor-${s.latest}.zip`}</span>{s.zip_size > 0 && <span className="size">{bytesText(s.zip_size)}</span>}
        <span className="spacer" />
        {s.zip_url && <a className="btn sm accent" href={s.zip_url} target="_blank" rel="noreferrer"><Icon name="download" />下载 zip</a>}
        <a className="btn sm" href={s.html_url} target="_blank" rel="noreferrer">查看 Release</a>
      </div>
      <ol style={{ marginTop: 8 }}>
        <li>下载后<b>解压</b>得到 <code>family-doctor-{s.latest}</code> 文件夹；</li>
        <li>把旧的 <code>.venv</code> 和 <code>data</code> 目录复制到新目录（<b>data 是你的健康数据，务必保留</b>）；</li>
        <li>在新目录双击 <code>启动桌面版.bat</code>，确认版本号变成 {s.latest} 即可。</li>
      </ol>
      <p className="up-note">系统不会自动安装或覆盖程序，由你确认后手动解压；更新只换程序，不会动 data/ 里的数据。</p>
    </div>}
    <p className="up-note">版本信息来自 GitHub Release（shuyinglp/family-doctor）；每次检查会请求 GitHub 的 releases 接口，离线时自动降级为「无法检查」。</p>
  </div>
}

function GrowthChart({ bundle, kind }: { bundle: GrowthBundle; kind: 'height' | 'weight' | 'head' }) {
  const KINDS: { key: 'height' | 'weight' | 'head'; label: string; unit: string }[] = [
    { key: 'height', label: '身高', unit: 'cm' },
    { key: 'weight', label: '体重', unit: 'kg' },
    { key: 'head', label: '头围', unit: 'cm' },
  ]
  const meta = KINDS.find((k) => k.key === kind) ?? KINDS[0]
  // 图表坐标系（每张小图）
  const W = 400, H = 230, L = 34, R = 26, T = 12, B = 26
  const monthMax = bundle.month_max ?? 60
  const curve = bundle.curves[kind]
  const points = bundle.series.filter((p) => p.kind === kind && p.value !== null && p.month != null)
  const entries: { pct: number; pts: [number, number][] }[] = curve
    ? Object.entries(curve.lines).map(([k, v]) => ({ pct: Number(k), pts: v as [number, number][] })).sort((a, b) => a.pct - b.pct)
    : []
  const sorted = entries.map((e) => e.pts)
  const allVals = [...sorted.flat().map((p) => p[1]), ...points.map((p) => p.value as number)]
  const yMin = allVals.length ? Math.floor(Math.min(...allVals) * 0.98) : 0
  const yMax = allVals.length ? Math.ceil(Math.max(...allVals) * 1.02) : 1
  const x = (m: number) => L + (Math.max(0, Math.min(monthMax, m)) / monthMax) * (W - L - R)
  const y = (v: number) => H - B - ((v - yMin) / (yMax - yMin || 1)) * (H - T - B)
  const pathOf = (pts: [number, number][]) => pts.map(([m, v], i) => `${i === 0 ? 'M' : 'L'}${x(m).toFixed(1)},${y(v).toFixed(1)}`).join(' ')
  const band = sorted.length >= 2
    ? pathOf(sorted[0]) + ' ' + [...sorted[sorted.length - 1]].reverse().map(([m, v]) => `L${x(m).toFixed(1)},${y(v).toFixed(1)}`).join(' ') + ' Z'
    : ''
  const xTicks = [0, 12, 24, 36, 48, 60]
  const yTicks = [0, 0.25, 0.5, 0.75, 1].map((t) => yMin + (yMax - yMin) * t)
  const pctText = (p: number | null | undefined) => p === null || p === undefined ? '—' : (p > 99 ? '>99%' : p < 1 ? '<1%' : `${p}%`)
  const pctOf = (p: typeof points[number]) => pctText(p.kind === 'height' ? p.height_percentile : p.kind === 'weight' ? p.weight_percentile : p.head_percentile)
  const zOf = (p: typeof points[number]) => { const z = p.kind === 'height' ? p.height_z : p.kind === 'weight' ? p.weight_z : p.head_z; return z == null ? null : (z > 0 ? `+${z.toFixed(2)}` : z.toFixed(2)) }
  const latest = points.length ? points[points.length - 1] : null
  // v5.21：测量点悬停提示——SVG <title> 太迟钝且样式不可控，改为自绘 HTML tooltip（鼠标移入/聚焦即显示）
  const [hover, setHover] = useState<number | null>(null)
  const hp = hover != null ? points[hover] : null
  const tipW = 172, tipH = hp ? (zOf(hp) ? 76 : 62) : 0
  const tipLeft = hp ? Math.min(Math.max(x(hp.month as number) - tipW / 2, 2), W - tipW - 2) : 0
  const tipTop = hp ? Math.max(T, y(hp.value as number) - tipH - 12) : 0
  return <div className="gc-chart">
    <div className="gc-chart-head"><b>{meta.label}</b><span className="muted">{meta.unit}</span>{latest && <span className="gc-chart-latest">最近 {latest.value} {meta.unit} · {pctOf(latest)}</span>}</div>
    <svg viewBox={`0 0 ${W} ${H}`} className="gc-svg" role="img" aria-label={`${bundle.name || '儿童'} ${meta.label}生长曲线`}>
      {yTicks.map((t, i) => <g key={i}><line x1={L} x2={W - R} y1={y(t)} y2={y(t)} stroke="var(--line)" strokeWidth="1" /><text x={L - 5} y={y(t) + 3} textAnchor="end" fontSize="9" fill="var(--text-3,#9a948a)">{t.toFixed(0)}</text></g>)}
      {xTicks.map((m) => <g key={m}><line x1={x(m)} x2={x(m)} y1={T} y2={H - B} stroke="var(--line)" strokeWidth="1" opacity="0.5" /><text x={x(m)} y={H - B + 12} textAnchor="middle" fontSize="9" fill="var(--text-3,#9a948a)">{m}月</text></g>)}
      {band && <path d={band} fill="rgba(47,107,90,.07)" stroke="none" />}
      {entries.map((e, i) => <path key={e.pct} d={pathOf(e.pts)} fill="none" stroke={i === 0 || i === entries.length - 1 ? 'rgba(47,107,90,.35)' : i === 1 || i === entries.length - 2 ? 'rgba(47,107,90,.25)' : 'rgba(47,107,90,.65)'} strokeWidth={e.pct === 50 ? 1.8 : 1} />)}
      {entries.map((e) => {
        const last = e.pts[e.pts.length - 1]
        if (!last) return null
        return <text key={`lb-${e.pct}`} x={W - R + 2} y={y(last[1]) + 3} fontSize="8" fill="rgba(47,107,90,.75)">{e.pct}%</text>
      })}
      {points.length > 1 && <path d={pathOf(points.map((p) => [p.month as number, p.value as number]))} fill="none" stroke="var(--accent)" strokeWidth="2" strokeLinejoin="round" />}
      {points.map((p, i) => <g key={i} className="gc-dot" onMouseEnter={() => setHover(i)} onMouseLeave={() => setHover((h) => (h === i ? null : h))} onFocus={() => setHover(i)} onBlur={() => setHover((h) => (h === i ? null : h))} tabIndex={0}
        aria-label={`${p.date} ${meta.label} ${p.value} ${meta.unit} 百分位 ${pctOf(p)}`}>
        {/* 透明热区：把 3px 的小点扩到 22px，方便鼠标悬停 */}
        <circle cx={x(p.month as number)} cy={y(p.value as number)} r="11" fill="transparent" style={{ cursor: 'pointer' }} />
        {hover === i && <circle cx={x(p.month as number)} cy={y(p.value as number)} r="7" fill="rgba(47,107,90,.16)" pointerEvents="none" />}
        <circle cx={x(p.month as number)} cy={y(p.value as number)} r={hover === i ? 4.2 : 3.4} fill={p.level === 'high' || p.level === 'low' ? '#c0392b' : 'var(--accent)'} stroke="#fff" strokeWidth="1.4" pointerEvents="none" />
      </g>)}
      {hp && <g className="gc-tip" pointerEvents="none">
        <rect x={tipLeft} y={tipTop} width={tipW} height={tipH} rx="7" fill="var(--card, #fff)" stroke="var(--line, #d9d4c8)" strokeWidth="1" />
        <text x={tipLeft + 10} y={tipTop + 16} fontSize="10" fill="var(--text-2, #5b564c)">{hp.date}</text>
        <text x={tipLeft + 10} y={tipTop + 31} fontSize="11" fontWeight="600" fill="var(--text-1, #1f1c16)">{meta.label} {hp.value} {meta.unit}</text>
        <text x={tipLeft + 10} y={tipTop + 46} fontSize="10" fill="var(--text-2, #5b564c)">{hp.month != null ? `${hp.month} 月龄` : '—'} · 百分位 {pctOf(hp)}</text>
        {zOf(hp) && <text x={tipLeft + 10} y={tipTop + 61} fontSize="10" fill="var(--text-3, #9a948a)">Z 评分 {zOf(hp)}{hp.level === 'high' || hp.level === 'low' ? ' · 偏离正常范围' : ''}</text>}
      </g>}
    </svg>
    {points.length === 0 && <p className="gc-chart-empty">还没有{meta.label}记录</p>}
  </div>
}

function GrowthCurveCard({ bundle }: { bundle: GrowthBundle | null }) {
  if (!bundle) return <div className="card"><div className="card-head"><h2 className="card-title">儿童 · 生长曲线</h2></div><p className="muted" style={{ margin: 0 }}>正在读取生长曲线…</p></div>
  if (!bundle.available) return <div className="card">
    <div className="card-head"><h2 className="card-title">儿童 · 生长曲线</h2></div>
    <p className="muted" style={{ margin: 0 }}>{bundle.reason || '仅儿童成员适用（成长曲线不套用成人标准）。'}</p>
  </div>
  const hasAny = bundle.series.some((p) => p.value !== null)
  return <div className="card gc-card">
    <div className="card-head gc-head">
      <h2 className="card-title gc-title">{bundle.name || '儿童'} · 生长曲线</h2>
      <span className="tag accent gc-tag">WHO 0–5 岁</span>
      <span className="spacer" />
      <span className="muted" style={{ fontSize: 12 }}>{bundle.age_months != null ? `${Math.floor(bundle.age_months / 12)} 岁 ${Math.round(bundle.age_months % 12)} 个月` : ''}</span>
    </div>
    <p className="secondary" style={{ margin: '0 0 8px' }}>按<b>月龄</b>与<b>性别</b>对照 WHO 儿童生长标准（LMS）：灰带为 P3–P97 正常范围，五条线自下而上为 P3 / P15 / P50 / P85 / P97。</p>
    <div className="gc-legend"><span><i className="gc-sw gc-sw-band" />P3–P97 正常范围</span><span><i className="gc-sw gc-sw-p50" />P50 中位数</span><span><i className="gc-sw gc-sw-dot" />孩子的测量点</span></div>
    {!hasAny && <div className="gc-empty">
      <p style={{ margin: '0 0 4px' }}>下面三张是 <b>WHO 标准参考曲线</b>（同性别儿童的平均水平与正常范围）；还没有测量记录。</p>
      <p className="muted" style={{ margin: 0, fontSize: 12 }}>导入孩子的体检/儿保报告（含身高、体重、头围）后，会按测量时的月龄自动把实际点位标到曲线上。</p>
    </div>}
    <div className="gc-grid">
      <GrowthChart bundle={bundle} kind="height" />
      <GrowthChart bundle={bundle} kind="weight" />
      <GrowthChart bundle={bundle} kind="head" />
    </div>
    <p className="gc-note">参考：WHO 儿童生长标准（2006/2007，0–5 岁）。仅用于家庭趋势观察，不构成医学诊断；百分位超出 P3–P97 或曲线明显偏离时请咨询儿科医生。</p>
  </div>
}

/** v0.3.6 健康警示灯：男/女各一张原图（人体+器官+连线+器官小图标）等比缩小到高 300，
 *  标签文字由代码渲染并贴到对应图标外侧；有异常 = 橙色 + ★（可点击），无异常 = 蓝紫。 */
function BodyFigure({ profile, gender, selected, onPick }: { profile: HealthProfile; gender: string; selected: string; onPick: (key: string) => void }) {
  const issuesBySlot: Record<string, OrganIssue[]> = {}
  for (const g of profile.organs) for (const slot of slotForOrgan(g.organ)) issuesBySlot[slot] = [...(issuesBySlot[slot] || []), ...g.issues]
  // 系统/风险类（代谢/血液/肿瘤/一般检查）统一归到「其他检查」标签上
  const sysIssues = ['metabolic', 'blood', 'tumor', 'general'].flatMap((k) => issuesBySlot[k] || [])
  const rows = gender === 'female' ? WARN_ROWS.female : WARN_ROWS.male
  const bodySrc = gender === 'female' ? femaleBodyImg : maleBodyImg
  const figRef = useRef<HTMLDivElement | null>(null)
  const [figSize, setFigSize] = useState({ w: 0, h: 0 })
  useEffect(() => {
    const el = figRef.current
    if (!el) return
    const measure = () => setFigSize({ w: el.clientWidth, h: el.clientHeight })
    measure()
    const ro = new ResizeObserver(measure)
    ro.observe(el)
    return () => ro.disconnect()
  }, [])
  const imgW = rows.h ? figSize.h * rows.w / rows.h : 0
  const imgLeft = (figSize.w - imgW) / 2
  const imgRight = imgLeft + imgW
  const issueOf = (label: string): OrganIssue[] => {
    if (label === '其他检查') return sysIssues
    const slots = WARN_LABEL_SLOTS[label]
    if (!slots) return []
    return slots.flatMap((sl) => issuesBySlot[sl] || [])
  }
  const mk = (label: string, y: number, side: 'L' | 'R') => {
    const issues = issueOf(label)
    const bad = issues.length > 0
    const slots = WARN_LABEL_SLOTS[label] || []
    const sel = bad && selected !== '' && slots.some((sl) => sl === selected)
    const cls = `hp-lbl ${side}${bad ? ' bad' : ''}${sel ? ' sel' : ''}`
    const style = { top: (y / rows.h * 100).toFixed(3) + '%', ...(side === 'L' ? { right: Math.round(figSize.w - imgLeft + 4) + 'px' } : { left: Math.round(imgRight + 4) + 'px' }) }
    // 无异常的标签：纯文字，不可点击（无按钮语义、无手型、无 hover）
    if (!bad) {
      return <span key={side + label} className={cls} style={style}>{label}</span>
    }
    return <button
      key={side + label}
      className={cls}
      style={style}
      onClick={() => onPick(slots[0] || 'general')}
      title={`${label} · ${issues.length} 条发现`}
    >
      {side === 'L' && <span className="star">★</span>}
      <span>{label}</span>
      {side === 'R' && <span className="star">★</span>}
    </button>
  }
  return <div className="hp-warn-fig" ref={figRef}>
    <img src={bodySrc} alt="健康警示灯 · 人体示意图" style={{ height: 300 }} />
    {figSize.w > 0 && rows.left.map(([y, l]) => mk(l, y, 'L'))}
    {figSize.w > 0 && rows.right.map(([y, l]) => mk(l, y, 'R'))}
  </div>
}

/** v5.28 健康摘要卡：AI 生成的长摘要默认折叠（只显示结论摘要一行），展开再看趋势/异常/需关注，避免长文占满成员主页。 */
function SummaryCard({ summaryInsight, content, evidence, manualDates, onTrend, onReports, onImport, onCite }: {
  summaryInsight: Insight | null
  content: SummaryContent
  evidence: Evidence[]
  manualDates: Set<string>
  onTrend: () => void
  onReports: () => void
  onImport: () => void
  onCite: (index: number) => void
}) {
  // v5.29：默认展开（不再折叠）——折叠会让左栏变矮、与右栏高度不齐、留下大片空白，失去意义。
  // 内容较长时卡片自然向下延展，由页面整体滚动承载；两栏用 align-items:start 各自贴顶。
  const hasText = !!summaryInsight && (!!content.summary || content.trends.length > 0 || content.attention.length > 0)
  // 「证据 5、56、68」这类引用：把编号渲染成可点击的页码胶囊，点开原件并定位到对应页
  const evByIndex = new Map(evidence.map((e) => [e.index, e]))
  const renderLead = (text: string) => {
    if (!text.includes('证据')) return text
    const parts = text.split(/(证据\s*[\d、,，\s]+)/g)
    return parts.map((part, i) => {
      if (!/^证据/.test(part)) return <span key={i}>{part}</span>
      const nums = (part.match(/\d+/g) || []).map(Number).filter((n) => evByIndex.has(n))
      if (nums.length === 0) return <span key={i}>{part}</span>
      return <span key={i}>
        {part.replace(/证据\s*[\d、,，\s]+/, '')}
        <span className="cite-pill-wrap">证据
          {nums.map((n, k) => {
            const ev = evByIndex.get(n)!
            return <button key={n} className="cite-pill" title={`${ev.item_name} · ${ev.value}${ev.unit} · ${ev.date}${ev.page_no ? ` · 第 ${ev.page_no} 页` : ''}`} onClick={() => onCite(n)}>{n}</button>
          })}
        </span>
      </span>
    })
  }
  return <div className="card summary-card">
    <div className="card-head">
      <h2 className="card-title">健康摘要 <span className="muted" style={{ fontSize: 12, fontWeight: 400 }}>· AI 辅助生成，仅供参考</span></h2>
      <span className="spacer" />
      <span className="muted" style={{ fontSize: 12 }}>{summaryInsight ? summaryInsight.created_at.slice(0, 10) : '尚未生成'}</span>
    </div>
    {!summaryInsight && <div className="empty-guide"><p className="muted">{manualDates.size ? `暂无报告型摘要——该成员已有 ${manualDates.size} 次手动录入的体检测量记录（生长曲线 / 关键指标已经可用）；导入体检报告后会生成完整摘要。` : '还没有摘要——当前成员还没有可用的历史报告指标。'}</p><button className="btn sm accent" onClick={onImport}><Icon name="upload" />常规体检</button></div>}
    {summaryInsight && <>
      {content.summary && <p className="summary-lead">{renderLead(content.summary)}</p>}
      {content.trends.length > 0 && <div className="summary-block"><div className="summary-label">趋势</div><p style={{ margin: 0 }}>{content.trends.map((t) => t.text).join(' ')}</p>{content.trends[0]?.evidence?.[0] && <a className="cite" style={{ marginTop: 8, cursor: 'pointer' }} onClick={onTrend}>1</a>}</div>}
      {content.attention.length > 0 && <div className="summary-block"><div className="summary-label">异常项</div><p style={{ margin: 0 }}>{content.attention.map((t) => t.text).join(' ')}</p><a className="cite" style={{ marginTop: 8, cursor: 'pointer' }} onClick={onReports}>2</a></div>}
      {content.questions.length > 0 && <div className="summary-block"><div className="summary-label">需关注</div><p style={{ margin: 0 }}>{content.questions.join('；')}</p></div>}
      {!content.summary && content.trends.length === 0 && content.attention.length === 0 && content.questions.length === 0 && <p style={{ margin: 0 }} className="muted">摘要暂无内容。</p>}
    </>}
    <p className="muted" style={{ fontSize: 11, margin: '10px 0 0' }}>摘要基于历史体检报告生成，不含诊断结论；以医生面诊为准。点击「证据」编号可打开对应报告原件。</p>
  </div>
}

function BodyProfileCard({ profile, onView, onPick }: { profile: HealthProfile; onView: (reportId: number, page?: number | null) => void; onPick?: (code: string) => void }) {
  const [active, setActive] = useState('')
  const [selected, setSelected] = useState('')
  const pickSlot = (k: string) => {
    if (selected === k) { setSelected(''); setActive(''); return }
    setSelected(k); setActive(k)
    // 选中后把「该部位发现」滚到视野内，避免胶囊在下方被截断看不到
    window.setTimeout(() => {
      const el = document.querySelector('.hp-body-issues')
      if (el && !el.scrollIntoView) return
      el?.scrollIntoView({ block: 'nearest', behavior: 'smooth' })
      const card = document.querySelector('.hp-card')
      const rect = el?.getBoundingClientRect()
      if (card && rect && rect.bottom > window.innerHeight) card.scrollIntoView({ block: 'nearest', behavior: 'smooth' })
    }, 60)
  }
  const hasData = profile.report_count > 0
  const issuesBySlot: Record<string, OrganIssue[]> = {}
  for (const g of profile.organs) for (const slot of slotForOrgan(g.organ)) issuesBySlot[slot] = [...(issuesBySlot[slot] || []), ...g.issues]
  // 选中部位的器官（用于显示系统名 + 该部位对应的器官 + 可回跳的指标）
  const activeOrgan = active ? (profile.organs || []).find((g) => slotForOrgan(g.organ).includes(active)) : undefined
  const activeItems = activeOrgan?.item_codes || []
  // 人体图上的器官部位（排除系统/风险类槽位——它们归到右侧「系统 / 风险」小标签组）
  const SYSTEM_SLOTS = ['blood', 'metabolic', 'tumor', 'general']
  const slotList = Object.entries(issuesBySlot).filter(([k]) => !SYSTEM_SLOTS.includes(k)).map(([k, v]) => ({ key: k, label: SLOT_LABEL[k] || k, issues: v, status: SLOT_STATUS(v) }))
    .sort((a, b) => (a.status === 'normal' ? 1 : 0) - (b.status === 'normal' ? 1 : 0))
  // 系统 / 风险 小标签组
  const sysList = Object.entries(issuesBySlot).filter(([k]) => SYSTEM_SLOTS.includes(k))
    .map(([k, v]) => ({ key: k, label: SLOT_LABEL[k] || k, issues: v, status: SLOT_STATUS(v) }))
  // 合并成 1 个「系统 / 风险」胶囊：显示总数，点击后列出各项（代谢、血液、肿瘤标志物、其他检查）
  const sysAll = sysList.flatMap((s) => s.issues)
  const activeIssues = active === 'general' ? sysAll : (active ? (issuesBySlot[active] || []) : [])
  const activeLabel = active === 'general' ? '系统 / 风险' : (active ? (SLOT_LABEL[active] || active) : '')
  const abnormalCount = [...slotList, ...sysList].filter((s) => s.status !== 'normal').length
  const totalIssues = profile.organs.reduce((n, g) => n + g.issues.length, 0)
  return <div className="card hp-card" style={{ marginBottom: 16 }}>
    <div className="card-head">
      <h2 className="card-title">人体健康画像 · 健康警示灯 <span className="muted" style={{ fontSize: 12, fontWeight: 400 }}>· 按 {profile.report_count} 次体检汇总</span></h2>
      <span className="spacer" />
      <span className="tag accent">{profile.member_name} · {profile.age_text || '—'}</span>
    </div>
    {!hasData && <p className="muted" style={{ margin: 0 }}>还没有体检数据，上传体检报告或用智能医生录入体检数据后，这里会出现体检发现。</p>}
    {hasData && <div className="hp-body-grid">
      {/* 左：人体图 */}
      <div className="hp-body-figure">
        <BodyFigure profile={profile} gender={profile.gender} selected={selected} onPick={pickSlot} />
        <div className="hp-note-wrap">
          <p className="hp-note"><i className="lg-dot" style={{ background: '#ef8a3c' }} /><span>橙色表示该部位在报告中有异常发现，点标签查看该部位发现。</span></p>
          <p className="hp-note">不诊断、不作为医疗意见。</p>
        </div>
      </div>
      {/* 右：摘要 + 选中部位问题 */}
      <div className="hp-body-side">
        <div className="hp-body-summary">
          <div><b className="hp-num">{abnormalCount}</b> 个部位有需要关注的发现 <span className="muted">· 共 {totalIssues} 条</span></div>
          <div className="hp-body-pills">{slotList.map((s) => <button key={s.key} className={`hp-pill ${s.status !== 'normal' ? 'on' : ''} ${active === s.key ? 'cur' : ''}`} onClick={() => pickSlot(s.key)} title={s.issues.map((it) => `${it.title}：${cleanDetail(it.detail) || ''}`).join('\n')}>
            {s.label}<b>{s.issues.length}</b>
          </button>)}</div>
          {sysAll.length > 0 && <div className="hp-sys-row">
            <span className="hp-sys-label">系统 / 风险</span>
            <button className={`hp-pill sys ${selected === 'general' ? 'cur' : ''}`} onClick={() => pickSlot('general')} title={sysAll.map((it) => `${it.title}：${cleanDetail(it.detail) || ''}`).join('\n')}>
              代谢 / 血液 / 其他检查<b>{sysAll.length}</b>
            </button>
            <span className="hp-sys-note">非单一器官</span>
          </div>}
        </div>
        {active && <div className="hp-body-issues">
          <div className="hp-body-issues-head">
            <b>{activeLabel}</b>
            {activeOrgan && <span className="hp-sys-tag">{activeOrgan.system}</span>}
            <span className="muted"> · {activeIssues.length} 条发现</span>
          </div>
          {activeIssues.map((issue, i) => <button key={i} className="hp-issue-row" onClick={() => onView(issue.report_id, issue.source_page)} title={`${issue.title}${issue.detail ? '：' + issue.detail : ''}`}>
            <span className={`tag ${issue.severity === 'important' ? 'neg' : 'warn'}`}>{issue.severity === 'important' ? '需关注' : '提示'}</span>
            <span className="hp-issue-title">{issue.title}</span>
            <span className="hp-issue-date">{issue.date}</span>
            <span className="hp-issue-arrow">原件 →</span>
            <span className="hp-issue-sub">{cleanDetail(issue.detail) || issue.title}</span>
          </button>)}
          {activeItems.length > 0 && <div className="hp-items-row">
            <span className="muted" style={{ fontSize: 11.5 }}>该部位相关指标</span>
            {activeItems.map((c) => <button key={c} className="hp-item-chip" onClick={() => onPick?.(c)} title="查看该指标变化">{c}</button>)}
          </div>}
        </div>}
        {!active && <div className="hp-body-hint"><Icon name="body" /><span>点击人体图上的标签，或在右侧选择部位，查看该部位的体检发现；再点一次取消选中。</span></div>}
        {profile.diff && (profile.diff.new.length > 0 || profile.diff.persisted.length > 0 || profile.diff.resolved.length > 0) && <div className="hp-diff" style={{ marginTop: 12 }}>
          <div className="hp-diff-col"><span className="tag neg">新出现 {profile.diff.new.length}</span>{profile.diff.new.slice(0, 4).map((x, i) => <button key={i} className="link-view" onClick={() => onView(x.report_id, x.source_page)}>{x.title}</button>)}</div>
          <div className="hp-diff-col"><span className="tag warn">持续存在 {profile.diff.persisted.length}</span>{profile.diff.persisted.slice(0, 4).map((x, i) => <button key={i} className="link-view" onClick={() => onView(x.report_id, x.source_page)}>{x.title}</button>)}</div>
          <div className="hp-diff-col"><span className="tag">本次未见 {profile.diff.resolved.length}</span>{profile.diff.resolved.slice(0, 4).map((x, i) => <span key={i} className="muted">{x.title}</span>)}</div>
        </div>}
      </div>
    </div>}
  </div>
}

// 单个指标的小型时间轴图（异常指标历史提醒用）
function MetricHistoryChart({ row, dates, onPick, onView }: { row: KeyRow; dates: string[]; onPick: () => void; onView: (reportId: number, page?: number | null) => void }) {
  const W = 620, H = 132, padL = 46, padR = 20, padT = 22, padB = 26
  const vals = row.cells.map((c) => (c.value === null ? null : c.value))
  const lo = row.ref_low ?? null, hi = row.ref_high ?? null
  const cand = [...vals.filter((v): v is number => v !== null), ...(lo !== null ? [lo] : []), ...(hi !== null ? [hi] : [])]
  const mn = Math.min(...cand), mx = Math.max(...cand)
  const span = mx - mn || 1
  const yMin = mn - span * 0.18, yMax = mx + span * 0.18
  const y = (v: number) => padT + (1 - (v - yMin) / (yMax - yMin)) * (H - padT - padB)
  const x = (i: number) => dates.length <= 1 ? padL + 20 : padL + i * ((W - padL - padR) / (dates.length - 1))
  const band = lo !== null && hi !== null && hi > lo ? { top: y(hi), height: Math.max(0, y(lo) - y(hi)) } : null
  const pts = row.cells.map((c, i) => (c.value === null ? null : `${x(i)},${y(c.value)}`)).filter(Boolean).join(' ')
  return <div className="mh-chart">
    <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={`${row.label}历史数据`} style={{ width: '100%', height: 'auto' }}>
      <line x1={padL} y1={padT} x2={padL} y2={H - padB} stroke="rgba(31,27,22,.10)" />
      <line x1={padL} y1={H - padB} x2={W - padR} y2={H - padB} stroke="rgba(31,27,22,.10)" />
      {band && <rect x={padL} y={band.top} width={W - padL - padR} height={band.height} fill="rgba(47,107,90,.10)" rx="3" />}
      {band && <text x={W - padR + -4} y={band.top + band.height / 2 + 4} textAnchor="end" fontSize="9" fill="#7b7266">{row.reference}</text>}
      <g fontFamily="IBM Plex Mono, monospace" fontSize="10" fill="#8a8275">
        <text x="6" y={padT + 4}>{Number.isInteger(mx) ? mx : mx.toFixed(1)}</text>
        <text x="6" y={H - padB + 4}>{Number.isInteger(mn) ? mn : mn.toFixed(2)}</text>
        {dates.map((d, i) => <text key={i} x={x(i)} y={H - 8} textAnchor={i === 0 ? 'start' : i === dates.length - 1 ? 'end' : 'middle'}>{d.slice(2).replace(/-/g, '/')}</text>)}
      </g>
      <polyline points={pts} fill="none" stroke="var(--accent)" strokeWidth="2" strokeLinejoin="round" />
      {row.cells.map((c, i) => {
        if (c.value === null) return <g key={i}><text x={x(i)} y={H - padB - 6} textAnchor="middle" fontSize="10" fill="#b3ada2">—</text></g>
        const abn = c.flag === 'high' || c.flag === 'low'
        return <g key={i}>
          <circle cx={x(i)} cy={y(c.value)} r="5" fill={abn ? '#c0392b' : '#fdfbf7'} stroke={abn ? '#c0392b' : 'var(--accent)'} strokeWidth="2" />
          <text x={x(i)} y={y(c.value) - 9} textAnchor="middle" fontSize="11" fontWeight={abn ? 700 : 400} fill={abn ? '#c0392b' : 'var(--text)'}>
            {c.value}{abn ? (c.flag === 'high' ? '↑' : '↓') : ''}
          </text>
        </g>
      })}
    </svg>
    <button className="btn sm mh-go" onClick={onPick}>看完整趋势 →</button>
  </div>
}

// ── 异常指标历史提醒（图表化）：所有有异常的指标，连同它的全部历史数据 ──
function AbnormalMetricsCard({ km, dates, onPick }: { km: KeyMetrics; dates: string[]; onPick: (code: string) => void }) {
  const rows = (km as any).abnormal_rows as KeyRow[] | undefined
  const abn = rows || km.rows.filter((r) => r.abnormal)
  if (!abn.length) return <div className="card" style={{ marginBottom: 16 }}>
    <div className="card-head"><h2 className="card-title">异常指标提醒</h2></div>
    <p className="muted" style={{ margin: 0 }}>目前没有异常指标，继续保持。</p>
  </div>
  const stateOf = (r: KeyRow, i: number) => {
    const c = r.cells[i]; if (!c) return 'none'
    if (c.value === null) return 'none'
    if (c.flag === 'high') return 'high'
    if (c.flag === 'low') return 'low'
    if (c.flag === 'normal') return 'normal'
    return 'unknown'
  }
  return <div className="card mh-card" style={{ marginBottom: 16 }}>
    <div className="card-head">
      <h2 className="card-title">异常指标提醒 <span className="muted" style={{ fontSize: 12, fontWeight: 400 }}>· 共 {abn.length} 项指标有异常，以下列出它们的全部历史数据</span></h2>
      <span className="spacer" />
      <span className="tag neg">{abn.length} 项</span>
    </div>
    <div className="mh-grid">
      {abn.map((r) => {
        const last = r.cells.length - 1
        const cur = stateOf(r, last)
        const prev = last > 0 ? stateOf(r, last - 1) : 'none'
        let tag = '当前异常'
        if (cur === 'high' && prev === 'normal') tag = '本次升高'
        if (cur === 'high' && (prev === 'high' || prev === 'unknown' || prev === 'none')) tag = '本次偏高'
        if (cur === 'low' && prev === 'normal') tag = '本次降低'
        if (cur === 'low' && (prev === 'low' || prev === 'unknown' || prev === 'none')) tag = '本次偏低'
        const histText = r.cells.map((c, i) => c.value === null ? `${dates[i].slice(2)} —` : `${dates[i].slice(2)} ${c.value}${c.flag === 'high' ? '↑' : c.flag === 'low' ? '↓' : ''}`).join(' · ')
        return <div key={r.code} className={`mh-item ${cur === 'high' || cur === 'low' ? 'cur-abn' : ''}`}>
          <div className="mh-head">
            <span className="mh-name">{r.label} <span className="mh-code">{r.code}</span></span>
            <span className="spacer" />
            <span className={`mh-tag ${cur === 'low' ? 'low' : cur === 'high' ? 'high' : ''}`}>{tag}</span>
          </div>
          <div className="mh-sub">参考区间 {r.reference || '—'}{r.unit ? ` · ${r.unit}` : ''}</div>
          <MetricHistoryChart row={r} dates={dates} onPick={() => onPick(r.code)} onView={() => {}} />
          <div className="mh-hist">{histText}</div>
        </div>
      })}
    </div>
    <p className="muted" style={{ fontSize: 11, margin: '10px 0 0' }}>红点 = 该次报告判为偏高或偏低（按报告原文参考区间判定，不重新计算）；背景色带 = 参考区间。不诊断、不作为医疗意见。</p>
  </div>
}

// ── 关键指标变化一览（图表化：每项指标一条迷你折线，异常项高亮） ──
function MetricChangeGrid({ km, dates, onPick }: { km: KeyMetrics; dates: string[]; onPick: (code: string) => void }) {
  const [onlyAbn, setOnlyAbn] = useState(false)
  const [dim, setDim] = useState('')
  const all = km.rows
  if (!all.length) return null
  const dims = km.grouped.map((g) => g.dim)
  const filtered = all.filter((r) => (!onlyAbn || r.abnormal) && (!dim || r.dim === dim))
  const fmtShort = (v: number) => Math.abs(v) >= 100 ? v.toFixed(1) : Math.abs(v) >= 10 ? String(+v.toFixed(2)) : String(+v.toFixed(3))
  return <div className="card km-card" style={{ marginBottom: 16 }}>
    <div className="card-head">
      <h2 className="card-title">关键指标变化 <span className="muted" style={{ fontSize: 12, fontWeight: 400 }}>· 每项指标一条迷你曲线，按 {dates.length} 次体检报告自动汇总，不用手选</span></h2>
      <span className="spacer" />
      <span className="tag accent">异常 {km.summary.attention} 项</span>
    </div>
    <div className="km-filter">
      <button className={`chip ${!onlyAbn ? 'on' : ''}`} onClick={() => setOnlyAbn(false)}>全部 {all.length}</button>
      <button className={`chip ${onlyAbn ? 'on' : ''} abn`} onClick={() => setOnlyAbn(true)}>只看异常 {km.summary.attention}</button>
      <span className="km-sep" />
      {dims.map((d) => <button key={d} className={`chip ${dim === d ? 'on' : ''}`} onClick={() => setDim(dim === d ? '' : d)}>{d}</button>)}
    </div>
    <div className="km-grid">
      {filtered.map((r) => {
        const vals = r.cells.map((c) => (c.value === null ? null : c.value))
        const got = vals.filter((v): v is number => v !== null)
        const mn = Math.min(...got), mx = Math.max(...got)
        const span = mx - mn || 1
        const W = 150, H = 44, pad = 8
        const d = dates.length <= 1 ? 0 : (W - pad * 2) / (dates.length - 1)
        const px = (i: number) => pad + i * d
        const py = (v: number) => H - pad - ((v - mn) / span) * (H - pad * 2)
        const pts = r.cells.map((c, i) => (c.value === null ? null : `${px(i)},${py(c.value)}`)).filter(Boolean).join(' ')
        const rlo = r.ref_low ?? null, rhi = r.ref_high ?? null
        const refBand = rlo !== null && rhi !== null && rhi > rlo
          ? { top: py(rhi), bottom: py(rlo) } : null
        const lastCell = r.cells[r.cells.length - 1]
        const isAbn = r.abnormal
        return <button key={r.code} className={`km-tile ${isAbn ? 'abn' : ''}`} onClick={() => onPick(r.code)} title={`${r.label}：${r.cells.map((c, i) => `${dates[i]} ${c.value ?? '—'}${c.flag === 'high' ? ' 偏高' : c.flag === 'low' ? ' 偏低' : ''}`).join(' → ')}`}>
          <div className="km-tile-head">
            <span className="km-tile-name">{r.label}</span>
            {isAbn && <i className="km-tile-dot" />}
          </div>
          <div className="km-tile-val">
            {lastCell && lastCell.value !== null
              ? <>{fmtShort(lastCell.value)}<span className="unit">{lastCell.unit}</span>{lastCell.flag === 'high' && <span className="km-tile-tag high">偏高</span>}{lastCell.flag === 'low' && <span className="km-tile-tag low">偏低</span>}</>
              : <span className="muted">—</span>}
          </div>
          <svg viewBox={`0 0 ${W} ${H}`} className="km-tile-svg" aria-label={`${r.label}变化`}>
            {refBand && <rect x={pad} y={refBand.top} width={W - pad * 2} height={Math.max(2, refBand.bottom - refBand.top)} fill="rgba(47,107,90,.10)" rx="2" />}
            <polyline points={pts} fill="none" stroke={isAbn ? '#c0392b' : 'var(--accent)'} strokeWidth="2" strokeLinejoin="round" strokeOpacity={isAbn ? 1 : 0.8} />
            {r.cells.map((c, i) => c.value === null ? null : <circle key={i} cx={px(i)} cy={py(c.value)} r={c.flag === 'high' || c.flag === 'low' ? 3.3 : 2.6} fill={(c.flag === 'high' || c.flag === 'low') ? '#c0392b' : '#fdfbf7'} stroke={(c.flag === 'high' || c.flag === 'low') ? '#c0392b' : (isAbn ? '#c0392b' : 'var(--accent)')} strokeWidth="1.6" />)}
          </svg>
          <div className="km-tile-foot">
            <span>{dates.map((dt) => dt.slice(5).replace('-', '/')).join(' → ')}</span>
            <span className={`km-tile-dir ${r.direction}`}>{r.direction === 'up' ? '↑' : r.direction === 'down' ? '↓' : r.direction === 'flat' ? '→' : ''}</span>
          </div>
        </button>
      })}
    </div>
    {filtered.length === 0 && <p className="muted" style={{ margin: 0 }}>当前筛选下没有指标。</p>}
    <p className="muted" style={{ fontSize: 11, margin: '10px 0 0' }}>颜色只表示「相对上次是升是降」（红升绿降），不是好坏判断；背景色带 = 参考区间；绿框 = 正常项、红框 = 有异常项。点任意卡片看该指标完整趋势。</p>
  </div>
}

// ── v0.3.8 就诊资料单：本地草稿（只存选择与意图，不存健康结论） ─────────
const VP_DRAFT_KEY = 'visit-pack-draft-b1-r3'
interface VpDraft {
  memberId: number
  date: string
  hosp: string
  dept: string
  purpose: string
  purposeEdited: boolean
  purposeCandidateIdx: number
  on: {
    due: Record<string, boolean>
    metrics: Record<string, boolean>
    findings: Record<string, boolean>
    reports: Record<string, boolean>
    meds: Record<string, boolean>
  }
  questions: { id: string; text: string; on: boolean; from: string }[]
}

/** 复查提醒是否同指标重复（后端已算好；老数据） */
const dueIsDup = (d: VisitPack['due'][number]) => d.dup === true

/** 非数值发现默认勾选：排除与指标同义及解析残缺项，优先影像/胆囊/脂肪肝类 */
function vpFindingPick(pack: VisitPack) {
  const eligible = (name: string) => !/血脂异常|尿酸偏高|屈光不正/.test(name)
  const priority = (name: string) => (/肺结节|脂肪肝|胆囊|息肉/.test(name) ? 0 : 1)
  let picked = 0
  const map = new Map<number, boolean>()
  pack.findings.forEach((f) => {
    const pick = eligible(f.name) && priority(f.name) === 0 && picked < 3
    if (pick) picked += 1
    map.set(f.id, pick)
  })
  return map
}

function buildVpDraft(pack: VisitPack): VpDraft {
  const on: VpDraft['on'] = { due: {}, metrics: {}, findings: {}, reports: {}, meds: {} }
  // 默认取最近到期 2 条 + 影像随访类；同指标重复的不选
  let normalIdx = 0
  pack.due.forEach((d) => {
    const dup = dueIsDup(d)
    const pick = !dup && (/肺结节|CT|影像/.test(d.text) || normalIdx < 2)
    if (!dup) normalIdx += 1
    on.due[String(d.id)] = pick
  })
  pack.metrics.forEach((m, i) => { on.metrics[m.id] = i < 4 })
  const fPick = vpFindingPick(pack)
  pack.findings.forEach((f) => { on.findings[String(f.id)] = fPick.get(f.id) === true })
  pack.reports.forEach((r, i) => { on.reports[String(r.id)] = i === 0 })
  pack.meds.forEach((m) => { on.meds[String(m.id)] = true })
  return {
    memberId: pack.member.id,
    date: pack.default_date,
    hosp: '',
    dept: '',
    purpose: pack.purpose_candidates[0] || '',
    purposeEdited: false,
    purposeCandidateIdx: 0,
    on,
    questions: pack.questions.map((q, i) => ({ ...q, on: i < 3 })),
  }
}

function loadVpDraft(pack: VisitPack): VpDraft {
  try {
    const raw = localStorage.getItem(VP_DRAFT_KEY)
    if (raw) {
      const d = JSON.parse(raw) as VpDraft
      if (d && d.memberId === pack.member.id && d.on && Array.isArray(d.questions)) return d
    }
  } catch {
    // 草稿损坏时按档案事实重建
  }
  return buildVpDraft(pack)
}

export default function App() {
  const [page, setPage] = useState<Page>('dashboard')
  // 左侧菜单伸缩（收起后只剩 logo 与菜单图标，悬停显示菜单名）；状态记在 localStorage
  const [sbCollapsed, setSbCollapsed] = useState<boolean>(() => {
    try { return localStorage.getItem('fd.sidebarCollapsed') === '1' } catch { return false }
  })
  const toggleSidebar = () => setSbCollapsed((c) => {
    const v = !c
    try { localStorage.setItem('fd.sidebarCollapsed', v ? '1' : '0') } catch { /* 忽略 */ }
    return v
  })
  const [members, setMembers] = useState<Member[]>([])
  const [stats, setStats] = useState<Stats>({ members: 0, reports: 0, observations: 0, attention: 0 })
  const [reports, setReports] = useState<Report[]>([])
  const [observations, setObservations] = useState<Observation[]>([])
  // v0.3.7 需要关注摘要（总览 / 成员主页卡片）：后端 SQL 统计 + 排序取前 5 条，前端不计数、不截断
  const [attSummary, setAttSummary] = useState<AttentionSummary>({ total: 0, items: [] })
  // 总览成员卡「N 项需关注 / 最重要：xxx」：后端按 (成员, 指标) 去重计数的异常项数 + 最严重一条
  const [attMemberCounts, setAttMemberCounts] = useState<Record<string, AttentionMemberCount>>({})
  // v0.3.7 待校对报告摘要（总览复查提醒卡顶部「待校对」待办）：后端 SQL 统计 + 取前 3 份，前端不截取
  const [pendSummary, setPendSummary] = useState<PendingReportSummary>({ total: 0, items: [] })
  const [recentNodes, setRecentNodes] = useState<RecentNode[]>([])
  const [recentTotal, setRecentTotal] = useState(0)
  const [timelineNodes, setTimelineNodes] = useState<TimelineNode[]>([])
  // v0.3.0：时间线统一筛选——主轴只展示健康记录（日常生病/常规体检），另外可按子类标签（住院/用药/手术/报告）快筛
  const [tlKind, setTlKind] = useState<'' | 'sick' | 'checkup' | 'chronic'>('')
  const [tlTags, setTlTags] = useState<string[]>([])
  const [tlYear, setTlYear] = useState('')
  const [tlYears, setTlYears] = useState<string[]>([])
  const [tlQuery, setTlQuery] = useState('')
  // 服务端已按 q 过滤后返回的节点（前端不再二次过滤，避免只过滤已加载的 200 条）
  // v0.3.0 用药记录：当前成员用药列表 + 录入弹窗
  const [medications, setMedications] = useState<Medication[]>([])
  // v0.3.7 成员主页「最近用药」摘要：后端 SQL 统计 total / 在吃条数 + 排序取前 5 条，前端不排序、不截取
  const [medSummary, setMedSummary] = useState<MedicationSummary>({ total: 0, ongoing: 0, events: [], event_total: 0 })
  // v0.3.7 成员主页「关键指标」摘要：后端 SQL 取最近一次体检 + tab/q 筛选 + 前 8 条，前端不 filter/sort/slice
  const [metricSummary, setMetricSummary] = useState<LatestMetrics>({ measured_at: '', total: 0, abnormal: 0, counts: { all: 0, abn: 0 }, total_filtered: 0, items: [] })
  // v0.3.0：健康记录总入口弹窗（时间线页头「＋ 增加健康记录」/ 段卡片「继续添加」）
  const [hrModalOpen, setHrModalOpen] = useState(false)
  // v0.3.3 家庭总览：健康日历（日历 / 折线视图）+ 年度切换；dashboardNodes 存全量时间线节点
  const [dashYear, setDashYear] = useState(() => new Date().getFullYear())
  const [dashView, setDashView] = useState<'cal' | 'line'>('cal')
  // v0.3.7 健康日历悬浮提示：{x, y, date, rows: [{tone, text}]}
  const [calTip, setCalTip] = useState<{ x: number; y: number; date: string; rows: { tone: string; text: string }[] } | null>(null)
  const [dashboardNodes, setDashboardNodes] = useState<TimelineNode[]>([])
  const dashChartRef = useRef<HTMLDivElement | null>(null)
  const dashChartInst = useRef<echarts.ECharts | null>(null)
  // v0.3.3 成员主页：关键指标筛选 / 搜索 / 展开、健康摘要展开状态
  const [metricTab, setMetricTab] = useState<'all' | 'abn'>('all')
  const [metricQuery, setMetricQuery] = useState('')
  const [metricOpen, setMetricOpen] = useState(false)
  const [memberSummaryOpen, setMemberSummaryOpen] = useState(false)
  const [hrPreselect, setHrPreselect] = useState<number | null>(null)
  const [hrEditId, setHrEditId] = useState<number | null>(null)
  // v0.3.0：「＋ 常规体检」快车道弹窗
  const [ckModalOpen, setCkModalOpen] = useState(false)
  // v0.3.0：数据备份/恢复
  const backupFileRef = useRef<HTMLInputElement | null>(null)
  const [backupBusy, setBackupBusy] = useState(false)
  const [tlOpen, setTlOpen] = useState<number[]>([])
  const [trend, setTrend] = useState<TrendPoint[]>([])
  // v4.2 人体健康画像（器官分布 + 跨期变化），来自 /health-profile/{member_id}
  const [healthProfile, setHealthProfile] = useState<HealthProfile | null>(null)
  const [selectedMember, setSelectedMember] = useState(0)
  const [trendItem, setTrendItem] = useState('GLU')
  // v0.3.6：指标趋势页的「返回」回到进入前的页面（成员主页 / 综合报告 / 家庭总览…）
  const [trendFrom, setTrendFrom] = useState<Page>('report')
  const [trendQuery, setTrendQuery] = useState('')
  const [trendRange, setTrendRange] = useState(0)
  // v0.3.6：版本更新检查（只提示 + 下载，不自动安装）
  const [updateStatus, setUpdateStatus] = useState<UpdateStatus | null>(null)
  const [updateChecking, setUpdateChecking] = useState(false)
  const [updateModalOpen, setUpdateModalOpen] = useState(false)
  const updateExit = useExit(updateModalOpen)
  const [memberForm, setMemberForm] = useState(emptyMember)
  const [memberEditId, setMemberEditId] = useState(0)
  // 成员编辑弹窗：成员主页「编辑档案」与设置页共用（早期只用设置页内联表单，"编辑档案"点了不切页看不到表单）
  const [memberModalOpen, setMemberModalOpen] = useState(false)
  // 成员头像字：取姓名最后一个字（「张三」→ 鹏、「李四」→ 丹、「小明」→ 修），用于顶栏切换与成员列表
  const avatarChar = (name: string) => {
    const n = (name || '').trim()
    return n ? n[n.length - 1] : '?'
  }

  const [reportForm, setReportForm] = useState({ member_id: 0, report_type: '自动判断', hospital: '', report_date: '', file: null as File | null })
  const [obsForm, setObsForm] = useState(emptyObservation)
  const [proofReport, setProofReport] = useState<Report | null>(null)
  const [proofFields, setProofFields] = useState<ExtractedField[]>([])
  const [proofSummaries, setProofSummaries] = useState<ReportSummary[]>([])
  const [summaryEditingId, setSummaryEditingId] = useState<number | null>(null)
  const [summaryDraft, setSummaryDraft] = useState('')
  const [proofJob, setProofJob] = useState<ParseJob | null>(null)
  const [checkedFields, setCheckedFields] = useState<number[]>([])
  const [proofDate, setProofDate] = useState('')
  const [confirmResult, setConfirmResult] = useState<ConfirmResult | null>(null)
  const [activePGroup, setActivePGroup] = useState<'need' | 'done' | 'ok' | 'desc'>('need')
  const [descOpen, setDescOpen] = useState(false)
  const [proofFocusId, setProofFocusId] = useState<number | null>(null)
  const [previewDoc, setPreviewDoc] = useState<ViewDoc | null>(null)
  const [insights, setInsights] = useState<Insight[]>([])
  const [summary, setSummary] = useState<Insight | null>(null)
  const [scopeStart, setScopeStart] = useState('')
  const [scopeEnd, setScopeEnd] = useState('')
  const [analysisAll, setAnalysisAll] = useState(false)
  const [chatMessages, setChatMessages] = useState<ChatMessage[]>([])
  const [chatSessions, setChatSessions] = useState<ChatSession[]>([])
  // v5.24：问医生空态推荐问题（后端按档案动态生成），档案变化后重新拉取
  const [quickQuestions, setQuickQuestions] = useState<string[]>(QUICK_QUESTIONS)
  const [chatInput, setChatInput] = useState('')
  // v5.9：按会话记录「服务端正在生成回答」（true = 轮到医生回答了还没落库）。
  // 这是轮询/会话列表里得到的客观状态，不是某个挂起的 HTTP 请求——切换会话/新建对话完全不受它影响。
  const [chatPending, setChatPending] = useState<Record<number, boolean>>({})
  const [thinkSeconds, setThinkSeconds] = useState(0)
  const [thinkStep, setThinkStep] = useState(0)
  const [chatSessionId, setChatSessionId] = useState<number>(0)
  // 当前会话在等医生回答（禁用输入，避免同会话重复发问）
  const chatBusy = !!chatPending[chatSessionId]   // 当前会话（含 0=新对话）在等医生回答
  // 异步回调里判断「用户当前是否还停在这个会话」——用 ref 避免闭包拿到旧值
  const chatSessionIdRef = useRef(0)
  useEffect(() => { chatSessionIdRef.current = chatSessionId }, [chatSessionId])

  // 思考中计时与阶段文案：chatBusy 期间每秒推进，空闲时归零
  useEffect(() => {
    if (!chatBusy) { setThinkSeconds(0); setThinkStep(0); return }
    const t0 = Date.now()
    const timer = window.setInterval(() => {
      const el = Math.floor((Date.now() - t0) / 1000)
      setThinkSeconds(el)
      setThinkStep(Math.min(3, Math.floor(el / 4)))
    }, 250)
    return () => window.clearInterval(timer)
  }, [chatBusy])
  // v5.8：每次切换/新建会话 +1；迟到的请求（含旧会话的 messages 返回）token 不匹配就不覆盖当前视图
  const chatViewTokenRef = useRef(0)
  const [chatFile, setChatFile] = useState<File | null>(null)
  // v5.1：当前对话里「最近一次带附件的消息」（用于回答里的「导入到档案」按钮与回看原图）
  const [lastAttachmentMeta, setLastAttachmentMeta] = useState<{ file: string; name: string; url: string; messageId: number } | null>(null)
  // v5.1：来自对话的就诊摘要（就诊准备页显示并可打印）
  const [visitDigest, setVisitDigest] = useState<VisitDigest | null>(null)
  // v5.1：已从回答里一键转成复查提醒的消息 id 集合（按钮变为「已加入复查提醒」）
  const [reminderDone, setReminderDone] = useState<number[]>([])
  const [pendingQuestion, setPendingQuestion] = useState('')
  // v5.2：历史对话搜索（≥2 个字符时在会话列表上方显示命中的会话）
  const [chatQuery, setChatQuery] = useState('')
  const [chatSearchHits, setChatSearchHits] = useState<{ session_id: number | null; title: string; snippet: string; role: string }[]>([])
  // v0.3.8：就诊资料单（档案确定性聚合 + 本地草稿，进页不调 LLM）
  const [visitPack, setVisitPack] = useState<VisitPack | null>(null)
  const [vpDraft, setVpDraft] = useState<VpDraft | null>(null)
  const [vpMode, setVpMode] = useState(false)
  const [vpPurposeEditing, setVpPurposeEditing] = useState(false)
  const [vpBasisOpen, setVpBasisOpen] = useState(false)
  const [vpQEditing, setVpQEditing] = useState<string | null>(null)
  const [vpPages, setVpPages] = useState<number[][]>([[]])
  const vpMeasureRef = useRef<HTMLDivElement | null>(null)
  const [reminders, setReminders] = useState<Reminder[]>([])
  // v0.3.7 复查提醒摘要（总览 / 成员主页卡片）：后端 SQL 统计 + 排序取前 5 条，前端不计数/不截断
  const [remSummary, setRemSummary] = useState<ReminderSummary>({ total: 0, overdue: 0, soon: 0, items: [] })
  // v0.3.7 报告校对：表格数据（服务端分页 + 搜索 + 成员筛选，前端只渲染）
  const [rpPage, setRpPage] = useState<ReportPage | null>(null)
  const [rpMember, setRpMember] = useState<number>(0)
  const [rpQuery, setRpQuery] = useState('')
  const [rpPageNo, setRpPageNo] = useState(1)
  const [rpPageSize, setRpPageSize] = useState(8)
  const [rpLoading, setRpLoading] = useState(false)
  const [rpReload, setRpReload] = useState(0)
  // v0.3.7 复查管理：表格数据（服务端分页，前端只渲染）
  const [fuPage, setFuPage] = useState<ReminderPage | null>(null)
  const [fuTab, setFuTab] = useState<ReminderTab>('all')
  const [fuMember, setFuMember] = useState<number>(0)
  const [fuQuery, setFuQuery] = useState('')
  const [fuPageNo, setFuPageNo] = useState(1)
  const [fuPageSize, setFuPageSize] = useState(8)
  const [fuLoading, setFuLoading] = useState(false)
  const [fuReload, setFuReload] = useState(0)
  // 常规体检/复查上传弹窗（同一组件，mode=recheck 时标题按内容归类并自动匹配待复查项）
  const [ckModalMode, setCkModalMode] = useState<'checkup' | 'recheck'>('checkup')
  // v0.3.7 行内「更多 ⋯」菜单：当前展开的提醒 id（同一时间只开一个）
  const [fuMenuId, setFuMenuId] = useState<number | null>(null)
  // v0.3.7 系统统一模态弹窗（替代 window.confirm / prompt / alert）
  const [sysModal, setSysModal] = useState<SystemModalSpec | null>(null)
  // 家庭成员管理页搜索 / 关系筛选
  const [fmQuery, setFmQuery] = useState('')
  const [fmRelation, setFmRelation] = useState('')
  const [remCounts, setRemCounts] = useState<Record<string, number>>({})
  // 参考区间（设置页「管理」弹窗）：成人区间 / 儿科区间按是否纯儿科（age_max_month ≤ 143）分流
  const [referenceRanges, setReferenceRanges] = useState<ReferenceRange[]>([])
  const [rangeModal, setRangeModal] = useState<'adult' | 'child' | null>(null)
  const [rangeForm, setRangeForm] = useState({ id: 0, item_code: '', category: '生化', gender: 'any', age_min_month: 144, age_max_month: 1200, low: '', high: '', text: '', source: '自定义区间' })
  const [reminderForm, setReminderForm] = useState({ type: '复查', due_date: '', content: '' })
  const [growth, setGrowth] = useState<GrowthPoint[]>([])
  // v5.12：儿童生长曲线整包（WHO 百分位线 + 测量点）
  const [growthBundle, setGrowthBundle] = useState<GrowthBundle | null>(null)
  const [wearableDraft, setWearableDraft] = useState<WearableReading[]>([])
  const [wearableForm, setWearableForm] = useState({ date: new Date().toISOString().slice(0, 10), item_code: 'GLU', value: '', unit: '' })
  const [modelConfigs, setModelConfigs] = useState<ModelConfig[]>([])
  const [modelPresets, setModelPresets] = useState<ModelPreset[]>([])
  const [modelForm, setModelForm] = useState({ id: 0, name: '', provider: 'deepseek', base_url: '', api_key: '', model: '', temperature: 0.2, reasoning_effort: 'none', enabled: true })
  const [modelModalOpen, setModelModalOpen] = useState(false)
  const [modelTest, setModelTest] = useState<ModelTestResult | null>(null)
  const [modelOptions, setModelOptions] = useState<string[]>([])
  const [modelFetchMsg, setModelFetchMsg] = useState('')
  const [busy, setBusy] = useState('')
  const memberExit = useExit(memberModalOpen)
  const modelExit = useExit(modelModalOpen)
  const rangeExit = useExit(!!rangeModal)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [confirmDelete, setConfirmDelete] = useState<{ kind: 'report' | 'member'; title: string; items: { label: string; count: number }[]; onConfirm: () => void } | null>(null)
  // 抽屉/弹窗退场：关闭后先播收回动画再卸载（见 hooks/useExit.ts）
  // 确认删除抽屉：面板滑出 320ms + 留 60ms 余量，不能被 300ms 提前卸载
  const confirmExit = useExit(!!confirmDelete, 380)
  // 退场期间保留快照：confirmDelete 置 null 后仍要渲染最后一份内容，否则条件卸载会抢先于动画
  const [confirmLast, setConfirmLast] = useState<typeof confirmDelete>(null)
  useEffect(() => { if (confirmDelete) setConfirmLast(confirmDelete) }, [confirmDelete])
  const confirmShow = confirmDelete ?? (confirmExit.closing || confirmExit.mounted ? confirmLast : null)
  const [pageLoading, setPageLoading] = useState(false)
  // F9：摘要生成进度（秒）与失败原因（本地兜底时来自 content.fallback_reason）

  const memberName = (id: number) => members.find((m) => m.id === id)?.name ?? '未指定'
  const activeNav = page === 'proof' ? 'reports' : page

  // v5.24：问医生推荐问题——按当前档案动态生成（成员/体检/异常/提醒变化后自动更新）
  async function loadQuickQuestions() {
    try {
      const res = await api<{ questions: string[]; version: string }>('/chat/suggestions')
      if (res?.questions?.length) setQuickQuestions(res.questions)
    } catch { /* 失败时保留兜底问题 */ }
  }

  async function load(target: Page = page) {
    try {
      setError('')
      setPageLoading(true)
      const [m, s] = await Promise.all([api<Member[]>('/members'), api<Stats>('/data/stats')])
      setMembers(m)
      setStats(s)
      if (m.length && (!selectedMember || !m.some((x) => x.id === selectedMember))) setSelectedMember(m[0].id)

      if (target === 'dashboard') {
        // v5.3：家庭总览不再放对话界面（对话在「问医生」页），这里不再拉会话列表
        const res = await listTimeline({ limit: 500 })
        setDashboardNodes(res.nodes)
        setRecentTotal(res.total ?? res.nodes.length)
        setRecentNodes(res.nodes.slice(0, 8).map((n) => ({ id: n.id, member_id: n.member_id, title: n.title, date: n.event_date || n.start_date || '', end_date: n.end_date || '', eventType: n.event_type || n.episode_type || '', report_id: n.report_id ?? null, hospital: n.report?.hospital || '', reportCount: n.report_count || 0, summary: n.summary || '', location: n.location || '', observation_count: n.observation_count || 0, abnormal_count: n.abnormal_count || 0, record_kind: n.record_kind || null, node_kind: n.node_kind || null })))
        setReports(await api<Report[]>('/reports'))
        setRemSummary(await reminderSummary({})); setReminders([])
        // v0.3.7 需要关注：后端 SQL 统计 total + 按严重度排序取前 5 条；成员卡异常数也用后端计数
        setAttSummary(await attentionSummary({}))
        setAttMemberCounts(await attentionMemberCounts().catch(() => ({} as Record<string, AttentionMemberCount>)))
        // v0.3.7 待校对：后端 SQL 统计 total + 取前 3 份（不再用 reports.filter().slice(0,3)）
        setPendSummary(await pendingReportSummary({ limit: 3 }))
      }
      if (target === 'member' && selectedMember) {
        setReports(await api<Report[]>('/reports'))
        setObservations(await api<Observation[]>(`/observations?member_id=${selectedMember}`))
        setInsights(await api<Insight[]>(`/insights?member_id=${selectedMember}`))
        // v0.3.7：成员主页用后端 summary（按 member_id SQL 统计 + 前 5 条），前端不计不截
        setRemSummary(await reminderSummary({ member_id: selectedMember }))
        setAttSummary(await attentionSummary({ member_id: selectedMember }))
        // 关键指标卡片：后端 SQL 取最近一次体检 + 当前 tab/q 的前 8 条（与 tab/q effect 同参，避免闪烁）
        setMetricSummary(await latestMetricsSummary({ member_id: selectedMember, tab: metricTab, q: metricQuery.trim(), limit: metricOpen ? 200 : 8 }).catch(() => ({ measured_at: '', total: 0, abnormal: 0, counts: { all: 0, abn: 0 }, total_filtered: 0, items: [] } as LatestMetrics)))
        // 健康历程卡片：后端 SQL 取最近 5 条 + 总数（/timeline/recent），前端不 slice
        const res = await listTimelineRecent({ member_id: selectedMember, limit: 5 })
        setRecentTotal(res.total ?? res.nodes.length)
        setRecentNodes(res.nodes.map((n) => ({ id: n.id, member_id: n.member_id, title: n.title, date: n.event_date || n.start_date || '', end_date: n.end_date || '', eventType: n.event_type || n.episode_type || '', report_id: n.report_id ?? null, hospital: n.report?.hospital || '', reportCount: n.report_count || 0, summary: n.summary || '', location: n.location || '', observation_count: n.observation_count || 0, abnormal_count: n.abnormal_count || 0, record_kind: n.record_kind || null, node_kind: n.node_kind || null })))
        // 最近用药卡片：后端 SQL 统计 total / 在吃条数 + 排序取前 5 条（/medications/summary），前端不排序不 slice
        setMedSummary(await medicationSummary({ member_id: selectedMember, limit: 5 }).catch(() => ({ total: 0, ongoing: 0, events: [], event_total: 0 } as MedicationSummary)))
        await loadHealthProfile()
      }
      if (target === 'timeline') await loadTimeline()
      if (target === 'report' && selectedMember) {
        const [obs, reportList] = await Promise.all([
          api<Observation[]>(`/observations?member_id=${selectedMember}`),
          api<Report[]>('/reports'),
        ])
        setObservations(obs)
        setReports(reportList)
        await loadHealthProfile()
      }
      if (target === 'trend' && selectedMember) {
        const growthId = selectedMember
        const [bundle, obs] = await Promise.all([
          api<GrowthBundle>(`/growth/curve?member_id=${growthId}`).catch(() => null),
          api<Observation[]>(`/observations?member_id=${selectedMember}`),
        ])
        setGrowthBundle(bundle)
        setGrowth(bundle?.series ?? [])
        setObservations(obs)
        // 该成员没有该指标数据时不请求趋势（避免 404 噪音）
        if (obs.some((o) => o.item_code === trendItem)) await loadTrend()
        else setTrend([])
        await loadHealthProfile()
      }
      if (target === 'reports' || target === 'proof') {
        const [reportList, obsLists] = await Promise.all([
          api<Report[]>('/reports'),
          Promise.all(m.map((x) => api<Observation[]>(`/observations?member_id=${x.id}`).catch(() => [] as Observation[]))),
        ])
        setReports(reportList)
        setObservations(obsLists.flat())
      }
      if (target === 'ai') {
        const sessions = await api<ChatSession[]>('/chat/sessions').catch(() => [] as ChatSession[])
        setChatSessions(sessions)
        void loadQuickQuestions()
        // v5.3：每次点导航「问医生」都优先显示「新开启对话窗口」（空态 + 推荐问题），
        // 历史会话在左侧列表里点开即可；从其它页面带预设问题进来时同样落到新对话并填入问题
        if (pendingQuestion) {
          setChatInput(pendingQuestion)
          setPendingQuestion('')
        }
        chatViewTokenRef.current += 1
        chatSessionIdRef.current = 0
        setChatSessionId(0)
        setChatMessages([])
        setLastAttachmentMeta(null)
        setError('')
      }
      if (target === 'visit' && selectedMember) {
        const [obs, reportList, meds] = await Promise.all([
          api<Observation[]>(`/observations?member_id=${selectedMember}`),
          api<Report[]>('/reports'),
          listMedications({ member_id: selectedMember }).catch(() => [] as Medication[]),
        ])
        setObservations(obs)
        setReports(reportList)
        setMedications(meds)
      }
      if (target === 'healthdata') {
        setReports(await api<Report[]>('/reports'))
      }
      if (target === 'members' || target === 'followup') {
        // 家庭成员管理（报告/指标/复查数）与复查管理（成员筛选/提示）都需要报告与全量指标
        const [reportList, obsLists] = await Promise.all([
          api<Report[]>('/reports'),
          Promise.all(m.map((x) => api<Observation[]>(`/observations?member_id=${x.id}`).catch(() => [] as Observation[]))),
        ])
        setReports(reportList)
        setObservations(obsLists.flat())
        if (target === 'members') setRemCounts(await reminderMemberCounts().catch(() => ({} as Record<string, number>)))
      }
      if (target === 'settings') {
        const [configs, presets] = await Promise.all([api<ModelConfig[]>('/models'), api<ModelPreset[]>('/models/presets')])
        setModelConfigs(configs)
        setModelPresets(presets)
        setReferenceRanges(await api<ReferenceRange[]>('/reference-ranges').catch(() => [] as ReferenceRange[]))
      }
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setPageLoading(false)
    }
  }

  // 用户体验3：切换成员时清掉上一位成员的数据，避免短暂展示旧成员内容造成误读
  useEffect(() => {
    setObservations([])
    setInsights([])
    setHealthProfile(null)
    setRecentNodes([])
    setRecentTotal(0)
    setTrend([])
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selectedMember])

  useEffect(() => { void load(page) }, [page, selectedMember, trendItem])

  // v0.3.7 成员主页「关键指标」：tab / 搜索词 / 展开状态变化时向后端要数据（SQL 筛选 + 截断），前端不 filter/slice。
  // 下拉防抖 250ms，避免每敲一个字打一次接口；展开（metricOpen）时 limit 放大到 200 取全部。
  useEffect(() => {
    if (page !== 'member' || !selectedMember) return
    const timer = window.setTimeout(() => {
      void latestMetricsSummary({
        member_id: selectedMember,
        tab: metricTab,
        q: metricQuery.trim(),
        limit: metricOpen ? 200 : 8,
      }).then(setMetricSummary).catch(() => { /* 保持上次结果 */ })
    }, metricQuery ? 250 : 0)
    return () => window.clearTimeout(timer)
  }, [page, selectedMember, metricTab, metricQuery, metricOpen])

  // v0.3.6：启动时后台检查一次版本更新（不阻塞页面；离线/超时后端会降级）
  useEffect(() => { void refreshUpdate(false) }, [])

  async function refreshUpdate(force = true): Promise<UpdateStatus | null> {
    setUpdateChecking(true)
    try {
      const st = await checkUpdate(force)
      setUpdateStatus(st)
      return st
    } catch {
      setUpdateStatus({ current: '', latest: '', has_update: false, html_url: 'https://github.com/shuyinglp/family-doctor/releases', zip_url: '', zip_name: '', zip_size: 0, published_at: '', notes: [], checked_at: '', error: '无法连接后端' })
      return null
    } finally {
      setUpdateChecking(false)
    }
  }

  // 行内「更多」菜单：点空白处 / 切页时收起
  useEffect(() => {
    const close = () => setFuMenuId(null)
    document.addEventListener('click', close)
    return () => document.removeEventListener('click', close)
  }, [])
  useEffect(() => { setFuMenuId(null) }, [page, fuTab, fuPageNo, fuMember])

  // 切换页面（点菜单 / 页内跳转 / 浏览器前进后退）后内容区回到顶部，不沿用上一页的滚动位置
  useEffect(() => { window.scrollTo(0, 0) }, [page])

  // v5.24：停留在问医生页时，家庭成员/体检/观测/提醒变化 → 推荐问题跟着更新
  useEffect(() => {
    if (page !== 'ai') return
    void loadQuickQuestions()
  }, [page, members.length, stats.observations, stats.attention, observations.length, reminders.length, selectedMember])

  useEffect(() => {
    if (!notice) return
    const timer = window.setTimeout(() => setNotice(''), 4000)
    return () => window.clearTimeout(timer)
  }, [notice])

  useEffect(() => {
    const proofId = Number(new URLSearchParams(window.location.search).get('proof'))
    if (!proofId) return
    void api<Report[]>('/reports').then((list) => {
      const report = list.find((r) => r.id === proofId)
      if (report) openProof(report)
    }).catch(() => undefined)
  }, [])

  async function loadTimeline() {
    try {
      const [res, reportList, all] = await Promise.all([
        listTimeline({
          member_id: selectedMember || undefined,
          record_kind: tlKind || undefined,
          tags: tlTags.length ? tlTags.join(',') : undefined,
          q: tlQuery.trim() || undefined,
          date_from: tlYear ? `${tlYear}-01-01` : undefined,
          date_to: tlYear ? `${tlYear}-12-31` : undefined,
          limit: 200,
        }),
        api<Report[]>('/reports').catch(() => [] as Report[]),
        // 年份下拉：取成员全部节点的年份（不随当前筛选变化）
        tlYear ? Promise.resolve(null) : listTimeline({ member_id: selectedMember || undefined, limit: 1000 }).catch(() => null),
      ])
      setTimelineNodes(res.nodes)
      if (all) {
        const ys = [...new Set(all.nodes.map((n) => (n.event_date || n.start_date || '').slice(0, 4)).filter((y) => /^\d{4}$/.test(y)))]
        ys.sort((a, b) => b.localeCompare(a))
        setTlYears(ys)
      }
      // 段内"查看原件"要用到 page_count 做 PDF 翻页，这里补齐报告列表
      if (reportList.length) setReports(reportList)
    } catch (e) { setError((e as Error).message) }
  }

  useEffect(() => {
    if (page !== 'timeline') return
    const t = setTimeout(() => { void loadTimeline() }, 250)
    return () => clearTimeout(t)
  }, [page, selectedMember, tlKind, tlTags.join(','), tlYear, tlQuery])

  useEffect(() => {
    if (page !== 'visit' || !selectedMember) return
    let cancelled = false
    setVisitPack(null)
    setVpDraft(null)
    void api<VisitPack>(`/visit/pack?member_id=${selectedMember}`).then((pack) => {
      if (cancelled) return
      setVisitPack(pack)
      setVpDraft(loadVpDraft(pack))
    }).catch((err: Error) => { if (!cancelled) setError(err.message) })
    return () => { cancelled = true }
  }, [page, selectedMember])

  // ── 家庭总览：年份 / 每日聚合 / 折线图（全部放组件顶层；renderDashboard 是普通函数，内部不能调用 hooks）──
  const dashDate = (n: TimelineNode) => (n.event_date || n.start_date || '').slice(0, 10)
  // 记录类型看 record_kind（sick / checkup / chronic）；只有当它缺失时才按形态兜底
  const dashKindOf = (n: TimelineNode): 'sick' | 'checkup' | 'chronic' => {
    if (n.record_kind === 'sick' || n.record_kind === 'checkup' || n.record_kind === 'chronic') return n.record_kind
    if (n.event_type === 'checkup') return 'checkup'
    return 'sick'
  }
  const dashYears = Array.from(new Set(dashboardNodes.map((n) => dashDate(n).slice(0, 4)).filter((y) => /^\d{4}$/.test(y)))).sort().reverse()
  const dashYearList = dashYears.length ? dashYears.map(Number) : [new Date().getFullYear()]
  const dashCurYear = dashYearList.includes(dashYear) ? dashYear : dashYearList[0]
  const dashYearNodes = dashboardNodes.filter((n) => dashDate(n).startsWith(String(dashCurYear)))
  const dashDayMap = new Map<string, { sick: TimelineNode[]; chronic: TimelineNode[]; checkup: TimelineNode[] }>()
  for (const n of dashYearNodes) {
    const d = dashDate(n)
    if (!d) continue
    const k = dashKindOf(n)
    let e = dashDayMap.get(d)
    if (!e) { e = { sick: [], chronic: [], checkup: [] }; dashDayMap.set(d, e) }
    if (k === 'sick') e.sick.push(n)
    else if (k === 'chronic') e.chronic.push(n)
    else e.checkup.push(n)
  }
  const dashMonthSick = new Map<number, number[]>()
  const dashMonthCheck = new Map<number, number[]>()
  for (const m of members) { dashMonthSick.set(m.id, new Array(12).fill(0)); dashMonthCheck.set(m.id, new Array(12).fill(0)) }
  for (const n of dashYearNodes) {
    const d = dashDate(n)
    const mo = Number(d.slice(5, 7)) - 1
    if (mo < 0 || mo > 11) continue
    const k = dashKindOf(n)
    const ms = dashMonthSick.get(n.member_id)
    const mc = dashMonthCheck.get(n.member_id)
    if (!ms || !mc) continue
    if (k === 'sick' || k === 'chronic') ms[mo]++
    else mc[mo]++
  }
  const dashTotalSick = new Array(12).fill(0)
  for (const arr of dashMonthSick.values()) arr.forEach((v, i) => { dashTotalSick[i] += v })

  // ECharts 折线图：每人每月 生病/体检（柱）+ 全家生病合计（红色折线）
  useEffect(() => {
    if (page !== 'dashboard' || dashView !== 'line') return
    const el = dashChartRef.current
    if (!el) return
    if (!dashChartInst.current) dashChartInst.current = echarts.init(el)
    const chart = dashChartInst.current
    const memberIds = members.map((m) => m.id)
    const short = (name: string) => name.slice(-1)
    const series: Record<string, unknown>[] = []
    memberIds.forEach((id, k) => {
      if (k > 0) series.push({ name: `__gap${k}`, type: 'bar', barWidth: 8, barGap: '0%', itemStyle: { color: 'transparent' }, data: new Array(12).fill(0), silent: true, z: 0, tooltip: { show: false } })
      series.push({
        name: `${members.find((m) => m.id === id)?.name || id}·生病`, type: 'bar', barWidth: 8, barGap: '0%',
        itemStyle: { color: '#b13b32', borderRadius: [2, 2, 0, 0] }, data: dashMonthSick.get(id) || new Array(12).fill(0), z: 2,
        label: { show: true, position: 'bottom', distance: 20, color: '#5e554a', fontSize: 9, formatter: () => short(members.find((m) => m.id === id)?.name || '') },
      })
      series.push({
        name: `${members.find((m) => m.id === id)?.name || id}·体检`, type: 'bar', barWidth: 8, barGap: '0%',
        itemStyle: { color: '#2f6b5a', borderRadius: [2, 2, 0, 0] }, data: dashMonthCheck.get(id) || new Array(12).fill(0), z: 2,
      })
    })
    series.push({
      name: '全家生病合计', type: 'line', symbol: 'circle', symbolSize: 5,
      lineStyle: { color: '#b13b32', width: 2.2 }, itemStyle: { color: '#b13b32' },
      label: { show: true, position: 'top', color: '#b13b32', fontSize: 10, formatter: (p: { value: number }) => p.value > 0 ? String(p.value) : '' },
      data: dashTotalSick, z: 5,
    })
    chart.setOption({
      animation: false,
      grid: { left: 34, right: 16, top: 20, bottom: 62 },
      tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' } },
      legend: { show: false },
      xAxis: {
        type: 'category',
        data: Array.from({ length: 12 }, (_, i) => `${i + 1}月`),
        axisTick: { show: false },
        axisLine: { lineStyle: { color: 'rgba(31,27,22,.25)' } },
        axisLabel: { show: true, color: '#7b7266', fontSize: 10, lineHeight: 13, interval: 0, margin: 6 },
      },
      yAxis: {
        type: 'value', minInterval: 1,
        splitLine: { lineStyle: { color: 'rgba(31,27,22,.06)' } },
        axisLabel: { color: '#7b7266', fontSize: 10 },
      },
      series,
    }, true)
    chart.resize()
  }, [page, dashView, dashCurYear, dashboardNodes.length, members.length])

  // 切走视图 / 卸载时销毁 ECharts 实例（容器已销毁，直接 dispose 释放）
  useEffect(() => {
    if (page === 'dashboard' && dashView === 'line') return
    if (dashChartInst.current) { dashChartInst.current.dispose(); dashChartInst.current = null }
  }, [page, dashView])
  useEffect(() => {
    const m = members.find((x) => x.id === selectedMember)
    if (visitDigest && m && visitDigest.member_name !== m.name) setVisitDigest(null)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selectedMember])
  // v0.3.8：就诊资料单全屏模式（切页或卸载时自动还原页头页尾）
  useEffect(() => {
    if (page === 'visit' && vpMode) document.body.classList.add('card-mode')
    else document.body.classList.remove('card-mode')
    return () => document.body.classList.remove('card-mode')
  }, [page, vpMode])
  // v0.3.8：按真实 A4 内容高度逐块测量装页，屏幕分页与打印共用同一套页边界
  useLayoutEffect(() => {
    if (page !== 'visit' || !visitPack || !vpDraft || !vpMeasureRef.current) return
    const items = Array.from(vpMeasureRef.current.querySelectorAll('.m-item')) as HTMLElement[]
    if (items.length < 2) return
    const headH = items[0].getBoundingClientRect().height
    const footH = items[items.length - 1].getBoundingClientRect().height
    const secHs = items.slice(1, -1).map((el) => el.getBoundingClientRect().height)
    const PAGE_H = 1000
    const pages: number[][] = [[0]]
    const used = [headH]
    secHs.forEach((sh, i) => {
      const last = pages.length - 1
      if (used[last] + sh + footH > PAGE_H && pages[last].length > 1) {
        pages.push([i + 1]); used.push(sh)
      } else {
        pages[last].push(i + 1); used[last] += sh
      }
    })
    pages[pages.length - 1].push(secHs.length + 1)
    setVpPages(pages)
  }, [page, visitPack, vpDraft])

  async function loadHealthProfile() {
    if (!selectedMember) { setHealthProfile(null); return }
    try {
      const me = members.find((x) => x.id === selectedMember)
      const isChild = !!me?.birth_date && ageMonths(me.birth_date) < 144
      const [hp, gb] = await Promise.all([
        api<HealthProfile>(`/health-profile/${selectedMember}`),
        isChild ? api<GrowthBundle>(`/growth/curve?member_id=${selectedMember}`).catch(() => null) : Promise.resolve(null),
      ])
      setHealthProfile(hp)
      setGrowthBundle(gb)
      setGrowth(gb?.series ?? [])
    } catch { setHealthProfile(null) }
  }

  async function loadTrend() {
    if (!selectedMember || !trendItem) return
    try {
      setError('')
      setTrend(await api<TrendPoint[]>(`/trends/${encodeURIComponent(trendItem)}?member_id=${selectedMember}`))
    } catch (e) {
      // FR-14：404（无趋势 / 单位未识别暂不可比）/ 409（多基准单位）不是异常，置空即可，避免整页报错
      const msg = (e as Error).message
      if (msg.includes('404') || msg.includes('409') || msg.includes('暂不可比')) { setTrend([]); return }
      setError(msg)
    }
  }

  async function loadProof(reportId: number) {
    try {
      const [fields, job, summaries] = await Promise.all([
        api<ExtractedField[]>(`/reports/${reportId}/fields`),
        api<ParseJob>(`/reports/${reportId}/job`),
        api<ReportSummary[]>(`/reports/${reportId}/summaries`),
      ])
      setProofFields(fields)
      setProofJob(job)
      setProofSummaries(summaries)
      // 默认勾选已识别 + 已确认（已入库）字段；需确认项保持未勾选，便于一眼看出还差哪些没确认
      setCheckedFields(fields.filter((f) => f.group === 'recognized' || f.group === 'confirmed').map((f) => f.id))
      setProofDate((prev) => prev || proofReport?.report_date || '')
    } catch (e) { setError((e as Error).message) }
  }

  function openProof(report: Report) {
    setProofReport(report)
    setProofDate(report.report_date || '')
    setProofSummaries([])
    setSummaryEditingId(null)
    setConfirmResult(null)
    setActivePGroup('need')
    setDescOpen(false)
    setProofFocusId(null)
    setError('')
    setPage('proof')
    void loadProof(report.id)
  }

  useEffect(() => {
    if (page !== 'proof' || !proofReport) return
    const status = proofJob?.status
    if (status !== 'queued' && status !== 'running') return
    const timer = window.setInterval(() => { void loadProof(proofReport.id) }, 2000)
    return () => window.clearInterval(timer)
  }, [page, proofReport, proofJob?.status])

  function updateProofField(id: number, key: keyof ExtractedField, value: string) {
    setProofFields((fields) => fields.map((f) => f.id === id ? { ...f, [key]: value } : f))
  }

  async function saveSummaryText(summary: ReportSummary) {
    const text = summaryDraft.trim()
    if (!text) { setError('报告总结内容不能为空'); return }
    try {
      const updated = await api<ReportSummary>(`/reports/${summary.report_id}/summaries/${summary.id}`, jsonInit('PATCH', { text }))
      setProofSummaries((rows) => rows.map((row) => row.id === updated.id ? updated : row))
      setSummaryEditingId(null)
      setNotice('报告总结已更新')
    } catch (err) { setError((err as Error).message) }
  }

  async function confirmProof() {
    if (!proofReport) return
    const fields = proofFields
      .filter((f) => checkedFields.includes(f.id) && !f.descriptive)
      .map((f) => ({ id: f.id, item_name: f.item_name, value_raw: f.value_raw, unit: f.unit, ref_text: f.ref_text, flag: f.flag }))
    if (!fields.length) { setError('请至少勾选一项有效指标'); return }
    if (!proofDate) { setError('请填写检查日期后再入库（不会自动使用导入当天）'); return }
    try {
      const backfilling = proofReport.parse_status === 'indexed'
      const result = await api<ConfirmResult>(
        `/reports/${proofReport.id}/confirm`,
        jsonInit('POST', { fields, report_date: proofDate }),
      )
      setConfirmResult(result)
      setError('')
      const memberId = proofReport.member_id
      void api<Insight>('/insights', jsonInit('POST', { member_ids: [memberId] }))
        .then((created) => setSummary((prev) => created.member_id === memberId ? created : prev))
        .catch(() => undefined)
      void load('reports')
      // 已入库报告补确认：不弹「已入库成功」，就地刷新校对页，字段移到「已确认」分组
      if (backfilling) {
        const updated = await api<Report>(`/reports/${proofReport.id}`).catch(() => ({ ...proofReport, pending_confirm: 0 }))
        setProofReport(updated)
        setConfirmResult(null)
        await loadProof(proofReport.id)
        setActivePGroup(updated.pending_confirm && updated.pending_confirm > 0 ? 'need' : 'done')
        setNotice(`已确认并入库 ${result.inserted} 项，剩余待确认 ${updated.pending_confirm ?? 0} 项`)
      }
    } catch (e) { setError((e as Error).message) }
  }

  function editMember(m: Member) {
    setMemberEditId(m.id)
    setMemberForm({
      name: m.name,
      relation: m.relation,
      gender: m.gender,
      birth_date: m.birth_date || '',
      blood_type: m.blood_type || '',
      allergies: m.allergies || '',
      note: m.note || '',
    })
    setMemberModalOpen(true)
  }

  function addMember() {
    setMemberEditId(0)
    setMemberForm(emptyMember)
    setMemberModalOpen(true)
  }

  function closeMemberModal() {
    setMemberModalOpen(false)
    setMemberEditId(0)
    setMemberForm(emptyMember)
    // 关闭后停留在当前页（家庭总览/设置等），不再强制跳到成员页
  }

  async function saveMember(e: FormEvent) {
    e.preventDefault()
    if (!memberForm.name.trim()) { setError('请填写姓名'); return }
    try {
      const editing = memberEditId > 0
      const payload = { ...memberForm, birth_date: memberForm.birth_date || null }
      if (editing) await api(`/members/${memberEditId}`, jsonInit('PATCH', payload))
      else await api('/members', jsonInit('POST', payload))
      setMemberForm(emptyMember)
      setMemberEditId(0)
        setMemberModalOpen(false)
      setNotice(editing ? '成员已更新' : '成员已添加')
      await load()
      void loadQuickQuestions()
    } catch (err) { setError((err as Error).message) }
  }

  async function updateReportMember(report: Report, memberId: number) {
    try {
      const updated = await api<Report>(`/reports/${report.id}`, jsonInit('PATCH', { member_id: memberId }))
      setReports((list) => list.map((r) => r.id === updated.id ? updated : r))
      setProofReport((prev) => prev?.id === updated.id ? updated : prev)
      setSelectedMember(memberId)
      setNotice('归属成员已更新')
    } catch (err) { setError((err as Error).message) }
  }

  async function updateReportType(report: Report, reportType: string) {
    if (reportType === report.report_type) return
    try {
      const updated = await api<Report>(`/reports/${report.id}`, jsonInit('PATCH', { member_id: report.member_id, report_type: reportType }))
      setReports((list) => list.map((r) => r.id === updated.id ? updated : r))
      setProofReport((prev) => prev?.id === updated.id ? updated : prev)
      setNotice(`报告类型已改为「${updated.report_type}」（人工）`)
      void loadTimeline()
    } catch (err) { setError((err as Error).message) }
  }

  // 业务功能5：删除前给出明确的二次确认弹窗，逐一列出会被级联清理的内容与数量

  async function deleteReport(r: Report) {
    const impact = await api<{ observations: number; summaries: number; nodes: number }>(`/reports/${r.id}/impact`).catch(() => null)
    const items = [
      { label: '报告原件文件与记录', count: 1 },
      { label: '关联指标（观察值）', count: impact?.observations ?? observations.filter((o) => o.report_id === r.id).length },
      { label: '报告摘要/结论', count: impact?.summaries ?? 1 },
      { label: '健康记录节点', count: impact?.nodes ?? timelineNodes.filter((n) => n.report_id === r.id).length },
    ].filter((x) => x.count > 0)
    setConfirmDelete({ kind: 'report', title: `报告「${r.original_name}」`, items, onConfirm: () => void doDeleteReport(r) })
  }

  async function doDeleteReport(r: Report) {
    setConfirmDelete(null)
    setNotice('')
    try {
      await api(`/reports/${r.id}`, { method: 'DELETE' })
      setNotice('报告及关联数据已删除')
      await load()
    } catch (err) { setError((err as Error).message) }
  }

  async function deleteMember(m: Member) {
    const after = await api<{ nodes?: { total?: number }; observations?: unknown[]; reports?: Report[]; reminders?: unknown[] }>(`/members/${m.id}/impact`).catch(() => null)
    const mr = reports.filter((r) => r.member_id === m.id)
    const items = after ? [
      { label: '报告（含原件文件）', count: after.reports?.length ?? mr.length },
      { label: '指标（观察值）', count: after.observations?.length ?? 0 },
      { label: '健康记录节点', count: after.nodes?.total ?? 0 },
      { label: '复查提醒', count: after.reminders?.length ?? 0 },
    ].filter((x) => x.count > 0) : [{ label: '全部报告、指标、健康记录、提醒与摘要', count: 1 }]
    setConfirmDelete({ kind: 'member', title: `成员「${m.name}」`, items, onConfirm: () => void doDeleteMember(m) })
  }

  async function doDeleteMember(m: Member) {
    setConfirmDelete(null)
    setNotice('')
    try {
      await api(`/members/${m.id}`, { method: 'DELETE' })
      if (selectedMember === m.id) setSelectedMember(0)
      setNotice('成员及全部数据已删除')
      await load()
    } catch (err) { setError((err as Error).message) }
  }

  async function doImportBackup(file: File) {
    setSysModal({
      kind: 'confirm', title: '导入备份（恢复）', danger: true,
      message: '导入备份会清空当前全部健康数据，并用备份文件还原。此操作不可撤销，确认继续？',
      confirmText: '继续导入',
      onConfirm: () => { void doImportBackupConfirmed(file) },
    })
  }

  async function doImportBackupConfirmed(file: File) {
    setBackupBusy(true); setError(''); setNotice('')
    try {
      const res = await importBackup(file)
      const total = Object.values(res.restored || {}).reduce((a, b) => a + b, 0)
      setNotice(`备份已恢复：共 ${total} 条记录、${res.uploaded_files || 0} 个原始报告文件`)
      await load(page)
    } catch (err) { setError((err as Error).message) } finally { setBackupBusy(false) }
  }

  async function uploadReportWith(file: File, memberId: number, reportType: string) {
    setError('')
    const data = new FormData()
    data.append('member_id', String(memberId))
    data.append('report_type', reportType === '自动判断' ? '' : reportType)
    data.append('file', file)
    try {
      // v0.3.0：常规体检快车道——服务端解析并自动确认入库（跳过校对），返回 record/warnings
      const res = await uploadCheckupReport(memberId, file)
      if (res.warnings.length) setError(res.warnings.join('；'))
      else setNotice(`已记入：${res.record?.title || '常规体检'}${res.inserted ? ` · 入库 ${res.inserted} 项指标` : ''}`)
      // 体检记录已入库：刷新当前页面数据（弹窗内上传不依赖 import 页）
      if (page === 'dashboard' || page === 'timeline' || page === 'member') await load(page)
      else await load('member')
    } catch (err) { setError((err as Error).message) }
  }

  async function addObservation(e: FormEvent) {
    e.preventDefault()
    try {
      await api('/observations', jsonInit('POST', {
        member_id: selectedMember, report_id: null,
        item_code: obsForm.item_code, item_name: obsForm.item_name, category: obsForm.category,
        value_raw: obsForm.value_raw, unit: obsForm.unit,
        ref_low: obsForm.ref_low ? Number(obsForm.ref_low) : null,
        ref_high: obsForm.ref_high ? Number(obsForm.ref_high) : null,
        ref_text: obsForm.ref_text,
        ref_source: obsForm.ref_low || obsForm.ref_high ? 'report' : 'none',
        measured_at: obsForm.measured_at,
      }))
      setObsForm({ ...emptyObservation })
      setNotice('指标已记录')
      await load('member')
    } catch (err) { setError((err as Error).message) }
  }

  async function reviseObservation(obs: Observation) {
    setSysModal({
      kind: 'prompt', title: `修订 ${obs.item_name} 的结果`, defaultValue: obs.value_raw, confirmText: '保存修订',
      onConfirm: (value) => { if (value && value !== obs.value_raw) void reviseObservationValue(obs, value) },
    })
  }

  async function reviseObservationValue(obs: Observation, value: string) {
    try {
      await api(`/observations/${obs.id}`, jsonInit('PATCH', { value_raw: value, reason: '人工校对' }))
      setNotice('指标已修订，旧版本保留在历史中')
      await load('member')
    } catch (err) { setError((err as Error).message) }
  }

  async function deleteAll() {
    setSysModal({
      kind: 'confirm', title: '删除全部数据', danger: true,
      message: '确认删除全部成员、报告与指标？此操作不可恢复。',
      confirmText: '删除全部',
      onConfirm: () => { void deleteAllConfirmed() },
    })
  }

  async function deleteAllConfirmed() {
    try {
      await api('/data?confirm=true', { method: 'DELETE' })
      setSelectedMember(0)
      setNotice('全部数据已删除')
      await load()
    } catch (err) { setError((err as Error).message) }
  }

  const analysisMemberIds = () => analysisAll ? members.map((m) => m.id) : (selectedMember ? [selectedMember] : [])

  async function generateInsight() {
    const ids = analysisMemberIds()
    if (!ids.length) { setError('请先选择分析对象'); return }
    setBusy('summary')
    // F9：大模型摘要需要数十秒（上下文长 + 走网络），给页面可见的「正在生成」与耗时提示，避免被当成按钮没反应
    try {
      const body: { member_ids: number[]; start?: string; end?: string } = { member_ids: ids }
      if (scopeStart) body.start = scopeStart
      if (scopeEnd) body.end = scopeEnd
      const created = await api<Insight>('/insights', jsonInit('POST', body))
      setSummary(created)
      setInsights(await api<Insight[]>(`/insights?member_id=${ids[0]}`))
      if (created.model === 'local-fallback') {
        // 本地兜底：把模型失败原因暴露出来（配置未就绪 / 网络失败 / 格式不符），不再只给一句「本地规则」
        setNotice('已生成摘要（本地规则兜底，未调用模型）')
      } else {
        setNotice('已生成摘要（模型：' + created.model + '）')
      }
    } catch (err) { setError((err as Error).message) }
    finally { setBusy('') }
  }

  // F9：当前模型是否就绪（用于 AI 页「当前分析方式」与设置页一致）
  const activeModelConfig = modelConfigs.find((c) => c.is_active) ?? modelConfigs[0]
  const modelReady = !!activeModelConfig?.ready
  const modelReadyReason = activeModelConfig?.ready_reason || (activeModelConfig ? '' : '尚未配置模型')

  function contentOf(insight: Insight | null): SummaryContent {
    if (!insight) return { summary: '', trends: [], attention: [], questions: [] }
    try { return JSON.parse(insight.content) as SummaryContent }
    catch { return { summary: insight.content, trends: [], attention: [], questions: [] } }
  }

  function evidenceOf(insight: Insight | null): Evidence[] {
    if (!insight) return []
    try { return JSON.parse(insight.evidence_json) as Evidence[] }
    catch { return [] }
  }

  // v5.10：发送一条消息 → 立刻拿到 session_id → 后台生成 → 轮询该会话消息。
  // 铁律：轮询只「读该会话的消息」并同步到会话列表/（若仍在该会话）当前消息区；
  //       绝不修改当前正在看的会话 id，绝不把当前视图切回发生问题的会话。
  async function sendAndWait(opts: { sessionId: number; fd: FormData; question: string; tempId: number; tempSessionKey?: number }) {
    const targetSid = opts.sessionId            // 发起时的会话（0 = 新对话）
    let lastSid = targetSid
    try {
      const resp = await fetch('/api/chat', { method: 'POST', body: opts.fd })
      if (!resp.ok) { const t = await resp.text(); throw new Error(t.slice(0, 200)) }
      const created = (await resp.json()) as ChatMessage
      const sid = created.session_id || targetSid
      lastSid = sid
      // 仍然停在这个视图上（没切走）→ 把当前会话切到新拿到的 sid，让用户看到"思考中"
      if (chatSessionIdRef.current === targetSid) {
        if (sid) { chatSessionIdRef.current = sid; setChatSessionId(sid) }
        const cur = await api<ChatMessage[]>(`/chat/messages?session_id=${sid}`).catch(() => [] as ChatMessage[])
        if (chatSessionIdRef.current === sid && cur.length) setChatMessages(cur)
      }
      // 关键：先标 pending（新 sid），再清掉「发起时那个会话」的占位标记——
      // 否则 targetSid=0 时会把刚设的 [sid] 又删掉（当 sid=targetSid 的情况），导致思考中卡片闪一下就不见。
      if (sid) setChatPending((p) => ({ ...p, [sid]: true }))
      setChatPending((p) => { const q = { ...p }; if (sid && targetSid !== sid) { delete q[targetSid] } return q })
      setChatSessions(await api<ChatSession[]>('/chat/sessions').catch(() => [] as ChatSession[]))

      // 轮询：直到该会话最后一条是 assistant（回答落库）或确认 job 失败/超时
      const deadline = Date.now() + 240000
      let list: ChatMessage[] = []
      while (Date.now() < deadline) {
        list = await api<ChatMessage[]>(`/chat/messages?session_id=${sid}`).catch(() => [] as ChatMessage[])
        const last = list[list.length - 1]
        const answered = !!last && last.role === 'assistant'
        // 若前端仍停在这个会话上 → 实时刷新消息区（用户消息/思考中）；已切走则不动当前视图
        if (chatSessionIdRef.current === sid && !answered) setChatMessages(list)
        if (answered) break
        // 顺手刷新会话列表（思考中标记以服务端为准；不要本地硬设，避免覆盖后端已结束的状态）
        setChatSessions(await api<ChatSession[]>('/chat/sessions').catch(() => [] as ChatSession[]))
        // 若已切到别的会话：停止刷新当前消息区，继续等它自己完成（仅更新列表）
        await new Promise((r) => setTimeout(r, 900))
      }
      list = await api<ChatMessage[]>(`/chat/messages?session_id=${sid}`).catch(() => [] as ChatMessage[])
      const finalLast = list[list.length - 1]
      const finalMeta = finalLast?.meta || {}
      // 只有当「当前正好在看这个会话」时才把最终内容写进消息区（否则只更新列表）
      if (chatSessionIdRef.current === sid) {
        if (list.length) { setChatMessages(list); syncAttachmentMeta(list) }
        window.setTimeout(() => { document.getElementById('chat-body')?.scrollTo({ top: 999999 }) }, 30)
        if ((finalMeta.reminders || []).length) setNotice(`医生给出 ${finalMeta.reminders!.length} 条复查建议，可点回答下方「加入复查提醒」`)
        else if (finalMeta.need_ingest) setNotice('医生识别到一份尚未导入的报告，可点回答下方「导入到档案」')
      }
      setChatSessions(await api<ChatSession[]>('/chat/sessions').catch(() => [] as ChatSession[]))
      // v5.24：医生回答里可能执行了写操作（录入测量/改成员/加提醒…）→ 推荐问题随档案更新
      if ((finalMeta.actions || []).some((a) => a.ok) || (finalMeta.saved_measurement_ids || []).length) void loadQuickQuestions()
    } catch (err) {
      setChatMessages((prev) => prev.filter((m) => m.id !== opts.tempId))
      setError((err as Error).message)
      if (chatSessionIdRef.current === targetSid) setChatInput(opts.question)
    } finally {
      setChatPending((p) => {
        const q = { ...p }
        if (opts.tempSessionKey) delete q[opts.tempSessionKey]
        return q
      })
      // 轮询结束后把本次会话从「思考中」集合里移除
      if (lastSid) setChatPending((p) => { const q = { ...p }; delete q[lastSid]; return q })
    }
  }

  async function sendChat(e?: FormEvent, textOverride?: string) {
    e?.preventDefault()
    const allIds = members.map((m) => m.id)
    const rawInput = (textOverride ?? chatInput).trim()
    if (!rawInput && !chatFile) { setError('请输入问题'); return }
    if (chatBusy) { setNotice('当前会话还在等待医生回答，可以等它结束，或开启新对话并发提问'); return }
    setChatPending((p) => ({ ...p, [chatSessionId]: true }))
    const question = rawInput
    setChatInput('')
    const taEl = document.querySelector('.doc-textarea') as HTMLTextAreaElement | null
    if (taEl) taEl.style.height = '38px'
    setError('')
    const tempId = -Date.now()
    setChatMessages((prev) => [...prev, { id: tempId, role: 'user', content: question, evidence_json: '[]', created_at: new Date().toISOString() }])
    window.setTimeout(() => { document.getElementById('chat-body')?.scrollTo({ top: 999999 }) }, 30)
    const fileToSend = chatFile
    setChatFile(null)
    const fd = new FormData()
    fd.append('question', question)
    fd.append('member_ids', JSON.stringify(allIds))
    fd.append('session_id', chatSessionId ? String(chatSessionId) : '')
    if (fileToSend) fd.append('file', fileToSend)
    else if (lastAttachmentMeta && lastAttachmentMeta.messageId > 0) {
      fd.append('attachment_file', lastAttachmentMeta.file)
      fd.append('attachment_name', lastAttachmentMeta.name)
    }
    await sendAndWait({ sessionId: chatSessionId, fd, question, tempId, tempSessionKey: 0 })
  }

  // v5.1：同会话继续追问已发的附件（不重新上传文件，只带文件哈希）
  async function askAboutLastAttachment(question: string) {
    if (!selectedMember || !lastAttachmentMeta) return
    if (chatBusy) { setNotice('当前会话还在等待医生回答，可稍候或开启新对话'); return }
    setChatPending((p) => ({ ...p, [chatSessionId]: true }))
    const allIds = members.map((m) => m.id)
    setError('')
    const tempId = -Date.now()
    setChatMessages((prev) => [...prev, { id: tempId, role: 'user', content: question, evidence_json: '[]', created_at: new Date().toISOString() }])
    const fd = new FormData()
    fd.append('question', question)
    fd.append('member_ids', JSON.stringify(allIds))
    fd.append('session_id', chatSessionId ? String(chatSessionId) : '')
    fd.append('attachment_file', lastAttachmentMeta.file)
    fd.append('attachment_name', lastAttachmentMeta.name)
    await sendAndWait({ sessionId: chatSessionId, fd, question, tempId, tempSessionKey: 0 })
  }

  // v5.15：把医生从口述中整理出的测量数据（体重/身高/头围/血压/血糖…）一键录入到档案
  async function saveMeasurementsFromMessage(msg: ChatMessage) {
    const items: ChatMeasurement[] = (msg.meta?.measurements || []).filter((m) => !m.saved)
    if (!items.length) { setNotice('这些数据之前已经录入过了'); return }
    try {
      const saved = await api<Observation[]>('/observations/measure-batch', jsonInit('POST', { items }))
      setChatMessages((prev) => prev.map((m) => m.id === msg.id ? { ...m, meta: { ...(m.meta || {}), measurements: (m.meta?.measurements || []).map((x) => ({ ...x, saved: true })) } } : m))
      const names = Array.from(new Set(items.map((m) => m.member))).join('、')
      setNotice(`已录入 ${saved.length} 条测量数据（${names}），可在综合报告 / 生长曲线看到`)
      // 如果当前就在看这些成员的数据，刷新相关页面
      if (names.length) void load(page)
    } catch (err) { setError((err as Error).message) }
  }

  // v5.1：把医生回答里的复查建议一键转成「复查提醒」
  async function addRemindersFromMessage(msg: ChatMessage) {
    const suggestions = (msg.meta?.reminders || [])
      .map((r) => ({ member_name: r.member, type: r.type || '复查', due_date: r.due_date, content: r.content }))
      .filter((r) => r.due_date && r.content)
    if (!suggestions.length) return
    try {
      const created = await api<Reminder[]>('/reminders/from-message', jsonInit('POST', { message_id: msg.id, items: suggestions }))
      setReminderDone((ids) => ids.includes(msg.id) ? ids : [...ids, msg.id])
      setReminders((await listReminderPage({ page: 1, page_size: 50 })).items as unknown as Reminder[])
      setRemSummary(await reminderSummary({}))
      setNotice(`已加入 ${created.length} 条复查提醒，可在「家庭总览 · 待办」或成员主页查看`)
    } catch (err) { setError((err as Error).message) }
  }

  // v5.1：把医生回答下的附件导入档案（成员归属先确认，默认用医生建议的成员）
  async function importFromMessage(msg: ChatMessage, fileName: string, fileHash: string) {
    if (!members.length) { setError('还没有家庭成员'); return }
    const guess = msg.meta?.suggested_member
    const guessMember = guess ? members.find((m) => m.name === guess) : undefined
    const defaultId = (guessMember || members.find((m) => m.id === selectedMember) || members[0]).id
    const label = `请选择这份「${fileName}」要归属到哪位成员（填编号或姓名）：\n` + members.map((m) => `${m.id} = ${m.name}`).join('\n')
    setSysModal({
      kind: 'prompt', title: '导入到档案 · 选择归属成员', message: label,
      defaultValue: String(defaultId), confirmText: '导入',
      onConfirm: (picked) => {
        const memberId = Number(picked)
        const target = members.find((m) => m.id === memberId) || members.find((m) => m.name === picked.trim())
        if (!target) { setError('成员编号不存在'); return }
        void importFromMessageConfirmed(msg, target, fileHash)
      },
    })
  }

  async function importFromMessageConfirmed(msg: ChatMessage, target: Member, fileHash: string) {
    try {
      const fd = new FormData()
      fd.append('member_id', String(target.id))
      fd.append('attachment_file', fileHash)
      const r = await fetch('/api/chat/ingest', { method: 'POST', body: fd })
      if (!r.ok) throw new Error((await r.text()).slice(0, 200))
      const data = await r.json() as { report_id: number }
      setNotice(`已提交导入（报告 #${data.report_id}，归属 ${target.name}），请到「报告校对」确认`)
      // 更新这条消息的 need_ingest 状态，避免重复点
      setChatMessages((prev) => prev.map((m) => m.id === msg.id ? { ...m, meta: { ...(m.meta || {}), need_ingest: false } } : m))
    } catch (e) { setError((e as Error).message) }
  }

  function saveVpDraft(d: VpDraft) {
    setVpDraft(d)
    try {
      localStorage.setItem(VP_DRAFT_KEY, JSON.stringify(d))
    } catch (err) {
      console.warn('就诊资料单草稿写入本机失败', err)
    }
  }

  // v0.3.8：问医生页显式「整理成就诊摘要」只调一次 digest，不再串调 /visit/prepare（避免进页/连调 LLM）
  async function digestToVisit() {
    if (!selectedMember) { setError('请先选择成员'); return }
    setBusy('digest'); setError('')
    try {
      setVisitDigest(await api<VisitDigest>('/visit/digest', jsonInit('POST', { member_id: selectedMember })))
      setPage('visit')
      setNotice('已整理对话要点，就诊资料单内容均来自健康档案')
    } catch (err) { setError((err as Error).message) }
    finally { setBusy('') }
  }

  async function addReminder(e: FormEvent) {
    e.preventDefault()
    if (!selectedMember || !reminderForm.due_date) { setError('请选择成员与到期日期'); return }
    try {
      await api('/reminders', jsonInit('POST', { ...reminderForm, member_id: selectedMember }))
      setReminderForm({ type: '复查', due_date: '', content: '' })
      setReminders((await listReminderPage({ page: 1, page_size: 50 })).items as unknown as Reminder[])
      setRemSummary(await reminderSummary({}))
      setNotice('提醒已添加')
    } catch (err) { setError((err as Error).message) }
  }

  async function autoReminders() {
    if (!selectedMember) { setError('请先选择成员'); return }
    try {
      const res = await autoRemindersFor(selectedMember)
      setReminders((await listReminderPage({ page: 1, page_size: 50 })).items as unknown as Reminder[])
      setRemSummary(await reminderSummary({ member_id: selectedMember }))
      setFuReload((n) => n + 1)
      const skipped = res.skipped?.length || 0
      setNotice(res.created.length
        ? `已根据异常指标生成 ${res.created.length} 条复查提醒${skipped ? `（跳过 ${skipped} 条：已有未完成提醒）` : ''}`
        : (skipped ? `没有新增：${skipped} 条已有未完成提醒` : '没有需要新增的复查提醒'))
    } catch (err) { setError((err as Error).message) }
  }

  /** 行内：编辑到期日（原型里 ── 编辑到期日） */
  async function editReminderDue(reminder: Reminder) {
    setSysModal({
      kind: 'prompt', title: '修改到期日', message: `修改这条复查的到期日（YYYY-MM-DD）\n${reminder.content || ''}`,
      defaultValue: reminder.due_date, confirmText: '保存',
      onConfirm: (next) => {
        if (!next || next === reminder.due_date) return
        if (!/^\d{4}-\d{2}-\d{2}$/.test(next)) { setError('到期日格式应为 YYYY-MM-DD'); return }
        void updateReminder(reminder, { due_date: next }).then(() => setNotice('到期日已修改'))
      },
    })
  }

  async function updateReminder(reminder: Reminder, patch: Partial<Reminder>) {
    try {
      await api(`/reminders/${reminder.id}`, jsonInit('PATCH', patch))
      setFuReload((n) => n + 1)
      // 其他页面仍用全量提醒做摘要：只取当前成员（或全部第一页）即可
      const all = await listReminderPage({ page: 1, page_size: 50 })
      setReminders(all.items as unknown as Reminder[])
      setRemSummary(await reminderSummary({}))
    } catch (err) { setError((err as Error).message) }
  }

  async function deleteReminder(reminder: Reminder) {
    setSysModal({
      kind: 'confirm', title: '删除复查提醒', danger: true, confirmText: '删除',
      message: `确认删除这条复查提醒？\n${reminder.content || ''}${reminder.due_date ? `（${reminder.due_date}）` : ''}`,
      onConfirm: () => { void deleteReminderConfirmed(reminder) },
    })
  }

  async function deleteReminderConfirmed(reminder: Reminder) {
    try {
      await api(`/reminders/${reminder.id}`, { method: 'DELETE' })
      setFuReload((n) => n + 1)
      const all = await listReminderPage({ page: 1, page_size: 50 })
      setReminders(all.items as unknown as Reminder[])
      setRemSummary(await reminderSummary({}))
    } catch (err) { setError((err as Error).message) }
  }

  function addWearableReading() {
    const value = Number(wearableForm.value)
    if (!wearableForm.value || Number.isNaN(value)) { setError('请输入有效数值'); return }
    setError('')
    setWearableDraft((rows) => [...rows, { date: wearableForm.date, item_code: wearableForm.item_code, value, unit: wearableForm.unit }])
    setWearableForm({ ...wearableForm, value: '' })
  }

  async function importWearable() {
    if (!selectedMember || !wearableDraft.length) { setError('请选择成员并添加至少一条读数'); return }
    setBusy('wearable')
    try {
      const ids = await api<number[]>('/wearable/import', jsonInit('POST', { member_id: selectedMember, readings: wearableDraft }))
      setWearableDraft([])
      setNotice(`已导入 ${ids.length} 条读数，可在指标记录中查看`)
    } catch (err) { setError((err as Error).message) }
    finally { setBusy('') }
  }

  function applyPreset(presetId: string) {
    const preset = modelPresets.find((p) => p.id === presetId)
    if (!preset) return
    setModelForm((f) => ({ ...f, provider: preset.id, base_url: preset.base_url, model: preset.model, name: f.name || preset.name }))
  }

  function startNewModel() {
    setModelForm({ id: 0, name: '', provider: 'deepseek', base_url: '', api_key: '', model: '', temperature: 0.2, reasoning_effort: 'none', enabled: true })
    setModelModalOpen(true)
    setModelTest(null)
    setModelOptions([])
    setModelFetchMsg('')
    setError('')
  }

  function editModel(c: ModelConfig) {
    setModelForm({ id: c.id, name: c.name, provider: c.provider, base_url: c.base_url, api_key: '', model: c.model, temperature: c.temperature, reasoning_effort: c.reasoning_effort ?? 'none', enabled: c.enabled })
    setModelModalOpen(true)
    setModelTest(null)
    setModelOptions([])
    setModelFetchMsg('')
    setError('')
  }

  async function saveModel(e: FormEvent) {
    e.preventDefault()
    if (!modelForm.name || !modelForm.base_url || !modelForm.model) { setError('请填写名称、服务地址与模型名称'); return }
    const body = {
      name: modelForm.name, provider: modelForm.provider, base_url: modelForm.base_url,
      api_key: modelForm.api_key, model: modelForm.model, temperature: Number(modelForm.temperature), reasoning_effort: modelForm.reasoning_effort, enabled: modelForm.enabled,
    }
    setBusy('model-save')
    try {
      if (modelForm.id) await api(`/models/${modelForm.id}`, jsonInit('PATCH', body))
      else await api('/models', jsonInit('POST', { ...body, is_active: modelConfigs.length === 0 }))
      setModelConfigs(await api<ModelConfig[]>('/models'))
      setModelModalOpen(false)
      setNotice(modelForm.id ? '模型配置已更新' : '模型配置已添加')
    } catch (err) { setError((err as Error).message) }
    finally { setBusy('') }
  }

  async function activateModel(c: ModelConfig) {
    try {
      setModelConfigs(await api<ModelConfig[]>(`/models/${c.id}/activate`, { method: 'POST' }))
      setNotice(`已将「${c.name}」设为默认模型`)
    } catch (err) { setError((err as Error).message) }
  }

  async function deleteModel(c: ModelConfig) {
    setSysModal({
      kind: 'confirm', title: '删除模型配置', danger: true, confirmText: '删除',
      message: `确认删除模型配置「${c.name}」？`,
      onConfirm: () => { void deleteModelConfirmed(c) },
    })
  }

  async function deleteModelConfirmed(c: ModelConfig) {
    try {
      await api(`/models/${c.id}`, { method: 'DELETE' })
      setModelConfigs(await api<ModelConfig[]>('/models'))
      setNotice('模型配置已删除')
    } catch (err) { setError((err as Error).message) }
  }

  async function testModel(c?: ModelConfig) {
    setBusy('model-test')
    setModelTest(null)
    try {
      const result = c
        ? await api<ModelTestResult>(`/models/${c.id}/test`, { method: 'POST' })
        : (modelForm.id && !modelForm.api_key
            ? await api<ModelTestResult>(`/models/${modelForm.id}/test`, { method: 'POST' })
            : await api<ModelTestResult>('/models/test', jsonInit('POST', { base_url: modelForm.base_url, api_key: modelForm.api_key, model: modelForm.model, provider: modelForm.provider })))
      setModelTest(result)
    } catch (err) { setModelTest({ ok: false, message: (err as Error).message, latency_ms: null }) }
    finally { setBusy('') }
  }

  // 按服务商地址自动获取可用模型清单（「模型名称」下拉候选）
  async function fetchModelList() {
    if (!modelForm.base_url.trim()) { setModelFetchMsg('请先填写服务地址（base_url）'); return }
    setBusy('model-list')
    setModelFetchMsg('')
    setModelOptions([])
    try {
      const res = await api<{ ok: boolean; models: string[]; message: string }>('/models/list', jsonInit('POST', { base_url: modelForm.base_url, api_key: modelForm.api_key, config_id: modelForm.id || undefined }))
      if (res.ok && res.models.length) {
        setModelOptions(res.models)
        setModelFetchMsg(`已获取 ${res.models.length} 个模型，请从下拉中选择`)
        if (!res.models.includes(modelForm.model) && res.models.length === 1) setModelForm((f) => ({ ...f, model: res.models[0] }))
      } else {
        const raw = res.message || '未获取到模型列表'
        // 把技术错误翻译成一句人话，避免用户看不懂 ProxyError/401 就像"程序坏了"
        let hint = raw
        if (/401|Authentication|authentication/i.test(raw)) hint = 'API Key 未填写或不正确（401）：请确认已填入该服务商的 Key 再点「获取模型」。' + raw
        else if (/Proxy|Bad Gateway|502|Timeout|timed out|Connect/i.test(raw)) hint = '当前网络无法直连该服务商（' + raw + '）。常见原因：本机开了代理但代理不通，或该服务商需代理才能访问。可先填「模型名称」手动保存，稍后再试。'
        setModelFetchMsg(hint)
      }
    } catch (err) { setModelFetchMsg((err as Error).message) }
    finally { setBusy('') }
  }

  function openViewer(report: Report, page?: number | null) {
    // 部分调用点（时间线段内报告）构造的是精简对象，缺 page_count 等字段 —— 从完整报告列表补齐
    const full = reports.find((r) => r.id === report.id) ?? report
    setPreviewDoc({ name: full.original_name, url: `/api/reports/${full.id}/file`, isPdf: full.original_name.toLowerCase().endsWith('.pdf'), reportId: full.id, page: page ?? null, pageCount: full.page_count ?? null, hospital: full.hospital, reportDate: full.report_date || '', reportType: full.report_type })
  }

  // 按报告 id 打开校对页（拿到完整 Report 再 openProof）；列表里没有时重新拉一次
  function openProofById(reportId: number, memberId?: number) {
    if (memberId) setSelectedMember(memberId)
    const found = reports.find((r) => r.id === reportId)
    if (found) { openProof(found); return }
    void api<Report[]>('/reports').then((list) => {
      const one = list.find((r) => r.id === reportId)
      if (one) openProof(one)
    })
  }

  function gotoProofFromViewer(reportId: number) {
    setPreviewDoc(null)
    const report = reports.find((r) => r.id === reportId) ?? proofReport
    if (report && report.id === reportId) openProof(report)
    else void api<Report[]>('/reports').then((list) => { const found = list.find((r) => r.id === reportId); if (found) openProof(found) })
  }

  function ageMonths(birth: string) {
    const b = new Date(birth)
    const now = new Date()
    return (now.getFullYear() - b.getFullYear()) * 12 + now.getMonth() - b.getMonth()
  }

  function ageText(birth: string) {
    const months = ageMonths(birth)
    return months < 24 ? `${months} 个月` : `${Math.floor(months / 12)} 岁`
  }

  function flagTag(flag: string, text?: string) {
    if (flag === 'high' || flag === 'low') return <span className="tag neg">{text ?? (flag === 'high' ? '偏高' : '偏低')}</span>
    if (flag === 'borderline') return <span className="tag warn">上界</span>
    if (flag === 'unknown') return <span className="tag">无法判定</span>
    return <span className="tag accent">正常</span>
  }

  // 参考区间位置条：把结果放到区间中的相对位置（原型 .bracket 视觉）
  function bracket(valueNum: number | null, refLow: number | null, refHigh: number | null, flag: string) {
    const v = valueNum ?? 0
    const lo = refLow ?? (refHigh !== null ? 0 : v * 0.7)
    const hi = refHigh ?? (refLow !== null ? refLow * 1.4 : v * 1.3 || 1)
    const pos = hi > lo ? Math.max(2, Math.min(98, ((v - lo) / (hi - lo)) * 100)) : 50
    const bandLeft = refLow !== null ? Math.max(0, Math.min(100, (0 - lo) / (hi - lo) * 100)) : 0
    const bandRight = refHigh !== null ? Math.max(0, Math.min(100, 100 - pos)) : 14
    return <span className="bracket"><span className="band" style={{ left: `${bandLeft}%`, right: `${bandRight}%` }} /><span className={`mark ${flag === 'high' || flag === 'borderline' ? 'high' : flag === 'low' ? 'low' : ''}`} style={{ left: `${pos}%` }} /></span>
  }

  function monthHeading(node: RecentNode) {
    const start = node.date || ''
    if (!start) return '日期待确认'
    const startYear = start.slice(0, 4)
    const startMonth = Number(start.slice(5, 7))
    // 是否跨月/跨年由「有没有结束日期」决定；记录类型（sick/checkup/chronic）用 node_kind 以外的方式判断
    if (!node.end_date || node.end_date.slice(0, 7) === start.slice(0, 7)) return `${startYear} 年 ${startMonth} 月`
    const endYear = node.end_date.slice(0, 4)
    const endMonth = Number(node.end_date.slice(5, 7))
    if (startYear === endYear) return `${startYear} 年 ${startMonth} – ${endMonth} 月`
    return `${startYear} 年 ${startMonth} 月 – ${endYear} 年 ${endMonth} 月`
  }

  // v5.7：成员关键信息行（性别 · 年龄 · 血型），用于家庭成员卡 / 成员主页头 / 设置页成员列表
  function memberInfo(m: Member) {
    const parts: string[] = []
    parts.push(m.gender === 'male' ? '男' : m.gender === 'female' ? '女' : '性别未填')
    parts.push(m.birth_date ? ageText(m.birth_date) : '年龄未填')
    parts.push(m.blood_type ? `${m.blood_type} 型` : '血型未填')
    return parts.join(' · ')
  }

  // 到期判定（圆点颜色 / 文案 / 文字颜色）已由后端 /reminders/summary|列表 按同一个「今天」算好
  // （due_class / due_text / due_class_text），前端不再用 new Date() 重算，避免与后端 overdue 计数不一致

  // 严重度分级（明显异常 / 轻微偏离）已由后端 /observations/attention 算好（services/attention.py），前端不再计算

  // v0.3.6：所有「看趋势 / 趋势 / 看完整趋势」统一走这里——记住当前页作为返回目标，并定位到具体指标
  const openTrend = (code?: string, member?: number) => {
    setTrendFrom(page === 'trend' ? 'report' : page)
    if (member && member !== selectedMember) setSelectedMember(member)
    if (code) setTrendItem(code)
    setPage('trend')
  }

  // ── 1. 家庭总览 ──────────────────────────────────────────────
  // v0.3.3：页头 → 家庭成员卡 → 全家健康日历（日历/折线）→ 需要关注 ‖ 复查提醒 → 全家健康时间线
  function renderDashboard() {
    // v0.3.7 待校对：来自后端 /reports/pending-summary（SQL 统计 total + 前 3 份），前端不再 filter/slice
    const pending = pendSummary.items
    const latestUpdate = reports.filter((r) => !!r.report_date).sort((a, b) => (b.report_date || '').localeCompare(a.report_date || ''))[0]?.report_date
    const memberCount = members.length
    // v0.3.7 需要关注：全部来自后端 summary（SQL 统计 total + 按严重度排序的前 5 条），前端不再 filter/slice
    const rowAbnormal = (memberId: number) => attMemberCounts[String(memberId)]?.count ?? 0
    const rowTopProblem = (memberId: number) => attMemberCounts[String(memberId)]?.top_item ?? ''
    const rowLatestReport = (memberId: number) => attMemberCounts[String(memberId)]?.latest_report_date ?? ''

    // ── 日历 / 折线 用的节点 ──
    const yearList = dashYearList
    const curYear = dashCurYear
    const dayMap = dashDayMap
    const totalSick = dashTotalSick
    const sickTotal = totalSick.reduce((a, b) => a + b, 0)
    const checkTotal = Array.from(dashMonthCheck.values()).reduce((a, arr) => a + arr.reduce((x, y) => x + y, 0), 0)

    const today = new Date().toISOString().slice(0, 10)

    return <>
      <div className="page-head">
        <div><h1 className="page-title">家庭总览</h1><p className="page-sub">{memberCount} 位成员 · 最近更新 {latestUpdate || '暂无报告'} · 全家健康档案速览</p></div>
        <span className="spacer" />
      </div>

      {/* 家庭成员：3 列卡片（标题行已按原型去掉），每卡带「最重要一条」 */}
      <div className="home-members-row">
        <div className="grid-members home-members">
          {members.map((m) => {
            const hasReport = reports.some((r) => r.member_id === m.id)
            const abn = rowAbnormal(m.id)
            const top = rowTopProblem(m.id)
            return <button key={m.id} className="member-card" onClick={() => { setSelectedMember(m.id); setPage('member') }}>
              <span className="avatar">{avatarChar(m.name)}</span>
              <span className="member-meta">
                <span className="member-name">{m.name} <span className="member-relation">{m.relation || '成员'}</span></span>
                <span className="member-line">{memberInfo(m)}</span>
                <span className={`member-top-problem ${abn > 0 ? '' : hasReport ? 'ok' : 'wait'}`}>{abn > 0 ? `最重要：${top}` : hasReport ? '暂无异常' : '还没有体检报告'}</span>
                <span className="member-foot"><span className="muted">最近报告 {rowLatestReport(m.id) || '—'}</span><span className={`tag ${hasReport ? (abn > 0 ? 'neg' : '') : 'warn'}`}>{!hasReport ? '待上传体检报告' : abn > 0 ? `${abn} 项需关注` : '状态平稳'}</span></span>
              </span>
            </button>
          })}
        </div>
        {members.length === 0 && <div className="card"><p className="muted" style={{ margin: 0 }}>还没有成员，先到「家庭成员」添加一位。</p></div>}
      </div>

      {/* 全家健康日历：每年一张；日历视图（红=生病 / 深绿=体检 / 悬浮看是谁）或折线视图 */}
      <div className="cal-sec">
        <div className="cal-head">
          <h2 className="card-title">全家健康日历</h2>
          <span className="muted">每年一张；红 = 生病，深绿 = 体检，悬浮查看是谁</span>
          <span className="cal-spacer" />
          <div className="cal-year-switch" role="group" aria-label="年份">
            {yearList.map((y) => <button key={y} className={y === curYear ? 'on' : ''} onClick={() => setDashYear(y)}>{y}</button>)}
          </div>
          <div className="cal-view-switch" role="group" aria-label="视图">
            <button className={dashView === 'cal' ? 'on' : ''} onClick={() => setDashView('cal')}>日历</button>
            <button className={dashView === 'line' ? 'on' : ''} onClick={() => setDashView('line')}>折线</button>
          </div>
        </div>
        <div className="card cal-card">
          {dashView === 'cal' ? <div className="cal-panel on">
            <div className="cal-heat-wrap">
              <div className="cal-heat-dow"><span>周一</span><span>周二</span><span>周三</span><span>周四</span><span>周五</span><span>周六</span><span>周日</span></div>
              <div className="cal-heat-main">
                {(() => {
                  const jan1 = new Date(curYear, 0, 1)
                  // 行 = 周几（周一→周日），列 = 周；从 1 月 1 日所在的那一周（周一）开始铺
                  const dowMon = (jan1.getDay() + 6) % 7
                  const start = new Date(curYear, 0, 1 - dowMon)
                  const end = new Date(curYear, 11, 31)
                  const days: { ds: string; inYear: boolean }[] = []
                  for (let d = new Date(start); d <= end; d = new Date(d.getFullYear(), d.getMonth(), d.getDate() + 1)) {
                    days.push({
                      ds: `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`,
                      inYear: d.getFullYear() === curYear,
                    })
                  }
                  const weeks = Math.ceil(days.length / 7)
                  // 月份刻度：每个月 1 号所在的列
                  const monthStarts: Record<number, number> = {}
                  days.forEach((d, idx) => {
                    if (d.inYear && d.ds.slice(8) === '01') monthStarts[Number(d.ds.slice(5, 7)) - 1] = Math.floor(idx / 7)
                  })
                  const CN_MONTHS = ['1月', '2月', '3月', '4月', '5月', '6月', '7月', '8月', '9月', '10月', '11月', '12月']
                  return <>
                    <div className="cal-months-row" style={{ gridTemplateColumns: `repeat(${weeks}, minmax(0,1fr))` }}>
                      {CN_MONTHS.map((m, mi) => <span key={m} style={{ gridColumn: (monthStarts[mi] != null ? monthStarts[mi] : 0) + 1 }}>{m}</span>)}
                    </div>
                    <div className="cal-heat-grid" style={{ ['--weeks' as string]: weeks }}>
                      {days.map((d, i) => {
                        const inYear = d.inYear
                        const ev = inYear ? dayMap.get(d.ds) : undefined
                        let cls = 'cal-heat-cell'
                        if (!inYear) cls += ' none'
                        else if (ev) {
                          const hasSick = ev.sick.length > 0 || ev.chronic.length > 0
                          const hasCh = ev.chronic.length > 0
                          const hasCu = ev.checkup.length > 0
                          if (hasSick && hasCu) cls += ' both'
                          else if (hasSick) cls += hasCh ? ' chronic' : ' sick'
                          else if (hasCu) cls += ' checkup'
                        }
                        if (inYear && d.ds === today) cls += ' today'
                        const rows: { tone: string; text: string }[] = []
                        if (ev) {
                          ev.sick.forEach((n) => rows.push({ tone: 's', text: `${memberName(n.member_id)} · ${n.title}` }))
                          ev.chronic.forEach((n) => rows.push({ tone: 'c', text: `${memberName(n.member_id)} · ${n.title}（长期）` }))
                          ev.checkup.forEach((n) => rows.push({ tone: 'e', text: `${memberName(n.member_id)} · ${n.title}（体检）` }))
                        }
                        return <span
                          key={i}
                          className={cls}
                          data-day={d.ds}
                          onMouseMove={(e) => {
                            if (!inYear) { setCalTip(null); return }
                            setCalTip({ x: e.clientX, y: e.clientY, date: d.ds, rows })
                          }}
                          onMouseLeave={() => setCalTip(null)}
                        ><span className="sr-only">{inYear ? String(Number(d.ds.slice(8))) : ''}</span></span>
                      })}
                    </div>
                  </>
                })()}
              </div>
            </div>
            {calTip && <div className="cal-tip" style={{ left: calTip.x + 14, top: calTip.y + 14 }}>
              <div className="tip-date">{calTip.date}</div>
              {calTip.rows.length === 0 && <div className="tip-row"><span className="tip-m">无记录</span></div>}
              {calTip.rows.map((r, i) => <div className="tip-row" key={i}><span className={`tip-m ${r.tone}`}>{r.text}</span></div>)}
            </div>}
            <div className="cal-legend">
              <span><i className="none" />无记录</span>
              <span><i className="sick" />生病</span>
              <span><i className="checkup" />体检</span>
              <span><i className="both" />生病 + 体检同日</span>
              <span className="sp" />
              <span className="hint">{curYear} 年：生病 {sickTotal} 次 · 体检 {checkTotal} 次 · 悬浮日期格查看</span>
            </div>
          </div> : <div className="cal-panel on">
            <div key={`chart-${dashView}`} ref={dashChartRef} className="cal-chart" />
            <div className="cal-legend-inline">
              <span><i className="ln-neg" />全家生病合计（折线）</span>
              <span><i className="b-neg" />生病次数</span>
              <span><i className="b-acc" />体检次数</span>
              <span className="sp" />
              <span>{curYear} 年合计：生病 {sickTotal} 次 · 体检 {checkTotal} 次</span>
            </div>
          </div>}
        </div>
      </div>

      {/* 需要关注 ‖ 复查提醒 */}
      <div className="home-grid">
        <div className="card">
          <div className="card-head"><h2 className="card-title">需要关注</h2><span className="muted" style={{ fontSize: 12 }}>按严重度排序 · 明显项在前</span></div>
          <ul className="ul-reset">
            {attSummary.items.map((o, i) => <li className="list-row" key={`att-${i}`}>
              <span className={`dot ${o.severity === 'high' ? 'neg' : 'warn'}`} />
              <span className="grow"><span className="row-title">{o.member_name} · {o.item_name} <span className="num">{o.value_raw}</span> {o.unit} {flagTag(o.flag)}</span><span className="row-sub">{o.severity_text} · 参考区间 {o.ref_text || '—'} · {o.measured_at}</span></span>
              <button className="btn sm" onClick={() => openTrend(o.item_code, o.member_id)}>看趋势</button>
            </li>)}
            {attSummary.total === 0 && <li className="member-v2-empty" style={{ listStyle: 'none' }}>暂无需关注指标，继续保持。</li>}
          </ul>
          {attSummary.total > attSummary.items.length && <p className="muted home-more">还有 {attSummary.total - attSummary.items.length} 项需关注 · <button className="link-view" onClick={() => setPage('report')}>在综合报告查看全部</button></p>}
        </div>

        <div className="card">
          <div className="card-head">
            <h2 className="card-title">复查提醒</h2>
            <span className="muted" style={{ fontSize: 12 }}>全家未完成 · 共 {remSummary.total} 条{remSummary.overdue || remSummary.soon ? `（${[remSummary.overdue ? `已逾期 ${remSummary.overdue}` : '', remSummary.soon ? `即将到期 ${remSummary.soon}` : ''].filter(Boolean).join(' · ')}）` : ''}</span>
          </div>
          <div className="todo-groups">
            {pending.map((r) => <div className="todo-item" key={`p-${r.id}`}><span className="dot warn" /><span className="grow"><span className="row-title">{r.member_name || memberName(r.member_id)} · {r.original_name || '新报告'} 待校对</span><span className="row-sub">校对后指标才会进入健康记录</span></span><button className="btn sm" onClick={() => { openProofById(r.id, r.member_id) }}>去校对</button></div>)}
            {remSummary.items.map((r) => <div className="todo-item" key={r.id}>
              <span className={`dot ${r.due_class}`} />
              <span className="grow"><span className="row-title">{r.member_name || memberName(r.member_id)} · {r.content || r.type}</span><span className="row-sub">{r.type} · 到期 {r.due_date} · <b className={r.due_class_text}>{r.due_text}</b></span></span>
            </div>)}
            {pendSummary.total === 0 && remSummary.total === 0 && <div className="member-v2-empty">暂无待复查：到「复查管理」点「上传复查报告」或「按异常生成」。</div>}
          </div>
          {remSummary.total > 5 && <p className="muted home-more">还有 {remSummary.total - 5} 条复查 · <button className="link-view" onClick={() => setPage('followup')}>去复查管理查看全部</button></p>}
        </div>
      </div>

    </>
  }

  // ── 2. 成员主页（严格对齐原型 §464-547）────────────────────────
  function renderMember() {
    const current = members.find((m) => m.id === selectedMember)
    const summaryInsight = summary ?? insights[0] ?? null
    const content = contentOf(summaryInsight)
    const evid = evidenceOf(summaryInsight)
    const manualDates = new Set(observations.filter((o) => o.report_id == null && !o.superseded_by_id).map((o) => o.measured_at))
    const reportCount = reports.filter((r) => r.member_id === selectedMember).length
    // v0.3.7 需要关注：全部走后端 summary（/observations/attention?member_id=，SQL 按 (成员, 指标) 去重取最新 +
    // 严重度排序 + 前 5 条 + total），前端不 filter/sort/slice。字段与总览同一接口，只是多了 member_id。
    const attentionList = attSummary.items
    // v0.3.7：复查提醒全部走后端 summary（按 member_id SQL 统计 total/overdue/soon + 按到期日升序前 5 条），前端不计不截
    const myOverdue = remSummary.overdue
    const blockCount = (recentTotal || recentNodes.length)
    // v0.3.0 方案 C：慢性病以「时间线顶部长期性疾病」为准（HealthRecord kind=chronic）
    const myChronic = recentNodes.filter((n) => n.record_kind === 'chronic').map((n) => n.title)
    const chronicLabel = Array.from(new Set(myChronic.filter(Boolean)))
    // v0.3.3 成员主页重设计：覆盖范围、最近一次体检、用药概览
    const measuredDates = observations.map((o) => o.measured_at).filter(Boolean).sort()
    const rangeText = measuredDates.length ? `${measuredDates[0]} ～ ${measuredDates[measuredDates.length - 1]}` : ''
    // v0.3.7：最近一次体检日期 / 指标数 / 异常数 / 当前 tab+q 的命中与展示条目，全部来自后端 /observations/latest-summary
    const latestMeasured = metricSummary.measured_at
    // v0.3.7：在吃条数/总数来自后端 /medications/summary（按推导后状态 SQL 统计），前端不再 filter
    const medOngoingCount = medSummary.ongoing
    const medEvents = medSummary.events
    const latestReportForMember = reports.filter((r) => r.member_id === selectedMember).sort((a, b) => (b.report_date || '').localeCompare(a.report_date || ''))[0]
    return <>
      {/* ① 页头：谁 + 一句身份 + 行动 */}
      <div className="page-head member-head-v2">
        <div className="member-who">
          <div>
            <h1 className="page-title">{current?.name ?? '成员'}</h1>
            <p className="page-sub member-facts">
              {current ? <>
                {current.relation || '成员'} · {current.gender === 'male' ? '男' : current.gender === 'female' ? '女' : '性别未填'} · {current.birth_date ? ageText(current.birth_date) : '年龄未填'} · {current.blood_type ? <><span className="num">{current.blood_type}</span> 型</> : '血型未填'}
                {current.allergies ? <> · <span className="tag">{current.allergies}</span></> : ''}
                {chronicLabel.length > 0 ? <span className="tag">{chronicLabel.join(' · ')}</span> : <span className="tag">无慢性病</span>}
                {medOngoingCount > 0 && <span className="tag accent">长期用药 {medOngoingCount} 种</span>}
              </> : '请先在设置中添加成员'}
            </p>
          </div>
        </div>
        <span className="spacer" />
        <button className="btn sm" onClick={() => { setChatSessionId(0); setChatMessages([]); setPendingQuestion(`${current?.name || '这位成员'}健康档案里的问题，哪些最需要关注？`); setPage('ai') }}><Icon name="message" />问医生</button>
        <button className="btn sm" onClick={() => { if (current) editMember(current); else setPage('members') }}><Icon name="edit" />编辑档案</button>
        <button className="btn sm accent" onClick={() => openCkModal('checkup')}><Icon name="upload" />常规体检</button>
      </div>

      {/* ② 档案状态条：来源 + 覆盖范围 */}
      <div className="archive-strip">
        <span className="dot accent" /><span><strong>个人健康档案</strong> · 由 {blockCount} 次体检（报告 {reportCount} 份{manualDates.size ? ` + 手动录入 ${manualDates.size} 次` : ''}）汇聚{rangeText ? ` · 指标覆盖 ${rangeText}` : ''}</span><span className="spacer" />
        <button className="link-view" onClick={() => { if (latestReportForMember) openViewer(latestReportForMember) }} style={{ border: 0, background: 'none', padding: 0 }}>调阅最新原件</button>
      </div>

      {/* ③ 概览格：4 个数字 */}
      <div className="member-stats">
        <button className="member-stat s-neg" onClick={() => { const el = document.querySelector('.member-tl-anchor'); el && el.scrollIntoView({ behavior: 'smooth', block: 'start' }) }}>
          <span className="member-stat-k"><span className="dot neg" />需要关注</span>
          <span className="member-stat-v"><b>{attSummary.total}</b><small>项{latestMeasured ? ` · 最近 ${latestMeasured}` : ''}</small></span>
          <span className="member-stat-s">{attentionList.slice(0, 3).map((o) => o.item_name).join('、') || '暂无异常'}</span>
        </button>
        <button className="member-stat s-acc" onClick={() => setPage('timeline')}>
          <span className="member-stat-k"><span className="dot acc" />健康记录</span>
          <span className="member-stat-v"><b>{blockCount}</b><small>条{recentNodes[0]?.date ? ` · 最近 ${recentNodes[0].date}` : ''}</small></span>
          <span className="member-stat-s">日常生病 / 常规体检 / 长期疾病</span>
        </button>
        <button className="member-stat s-acc" onClick={() => setPage('timeline')}>
          <span className="member-stat-k"><span className="dot acc" />体检次数</span>
          <span className="member-stat-v"><b>{reportCount}</b><small>次{latestMeasured ? ` · 最近 ${latestMeasured}` : ''}</small></span>
          <span className="member-stat-s">共 {observations.length} 项指标记录</span>
        </button>
        <button className="member-stat s-warn" onClick={() => { setFuMember(selectedMember); setPage('followup') }}>
          <span className="member-stat-k"><span className="dot warn" />待复查</span>
          <span className="member-stat-v"><b>{remSummary.total}</b><small>条 · 未完成{myOverdue ? `（已逾期 ${myOverdue}）` : ''}</small></span>
          <span className="member-stat-s">{remSummary.items[0] ? `最近到期 ${remSummary.items[0].due_date}` : '暂无待复查'}</span>
        </button>
      </div>

      {/* ④ 第一主区：第一行两张核心卡（需要关注 / 复查提醒）并排等高；第二行两栏（健康历程 / 最近用药） */}
      <div className="member-v2-cols">
        <div className="member-v2-row">
          {/* 需要关注 */}
          <div className="card member-attention member-tl-anchor">
            <div className="card-head"><h2 className="card-title">需要关注</h2><span className="muted" style={{ fontSize: 12 }}>按严重度排序 · 明显项在前</span></div>
            <div className="member-v2-rows">
              {attentionList.map((o) => {
                const arrow = o.arrow
                const valCls = o.flag === 'high' ? 'neg' : o.flag === 'low' ? 'accent' : ''
                return <div className="member-v2-row-item" key={`${o.item_code}-${o.measured_at}`}>
                  <span className="dot neg" />
                  <span className="grow"><span className="row-title">{o.item_name} <span className={`num ${valCls}`}>{o.value_raw}{arrow && <span className="att-arrow"> {arrow}</span>}</span> <span className="muted" style={{ fontWeight: 400, fontSize: 12 }}>{o.unit}</span></span><span className="row-sub">{o.flag_text} · 参考 {o.ref_text || '—'} · <span className="num att-date">{o.measured_at}</span></span></span>
                  <button className="btn sm" onClick={() => openTrend(o.item_code)}>看趋势</button>
                </div>
              })}
              {attSummary.total === 0 && <div className="member-v2-empty">暂无异常标记，继续保持。</div>}
            </div>
            {attSummary.total > attentionList.length && <p className="muted home-more">还有 {attSummary.total - attentionList.length} 项需关注 · <button className="link-view" onClick={() => setPage('report')} style={{ border: 0, background: 'none', padding: 0 }}>在综合报告查看全部</button></p>}
          </div>
          {/* 复查提醒（v0.3.7：数据来自后端 /reminders/summary?member_id= 的 total/overdue/items） */}
          <div className="card member-reminder-anchor">
            <div className="card-head">
              <h2 className="card-title">复查提醒</h2>
              <span className="muted" style={{ fontSize: 12 }}>未完成 · 共 {remSummary.total} 条{remSummary.overdue || remSummary.soon ? `（${[remSummary.overdue ? `已逾期 ${remSummary.overdue}` : '', remSummary.soon ? `即将到期 ${remSummary.soon}` : ''].filter(Boolean).join(' · ')}）` : ''}</span>
              <span className="spacer" />
              <button className="btn sm" onClick={() => void autoReminders()} title="按该成员的异常指标生成复查提醒">按异常生成</button>
            </div>
            <div className="member-v2-rows">{remSummary.items.map((r) => <div className="member-v2-row-item" key={r.id}>
              <span className={`dot ${r.due_class}`} />
              <span className="grow"><span className="row-title">{r.content || r.type}</span><span className="row-sub">{r.type} · 到期 {r.due_date} · <b className={r.due_class_text}>{r.due_text}</b></span></span>
            </div>)}
              {remSummary.total === 0 && <div className="member-v2-empty">暂无待复查：到「复查管理」点「上传复查报告」，或点右上角「按异常生成」。</div>}
            </div>
            {remSummary.total > 5 && <p className="muted home-more">还有 {remSummary.total - 5} 条复查 · <button className="link-view" onClick={() => { setFuMember(selectedMember); setPage('followup') }} style={{ border: 0, background: 'none', padding: 0 }}>去复查管理查看全部</button></p>}
          </div>
        </div>

        <div className="member-v2-row member-v2-row2">
          {/* 健康历程 */}
          <div className="card">
            <div className="card-head"><h2 className="card-title">健康历程</h2><span className="muted" style={{ fontSize: 12, fontWeight: 400 }}>最近 {Math.min(5, recentNodes.length)} 条 · 共 {blockCount} 条</span><span className="spacer" /><button className="link-view" onClick={() => setPage('timeline')} style={{ border: 0, background: 'none', padding: 0, font: 'inherit', fontSize: 12 }}>查看全部健康历程 →</button></div>
            <div className="archive-tl member-v2-tl">
              {recentNodes.length === 0 && <div className="member-v2-empty">还没有体检/健康事件，上传体检报告或用智能医生录入体检数据后自动生成。</div>}
              {recentNodes.slice(0, 5).map((n, i) => {
                const heading = monthHeading(n)
                const previous = i > 0 ? monthHeading(recentNodes[i - 1]) : ''
                // 记录类型用 record_kind（sick / checkup / chronic）：体检=单日时间点，生病/慢病=有起止的时间段
                const rk = n.record_kind || (n.eventType === 'checkup' ? 'checkup' : 'sick')
                const isCheckup = rk === 'checkup'
                const place = isCheckup ? (n.hospital || n.location) : ''
                // 副标题：类型标签（日常生病/常规体检/长期疾病）在前，后面接原来的「79 项指标 · 5 项异常」/「段内 N 份报告」
                const typeTag = rk === 'checkup' ? '常规体检' : rk === 'chronic' ? '长期疾病' : '日常生病'
                const subBody = isCheckup
                  ? (n.report_id == null && n.summary)
                    ? (n.summary)
                    : `${n.observation_count} 项指标${n.abnormal_count > 0 ? ` · ${n.abnormal_count} 项异常` : ''}`
                  : `段内 ${n.reportCount} 份报告`
                // v0.3.7：圆点与其他卡片一致（.dot，异常红 / 体检绿）；类型标签放在副标题最前（不再放在行尾）
                const dotCls = n.abnormal_count > 0 ? 'neg' : rk === 'checkup' ? 'accent' : ''
                // 有没有报告：point 节点看 report_id；episode（生病/慢病）节点看 reportCount（段内报告数）
                const hasReport = n.report_id != null || n.reportCount > 0
                return <div key={n.id}>{(i === 0 || heading !== previous) && <div className="ar-year">{heading}</div>}
                  <div className="ar-row"><span className={`dot ${dotCls}`} /><span className="ar-date">{n.date.slice(5) || '—'}{!isCheckup && n.end_date ? <><br />{n.end_date.slice(5)}</> : ''}</span><span className="ar-main"><span className="row-title">{n.title}{place ? ` · ${place}` : ''}</span><span className="row-sub"><span className={`tag ${rk === 'checkup' ? 'accent' : rk === 'chronic' ? 'chronic' : 'neg'}`}>{typeTag}</span> · {subBody}</span></span>{n.abnormal_count > 0 && isCheckup && <span className="tag neg">需关注</span>}
                    {hasReport && <a className="link-view" onClick={() => { const r = n.report_id ? reports.find((x) => x.id === n.report_id) : null; if (r) openViewer(r); else setPage('timeline') }}>看报告</a>}
                  </div>
                </div>
              })}
            </div>
          </div>
          {/* 最近用药：同一病程的药合并成一行（病程 · 药1、药2），不按药品分行 */}
          <div className="card">
            <div className="card-head"><h2 className="card-title">最近用药</h2><span className="muted" style={{ fontSize: 12 }}>在吃 {medSummary.ongoing} 种 · 共 {medSummary.total} 条药 · {medSummary.event_total} 次病程</span><span className="spacer" /><button className="link-view" onClick={() => setPage('healthdata')} style={{ border: 0, background: 'none', padding: 0, fontSize: 12 }}>去健康历程看详情 →</button></div>
            <div className="member-v2-rows">
              {medEvents.map((e) => {
                const isStandalone = e.record_id == null
                const courseName = isStandalone ? '独立用药' : (e.title || '未命名病程')
                const anyOngoing = e.meds.some((m) => m.status === 'ongoing')
                // 年份带上（副行日期显示全）
                const fmtRange = (s?: string | null, t?: string | null) => {
                  if (!s) return ''
                  return `${s}${t && t !== s ? `～${t}` : t ? '' : ' 起'}`
                }
                const courseRange = e.start_date
                  ? fmtRange(e.start_date, e.end_date)
                  : e.meds[0]?.start_date ? e.meds[0].start_date : ''
                const names = e.med_names.filter(Boolean)
                // 主行：病程：①药1 · ②药2 …（不限数量，一行放不下就换行；序号是圆形小徽章）
                const moreMeds = e.course_count > e.meds.length ? ` · 还有 ${e.course_count - e.meds.length} 种` : ''
                const medList = (
                  <>
                    {names.map((n, i) => (
                      <span className="med-name" key={`${n}-${i}`}>
                        <span className="med-idx">{i + 1}</span>{n}
                      </span>
                    ))}
                  </>
                )
                return <div className="member-v2-row-item" key={e.record_id ?? 'standalone'}>
                  <span className={`dot ${anyOngoing ? 'pos' : ''}`} />
                  <span className="grow">
                    <span className="row-title"><span className="med-course">{courseName}：</span>{names.length ? medList : '—'}</span>
                    <span className="row-sub">{courseRange ? `${courseRange} · ` : ''}{anyOngoing ? '在吃' : '已结束'}{moreMeds}</span>
                  </span>
                </div>
              })}
              {medSummary.total === 0 && <div className="member-v2-empty">还没有用药记录，可在「健康记录」里给生病 / 慢病添加用药。</div>}
            </div>
            {medSummary.event_total > medEvents.length && <p className="muted home-more">还有 {medSummary.event_total - medEvents.length} 次病程 · <button className="link-view" onClick={() => setPage('healthdata')} style={{ border: 0, background: 'none', padding: 0 }}>查看全部</button></p>}
          </div>
        </div>
      </div>

      {/* ⑤ 健康摘要：默认收起；展开后显示与 SummaryCard 相同的内容（编号证据可点开原件） */}
      <div className={`card member-v2-summary${memberSummaryOpen ? ' open' : ''}`}>
        <div className="card-head" style={{ marginBottom: 0 }}>
          <h2 className="card-title">健康摘要</h2>
          <span className="muted" style={{ fontSize: 12 }}>AI 辅助生成，仅供参考</span>
          <span className="spacer" />
          <span className="muted" style={{ fontSize: 12 }}>{summaryInsight ? summaryInsight.created_at.slice(0, 10) : '尚未生成'}</span>
          <button className="link-view" onClick={() => setMemberSummaryOpen(!memberSummaryOpen)} style={{ border: 0, background: 'none', padding: 0, fontSize: 12 }}>{memberSummaryOpen ? '收起 ▴' : '展开 ▾'}</button>
        </div>
        {memberSummaryOpen && <div className="member-v2-summary-body">
          {!summaryInsight && <div className="empty-guide"><p className="muted">{manualDates.size ? `暂无报告型摘要——该成员已有 ${manualDates.size} 次手动录入的体检测量记录（生长曲线 / 关键指标已经可用）；导入体检报告后会生成完整摘要。` : '还没有摘要——当前成员还没有可用的历史报告指标。'}</p></div>}
          {summaryInsight && <>
            {content.summary && <p className="summary-lead">{content.summary}</p>}
            {content.trends.length > 0 && <div className="summary-block"><div className="summary-label">趋势</div><p style={{ margin: 0 }}>{content.trends.map((t) => t.text).join(' ')}</p>{content.trends[0]?.evidence?.[0] && <a className="cite" style={{ marginTop: 8, cursor: 'pointer' }} onClick={() => { const n0 = content.trends[0].evidence[0]; const ev0 = evid.find((e) => e.index === n0); if (!ev0) return; if (ev0.report_id) { const r0 = reports.find((x) => x.id === ev0.report_id); if (r0) { openViewer(r0, ev0.page_no ?? null); return } } setNotice(`证据 ${n0}：${ev0.item_name} ${ev0.value}${ev0.unit}（${ev0.date}）${ev0.page_no ? ` · 第 ${ev0.page_no} 页` : ''}，该记录来自手动录入或已删除报告，无法打开原件`) }}>1</a>}</div>}
            {content.attention.length > 0 && <div className="summary-block"><div className="summary-label">异常项</div><p style={{ margin: 0 }}>{content.attention.map((t) => t.text).join(' ')}</p><a className="cite" style={{ marginTop: 8, cursor: 'pointer' }} onClick={() => setPage('reports')}>2</a></div>}
            {content.questions.length > 0 && <div className="summary-block"><div className="summary-label">需关注</div><p style={{ margin: 0 }}>{content.questions.join('；')}</p></div>}
            {!content.summary && content.trends.length === 0 && content.attention.length === 0 && content.questions.length === 0 && <p style={{ margin: 0 }} className="muted">摘要暂无内容。</p>}
            <p className="muted" style={{ fontSize: 11, margin: '10px 0 0' }}>摘要基于历史体检报告生成，不含诊断结论；以医生面诊为准。点击「证据」编号可打开对应报告原件。</p>
          </>}
        </div>}
      </div>

      {/* ⑥ 关键指标：最近一次体检的全部指标，异常高亮，可筛选/搜索/展开 */}
      <div className="card member-metrics member-v2-metrics">
        <div className="card-head member-v2-metrics-head">
          <h2 className="card-title">关键指标</h2>
          <span className="muted" style={{ fontSize: 12 }}>{latestMeasured ? `最近一次体检 · ${latestMeasured} · 共 ${metricSummary.total} 项` : '暂无体检数据'}</span>
          <span className="spacer" />
          <div className="member-v2-chips">
            <button className={`chip${metricTab === 'all' ? ' on' : ''}`} onClick={() => setMetricTab('all')}>全部 <i>{metricSummary.counts.all ?? 0}</i></button>
            <button className={`chip${metricTab === 'abn' ? ' on' : ''}`} onClick={() => setMetricTab('abn')}>异常 <i>{metricSummary.counts.abn ?? 0}</i></button>
          </div>
          <div className="member-v2-search"><input value={metricQuery} onChange={(e) => setMetricQuery(e.target.value)} placeholder="搜指标名…" /></div>
        </div>
        <table className="table member-v2-table"><thead><tr><th>项目</th><th>结果</th><th>参考区间</th><th>位置</th><th>来源</th><th className="r">趋势</th></tr></thead><tbody>
          {metricSummary.items.map((o) => { const abn = o.flag === 'high' || o.flag === 'low'; const arrow = o.flag === 'high' ? '↑' : o.flag === 'low' ? '↓' : ''; return <tr key={o.id} className={abn ? 'abn' : ''}><td>{o.item_name}</td><td><span className={`num ${o.flag === 'high' ? 'neg' : o.flag === 'low' ? 'accent' : ''}`}>{o.value_raw}{arrow}</span> <span className="muted">{o.unit}</span>{o.flag === 'borderline' && <span className="tag neg">上界</span>}</td><td className="muted num">{o.ref_text || (o.ref_low !== null || o.ref_high !== null ? `${o.ref_low ?? ''} – ${o.ref_high ?? ''}` : '—')}</td><td>{bracket(o.value_num, o.ref_low, o.ref_high, o.flag)}</td><td className="muted num">{o.measured_at}</td><td className="r"><a className="link-view" onClick={() => openTrend(o.item_code)}>趋势</a></td></tr> })}
          {metricSummary.items.length === 0 && <tr><td colSpan={6} className="muted">{metricSummary.total === 0 ? <>还没有入库指标——<a className="link-view" onClick={() => openCkModal('checkup')}>常规体检</a>并完成校对后会显示在这里</> : '没有匹配的指标'}</td></tr>}
          {metricSummary.total_filtered > metricSummary.items.length && <tr className="more"><td colSpan={6}><button className="link-view" onClick={() => setMetricOpen(true)} style={{ border: 0, background: 'none', padding: 0 }}>展开全部 {metricSummary.total_filtered} 项 ▾</button></td></tr>}
        </tbody></table>
      </div>
    </>
  }

  // ── 3. 健康时间线（v0.3.3：单栏 · 纸面 · 三层层级 · 展开病历内页，对齐 prototype/timeline-redesign.html）──
  function renderTimeline() {
    const tlQ = tlQuery.trim().toLowerCase()
    const nodeTags = (n: TimelineNode): string[] => {
      if (n.tags && n.tags.length) return n.tags
      const t: string[] = []
      if (n.is_hospitalized || n.episode_type === 'hospitalization') t.push('hospitalized')
      if ((n.medications && n.medications.length) || (n.med_names && n.med_names.length)) t.push('medication')
      if ((n.procedures && n.procedures.length) || (n.event_type === 'surgery')) t.push('procedure')
      if (n.report_id != null || (n.reports && n.reports.length) || n.report) t.push('report')
      return t
    }
    const mainNodes = timelineNodes
    const chronicNodes = mainNodes.filter((n) => recordKindOf(n) === 'chronic')
    const datedNodes = mainNodes.filter((n) => recordKindOf(n) !== 'chronic')
    const tagCounts = mainNodes.reduce<Record<string, number>>((acc, n) => {
      for (const t of nodeTags(n)) acc[t] = (acc[t] || 0) + 1
      return acc
    }, {} as Record<string, number>)
    const TAG_LABEL: Record<string, string> = { hospitalized: '住院', medication: '用药', procedure: '手术', report: '报告' }
    const toggleTag = (t: string) => setTlTags((cur) => cur.includes(t) ? cur.filter((x) => x !== t) : [...cur, t])
    const MONTH_EN = ['JAN', 'FEB', 'MAR', 'APR', 'MAY', 'JUN', 'JUL', 'AUG', 'SEP', 'OCT', 'NOV', 'DEC']
    type TlMonth = { key: string; year: string; month: number; label: string; cross: boolean; nodes: TimelineNode[] }
    const byKey = new Map<string, TlMonth>()
    for (const n of datedNodes) {
      const d = n.event_date || n.start_date || ''
      const year = d ? d.slice(0, 4) : ''
      const m = d ? Number(d.slice(5, 7)) : 0
      const key = d ? `${year}-${String(m).padStart(2, '0')}` : 'unknown'
      let entry = byKey.get(key)
      if (!entry) {
        entry = { key, year, month: m, label: d ? `${m} 月` : '日期待确认', cross: false, nodes: [] }
        byKey.set(key, entry)
      }
      entry.nodes.push(n)
    }
    for (const n of datedNodes) {
      // 跨月归属：只要不是「体检（checkup）」，都可能是跨月的时间段（生病/慢病）
      if (recordKindOf(n) === 'checkup') continue
      const sd = n.start_date || ''
      const ed = n.end_date || ''
      if (!sd) continue
      const sm = Number(sd.slice(5, 7)), sy = sd.slice(0, 4)
      const em = ed ? Number(ed.slice(5, 7)) : null, ey = ed ? ed.slice(0, 4) : null
      const spans = em !== null && (ey !== sy || em !== sm)
      if (!spans) continue
      const target = byKey.get(`${sy}-${String(sm).padStart(2, '0')}`) || byKey.get(`${ey}-${String(em).padStart(2, '0')}`)
      if (!target) continue
      target.cross = true
      if (ey && ey !== sy) target.label = `${sm} 月 – ${ey} 年 ${em} 月`
      else target.label = `${Math.min(sm, em!)} – ${Math.max(sm, em!)} 月`
    }
    const years = new Map<string, TlMonth[]>()
    for (const m of byKey.values()) {
      const y = m.year || '日期待确认'
      if (!years.has(y)) years.set(y, [])
      years.get(y)!.push(m)
    }
    const yearList = [...years.entries()].sort((a, b) => (a[0] === '日期待确认' ? 1 : 0) - (b[0] === '日期待确认' ? 1 : 0) || b[0].localeCompare(a[0]))

    // 记录类型看 record_kind（sick / checkup / chronic）；缺省兜底看 event_type（体检=checkup，其余按生病）
    function recordKindOf(n: TimelineNode): 'sick' | 'checkup' | 'chronic' {
      if (n.record_kind === 'sick' || n.record_kind === 'checkup' || n.record_kind === 'chronic') return n.record_kind
      return n.event_type === 'checkup' ? 'checkup' : 'sick'
    }
    function episodeRange(n: TimelineNode) {
      if (recordKindOf(n) === 'chronic') {
        return `${(n.start_date || '').slice(0, 10) || '待确认'} 起 · 长期`
      }
      const s = (n.start_date || '').slice(5)
      const e = n.end_status === 'ongoing' ? '至今' : n.end_date ? n.end_date.slice(5) : '结束日期未知'
      const days = n.span_days != null ? ` · ${n.span_days} 天` : ''
      return `${s || '待确认'} ～ ${e}${days}`
    }
    function kindLabel(n: TimelineNode): string {
      const kind = recordKindOf(n)
      if (kind === 'checkup') return '常规体检'
      if (kind === 'chronic') return '长期疾病'
      return '日常生病'
    }
    function kindTagClass(n: TimelineNode): string {
      const kind = recordKindOf(n)
      if (kind === 'checkup') return 'accent'
      if (kind === 'chronic') return 'chronic'
      return 'neg'
    }
    function cardKindClass(n: TimelineNode): string {
      const kind = recordKindOf(n)
      if (kind === 'checkup') return 'checkup'
      if (kind === 'chronic') return 'chronic'
      return n.end_status === 'ongoing' ? 'sick ongoing' : 'sick'
    }
    function factParts(n: TimelineNode): string[] {
      const kind = recordKindOf(n)
      const parts: string[] = []
      if (kind === 'chronic') {
        if ((n.medications && n.medications.length)) parts.push(`长期用药 ${n.medications.length} 种`)
        if (n.report_count || (n.reports || []).length) parts.push(`报告 ${n.report_count || (n.reports || []).length} 份`)
        if (n.location) parts.push(n.location)
        return parts
      }
      if (kind === 'sick') {
        if (n.is_hospitalized) {
          const hs = n.hospital_start_date ? `${n.hospital_start_date.slice(5)}～${n.hospital_end_date ? n.hospital_end_date.slice(5) : '至今'}` : ''
          parts.push(`住院${hs ? ` ${hs}` : ''}${n.hospital ? `（${n.hospital}）` : ''}`)
        }
        if (n.medications?.length) parts.push(`用药 ${n.medications.length} 种`)
        if (n.reports?.length || n.report_count) parts.push(`报告 ${n.report_count || (n.reports || []).length} 份`)
        if (n.procedures?.length) parts.push(`手术 ${n.procedures.length} 项`)
        if (n.measurements?.length) parts.push(`测量 ${new Set(n.measurements.map((m) => (m.measured_at || '').slice(0, 10))).size} 次`)
      } else {
        if (n.report?.hospital || n.location) parts.push(n.report?.hospital || n.location || '')
        if (n.observation_count) parts.push(`${n.observation_count} 项指标`)
        if (n.abnormal_count > 0) parts.push(`${n.abnormal_count} 项异常`)
        if (n.measurements?.length) parts.push(`测量 ${new Set(n.measurements.map((m) => (m.measured_at || '').slice(0, 10))).size} 次`)
      }
      return parts
    }
    function detailCount(n: TimelineNode): number {
      return (n.is_hospitalized ? 1 : 0) + ((n.reports || []).length) + ((n.medications || []).length) + ((n.procedures || []).length) + (new Set((n.measurements || []).map((m) => (m.measured_at || '').slice(0, 10))).size)
    }
    function abnormalItemsOf(n: TimelineNode): { name: string; value: string; unit: string; flag: string }[] {
      const seen = new Set<string>()
      const out: { name: string; value: string; unit: string; flag: string }[] = []
      const push = (list?: { name: string; value: string; unit: string; flag: string }[]) => {
        for (const it of list || []) {
          const k = `${it.name}|${it.value}|${it.flag}`
          if (seen.has(k)) continue
          seen.add(k)
          out.push(it)
          if (out.length >= 6) return
        }
      }
      if (n.report?.abnormal_items) push(n.report.abnormal_items)
      for (const r of n.reports || []) push(r.abnormal_items)
      return out
    }
    const fmtVal = (o: { value: string; flag: string }) => `${o.value}${o.flag === 'high' ? ' ↑' : o.flag === 'low' ? ' ↓' : ''}`
    const mmdd = (d?: string | null) => (d || '').slice(5)

    function renderNodeCard(n: TimelineNode) {
      const open = tlOpen.includes(n.id)
      const kind = recordKindOf(n)
      // 记录类型 → 形态：体检(checkup)是单日时间点，其余（生病/慢病）是有起止的时间段
      const isEpisode = kind !== 'checkup'
      const toggle = () => setTlOpen((ids) => open ? ids.filter((x) => x !== n.id) : [...ids, n.id])
      const _dateRaw = isEpisode ? (n.end_date || n.start_date || '') : (n.event_date || '')
      const dateTop = _dateRaw ? _dateRaw.slice(5, 10) : '待确认'
      const dateSub = isEpisode
        ? (kind === 'chronic' ? '长期' : n.end_status === 'ongoing' ? '至今' : n.end_status === 'ended_unknown' ? '未知结束' : '结束')
        : '体检'
      const facts = factParts(n)
      const abn = abnormalItemsOf(n)
      const shownAbn = abn.slice(0, 3)
      const moreAbn = abn.length - shownAbn.length
      const nCount = detailCount(n)
      const kindCls = cardKindClass(n)
      const reports = n.reports || []
      const singleReport = n.report && !reports.some((r) => r.id === n.report!.id) ? n.report : null
      return <div className="tl-item" key={n.id}>
        <button className={`tl-card ${kindCls}${open ? ' open' : ''}`} onClick={toggle}>
          <span className={`tl-date num ${isEpisode ? 'tl-date-epi' : ''}`}>
            <b>{dateTop}</b>
            <i>{dateSub}</i>
          </span>
          <span className="tl-body">
            <span className="tl-title-row">
              <span className={`tag ${kindTagClass(n)}`}>{kindLabel(n)}</span>
              <h3 className="tl-title">{n.title}</h3>
              {isEpisode && kind !== 'chronic' && <span className="tl-span">{episodeRange(n)}</span>}
              {isEpisode && kind === 'chronic' && n.start_date && <span className="tl-span">自 {n.start_date.slice(0, 10)} 起</span>}
              {n.is_hospitalized && <span className="tag neg">住院</span>}
            </span>
            <span className="tl-fact">
              {facts.length > 0 ? facts.map((f, i) => <span key={i}>{i > 0 ? ' · ' : ''}{f}</span>) : '暂无明细，点开查看'}
            </span>
            {abn.length > 0 && <span className="tl-abn">
              {shownAbn.map((o, i) => <span className="abn-pill" key={i}>{o.name} {fmtVal(o)}</span>)}
              {moreAbn > 0 && <span className="abn-pill more">+{moreAbn} 项</span>}
            </span>}
          </span>
          <span className="tl-actions">
            {kind === 'sick' && n.end_status === 'ongoing' && <span className="tl-state"><span className="st-dot warn" />进行中</span>}
            <span className="tl-open-btn"><span className="chev">▾</span>{nCount > 0 ? `展开 ${nCount} 项` : '展开'}</span>
          </span>
        </button>
        <div className={`tl-detail ${open ? 'open' : ''}`} aria-hidden={!open}>
          <div className="tl-detail-inner">
          <div className="tl-detail-body">
          {n.summary || n.location ? <div className="tl-detail-head"><b>本次记录明细</b>{n.summary && <span className="muted" style={{ fontSize: 12 }}>{n.summary}</span>}{n.location && <span className="muted" style={{ fontSize: 12 }}>· {n.location}</span>}</div> : null}
          {n.is_hospitalized && <div className="tl-sec hosp">
            <div className="tl-sec-head"><span className="t">住院</span><span className="spacer" /><span className="hint">住院期间 {n.hospital_start_date ? `${mmdd(n.hospital_start_date)} ～ ${n.hospital_end_date ? mmdd(n.hospital_end_date) : '至今'}` : ''}{n.hospital_end_date ? '（已出院）' : ''}</span></div>
            <div className="tl-row">
              <span className="tl-date num"><b>{mmdd(n.hospital_start_date) || '—'}</b></span>
              <span className="grow">
                <span className="row-title">{n.hospital || '医院未填'} <span className="tag neg">住院</span> <span className="tag">{n.hospital_end_date ? '已出院' : '仍在住院'}</span></span>
                <span className="row-sub">住院开始 {n.hospital_start_date || '未填'} · 住院结束 {n.hospital_end_date || '仍在住院'}{n.hospital_start_date && n.hospital_end_date ? ` · 共 ${Math.round((new Date(n.hospital_end_date).getTime() - new Date(n.hospital_start_date).getTime()) / 86400000) + 1} 天` : ''}</span>
              </span>
            </div>
          </div>}
          {(reports.length > 0 || singleReport) && <div className="tl-sec">
            <div className="tl-sec-head"><span className="t">报告</span><span className="n">{reports.length || (singleReport ? 1 : 0)}</span><span className="spacer" /></div>
            {reports.map((r) => <div className="tl-row" key={r.id}>
              <span className="tl-date num">{mmdd(r.node_event_date || r.report_date)}</span>
              <span className="grow">
                <span className="row-title">{r.report_type} · {r.original_name}{r.abnormal_count > 0 && <span className="tag neg">{r.abnormal_count} 项异常</span>}</span>
                <span className="row-sub">{r.hospital}{r.report_date ? ` · ${r.report_date}` : ''}{r.page_count ? ` · ${r.page_count} 页` : ''}</span>
              </span>
              <a className="link-view" onClick={() => openViewer({ id: r.id, member_id: n.member_id, original_name: r.original_name, hospital: r.hospital, report_date: r.report_date, report_type: r.report_type, parse_status: 'indexed', created_at: '' })}>查看原件</a>
            </div>)}
            {singleReport && <div className="tl-row">
              <span className="tl-date num">{mmdd(singleReport.report_date)}</span>
              <span className="grow">
                <span className="row-title">{singleReport.report_type} · {singleReport.original_name}{singleReport.abnormal_count > 0 && <span className="tag neg">{singleReport.abnormal_count} 项异常</span>}</span>
                <span className="row-sub">{singleReport.hospital}{singleReport.report_date ? ` · ${singleReport.report_date}` : ''}{singleReport.page_count ? ` · ${singleReport.page_count} 页` : ''}</span>
              </span>
              <a className="link-view" onClick={() => openViewer({ id: singleReport.id, member_id: n.member_id, original_name: singleReport.original_name, hospital: singleReport.hospital, report_date: singleReport.report_date, report_type: singleReport.report_type, parse_status: 'indexed', created_at: '' })}>查看原件</a>
            </div>}
          </div>}
          {(n.measurements || []).length > 0 && (() => {
            // 按测量日期分组：一个日期 = 一次测量（与健康记录管理口径一致）；同一次的所有项目在一行内
            type MeasItem = NonNullable<typeof n.measurements>[number]
            const measGroups = new Map<string, MeasItem[]>()
            for (const m of (n.measurements || [])) {
              const d = (m.measured_at || '').slice(0, 10) || '—'
              const arr = measGroups.get(d) || []
              arr.push(m)
              measGroups.set(d, arr)
            }
            const groupList = [...measGroups.entries()].sort((a, b) => b[0].localeCompare(a[0]))
            return <div className="tl-sec">
              <div className="tl-sec-head"><span className="t">测量</span><span className="n">{groupList.length}</span><span className="spacer" /></div>
              {groupList.map(([day, items]) => <div className="tl-row" key={`meas-${day}`}>
                <span className="tl-date num">{mmdd(day)}</span>
                <span className="grow">
                  <span className="row-title"><span className="tag">测量</span>
                    <span className="meas-line">
                      {items.map((m, i) => <span key={m.id} className="meas-item">{i > 0 ? ' · ' : ''}{m.item_name} <b className="num">{m.value_raw}</b> <i className="meas-unit">{m.unit}</i>{m.flag === 'high' && <span className="tag neg">偏高</span>}{m.flag === 'low' && <span className="tag neg">偏低</span>}</span>)}
                    </span>
                    <span className="tl-row-period">测量日期 {mmdd(day)}</span>
                  </span>
                </span>
              </div>)}
            </div>
          })()}
          {(n.medications || []).length > 0 && <div className="tl-sec">
            <div className="tl-sec-head"><span className="t">用药</span><span className="n">{(n.medications || []).length}</span><span className="spacer" />{kind === 'chronic' && <span className="hint">长期服用</span>}</div>
            {(n.medications || []).map((m) => <div className="tl-row" key={`med-${m.id}`}>
              <span className="tl-date num">{mmdd(m.start_date) || '—'}</span>
              <span className="grow">
                <span className="row-title"><span className="tag">用药</span> {m.name}{m.spec ? ` · ${m.spec}` : ''} <span className={`tag ${m.status === 'ongoing' ? 'accent' : ''}`}>{m.status === 'ongoing' ? '在吃' : m.status === 'finished' ? '已用完' : '已停用'}</span>{[m.dose || '', m.freq || '', m.days ? `${m.days} 天` : '', m.source === 'prescription' ? '医生处方' : m.source === 'pharmacy' ? '药店自购' : ''].filter(Boolean).map((t, i) => <span key={i} className="tl-row-extra">{t}</span>)}<span className="tl-row-period">用药期间 {mmdd(m.start_date) || '—'} ～ {m.status === 'ongoing' ? '至今' : (mmdd(m.end_date) || '至今')}</span></span>
              </span>
            </div>)}
          </div>}
          {(n.procedures || []).length > 0 && <div className="tl-sec">
            <div className="tl-sec-head"><span className="t">手术</span><span className="n">{(n.procedures || []).length}</span><span className="spacer" /></div>
            {(n.procedures || []).map((p) => <div className="tl-row" key={`proc-${p.id}`}>
              <span className="tl-date num">{mmdd(p.procedure_date) || '—'}</span>
              <span className="grow">
                <span className="row-title"><span className="tag">手术</span> {p.name}{p.approach ? ` · ${p.approach}` : ''}{p.hospital ? ` · ${p.hospital}` : ''}<span className="tl-row-period">手术日期 {mmdd(p.procedure_date) || '—'}</span></span>
              </span>
            </div>)}
          </div>}
          {(n.report?.summaries || []).length > 0 && <details className="tl-summary-fold">
            <summary>报告总结（AI 辅助提取）<span className="muted" style={{ fontWeight: 400, fontSize: 12 }}>{(n.report?.summaries || []).length} 段</span></summary>
            <div className="fold-body">
              {(n.report?.summaries || []).map((su) => <p key={su.id}>
                <span className="fold-label">{SUMMARY_LABEL[su.summary_type] || su.summary_type}</span>
                {su.text}
                {su.source_page && <a className="link-view" style={{ marginLeft: 8 }} onClick={() => openViewer({ id: n.report!.id, member_id: n.member_id, original_name: n.report!.original_name, hospital: n.report!.hospital, report_date: n.report!.report_date, report_type: n.report!.report_type, parse_status: 'indexed', created_at: '' }, su.source_page)}>第 {su.source_page} 页</a>}
              </p>)}
            </div>
          </details>}
          {!n.summary && !n.is_hospitalized && reports.length === 0 && !singleReport && (n.medications || []).length === 0 && (n.procedures || []).length === 0 && (n.measurements || []).length === 0 && <div className="tl-empty-hint">暂无明细</div>}
          <div className="tl-detail-actions">
            {isEpisode && n.record_id != null && <button className="btn sm" onClick={(e) => { e.stopPropagation(); setHrPreselect(n.record_id!); setHrEditId(null); setHrModalOpen(true) }}>＋ 继续添加记录（报告 / 用药 / 手术）</button>}
            <button className="btn sm" onClick={(e) => { e.stopPropagation(); setHrEditId(n.record_id ?? null); setPage('healthdata') }}>去健康记录</button>
            {n.report_id != null && n.record_id == null && <button className="btn sm" onClick={(e) => { e.stopPropagation(); setPage('reports') }}>去报告校对</button>}
          </div>
          {kind === 'sick' && n.record_id == null && <div className="tl-empty-hint">旧病程段（早期数据）· 可在「健康记录」里整理</div>}
          </div>
          </div>
        </div>
      </div>
    }

    return <>
      <div className="page-head">
        <div><h1 className="page-title">健康历程</h1><p className="page-sub">{memberName(selectedMember)} · 日常生病 / 常规体检 / 长期疾病统一记录 · 按类型 / 标签 / 年份筛选</p></div>
        <span className="spacer" />
        <button className="btn sm accent hr-add-btn" onClick={() => { setHrPreselect(null); setHrEditId(null); setHrModalOpen(true) }}><Icon name="plus" />增加健康记录</button>
      </div>
      <div className="tl-viewbar">
        <div className="fm-search tl-search" style={{ minWidth: 240 }}>
          <span className="ic"><Icon name="search" /></span>
          <input className="field" value={tlQuery} onChange={(e) => setTlQuery(e.target.value)} placeholder="搜索事件、医院、指标、药名" aria-label="搜索健康历程" />
          {tlQuery && <button className="tl-search-clear" onClick={() => setTlQuery('')} title="清除搜索">×</button>}
        </div>
        <select className="field" aria-label="健康历程类型" value={tlKind} onChange={(e) => setTlKind(e.target.value as '' | 'sick' | 'checkup' | 'chronic')}>
          <option value="">全部健康历程</option>
          <option value="sick">日常生病</option>
          <option value="checkup">常规体检</option>
          <option value="chronic">长期疾病</option>
        </select>
        <select className="field" aria-label="年份" value={tlYear} onChange={(e) => setTlYear(e.target.value)}><option value="">全部年份</option>{tlYears.map((y) => <option key={y} value={y}>{y} 年</option>)}</select>
        <span className="tl-tagbar" role="group" aria-label="按标签快速筛选">
          {(['hospitalized', 'medication', 'procedure', 'report'] as const).map((t) => (
            <button key={t} type="button" className={`tl-tagchip ${tlTags.includes(t) ? 'on' : ''}`} onClick={() => toggleTag(t)} aria-pressed={tlTags.includes(t)}>
              {TAG_LABEL[t]}{!tlQuery && !tlKind && (tagCounts[t] || 0) > 0 ? <i>{tagCounts[t]}</i> : null}
            </button>
          ))}
          {tlTags.length > 0 && <button type="button" className="tl-tagclear" onClick={() => setTlTags([])}>清空标签</button>}
        </span>
        <span className="spacer" style={{ flex: 1 }} />
        <span className="muted" style={{ fontSize: 12 }}>{tlQ ? `搜索到 ${mainNodes.length} 条` : `共 ${mainNodes.length} 条健康历程`}{tlTags.length > 0 && ` · 标签：${tlTags.map((t) => TAG_LABEL[t]).join(' + ')}`}</span>
      </div>
      <div className="tl-layout">
        {chronicNodes.length > 0 && <div className="tl-chronic-wrap">
          <div className="tl-chronic-head"><b>长期 / 持续中</b><span>{chronicNodes.length} 项</span><i>长期疾病，不按月份铺开</i></div>
          <div className="tl-year tl-year-chronic">
            <div className="tl-year-side">
              <div className="tl-year-num">{(() => { const ds = chronicNodes.map((n) => (n.start_date || n.event_date || '').slice(0, 4)).filter((y) => /^\d{4}$/.test(y)).sort().reverse(); return ds[0] || new Date().getFullYear() })()}<small>长期疾病</small></div>
              <span className="tl-year-dot" />
              <span className="tl-year-axis" />
            </div>
            <div className="tl-year-body"><div className="tl-month-nodes">{chronicNodes.map((n) => renderNodeCard(n))}</div></div>
          </div>
        </div>}
        {yearList.length === 0 && chronicNodes.length === 0 && <div className="tl-empty card"><p style={{ margin: 0 }}>当前筛选下暂无健康历程；点右上角「增加健康记录」记录一次日常生病 / 常规体检，或 <button className="link-view" style={{ border: 0, background: 'none', padding: 0 }} onClick={() => openCkModal('checkup')}>常规体检</button> 快速上传体检报告</p></div>}
        {yearList.map(([year, months]) => {
          const total = months.reduce((a, m) => a + m.nodes.length, 0)
          return <div className="tl-year" key={year}>
            <div className="tl-year-side">
              <div className="tl-year-num">{year === '日期待确认' ? '?' : year}<small>{total} 条记录</small></div>
              <span className="tl-year-dot" />
              <span className="tl-year-axis" />
            </div>
            <div className="tl-year-body">
              {months.map((m) => <div className="tl-month-block" key={m.key}>
                <div className={`tl-month-label ${m.cross ? 'cross' : ''}`}>
                  <b>{m.label}</b>
                  {m.cross && <em>跨月</em>}
                  <span>{m.month ? MONTH_EN[m.month - 1] : 'UNKNOWN'}</span>
                </div>
                <div className="tl-month-nodes">{m.nodes.map((n) => renderNodeCard(n))}</div>
              </div>)}
            </div>
          </div>
        })}
      </div>
    </>
  }

  // ── 4. 指标趋势（严格对齐原型 §638-698）────────────────────────
  // ── 9.5 综合健康报告（v4.4）：异常提醒 + 关键指标变化 + 人体健康画像 同页 ──
  function renderReport() {
    const km = healthProfile?.key_metrics
    return <>
      <div className="page-head">
        <div><h1 className="page-title">综合健康报告</h1><p className="page-sub">{memberName(selectedMember)} · 由 {(healthProfile?.report_dates?.length ?? 0)} 次体检自动汇总（{(() => { const ds = healthProfile?.report_dates || []; if (!ds.length) return '—'; return ds.length === 1 ? ds[0] : `${ds[0]} ～ ${ds[ds.length - 1]}` })()}）</p></div>
        <span className="spacer" />
        <button className="btn sm" onClick={() => { setChatSessionId(0); setChatMessages([]); setPendingQuestion(`${memberName(selectedMember)} 的综合报告里，哪些问题最需要关注？`); setPage('ai') }}><Icon name="message" />问医生</button>
        <button className="btn sm" onClick={() => openTrend()}><Icon name="chart" />看单项趋势</button>
      </div>
      {/* v5.13：儿童成员在综合报告首页直接展示生长曲线（不再藏在「看单项趋势」里） */}
      {(() => {
        const me = members.find((x) => x.id === selectedMember)
        const isChild = !!me?.birth_date && ageMonths(me.birth_date) < 144
        return isChild ? <div style={{ marginBottom: 16 }}><GrowthCurveCard bundle={growthBundle} /></div> : null
      })()}
      {!healthProfile && <div className="card"><p className="muted" style={{ margin: 0 }}>加载中…</p></div>}
      {healthProfile && healthProfile.report_count === 0 && <div className="card"><div className="empty-guide"><p className="muted">还没有体检报告数据，导入后这里会自动生成综合报告。</p><button className="btn sm accent" onClick={() => openCkModal('checkup')}><Icon name="upload" />常规体检</button></div></div>}
      {/* v5.28b 回退两栏：恢复上一版整宽纵向布局（异常提醒 → 关键指标变化 → 人体健康画像） */}
      {km && km.rows.length > 0 && <>
        <AbnormalMetricsCard km={km} dates={healthProfile.report_dates} onPick={(code) => openTrend(code)} />
        <MetricChangeGrid km={km} dates={healthProfile.report_dates} onPick={(code) => openTrend(code)} />
      </>}
      {healthProfile && healthProfile.report_count > 0 && <BodyProfileCard profile={healthProfile} onPick={(code) => openTrend(code)} onView={(reportId, page) => { const r = reports.find((x) => x.id === reportId); if (r && r.member_id === selectedMember) openViewer(r, page) }} />}
    </>
  }

  function renderTrend() {
    const ITEM_LABEL: Record<string, string> = { GLU: '空腹血糖', LDL_C: '低密度脂蛋白胆固醇', TC: '总胆固醇', HGB: '血红蛋白', CREA: '肌酐', UA: '血清尿酸', TG: '甘油三酯', ALT: '谷丙转氨酶', AST: '谷草转氨酶', GGT: 'γ-谷氨酰转肽酶', ALP: '碱性磷酸酶', TBA: '总胆汁酸', LDH: '乳酸脱氢酶', UREA: '血清尿素', CYSC: '胱抑素C', TSH: '促甲状腺激素', FT3: '游离三碘甲状腺原氨酸', FT4: '游离甲状腺素', HDL_C: '高密度脂蛋白', HBA1C: '糖化血红蛋白', LPA: '脂蛋白(a)', WBC: '白细胞计数', RBC: '红细胞计数', HCT: '红细胞比容', MCV: '红细胞平均体积', PLT: '血小板计数', ESR: '红细胞沉降率', CEA: '癌胚抗原', AFP: '甲胎蛋白', SG: '尿比重', PH: '尿酸碱度', BMI: '体重指数', WEIGHT: '体重', HEIGHT: '身高', SBP: '收缩压', DBP: '舒张压', PULSE: '脉搏' }
    const TREND_ITEMS = [['GLU', '空腹血糖'], ['LDL_C', '低密度脂蛋白胆固醇'], ['TC', '总胆固醇'], ['HGB', '血红蛋白'], ['CREA', '肌酐'], ['UA', '血清尿酸']]
    const memberObs = observations.filter((o) => o.member_id === selectedMember && !o.superseded_by_id)
    // 可选指标 = 常用指标 + 该成员档案里出现过的其他指标（去重，保持常用在前）
    const trendItemMap = new Map<string, string>(TREND_ITEMS as [string, string][])
    for (const o of memberObs) if (!trendItemMap.has(o.item_code)) trendItemMap.set(o.item_code, ITEM_LABEL[o.item_code] || o.item_name)
    const trendItemOptions = [...trendItemMap.entries()].map(([code, label]) => ({ code, label }))
    const trendQ = trendQuery.trim().toLowerCase()
    const filteredTrendItems = trendQ ? trendItemOptions.filter((x) => x.label.toLowerCase().includes(trendQ) || x.code.toLowerCase().includes(trendQ)) : trendItemOptions
    const itemObs = memberObs.filter((o) => o.item_code === trendItem)
    const latestObs = itemObs.slice().sort((a, b) => b.measured_at.localeCompare(a.measured_at))[0]
    const refObs = itemObs.find((o) => o.ref_low !== null || o.ref_high !== null) ?? latestObs
    const refLow = refObs?.ref_low ?? null
    const refHigh = refObs?.ref_high ?? null
    // FR-14：趋势统一用归一单位（analysis_unit）；不可比记录（unit_source='unknown'）不计入趋势
    const unit = latestObs?.analysis_unit || latestObs?.unit || ''
    const rawUnit = latestObs?.unit || ''
    const blockedCount = memberObs.filter((o) => o.item_code === trendItem && o.unit_source === 'unknown').length
    const refText = refObs?.ref_text?.trim() || (refLow !== null || refHigh !== null ? `${refLow ?? '—'} – ${refHigh ?? '—'}` : '—')
    const allPoints = trend.slice().sort((a, b) => a.date.localeCompare(b.date))
    const lastDate = allPoints[allPoints.length - 1]?.date
    const cutoff = trendRange && lastDate ? new Date(`${lastDate}T00:00:00`) : null
    if (cutoff) cutoff.setMonth(cutoff.getMonth() - trendRange)
    const points = cutoff ? allPoints.filter((p) => new Date(`${p.date}T00:00:00`) >= cutoff) : allPoints
    const min = points.length ? Math.min(...points.map((p) => p.value)) : 0
    const max = points.length ? Math.max(...points.map((p) => p.value)) : 1
    const pad = (max - min) * 0.15 || 1
    const axisMin = min - pad
    const axisMax = max + pad
    const span = axisMax - axisMin || 1
    const y = (v: number) => 252 - ((v - axisMin) / span) * 212
    const x = (i: number) => points.length > 1 ? 48 + i * (652 / (points.length - 1)) : 360
    const pts = points.map((p, i) => `${x(i)},${y(p.value)}`).join(' ')
    // U3：参考带只对「数值上下限都解析成功」的区间绘制；
    // 文本型区间（如 208--428）或单边（>0 / <3.4）不画带，避免画成整块异常色带
    const hasNumericRange = refLow !== null && refHigh !== null && refHigh > refLow
    const refBand = hasNumericRange
      ? { top: y(refHigh as number), height: Math.max(0, y(refLow as number) - y(refHigh as number)) }
      : null
    const labelIdx = points.length <= 5
      ? points.map((_, i) => i)
      : [0, Math.floor((points.length - 1) / 4), Math.floor((points.length - 1) / 2), Math.floor(3 * (points.length - 1) / 4), points.length - 1]
    // 业务功能4：趋势文字解读——相对上次变化、是否跨过参考区间、整体方向
    const fmt = (v: number) => Number(v.toFixed(2)).toString()
    const latest = points[points.length - 1]
    const prev = points.length > 1 ? points[points.length - 2] : null
    const refStatusOf = (v: number): 'high' | 'low' | 'normal' | null => {
      if (refLow === null && refHigh === null) return null
      if (refHigh !== null && v > refHigh) return 'high'
      if (refLow !== null && v < refLow) return 'low'
      return 'normal'
    }
    const statusText = (s: 'high' | 'low' | 'normal' | null) => s === 'high' ? '高' : s === 'low' ? '低' : s === 'normal' ? '正常' : '—'
    const trendDelta = latest && prev ? ((latest.value - prev.value) / prev.value * 100) : null
    const firstVsLast = points.length > 1 ? ((latest.value - points[0].value) / points[0].value * 100) : null
    const curStatus = latest ? refStatusOf(latest.value) : null
    const prevStatus = prev ? refStatusOf(prev.value) : null
    const statusChanged = curStatus && prevStatus && curStatus !== prevStatus
    return <>
      <div className="page-head">
        <div><h1 className="page-title">指标趋势</h1><p className="page-sub">{memberName(selectedMember)} · {ITEM_LABEL[trendItem] || trendItem}</p></div>
        <span className="spacer" />
        <button className="btn sm" onClick={() => setPage(trendFrom)} style={{ marginRight: 8 }}><Icon name="chevronLeft" />返回</button>
        <button className="btn sm" onClick={() => { setChatSessionId(0); setChatMessages([]); setPendingQuestion(`${memberName(selectedMember)} 的${ITEM_LABEL[trendItem] || trendItem}最近有什么变化？需要注意什么？`); setPage('ai') }} style={{ marginRight: 8 }}><Icon name="message" />问医生</button>
        <div className="segmented">
          <button className={trendRange === 3 ? 'active' : ''} onClick={() => setTrendRange(3)}>3 月</button>
          <button className={trendRange === 6 ? 'active' : ''} onClick={() => setTrendRange(6)}>6 月</button>
          <button className={trendRange === 12 ? 'active' : ''} onClick={() => setTrendRange(12)}>1 年</button>
          <button className={trendRange === 0 ? 'active' : ''} onClick={() => setTrendRange(0)}>全部</button>
        </div>
      </div>
      <div className="two-col">
        <div className="stack">
          <div className="chart-wrap">
            <div className="card-head"><h2 className="card-title">{ITEM_LABEL[trendItem] || trendItem} · {unit || 'mmol/L'}</h2><span className="spacer" /><span className="muted" style={{ fontSize: 12 }}>参考区间 {refText}</span></div>
            {blockedCount > 0 && <p className="muted" style={{ margin: '0 0 8px', fontSize: 12 }}>另有 {blockedCount} 条记录单位未识别（{rawUnit || '无单位'}），暂不参与趋势对比。</p>}
            {points.length > 0 && latest && <div className="trend-verdict">
              <div className="trend-verdict-head"><span className="summary-label" style={{ margin: 0 }}>变化解读</span><span className="muted" style={{ fontSize: 11 }}>自动计算 · 仅供健康管理参考</span></div>
              <ul className="ul-reset trend-verdict-list">
                {prev && trendDelta !== null && <li>较上次（{prev.date}）{trendDelta >= 0 ? '上升' : '下降'} <b>{Math.abs(trendDelta).toFixed(1)}%</b>（{fmt(prev.value)} → {fmt(latest.value)} {unit}）</li>}
                {!prev && <li>目前仅有 1 次记录，需至少 2 次才能比较变化。</li>}
                {curStatus && <li>本次结果 <b>{statusText(curStatus)}</b>{curStatus === 'high' ? '（高于参考上限 ' + refHigh + '）' : curStatus === 'low' ? '（低于参考下限 ' + refLow + '）' : '（在参考区间内）'}{statusChanged ? `，较上次由 ${statusText(prevStatus)} 变为 ${statusText(curStatus)}` : ''}</li>}
                {firstVsLast !== null && firstVsLast !== trendDelta && Math.abs(firstVsLast) > 0.05 && <li>与首测（{points[0].date}）相比{firstVsLast >= 0 ? '上升' : '下降'} {Math.abs(firstVsLast).toFixed(1)}%</li>}
              </ul>
            </div>}
            {points.length ? <svg viewBox="0 0 720 300" role="img" aria-label={`${ITEM_LABEL[trendItem] || trendItem}趋势图`} style={{ width: '100%', height: 'auto' }}>
              <line x1="48" y1="40" x2="48" y2="252" stroke="rgba(31,27,22,.12)" />
              <line x1="48" y1="252" x2="700" y2="252" stroke="rgba(31,27,22,.12)" />
              {refBand && <rect x="48" y={refBand.top} width="652" height={refBand.height} fill="rgba(47,107,90,.10)" />}
              <g fontFamily="IBM Plex Mono, monospace" fontSize="11" fill="#7b7266">
                <text x="8" y="46">{axisMax.toFixed(1)}</text><text x="8" y="154">{((axisMin + axisMax) / 2).toFixed(1)}</text><text x="8" y="256">{axisMin.toFixed(1)}</text>
                {labelIdx.map((i) => <text key={i} x={x(i)} y="274" textAnchor={i === 0 ? 'start' : i === points.length - 1 ? 'end' : 'middle'}>{points[i].date}</text>)}
              </g>
              <polyline points={pts} fill="none" stroke="var(--accent)" strokeWidth="2" strokeLinejoin="round" />
              {points.map((p, i) => <circle key={p.observation_id} cx={x(i)} cy={y(p.value)} r="4" fill="#fdfbf7" stroke={p.flag === 'high' || p.flag === 'low' ? 'var(--negative)' : 'var(--accent)'} strokeWidth="2" />)}
            </svg> : <div className="empty-guide"><p className="muted">暂无趋势数据，先在同一指标下入库多次结果。</p><button className="btn sm accent" onClick={() => openCkModal('checkup')}><Icon name="upload" />常规体检</button></div>}
            <div className="chart-legend"><span><i className="chart-key" />测量值</span><span><i className="chart-key band" />参考区间</span><span><i className="chart-key abn" />异常点</span></div>
          </div>
          <div className="card">
            <div className="card-head"><h2 className="card-title">历次结果</h2></div>
            <table className="table"><thead><tr><th>日期</th><th>结果</th><th>参考区间</th><th>位置</th><th className="r">来源</th></tr></thead><tbody>
              {points.map((p) => <tr key={p.observation_id}><td className="num">{p.date}</td><td className="num">{p.value}{p.flag === 'high' || p.flag === 'low' ? <span className="tag neg">{p.flag === 'high' ? '偏高' : '偏低'}</span> : p.flag === 'borderline' ? <span className="tag warn">上界</span> : null}</td><td className="muted num">{refText}</td><td>{bracket(p.value, refLow, refHigh, p.flag)}</td><td className="r">{p.report_id ? <a className="link-view" onClick={() => { const r = reports.find((x) => x.id === p.report_id); if (r) openViewer(r) }}>报告</a> : '—'}</td></tr>)}
              {points.length === 0 && blockedCount > 0 && <tr><td colSpan={5} className="muted">该指标单位未识别，暂不可比</td></tr>}
              {points.length === 0 && blockedCount === 0 && <tr><td colSpan={5} className="muted">暂无数据</td></tr>}
            </tbody></table>
          </div>
        </div>
        <div className="stack">
          <div className="card">
            <div className="card-head"><h2 className="card-title">选择指标</h2><span className="spacer" /><span className="muted" style={{ fontSize: 12 }}>共 {trendItemOptions.length} 项</span></div>
            <div className="trend-search"><Icon name="search" /><input className="field" value={trendQuery} onChange={(e) => setTrendQuery(e.target.value)} placeholder="搜索指标名称或编码，如 尿酸 / UA" aria-label="搜索指标" /></div>
            <ul className="ul-reset trend-item-list">
              {filteredTrendItems.map(({ code, label }) => <li className="list-row" key={code} style={{ cursor: 'pointer' }} onClick={() => setTrendItem(code)}><span className={`dot ${code === trendItem ? 'accent' : ''}`} /><span className="grow">{label}</span><span className="num muted">{memberObs.filter((o) => o.item_code === code).length}</span></li>)}
              {filteredTrendItems.length === 0 && <li className="list-row muted">没有匹配的指标，换个关键词试试</li>}
            </ul>
          </div>
        </div>
      </div>
    </>
  }

  // ── 6. 报告与校对（v0.3.7：列表 = 表格 + 后端分页 + 搜索/成员筛选）────────
  function rpStatusCell(r: ReportListRow) {
    const pendingCount = r.pending_confirm ?? 0
    if (r.parse_status === 'queued' || r.parse_status === 'running') {
      return <span className="rp-st wait"><span className="dot warn" />识别中</span>
    }
    if (r.parse_status === 'failed') {
      return <span className="rp-st fail"><span className="dot neg" />解析失败</span>
    }
    if (r.parse_status === 'indexed') {
      return pendingCount > 0
        ? <><span className="rp-st ok"><span className="dot pos" />已入库</span><span className="rp-st-sub">还有 {pendingCount} 项待确认</span></>
        : <span className="rp-st ok"><span className="dot pos" />已入库 · 全部已确认</span>
    }
    return <><span className="rp-st wait"><span className="dot warn" />待校对</span><span className="rp-st-sub">{pendingCount} 项待确认</span></>
  }

  function renderReports() {
    const res = rpPage
    const rows = res?.items ?? []
    return <>
      <div className="page-head">
        {page !== 'reports' && <button className="btn sm proof-back" onClick={() => setPage('reports')} title="返回报告列表">← 返回列表</button>}
        <div><h1 className="page-title">报告校对</h1><p className="page-sub">{page === 'reports' ? '核对识别结果 · 未确认的字段不会进入健康记录' : `${memberName(selectedMember)} · ${proofReport?.original_name || '报告校对'}`}</p></div>
        <span className="spacer" />
        {page === 'reports' && <button className="btn sm accent" onClick={() => openCkModal('checkup')}><Icon name="upload" />上传报告</button>}
      </div>
      {page === 'reports' ? <>
        {/* 工具栏：搜索框在左 · 成员筛选紧随 · 总数在右（与复查管理同一套控件） */}
        <div className="fu-toolbar">
          <div className="fm-search" style={{ minWidth: 280 }}>
            <span className="ic"><Icon name="search" /></span>
            <input className="field" placeholder="搜索报告名、机构、类型" aria-label="搜索报告" value={rpQuery}
              onChange={(e) => setRpQuery(e.target.value)}
              onKeyDown={(e) => { if (e.key === 'Enter') { setRpPageNo(1); setRpReload((n) => n + 1) } }} />
          </div>
          <select className="field" style={{ minWidth: 130 }} aria-label="成员筛选" value={rpMember}
            onChange={(e) => { setRpMember(Number(e.target.value)); setRpPageNo(1) }}>
            <option value={0}>全部成员</option>
            {members.map((m) => <option key={m.id} value={m.id}>{m.name}</option>)}
          </select>
          <span className="spacer" />
          <span className="fu-tab-count">全部报告 <b id="rp-total-badge">{res?.total ?? 0}</b> 份</span>
        </div>

        <div className="card fu-table-card">
          <div className="table-scroll">
            <table className="fu-table rp-table" id="rp-table">
              <colgroup>
                <col style={{ width: 250 }} />
                <col style={{ width: 92 }} />
                <col style={{ width: 132 }} />
                <col style={{ width: 132 }} />
                <col style={{ width: 76 }} />
                <col style={{ width: 150 }} />
                <col style={{ width: 138 }} />
              </colgroup>
              <thead>
                <tr>
                  <th>报告</th>
                  <th>成员</th>
                  <th>类型</th>
                  <th>上传时间</th>
                  <th>指标数</th>
                  <th>状态</th>
                  <th>操作</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((r) => {
                  const pendingCount = r.pending_confirm ?? 0
                  const isIndexed = r.parse_status === 'indexed'
                  const created = (r.created_at || '').replace('T', ' ').slice(0, 16)
                  return <tr key={r.id}>
                    <td><span className="rp-name" title={r.original_name}>{r.original_name}</span></td>
                    <td><span className="rp-who"><span className="avatar">{avatarChar(r.member_name || memberName(r.member_id))}</span><span>{r.member_name || memberName(r.member_id)}</span></span></td>
                    <td><span className="rp-type">{r.report_type}{(r.report_type_source === 'auto' || r.report_type_source === 'llm') ? <span className="sub">自动识别</span> : r.report_type_source === 'manual' ? <span className="sub">人工</span> : null}</span></td>
                    <td><span className="rp-date">{created || '—'}</span></td>
                    <td><span className="rp-metrics">{r.metrics_count} 项</span></td>
                    <td>{rpStatusCell(r)}</td>
                    <td><div className="rp-ops">
                      {isIndexed
                        ? <button className="btn sm" onClick={() => openProof(r)}>{pendingCount > 0 ? '补确认' : '查看'}</button>
                        : <button className="btn sm" onClick={() => openProof(r)}>{r.parse_status === 'queued' || r.parse_status === 'running' ? '识别中…' : '校对'}</button>}
                      <button className="btn sm danger" onClick={() => deleteReport(r)}>删除</button>
                    </div></td>
                  </tr>
                })}
                {(rpLoading || res === null) && <tr><td colSpan={7}><div className="fu-empty">加载中…</div></td></tr>}
                {!rpLoading && res !== null && rows.length === 0 && <tr><td colSpan={7}><div className="fu-empty"><b>没有符合条件的报告</b>换一个成员 / 关键词，或点右上角「上传报告」</div></td></tr>}
              </tbody>
            </table>
          </div>
          <div className="fu-pager">
            <span className="fu-total">共 <b>{res?.total ?? 0}</b> 条 · 第 {res?.page ?? 1} / {res?.pages ?? 1} 页</span>
            <span className="spacer" />
            <div className="fu-pages">
              <span className="fu-size">每页 <select onChange={(e) => { setRpPageSize(Number(e.target.value)); setRpPageNo(1) }} value={rpPageSize}>{[8, 20, 50].map((n) => <option key={n} value={n}>{n}</option>)}</select> 条</span>
              <button className="pg" onClick={() => setRpPageNo((p) => Math.max(1, p - 1))} disabled={(res?.page ?? 1) <= 1} aria-label="上一页">‹</button>
              {(() => {
                const pages = res?.pages ?? 1
                const pg = res?.page ?? 1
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
                  : <button key={n} className={`pg ${n === pg ? 'on' : ''}`} onClick={() => setRpPageNo(n)}>{n}</button>)
              })()}
              <button className="pg" onClick={() => setRpPageNo((p) => Math.min(res?.pages ?? 1, p + 1))} disabled={(res?.page ?? 1) >= (res?.pages ?? 1)} aria-label="下一页">›</button>
            </div>
          </div>
        </div>
      </> : renderProof()}
    </>
  }

  const FIELD_CODES: Record<string, string> = {
    空腹血糖: 'GLU', 低密度脂蛋白胆固醇: 'LDL_C', 总胆固醇: 'TC', 血红蛋白: 'HGB', 肌酐: 'CREA',
    血清尿酸: 'UA', 甘油三酯: 'TG', 尿素: 'UREA', 糖化血红蛋白: 'HBA1C', 收缩压: 'SBP', 舒张压: 'DBP',
  }

  // 字段「需要确认」的原因（与后端 classify_field 判定一致）
  function confirmReason(f: ExtractedField): string {
    if (f.group === 'confirmed') {
      const built: string[] = []
      if (f.flag === 'high') built.push('偏高')
      else if (f.flag === 'low') built.push('偏低')
      else if (f.flag === 'borderline') built.push('位于上界')
      if (f.confidence < 0.6) built.push('低置信度')
      return built.length ? `已确认入库（${built.join('、')}）` : '已确认入库'
    }
    if (f.group !== 'needs_confirm') return ''
    const reasons: string[] = []
    if (f.flag === 'high' || f.flag === 'low') reasons.push('异常项，需确认数值')
    if (f.confidence < 0.6) reasons.push('识别置信度低')
    if (f.ref_text && !/[0-9]/.test(f.ref_text)) reasons.push('参考区间解析失败')
    if (reasons.length === 0) reasons.push('需人工确认')
    return reasons.join('；')
  }

  // 校对联动：点击/悬停某字段 → 左右两侧对应行高亮并滚动到可见
  // 只滚动左右两侧各自的内部容器，不滚动整个页面（保持两侧同屏可见）
  function scrollRowIntoNearestBox(el: HTMLElement | null) {
    if (!el) return
    const box = el.closest('.paper, .proof-side .card') as HTMLElement | null
    if (!box) return
    const top = el.getBoundingClientRect().top - box.getBoundingClientRect().top + box.scrollTop
    const bottom = top + el.offsetHeight
    if (top < box.scrollTop + 8) box.scrollTo({ top: Math.max(0, top - 8), behavior: 'smooth' })
    else if (bottom > box.scrollTop + box.clientHeight - 8) box.scrollTo({ top: bottom - box.clientHeight + 8, behavior: 'smooth' })
  }

  function focusProofField(id: number, scroll = true) {
    setProofFocusId(id)
    if (!scroll) return
    window.requestAnimationFrame(() => {
      document.querySelectorAll(`.proof .proof-row[data-field-id="${id}"]`).forEach((n) => scrollRowIntoNearestBox(n as HTMLElement))
    })
  }

  function proofLocateBtn(f: ExtractedField, label: string) {
    return <button type="button" className="proof-locate" title={`定位到${label}中的「${f.item_name}」`} aria-label={`定位到${label}`}
      onClick={(e) => { e.stopPropagation(); focusProofField(f.id) }}>
      <Icon name="search" style={{ width: 13, height: 13 }} />
    </button>
  }

  function confTag(f: ExtractedField) {
    const cls = f.confidence_label.startsWith('高') ? 'hi' : f.confidence_label.startsWith('中') ? 'mid' : 'lo'
    const reason = confirmReason(f)
    return <span className={`conf-tag ${cls}`} title={reason || '置信度 ≥ 0.6，且非异常项'}>{f.confidence_label}</span>
  }

  function proofFlag(f: ExtractedField) {
    if (f.flag === 'high') return <span className="tag neg">偏高</span>
    if (f.flag === 'low') return <span className="tag neg">偏低</span>
    if (f.flag === 'borderline') return <span className="tag warn">上界</span>
    return null
  }

  function proofTable(list: ExtractedField[], readonly = false) {
    return <table className="table"><thead><tr><th style={{ width: 28 }}></th><th>项目</th><th>结果</th><th>参考区间</th><th className="r">置信度</th></tr></thead><tbody>
      {list.map((f) => <tr key={f.id} data-field-id={f.id}
        className={`proof-row${f.group === 'needs_confirm' ? ' needs-confirm' : ''}${f.group === 'confirmed' ? ' proof-confirmed' : ''}${proofFocusId === f.id ? ' proof-focus' : ''}`}
        onClick={() => focusProofField(f.id)}
        onMouseEnter={() => setProofFocusId(f.id)}>
        {readonly
          ? <td><span className="proof-ok-mark" title="已确认入库"><Icon name="check" style={{ width: 13, height: 13 }} /></span></td>
          : <td><input type="checkbox" className="cb proof-cb" checked={checkedFields.includes(f.id)} onChange={(e) => setCheckedFields((ids) => e.target.checked ? [...ids, f.id] : ids.filter((id) => id !== f.id))} /></td>}
        <td>{readonly ? <>{f.item_name}{FIELD_CODES[f.item_name] && <span className="item-code">{FIELD_CODES[f.item_name]}</span>}</> : <><input value={f.item_name} onChange={(e) => updateProofField(f.id, 'item_name', e.target.value)} style={{ width: 106, height: 28 }} />{FIELD_CODES[f.item_name] && <span className="item-code">{FIELD_CODES[f.item_name]}</span>}</>}{proofLocateBtn(f, '左侧报告')}</td>
        <td className="num">{readonly ? <>{f.value_raw} {proofFlag(f)}</> : <><input value={f.value_raw} onChange={(e) => updateProofField(f.id, 'value_raw', e.target.value)} style={{ width: 58, height: 28 }} /> {proofFlag(f)}</>}
          {f.unit_convert_note && <span className="muted" style={{ display: 'block', fontSize: 11 }} title={f.unit_convert_note}>已换算为 {f.analysis_unit}</span>}</td>
        <td>{readonly ? <span className="num muted">{f.ref_text || '—'}</span> : <input value={f.ref_text} onChange={(e) => updateProofField(f.id, 'ref_text', e.target.value)} style={{ width: 92, height: 28 }} />}</td>
        <td className="r"><span className="proof-conf-cell">{readonly ? <span className="conf-tag hi">{confirmReason(f)}</span> : confTag(f)}{f.group === 'needs_confirm' && confirmReason(f) && <span className="proof-reason">{confirmReason(f)}</span>}</span></td>
      </tr>)}
      {list.length === 0 && <tr><td colSpan={5} className="muted">该分组暂无字段</td></tr>}
    </tbody></table>
  }

  function descTable(list: ExtractedField[]) {
    return <table className="table"><tbody>
      {list.map((f) => <tr key={f.id}><td>{f.item_name}</td><td className="muted">{f.value_raw}</td><td className="muted">描述性</td></tr>)}
      {list.length === 0 && <tr><td colSpan={3} className="muted">暂无描述性内容</td></tr>}
    </tbody></table>
  }

  function renderProof() {
    if (!proofReport) return <p className="muted">未选择报告，请从列表进入校对</p>
    const status = proofJob?.status ?? proofReport.parse_status
    const parsing = status === 'queued' || status === 'running'
    const needsConfirm = proofFields.filter((f) => f.group === 'needs_confirm')
    const recognized = proofFields.filter((f) => f.group === 'recognized')
    const descriptive = proofFields.filter((f) => f.group === 'descriptive')
    const confirmed = proofFields.filter((f) => f.group === 'confirmed')
    const proofMember = members.find((m) => m.id === proofReport.member_id)
    const pageNo = proofFields.find((f) => f.page_no)?.page_no ?? 1
    const sourceTag = proofJob?.source === 'llm' ? 'AI 识别' : '本地规则识别'

    if (confirmResult) {
      const memberSummary = summary?.member_id === proofReport.member_id ? summary : null
      const trendText = memberSummary ? contentOf(memberSummary).trends[0]?.text : undefined
      const abnormalFields = proofFields.filter((f) => checkedFields.includes(f.id) && (f.flag === 'high' || f.flag === 'low'))
      const jumpCite = (n: number, key: string) => <a key={key} className="cite" style={{ cursor: 'pointer' }} onClick={() => { setSelectedMember(proofReport.member_id); setPage('trend') }}>{n}</a>
      return <div className="success-wrap show">
        <div className="success-card">
          <div className="success-head"><span className="success-check"><Icon name="check" /></span><span className="success-title">已入库成功</span></div>
          <div className="success-stats">
            <span>入库指标 <span className="num" id="ingest-total">{confirmResult.inserted}</span> 条</span>
            <span>异常标记 <span className="num" id="ingest-abn">{confirmResult.abnormal}</span> 项</span>
            <span>检查日期 <span className="num" id="ingest-date">{confirmResult.measured_at || '—'}</span></span>
          </div>
          <div className="success-jump">
            <button className="btn sm" onClick={() => { setSelectedMember(proofReport.member_id); setPage('trend') }}>查看指标记录</button>
            <button className="btn sm" onClick={() => { setSelectedMember(proofReport.member_id); setPage('timeline') }}>查看健康记录</button>
            <button className="btn sm accent" onClick={() => { setSelectedMember(proofReport.member_id); setPage('visit') }}>生成就诊清单</button>
          </div>
        </div>
        <div className="card read-card">
          <div className="card-head"><h2 className="card-title">这份报告说了什么</h2><span className="muted" style={{ fontSize: 12 }}>基于本次入库指标 · 本地规则生成</span></div>
          <div className="summary-block"><div className="summary-label">异常项</div><p style={{ margin: 0 }}>{abnormalFields.length ? <>{abnormalFields.map((f, i) => <span key={f.id}>{i > 0 ? '、' : ''}{f.item_name} <span className="num">{f.value_raw}</span> {f.unit}{' 高于/低于参考区间'}</span>)}。建议就诊时告知医生。{jumpCite(1, 'ingest-1')}</> : '本次入库指标均在参考区间内。'}</p></div>
          <div className="summary-block"><div className="summary-label">趋势</div><p style={{ margin: 0 }}>{trendText || '本次入库后已加入该成员健康记录，后续报告可继续对比同一指标的变化。'}{jumpCite(2, 'ingest-2')}</p></div>
          <div className="summary-block"><div className="summary-label">下一步</div><p style={{ margin: 0 }}>下次就诊时告知医生上述异常项，由医生判断是否需要进一步检查。可一键生成就诊清单。</p></div>

        </div>
      </div>
    }

    return <>
      {proofJob?.error && <div className="error" style={{ marginBottom: 12 }}>{proofJob.error}。</div>}
      {parsing && <p className="muted" style={{ margin: '0 0 12px', fontSize: 12 }}>正在识别，页面将自动刷新</p>}
      <div className="date-banner">
        <div className="date-field"><label>检查日期</label><input className="field" type="date" value={proofDate} onChange={(e) => setProofDate(e.target.value)} aria-label="检查日期" />{proofReport.report_date && <span className="auto-ok"><Icon name="check" style={{ width: 14, height: 14 }} />已从报告正文识别</span>}</div>
        <div className="date-field"><label>归属成员</label><select className="field" value={proofReport.member_id} disabled={proofReport.parse_status === 'indexed'} onChange={(e) => void updateReportMember(proofReport, Number(e.target.value))} aria-label="归属成员">{members.map((m) => <option key={m.id} value={m.id}>{m.name}</option>)}</select></div>
        <div className="date-field"><label>报告类型</label><select className="field" value={proofReport.report_type} onChange={(e) => void updateReportType(proofReport, e.target.value)} aria-label="报告类型">{REPORT_TYPE_OPTIONS.map((t) => <option key={t} value={t}>{t}</option>)}</select></div>
        <span className="spacer" style={{ flex: 1 }} />
        <span className={`tag ${proofReport.report_type === '其他' ? 'warn' : ''}`}>类型：{proofReport.report_type}{proofReport.report_type === '其他' ? ' · 待确认' : ''}{proofReport.report_type_source === 'auto' || proofReport.report_type_source === 'llm' ? ' · 自动识别' : ''}{proofReport.report_type_source === 'manual' ? ' · 人工' : ''}</span>
        <span className="tag">{sourceTag}</span>
        <p className="banner-hint"><Icon name="alert" style={{ width: 14, height: 14 }} />确认无误后，指标将按此检查日期入库，不再使用导入当天</p>
      </div>
      <div className="proof">
        <div className="paper">
          <div className="paper-h"><strong>{proofReport.report_type === '检验单' ? '健康体检检验报告单' : proofReport.report_type}</strong><div>{proofReport.hospital || '医院未填'} · {proofReport.report_type}</div></div>
          <div className="paper-meta">
            <span>姓名：{proofMember?.name || '未指定'}</span><span>性别：{proofMember?.gender || '—'}</span>
            <span>年龄：{proofMember?.birth_date ? ageText(proofMember.birth_date) : '—'}</span><span className="num">日期：{proofDate || '待确认'}</span>
          </div>
          <table><thead><tr><th>项目</th><th>结果</th><th>单位</th><th>参考区间</th><th style={{ width: 34 }}></th></tr></thead><tbody>
            {proofFields.map((f) => <tr key={f.id} data-field-id={f.id}
              className={`proof-row${f.group === 'needs_confirm' ? ' needs-confirm' : ''}${proofFocusId === f.id ? ' proof-focus' : ''}`}
              onClick={() => focusProofField(f.id)}
              onMouseEnter={() => setProofFocusId(f.id)}>
              <td>{f.item_name}{f.group === 'needs_confirm' && <span className="proof-reason" title={confirmReason(f)}>需确认</span>}{f.group === 'confirmed' && <span className="proof-done-mark" title={confirmReason(f)}>已确认</span>}</td><td className="num">{f.value_raw}</td><td>{f.unit}</td><td className="num muted">{f.ref_text || '—'}</td><td className="proof-locate-cell">{proofLocateBtn(f, '右侧校对区')}</td>
            </tr>)}
            {proofFields.length === 0 && <tr><td colSpan={5} className="muted">{parsing ? '正在识别报告内容' : '没有识别到数值指标'}</td></tr>}
          </tbody></table>
          <div className="report-summary" style={{ marginTop: 16, borderTop: '1px solid var(--line)', paddingTop: 12 }}>
            <div className="card-head"><h3 className="card-title" style={{ fontSize: 13 }}>报告总结（AI 辅助提取）</h3><span className="spacer" /><span className="tag">自动入档 · 可编辑</span></div>
            {proofSummaries.length === 0 && <p className="muted" style={{ margin: 0, fontSize: 12 }}>未识别到报告总结；本地规则仅提取指标，不生成诊断性结论。</p>}
            {proofSummaries.map((s) => <div className="summary-block" key={s.id}>
              <div className="summary-label">{SUMMARY_LABEL[s.summary_type] || s.summary_type}<span className="muted" style={{ marginLeft: 8, fontSize: 11 }}>{s.source === 'llm' ? `模型 ${s.model}` : '本地规则兜底'}{s.edited ? ' · 已编辑' : ''}</span></div>
              {summaryEditingId === s.id ? <>
                <textarea className="field" value={summaryDraft} onChange={(e) => setSummaryDraft(e.target.value)} rows={3} style={{ width: '100%' }} />
                <div style={{ display: 'flex', gap: 8, marginTop: 6 }}><button className="btn sm accent" onClick={() => void saveSummaryText(s)}>保存</button><button className="btn sm" onClick={() => setSummaryEditingId(null)}>取消</button></div>
              </> : <p style={{ margin: 0, fontSize: 12 }}>
                {s.text}
                {s.source_page && <><a className="link-view" style={{ marginLeft: 8 }} onClick={() => openViewer(proofReport, s.source_page)}>第 {s.source_page} 页</a></>}
                <button className="link-view" style={{ marginLeft: 8, border: 0, background: 'none', padding: 0 }} onClick={() => { setSummaryEditingId(s.id); setSummaryDraft(s.text) }}>编辑</button>
              </p>}
            </div>)}
          </div>
          <p className="muted" style={{ fontSize: 11, marginTop: 16 }}><a className="link-view" onClick={() => openViewer(proofReport)}>报告原件第 {pageNo} 页 · 可缩放与翻页</a></p>
        </div>
        <div className="proof-side">
          <div className="card" style={{ padding: 16 }}>
            <div className="proof-tabs" role="tablist">
              <button className={activePGroup === 'need' ? 'active' : ''} onClick={() => setActivePGroup('need')} role="tab">待确认<span className="cnt">{needsConfirm.length}</span></button>
              <button className={activePGroup === 'done' ? 'active' : ''} onClick={() => setActivePGroup('done')} role="tab">已确认<span className="cnt">{confirmed.length}</span></button>
              <button className={activePGroup === 'ok' ? 'active' : ''} onClick={() => setActivePGroup('ok')} role="tab">已识别<span className="cnt">{recognized.length}</span></button>
              <button className={activePGroup === 'desc' ? 'active' : ''} onClick={() => setActivePGroup('desc')} role="tab">描述性<span className="cnt">{descriptive.length}</span></button>
            </div>
            {proofReport.parse_status === 'indexed' && needsConfirm.length === 0 && (
              <div className="proof-all-done"><Icon name="check" style={{ width: 14, height: 14 }} /><span>本报告已入库，所有需确认字段都已确认（{confirmed.length} 项）</span></div>
            )}
            <div className="proof-tools">
              <button className="btn sm" onClick={() => { setCheckedFields(recognized.map((f) => f.id)); setActivePGroup('ok') }}>全选已识别</button>
              <button className="btn sm" title="高置信（≥0.85）且非异常的字段自动通过，只保留异常与低置信字段人工确认" onClick={() => { setCheckedFields(proofFields.filter((f) => !f.descriptive && f.confidence >= 0.85 && f.flag !== 'high' && f.flag !== 'low').map((f) => f.id)); setActivePGroup('need') }}>批量通过高置信（≥85%）</button>
              <button className="btn sm" onClick={() => { setCheckedFields(needsConfirm.filter((f) => f.flag !== 'normal').map((f) => f.id)); setActivePGroup('need') }}>仅确认异常</button>
              <span className="proof-progress"><strong id="proof-count">{checkedFields.length}</strong> / {proofFields.filter((f) => !f.descriptive).length} 已勾选</span>
              {confirmed.length > 0 && <span className="muted" style={{ fontSize: 11, marginLeft: 8 }}>其中 {confirmed.length} 项已确认入库</span>}
            </div>
            <div className={activePGroup === 'need' ? 'pgroup active' : 'pgroup'}>{proofTable(needsConfirm)}</div>
            <div className={activePGroup === 'done' ? 'pgroup active' : 'pgroup'}>
              <p className="muted" style={{ margin: '0 0 8px', fontSize: 11 }}>已确认并入库（或无需入库）的字段，只读展示；「已确认」表示它不会再被判为待确认。</p>
              {proofTable(confirmed, true)}
            </div>
            <div className={activePGroup === 'ok' ? 'pgroup active' : 'pgroup'}>{proofTable(recognized)}</div>
            <div className={activePGroup === 'desc' ? 'pgroup active' : 'pgroup'}>
              <div className="desc-fold"><Icon name="down" /><span className="grow">描述性内容 {descriptive.length} 项（阴性 / 未见明显异常等）· 默认折叠，不生成指标</span><button className="btn sm" onClick={() => setDescOpen((v) => !v)}>{descOpen ? '收起' : '展开'}</button></div>
              {descOpen && <div style={{ marginTop: 10 }}>{descTable(descriptive)}<p className="muted" style={{ fontSize: 11 }}>如需保留为记录，可手动提升为指标；默认不进入指标表。</p></div>}
            </div>
            <div className="proof-actions">
              <button className="btn sm proof-back" onClick={() => setPage('reports')}>← 返回列表</button>
              {needsConfirm.length > 0
                ? <button className="btn sm accent" onClick={confirmProof} disabled={parsing || checkedFields.length === 0}><Icon name="check" />{proofReport.parse_status === 'indexed' ? '确认并补入库' : '确认入库'}</button>
                : proofReport.parse_status === 'indexed'
                  ? <span className="proof-done-state"><Icon name="check" style={{ width: 14, height: 14 }} />已全部入库</span>
                  : null}
            </div>
          </div>
          <div className="disclaimer">异常项与低置信度字段需人工确认；已识别项默认勾选；描述性内容不生成指标。已确认入库的字段列在「已确认」分组，不会再被提示待确认。</div>
        </div>
      </div>
    </>
  }

  // v5.2：重新生成某条回答（旧回答保留，新回答接在后面）
  async function regenerateAnswer(msg: ChatMessage) {
    setBusy(`regen-${msg.id}`); setError('')
    try {
      await api<ChatMessage>(`/chat/messages/${msg.id}/regen`, { method: 'POST' })
      const sid = chatSessionId
      setChatMessages(await api<ChatMessage[]>(sid ? `/chat/messages?session_id=${sid}` : '/chat/messages').catch(() => chatMessages))
      setNotice('已重新生成回答（旧回答仍保留在上面）')
    } catch (err) { setError((err as Error).message) }
    finally { setBusy('') }
  }

  // v5.2：搜索历史对话（防抖 250ms）
  function onChatQueryChange(v: string) {
    setChatQuery(v)
    const kw = v.trim()
    if (kw.length < 2) { setChatSearchHits([]); return }
    window.clearTimeout((onChatQueryChange as unknown as { t?: number }).t)
    ;(onChatQueryChange as unknown as { t?: number }).t = window.setTimeout(async () => {
      try {
        setChatSearchHits(await api<{ session_id: number | null; title: string; snippet: string; role: string }[]>(`/chat/search?q=${encodeURIComponent(kw)}`))
      } catch { setChatSearchHits([]) }
    }, 250)
  }

  // v5.1：从一组消息里找最近一次带附件的用户消息，同步「继续追问 / 导入」需要的附件信息
  function syncAttachmentMeta(list: ChatMessage[]) {
    const withAtt = [...list].reverse().find((m) => m.role === 'user' && m.attachment_file && m.attachment_url)
    setLastAttachmentMeta(withAtt ? { file: withAtt.attachment_file!, name: withAtt.attachment_name || '附件', url: withAtt.attachment_url!, messageId: withAtt.id } : null)
  }

  // ── 7. AI 分析 · 家庭智能医生（类 ChatGPT：左侧会话列表 + 右侧对话）──
  function renderAI() {
    // 点推荐问题只把文字填进输入框（并可编辑），不自动发送；用户点「发送」或按 Enter 后才发出
    const fillQuestion = (text: string) => {
      setChatInput(text)
      window.setTimeout(() => {
        const ta = document.querySelector('.doc-textarea') as HTMLTextAreaElement | null
        ta?.focus(); ta?.setSelectionRange(text.length, text.length)
      }, 30)
    }
    const openSession = async (sess: ChatSession) => {
      chatViewTokenRef.current += 1
      const myToken = chatViewTokenRef.current
      let list: ChatMessage[]
      if (sess.session_id) {
        chatSessionIdRef.current = sess.session_id
        setChatSessionId(sess.session_id)
        setError('')
        list = await api<ChatMessage[]>(`/chat/messages?session_id=${sess.session_id}`).catch(() => [] as ChatMessage[])
      } else {
        chatSessionIdRef.current = 0
        setChatSessionId(0)
        setError('')
        list = (sess.messages as unknown as ChatMessage[]).map((m) => ({ ...m, evidence_json: '[]' }))
      }
      // 快速连点切换：如果期间又切到别的会话，丢弃这次迟到的结果，避免覆盖
      if (chatViewTokenRef.current !== myToken) return
      setChatMessages(list)
      syncAttachmentMeta(list)
      // 顺带刷新会话列表（拿到「思考中/待回答」状态）
      setChatSessions(await api<ChatSession[]>('/chat/sessions').catch(() => [] as ChatSession[]))
    }
    // v5.5：点「开启新对话」= 开一个新对话窗口，不受任何正在思考的会话影响
    const newChat = () => { chatViewTokenRef.current += 1; chatSessionIdRef.current = 0; setChatSessionId(0); setChatMessages([]); setChatInput(''); setError(''); setLastAttachmentMeta(null); const el = document.getElementById('chat-form') as HTMLFormElement | null; el?.querySelector('textarea')?.focus() }
    return <>
      <div className="page-head">
        <div><h1 className="page-title">问医生</h1><p className="page-sub">基于全家健康档案回答 · 结论附来源，可点击回到指标或报告</p></div>
        <span className="spacer" />
      </div>
      <div className="doc-shell">
        {/* 左侧：会话列表 */}
        <aside className="doc-side">
          <button className="doc-new-chat" onClick={newChat}><Icon name="plus" />开启新对话</button>
          {/* v5.2：历史对话搜索 */}
          <div className="doc-search"><input className="field doc-search-input" value={chatQuery} onChange={(e) => onChatQueryChange(e.target.value)} placeholder="搜索历史对话…" aria-label="搜索历史对话" /></div>
          {chatQuery.trim().length >= 2 && <div className="doc-search-hits">
            {chatSearchHits.length === 0 && <p className="muted" style={{ fontSize: 11, padding: '2px 8px' }}>没有匹配的对话</p>}
            {chatSearchHits.map((h) => <button key={`${h.session_id}-${h.snippet.length}-${h.title}`} className="doc-hit" onClick={async () => {
              const sess = chatSessions.find((x) => (x.session_id || 0) === (h.session_id || 0))
              if (sess) await openSession(sess)
              setChatQuery(''); setChatSearchHits([])
            }} title={h.snippet}>
              <span className="doc-hit-title">{h.title || '未命名对话'}</span>
              <span className="doc-hit-snip">{h.role === 'user' ? '我：' : '医生：'}{h.snippet.slice(0, 40)}</span>
            </button>)}
          </div>}
          <div className="doc-side-list">
            {chatPending[0] && <div className="doc-hist active doc-hist-new">
              <button className="doc-hist-main" title="新对话（思考中）" onClick={() => {}}>
                <span className="doc-hist-date"><span className="doc-hist-todo">思考中…</span></span>
                <span className="doc-hist-title">新对话 · 正在整理回答</span>
              </button>
            </div>}
            {chatSessions.length === 0 && !chatPending[0] && <p className="muted" style={{ fontSize: 12, padding: '4px 8px' }}>还没有历史对话</p>}
            {chatSessions.map((sess) => {
              const active = (sess.session_id || 0) === chatSessionId && chatMessages.length > 0
              // v5.5：只有本地真实在跑的请求才算「思考中」；后端 running（历史遗留的单条 user 会话）显示为「待回答」提示，不冒充思考中
              const thinking = !!(sess.session_id && chatPending[sess.session_id])
              const unanswered = !!(sess.session_id && sess.running_session_id)
              return <div key={`${sess.session_id}-${sess.started_at}`} className={`doc-hist ${active ? 'active' : ''}`}>
                <button className="doc-hist-main" onClick={() => void openSession(sess)} title={sess.title}>
                  <span className="doc-hist-date">{sess.started_at.slice(0, 10)}{thinking ? <span className="doc-hist-todo"> · 思考中…</span> : null}{!thinking && unanswered ? <span className="doc-hist-todo"> · 待回答</span> : null}</span>
                  <span className="doc-hist-title">{sess.title || '新对话'}</span>
                </button>
                {sess.session_id && <button className="doc-hist-del" title="删除这段对话" onClick={(e) => {
                  e.stopPropagation()
                  const sid = sess.session_id
                  setSysModal({
                    kind: 'confirm', title: '删除对话', danger: true, confirmText: '删除',
                    message: '确定删除这段对话吗？',
                    onConfirm: () => { void (async () => {
                      try {
                        await api(`/chat/sessions/${sid}/delete`, { method: 'POST' })
                        setChatSessions((list) => list.filter((x) => x.session_id !== sid))
                        if (chatSessionId === sid) { setChatSessionId(0); setChatMessages([]) }
                      } catch (err) { setError((err as Error).message) }
                    })() },
                  })
                }}><Icon name="trash" /></button>}
              </div>
            })}
          </div>
        </aside>

        {/* 右侧：对话 */}
        <section className="doc-main">
          {chatMessages.length === 0 && <div className="doc-hero">
            <DocMascot thinking={chatBusy} />
            <div className="doc-hero-title">你好，我是你的家庭智能医生</div>
            <div className="doc-hero-sub">我了解全家每个人的健康档案——可以问我体检报告、指标变化、生活方式或复查安排</div>
            <div className="doc-quick">{quickQuestions.map((q) => <button key={q} className="doc-quick-item" onClick={() => fillQuestion(q)}>{q}</button>)}</div>
          </div>}
          {chatMessages.length > 0 && <div className="doc-messages" id="chat-body">
            {chatMessages.map((msg) => {
              if (msg.role === 'user') return <div key={msg.id} className="question">
                {msg.content}
                {msg.attachment_file && msg.attachment_url && <div className="doc-attach-view"><a className="doc-attach-thumb" href={msg.attachment_url} target="_blank" rel="noreferrer" title="查看原图 / 原文件">
                  {/\.(png|jpe?g|webp|bmp|gif)$/i.test(msg.attachment_name || '') ? <img src={msg.attachment_url} alt={msg.attachment_name || '附件'} /> : <Icon name="file" />}
                  <span>{msg.attachment_name || '附件'}</span>
                </a></div>}
                {msg.id > 0 && <div className="doc-msg-actions">
                  {msg.attachment_file && <button className="doc-msg-link" onClick={() => void importFromMessage({ ...msg, meta: {} }, msg.attachment_name || '附件', msg.attachment_file!)}>导入到档案</button>}
                </div>}
              </div>
              const meta: ChatMeta = msg.meta || {}
              const sources: ChatSource[] = meta.sources || []
              const suggestions = meta.reminders || []
              return <div key={msg.id} className="answer">
                <div className="doc-answer-text">{msg.content.replace(/\[\d+\]/g, '').replace(/[ \t]+\n/g, '\n').trim()}</div>
                {/* v5.1：来源依据 —— 回答末尾一行可点小字，不占视线；点开回看报告原件对应页 */}
                {sources.length > 0 && <div className="doc-sources">
                  <span className="doc-sources-label">依据</span>
                  {sources.slice(0, 4).map((s, i) => {
                    const text = [s.member, s.date, s.item ? `${s.item} ${s.value || ''}${s.unit || ''}` : ''].filter(Boolean).join(' · ')
                    if (!s.report_id) return <span key={i} className="doc-source">{text}</span>
                    return <a key={i} className="doc-source link-view" title="查看报告原件" onClick={() => { const r = reports.find((x) => x.id === s.report_id); if (r) openViewer(r); else void api<Report[]>('/reports').then((list) => { const f = list.find((x) => x.id === s.report_id); if (f) openViewer(f) }) }}>{text}</a>
                  })}
                </div>}
                {/* v5.1：医生给出复查建议 → 一键加入复查提醒（幂等，重复点不会重复建） */}
                {suggestions.length > 0 && <div className="doc-actions">
                  {reminderDone.includes(msg.id)
                    ? <span className="doc-action-done"><Icon name="check" />已加入复查提醒（{suggestions.length} 条）</span>
                    : <button className="btn sm accent" onClick={() => void addRemindersFromMessage(msg)}><Icon name="calendar" />一键加入复查提醒（{suggestions.length} 条）</button>}
                  {suggestions.slice(0, 4).map((r, i) => <span key={i} className="doc-chip" title={r.content}>{r.member} · {r.interval || r.due_date} · {r.content.slice(0, 16)}{r.content.length > 16 ? '…' : ''}</span>)}
                  {suggestions.length > 4 && <span className="doc-chip muted">等 {suggestions.length} 条</span>}
                </div>}
                {/* v5.1：医生识别到尚未导入的新报告 → 导入到档案 */}
                {meta.need_ingest && meta.attachment_file && <div className="doc-actions">
                  <button className="btn sm" onClick={() => void importFromMessage(msg, meta.attachment_name || '新报告', meta.attachment_file!)}><Icon name="upload" />导入这份报告到档案</button>
                  <span className="muted" style={{ fontSize: 11 }}>导入后需到「报告校对」确认入库</span>
                </div>}
                {/* v5.16：智能医生执行的动作回执（已录入/已提醒/已改成员信息…） */}
                {(meta.actions || []).length > 0 && <div className="doc-actions doc-actions-done">
                  {meta.actions!.map((a, i) => <span key={i} className={a.ok ? 'doc-action-done' : 'doc-action-fail'} title={a.message}>
                    <Icon name={a.ok ? 'check' : 'alert'} />{a.message}
                  </span>)}
                </div>}
                {/* P1：智能医生的结构化待补信息 —— 点选项/填日期直接补全，无需打字 */}
                {(meta.needed || []).length > 0 && <div className="doc-actions doc-needed">
                  {meta.needed!.map((n, i) => <span className="doc-needed-item" key={i}>
                    <span className="doc-needed-q">{n.question}</span>
                    {(n.options || []).map((opt) => <button key={opt} type="button" className="btn sm" onClick={() => void sendChat(undefined, `${n.question} ${opt}`)}>{opt}</button>)}
                    {!n.options && n.type === 'date' && <button type="button" className="btn sm" onClick={() => {
                      setSysModal({ kind: 'prompt', title: '选择日期', message: n.question || '请填写日期', placeholder: 'YYYY-MM-DD', confirmText: '发送',
                        onConfirm: (raw) => { if (raw && raw.trim()) void sendChat(undefined, `${n.question} ${raw.trim()}`) } })
                    }}>选择日期</button>}
                    {!n.options && n.type !== 'date' && <button type="button" className="btn sm" onClick={() => {
                      setSysModal({ kind: 'prompt', title: '补充信息', message: n.question || '请补充信息', confirmText: '发送',
                        onConfirm: (raw) => { if (raw && raw.trim()) void sendChat(undefined, `${n.question} ${raw.trim()}`) } })
                    }}>填写</button>}
                  </span>)}
                </div>}
                {/* v5.15：医生从口述整理出的测量数据 —— 未保存则给「一键录入」；已保存则显示已录入 */}
                {(meta.measurements || []).length > 0 && (() => {
                  const ms = meta.measurements || []
                  const pending = ms.filter((m) => !m.saved)
                  return <div className="doc-actions">
                    {pending.length > 0
                      ? <button className="btn sm accent" onClick={() => void saveMeasurementsFromMessage(msg)}><Icon name="check" />一键录入 {pending.length} 条测量数据</button>
                      : <span className="doc-action-done"><Icon name="check" />已录入 {ms.length} 条测量数据</span>}
                    {ms.slice(0, 6).map((m, i) => <span key={i} className="doc-chip" title={`${m.member} · ${m.date} · ${m.name} ${m.value} ${m.unit}`}>{m.member} · {m.date.slice(5)} · {m.name} {m.value}{m.unit}</span>)}
                    {ms.length > 6 && <span className="doc-chip muted">等 {ms.length} 条</span>}
                  </div>
                })()}
                {/* v5.1：多轮任务 —— 把这段对话整理成就诊摘要，带入就诊准备 */}
                {!meta.need_ingest && <div className="doc-actions doc-actions-quiet">
                  <span style={{ display: 'inline-flex', gap: 10, alignItems: 'center' }}>
                    <button className="doc-msg-link" onClick={() => void digestToVisit()} disabled={busy === 'digest'}><Icon name="calendar" />{busy === 'digest' ? '正在整理就诊摘要…' : '整理成就诊摘要'}</button>
                    {msg.id > 0 && <button className="doc-msg-link" onClick={() => void regenerateAnswer(msg)} disabled={busy === `regen-${msg.id}`}>{busy === `regen-${msg.id}` ? '正在重新生成…' : '重新生成'}</button>}
                  </span>
                  {meta.cost && <span className="doc-cost" title={`上下文：${meta.cost.context_mode === 'focused' ? '按问题裁剪' : '全家全量'} · 证据 ${meta.cost.observations ?? '—'} 条 · 历史 ${meta.cost.history} 条${meta.cost.prompt_tokens ? ` · prompt ${meta.cost.prompt_tokens} tokens` : ''}${meta.cost.completion_tokens ? ` · 输出 ${meta.cost.completion_tokens} tokens` : ''}${meta.cost.reasoning_tokens ? ` · 思考 ${meta.cost.reasoning_tokens} tokens` : ''}`}>{meta.cost.cache_hit ? '命中缓存 · ' : ''}{meta.cost.cache_hit ? '秒回' : meta.cost.latency_ms ? `${(meta.cost.latency_ms / 1000).toFixed(1)} 秒` : ''}</span>}
                </div>}
              </div>
            })}
            {chatBusy && <DocThinkingBubble step={thinkStep} seconds={thinkSeconds} />}
          </div>}
          <div className="doc-composer">
            {chatFile && <div className="doc-attach">
              <span className="doc-attach-name"><Icon name="file" />{chatFile.name}<span className="muted">（{Math.round(chatFile.size / 1024)} KB）</span></span>
              <button type="button" className="btn sm" title="不解读，直接存进健康档案（报告导入管线，需在报告校对确认）" onClick={async () => {
                if (!selectedMember) { setError('请先选择要归属的成员'); return }
                const fd = new FormData(); fd.append('member_id', String(selectedMember)); fd.append('file', chatFile)
                try {
                  const r = await fetch('/api/chat/ingest', { method: 'POST', body: fd })
                  if (!r.ok) throw new Error((await r.text()).slice(0, 200))
                  const data = await r.json() as { report_id: number }
                  setChatFile(null); setNotice(`已提交导入（报告 #${data.report_id}），请到「报告校对」确认`)
                } catch (e) { setError((e as Error).message) }
              }}>导入档案</button>
              <button type="button" className="doc-attach-x" onClick={() => setChatFile(null)} title="移除附件">×</button>
            </div>}
            {/* v5.1：会话里已有附件时，输入框上方提示「可继续追问这份附件」（不重新上传文件） */}
            {!chatFile && lastAttachmentMeta && <div className="doc-attach doc-follow">
              <span className="doc-attach-name"><Icon name="file" />正在追问：{lastAttachmentMeta.name}</span>
              <button type="button" className="doc-attach-x" onClick={() => { setLastAttachmentMeta(null); setChatFile(null) }} title="不再追问这份附件">×</button>
            </div>}
            {/* v5.34 输入框重设计：大圆角卡片、多行自动换行、Shift+Enter 换行、圆形发送按钮 */}
            <form id="chat-form" className="chat-box" onSubmit={(e) => void sendChat(e)}>
              <textarea className="chat-box-input" rows={1} value={chatInput}
                onChange={(e) => { setChatInput(e.target.value); const t = e.target as HTMLTextAreaElement; t.style.height = 'auto'; t.style.height = Math.min(180, Math.max(44, t.scrollHeight)) + 'px' }}
                onPaste={(e) => { const f = e.clipboardData?.files?.[0]; if (f) { e.preventDefault(); setChatFile(f) } }}
                onKeyDown={(e) => { if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); if (!chatBusy && (chatInput.trim() || chatFile)) (e.currentTarget.form as HTMLFormElement | null)?.requestSubmit() } }}
                placeholder={chatBusy ? '当前会话还在思考中…可点左侧「开启新对话」并发提问' : '给家庭智能医生发消息，例如：我的血脂正常吗？'} aria-label="提问" disabled={chatBusy} />
              <div className="chat-box-bar">
                <label className="chat-box-clip" title="上传图片 / 报告文件，让医生解读或帮你导入">
                  <input type="file" accept="image/*,.pdf,.txt,.md" style={{ display: 'none' }} onChange={(e) => { const f = e.target.files?.[0]; if (f) { setChatFile(f); setLastAttachmentMeta(null) } e.currentTarget.value = '' }} disabled={chatBusy} />
                  <Icon name="file" />
                </label>
                <span className="chat-box-hint">Enter 发送 · Shift+Enter 换行</span>
                <span className="spacer" />
                <button className="chat-box-send" type="submit" aria-label="发送" title="发送" disabled={chatBusy || (!chatInput.trim() && !chatFile)}>
                  {chatBusy ? <span className="chat-box-sending">思考中…</span> : <Icon name="send" />}
                </button>
              </div>
            </form>
            <p className="doc-disclaimer">基于你上传的报告回答；可以给生活方式、复查、挂号科室的建议，但不诊断、不开药。急症或持续不适请尽快就医。</p>
          </div>
        </section>
      </div>
    </>
  }

  // ── 8. 就诊准备（v0.3.8 就诊资料单：主体严格按原型，全局样式以系统为准）──
  function renderVisit() {
    if (!visitPack || !vpDraft) return <div className="card muted">正在按健康档案汇总就诊资料单…</div>
    const pack = visitPack, draft = vpDraft, m = pack.member
    const isOn = (k: keyof VpDraft['on'], id: number | string) => draft.on[k][String(id)] === true
    const toggleOn = (k: keyof VpDraft['on'], id: number | string) => {
      saveVpDraft({ ...draft, on: { ...draft.on, [k]: { ...draft.on[k], [String(id)]: !isOn(k, id) } } })
    }
    const patchDraft = (p: Partial<VpDraft>) => saveVpDraft({ ...draft, ...p })
    const dueSel = pack.due.filter((x) => isOn('due', x.id))
    const metSel = pack.metrics.filter((x) => isOn('metrics', x.id))
    const finSel = pack.findings.filter((x) => isOn('findings', x.id))
    const repSel = pack.reports.filter((x) => isOn('reports', x.id))
    const medSel = pack.meds.filter((x) => isOn('meds', x.id))
    const qsSel = draft.questions.filter((x) => x.on && x.text.trim())
    const cnt = (n: number, tot: number) => <span className={`cnt-badge ${n > 0 ? 'on' : ''}`}>已选 {n}/{tot}</span>
    const h = (n: string, t: string) => <h4><span className="n">{n}</span>{t}</h4>
    const viewReport = (id: number | null) => {
      const r = reports.find((x) => x.id === id)
      if (r) openViewer(r)
      else setNotice('原件未在当前档案列表中，请到报告管理查看')
    }
    /** 打开原件并定位到指定页（非数值发现的溯源入口） */
    const viewReportAt = (id: number | null, page: number | null) => {
      const r = reports.find((x) => x.id === id)
      if (r) openViewer(r, page ?? null)
      else setNotice('原件未在当前档案列表中，请到报告管理查看')
    }

    // A4 就诊资料单的区块（与隐藏测量容器共用同一份节点，保证屏幕分页与打印一致）
    const head = <>
      <div className="a4-head"><div><div className="a4-title">就诊资料单</div><div className="a4-sub">由本人健康档案生成 · 仅供就诊参考</div></div></div>
      <div className="a4-who">
        <span><b>{m.name}</b> · {m.gender}{m.age !== null ? ` · ${m.age} 岁` : ''}</span>
        <span>就诊：<b>{draft.date || '未填'}</b></span>
        <span>医院：<b>{draft.hosp || '未填'}</b></span>
        <span>科室：<b>{draft.dept || '未填'}</b></span>
        <span>过敏史：{m.allergies}</span>
        <span>慢病：{m.chronic.length ? m.chronic.join('、') : '档案中无记录'}</span>
        <span>既往手术：{m.surgery.length ? m.surgery.join('、') : '档案中无记录'}</span>
      </div>
      <div className="a4-sec">{h('01', '本次就诊目的')}<div className="a4-purpose">{draft.purpose || '（未填写）'}</div></div>
    </>
    const secs: ReactNode[] = []
    if (dueSel.length) secs.push(<div className="a4-sec" key="due">{h('02', '本次复查待办')}<ul className="a4-list">{dueSel.map((x) => <li key={x.id}>{x.text} <span className="muted">（到期 {x.due}）</span></li>)}</ul></div>)
    if (metSel.length || finSel.length) secs.push(<div className="a4-sec" key="metrics">{h('03', '需关注指标与发现')}
      {metSel.length > 0 && <table className="a4-table"><thead><tr><th>项目</th><th>最近结果</th><th>参考区间</th><th>变化</th></tr></thead><tbody>{metSel.map((x) => <tr key={x.id}><td>{x.name}</td><td className={`v ${x.flag === 'low' ? 'low' : ''}`}>{x.val} {x.unit} {x.flag === 'high' ? '↑' : '↓'}</td><td className="ref">{x.ref}</td><td className="muted">{x.shortTrend || x.date}</td></tr>)}</tbody></table>}
      {finSel.length > 0 && <div style={{ marginTop: 6 }}><b style={{ fontSize: 10.5 }}>影像 / 检查发现：</b>{finSel.map((x) => x.name).join('、')} <span className="muted">（{finSel[0].src.split(' · ')[0]} 等）</span></div>}
    </div>)
    if (repSel.length) secs.push(<div className="a4-sec" key="reports">{h('04', '随带报告原件')}<ul className="a4-list">{repSel.map((x) => <li key={x.id}>{x.name} · {x.date || '日期未知'} · {x.hospital}</li>)}</ul></div>)
    if (medSel.length) {
      const lg = medSel.filter((x) => x.kind === 'chronic'), sk = medSel.filter((x) => x.kind !== 'chronic')
      secs.push(<div className="a4-sec" key="meds">{h('05', '当前用药（请医生核对）')}<table className="a4-table"><thead><tr><th>药名</th><th>用法</th><th>起始</th><th>归属</th></tr></thead><tbody>
        {lg.map((x) => <tr key={x.id}><td>{x.name}</td><td>{x.dose} · {x.freq}</td><td className="ref">{x.start}</td><td>长期 · {x.course}</td></tr>)}
        {sk.map((x) => <tr key={x.id}><td>{x.name}</td><td>{x.dose} · {x.freq}</td><td className="ref">{x.start}</td><td>生病期间 · {x.course}</td></tr>)}
      </tbody></table></div>)
    }
    if (qsSel.length) secs.push(<div className="a4-sec" key="questions">{h('06', '想向医生提出的问题')}<ol className="a4-list">{qsSel.map((x) => <li key={x.id}>{x.text}</li>)}</ol></div>)
    const foot = <div className="a4-foot"><span>数据来源：本人健康档案（报告原件唯一事实源）</span><span>不构成诊断或治疗建议</span></div>
    const renderPiece = (idx: number) => idx === 0 ? head : idx === secs.length + 1 ? foot : secs[idx - 1]
    const pages = vpPages.length && vpPages[0].length ? vpPages : [[0, secs.length + 1]]

    const addExtraQuestions = () => {
      const picks: string[] = []
      const unFin = pack.findings.find((f) => !isOn('findings', f.id) && !/屈光不正/.test(f.name))
      if (unFin) picks.push(`${unFin.name} 是否需要本次一并检查或定期随访，间隔多久？`)
      const unDue = pack.due.find((d) => !isOn('due', d.id) && !dueIsDup(d))
      if (unDue) picks.push(`${unDue.text} 的复查项目是否需要提前或合并到本次就诊？`)
      const next = [...draft.questions]
      picks.forEach((t) => { if (!next.some((q) => q.text === t)) next.push({ id: `q-extra-${Date.now()}-${next.length}`, text: t, on: true, from: '档案补充' }) })
      patchDraft({ questions: next })
      setNotice('已按档案未覆盖项补充提问（不调用模型）')
    }

    return <>
      <div className="page-head">
        <div><h1 className="page-title">就诊准备<button className="fu-help" aria-label="就诊准备提示" title="就诊准备提示" onClick={() => setSysModal({ kind: 'alert', title: '就诊准备提示', message: '草稿仅保存在本机浏览器，不改动健康档案；就诊日期、医院、科室、目的与勾选均为就诊意图，指标/报告/用药/提醒始终实时取自档案。仅供就诊参考，不构成诊断或治疗建议。' })}><Icon name="help" /></button></h1><p className="page-sub">一次就诊的就诊资料单 · 所有内容取自本人健康档案，勾选与编辑即时反映在右侧资料单</p></div>
        <span className="spacer" />
        <button className="btn" onClick={() => {
          const fresh = buildVpDraft(pack)
          saveVpDraft(fresh)
          setVpPurposeEditing(false); setVpBasisOpen(false); setVpQEditing(null)
          setNotice('已按档案事实重新汇总并重置勾选')
        }}><svg className="icon" viewBox="0 0 24 24"><path d="M20.5 12a8.5 8.5 0 0 1-14.5 6" /><path d="M3.5 12A8.5 8.5 0 0 1 18 6" /><path d="M18 2.5V6h-3.5" /><path d="M6 21.5V18h3.5" /></svg>重新汇总</button>
      </div>

      <section className="visit-meta">
        <div className="visit-meta-grid">
          <div className="vm-field"><label>就诊日期</label><input className="field" type="date" value={draft.date} onChange={(e) => patchDraft({ date: e.target.value })} /></div>
          <div className="vm-field"><label>医院</label><input className="field" value={draft.hosp} placeholder="如：武汉市第一医院" onChange={(e) => patchDraft({ hosp: e.target.value })} /></div>
          <div className="vm-field"><label>科室</label><input className="field" value={draft.dept} placeholder="如：内科 / 内分泌科" onChange={(e) => patchDraft({ dept: e.target.value })} /></div>
          <button className="btn sm" style={{ marginBottom: 3 }} onClick={() => {
            const idx = (draft.purposeCandidateIdx + 1) % Math.max(1, pack.purpose_candidates.length)
            patchDraft({ purposeCandidateIdx: idx, purpose: pack.purpose_candidates[idx] || '', purposeEdited: false })
            setVpPurposeEditing(false)
            setNotice('已根据最近体检与复查提醒重新拟句')
          }}>重新拟句</button>
        </div>
        <div className="purpose-box">
          <div className="purpose-top">
            <span className="purpose-label">本次就诊目的</span>
            <span className="purpose-src">{draft.purposeEdited ? '已手动修改 · 可重新拟句' : '自动拟句 · 来自最近体检与复查提醒'}</span>
            <span className="spacer" />
            <button className="btn sm ghost" onClick={() => setVpBasisOpen((v) => !v)}>{vpBasisOpen ? '收起依据' : '依据'}</button>
            <button className="btn sm ghost" onClick={() => setVpPurposeEditing((v) => !v)}>{vpPurposeEditing ? '完成' : '编辑'}</button>
          </div>
          {vpPurposeEditing ? <textarea className="purpose-edit" rows={3} value={draft.purpose} onChange={(e) => patchDraft({ purpose: e.target.value, purposeEdited: true })} />
            : <div className="purpose-text">{draft.purpose}</div>}
          {vpBasisOpen && <div className="basis-box">
            <b>这句目的是怎么拟出来的（点开可核对原件）：</b>
            <ul>
              {pack.purpose_basis.abnormal.length > 0 && <li>{pack.purpose_basis.latest_report_date} 体检异常：{pack.purpose_basis.abnormal.map((a) => `${a.name} ${a.val} ${a.unit}`).join('、')}
                {pack.purpose_basis.latest_report_id && <button className="link-view" style={{ marginLeft: 6 }} onClick={() => viewReport(pack.purpose_basis.latest_report_id)}>查看原件</button>}</li>}
              {pack.purpose_basis.reminders.length > 0 && <li>复查提醒（open）：{pack.purpose_basis.reminders.map((r) => r.text).join('、')} <button className="link-view" onClick={() => setPage('followup')}>去复查管理</button></li>}
              {pack.purpose_basis.findings.length > 0 && <li>非数值发现（需关注）：{pack.purpose_basis.findings.join('、')}</li>}
            </ul>
          </div>}
        </div>
      </section>

      <div className="vp-layout">
        <div className="prep-col">
          <section className="card">
            <div className="card-head"><h2 className="card-title"><span className="idx">01</span>本次复查待办</h2><span className="card-sub">来自复查管理 open 提醒</span><span className="spacer" />{cnt(dueSel.length, pack.due.length)}</div>
            <ul className="ul-reset">{pack.due.map((x) => {
              const dup = dueIsDup(x)
              return <li className="row" key={x.id} style={dup ? { opacity: .72 } : undefined}>
                <input type="checkbox" className="cb" checked={isOn('due', x.id)} onChange={() => toggleOn('due', x.id)} />
                <span className="grow"><span className="row-title">{x.text} {dup && <span className="dup-tag">同指标重复</span>}</span>
                  <span className="row-sub">到期 {x.due} · {x.src}{x.reason && <> · <span className="reason">{x.reason}</span></>}</span></span>
                <span className={`tag ${x.due < draft.date ? 'neg' : ''}`}>{x.due < draft.date ? '已逾期' : '待复查'}</span>
              </li>
            })}</ul>
          </section>

          <section className="card">
            <div className="card-head"><h2 className="card-title"><span className="idx">02</span>需关注指标与发现</h2><span className="card-sub">异常按项目去重取最新 · 含非数值发现</span><span className="spacer" />{cnt(metSel.length + finSel.length, pack.metrics.length + pack.findings.length)}</div>
            <div className="section-sub"><i className="dot neg" />异常指标（最近一次体检）</div>
            <ul className="ul-reset">{pack.metrics.map((x) => <li className="row" key={x.id}>
              <input type="checkbox" className="cb" checked={isOn('metrics', x.id)} onChange={() => toggleOn('metrics', x.id)} />
              <span className="grow"><span className="row-title">{x.name} {x.size && <span className="reason">{x.size}</span>}</span>
                <span className="metric-line"><span className={`metric-val ${x.flag === 'low' ? 'low' : ''}`}>{x.val} {x.unit} {x.flag === 'high' ? '↑' : '↓'}</span>
                  <span className="metric-ref">参考 {x.ref}</span><span className="scale"><i style={{ left: `${x.pos}%` }} /></span>
                  {x.trend && <span className="metric-delta">{x.trend}</span>}</span></span>
              <button className="link-view" onClick={() => openTrend()}>趋势</button>
            </li>)}</ul>
            <div className="section-sub"><i className="dot warn" />非数值发现（需关注，按名称去重）</div>
            <ul className="ul-reset">{pack.findings.map((x) => <li className="row" key={x.id}>
              <input type="checkbox" className="cb" checked={isOn('findings', x.id)} onChange={() => toggleOn('findings', x.id)} />
              <span className="grow"><span className="finding-title">{x.name} {x.reason && <span className="reason">{x.reason}</span>}</span>
                <span className="finding-src">{x.organ} · {x.src}</span></span>
              {x.report_id && <button className="link-view" title={`在原件中定位到第 ${x.page_no ?? 1} 页`} onClick={() => viewReportAt(x.report_id, x.page_no)}>原件</button>}</li>)}</ul>
          </section>

          <section className="card">
            <div className="card-head"><h2 className="card-title"><span className="idx">03</span>携带报告</h2><span className="card-sub">系统内嵌查看原件</span><span className="spacer" />{cnt(repSel.length, pack.reports.length)}</div>
            <ul className="ul-reset">{pack.reports.map((x, i) => <li className="row" key={x.id}>
              <input type="checkbox" className="cb" checked={isOn('reports', x.id)} onChange={() => toggleOn('reports', x.id)} />
              <span className="grow"><span className="row-title">{x.name}</span>
                <span className="row-sub">{x.date || '日期未知'} · {x.hospital}{x.pages ? ` · ${x.pages} 页` : ''} · <span className="reason">{i === 0 ? '本次异常指标来源' : '历史对照'}</span></span></span>
              <button className="link-view" onClick={() => viewReport(x.id)}>查看原件</button>
            </li>)}</ul>
          </section>

          <section className="card">
            <div className="card-head"><h2 className="card-title"><span className="idx">04</span>当前用药（请医生核对）</h2><span className="card-sub">长期 + 生病进行中</span><span className="spacer" />{cnt(medSel.length, pack.meds.length)}</div>
            {pack.meds.length > 0 && <>
              <div className="group-label"><i className="dot accent" />长期用药（慢病，请医生核对是否继续）</div>
              <ul className="ul-reset">{pack.meds.filter((x) => x.kind === 'chronic').map((x) => <li className="row" key={x.id}>
                <input type="checkbox" className="cb" checked={isOn('meds', x.id)} onChange={() => toggleOn('meds', x.id)} />
                <span className="grow"><span className="row-title">{x.name}</span><span className="row-sub">{x.dose} · {x.freq} · 自 {x.start} · {x.course}</span></span></li>)}
                {pack.meds.filter((x) => x.kind === 'chronic').length === 0 && <li className="row muted">无</li>}</ul>
              <div className="group-label"><i className="dot warn" />进行中的生病用药</div>
              <ul className="ul-reset">{pack.meds.filter((x) => x.kind !== 'chronic').map((x) => <li className="row" key={x.id}>
                <input type="checkbox" className="cb" checked={isOn('meds', x.id)} onChange={() => toggleOn('meds', x.id)} />
                <span className="grow"><span className="row-title">{x.name}</span><span className="row-sub">{x.dose} · {x.freq} · 自 {x.start} · {x.course}</span></span></li>)}
                {pack.meds.filter((x) => x.kind !== 'chronic').length === 0 && <li className="row muted">无</li>}</ul>
            </>}
            {pack.meds.length === 0 && <ul className="ul-reset"><li className="row muted">当前无在吃用药</li></ul>}
          </section>

          <section className="card">
            <div className="card-head"><h2 className="card-title"><span className="idx">05</span>想问医生的问题</h2><span className="card-sub">默认由档案事实确定性生成</span><span className="spacer" />
              <button className="btn sm" onClick={addExtraQuestions}>AI 补充提问</button>
              <button className="btn sm" onClick={() => {
                const id = `q-user-${Date.now()}`
                patchDraft({ questions: [...draft.questions, { id, text: '', on: true, from: '手动' }] })
                setVpQEditing(id)
              }}>＋ 添加</button>
            </div>
            <ul className="ul-reset">{draft.questions.map((q, i) => <li className="row" key={q.id}>
              <input type="checkbox" className="cb" checked={q.on} onChange={() => patchDraft({ questions: draft.questions.map((x) => x.id === q.id ? { ...x, on: !x.on } : x) })} />
              <span className="num muted" style={{ fontSize: 11.5, width: 20 }}>{String(i + 1).padStart(2, '0')}</span>
              {vpQEditing === q.id ? <input className="q-input" autoFocus value={q.text} onChange={(e) => patchDraft({ questions: draft.questions.map((x) => x.id === q.id ? { ...x, text: e.target.value } : x) })}
                onBlur={() => setVpQEditing(null)} onKeyDown={(e) => { if (e.key === 'Enter') setVpQEditing(null) }} />
                : <span className="grow" style={{ fontSize: 13 }}>{q.text}</span>}
              <span className="q-ops">
                <button title="编辑" onClick={() => setVpQEditing(q.id)}><Icon name="edit" /></button>
                <button className="del" title="删除" onClick={() => patchDraft({ questions: draft.questions.filter((x) => x.id !== q.id) })}><Icon name="trash" /></button>
              </span></li>)}
              {draft.questions.length === 0 && <li className="row muted">暂无问题，可点「＋ 添加」</li>}</ul>
          </section>

        </div>

        <div className="preview-col">
          <div className="a4-wrap">
            <div className="preview-bar">
              <h2 className="card-title" id="previewTitle">就诊资料单</h2>
              <span className="spacer" />
              <button className="btn sm" title="到诊室时切换为全屏就诊资料单，直接递给医生看" onClick={() => setVpMode((v) => !v)}>
                <svg className="icon" viewBox="0 0 24 24"><path d="M8 3H5a2 2 0 0 0-2 2v3M16 3h3a2 2 0 0 1 2 2v3M8 21H5a2 2 0 0 1-2-2v-3M16 21h3a2 2 0 0 0 2-2v-3" /></svg>
                {vpMode ? '返回准备' : '只看资料单'}
              </button>
              <button className="btn accent sm" onClick={() => window.print()}><svg className="icon" viewBox="0 0 24 24"><path d="M6 9V2h12v7M6 18H4a2 2 0 0 1-2-2v-5a2 2 0 0 1 2-2h16a2 2 0 0 1 2 2v5a2 2 0 0 1-2 2h-2" /><path d="M6 14h12v8H6z" /></svg>打印 / 另存 PDF</button>
            </div>
            <div className="a4-pad"><div className="a4" id="a4">
              {pages.map((items, pi) => <Fragment key={pi}>
                <section className="a4-sheet">{items.map((idx) => <Fragment key={idx}>{renderPiece(idx)}</Fragment>)}</section>
                {pi < pages.length - 1 && <div className="a4-sep"><span>第 {pi + 1} 页结束 · 第 {pi + 2} 页开始</span></div>}
              </Fragment>)}
            </div></div>
          </div>
        </div>
      </div>

      <div className="a4-sheet" id="a4Measure" ref={vpMeasureRef} aria-hidden="true">
        <div className="m-item">{head}</div>
        {secs.map((s, i) => <div className="m-item" key={i}>{s}</div>)}
        <div className="m-item">{foot}</div>
      </div>
    </>
  }

  // ── 9. 设置（严格对齐原型 §974-1010）──────────────────────────
  // ── 参考区间管理（设置页两处「管理」弹窗）────────────────────────────
  const isChildRange = (r: ReferenceRange) => r.age_max_month <= 143
  function openRangeModal(kind: 'adult' | 'child') {
    setRangeModal(kind)
    setRangeForm({ id: 0, item_code: '', category: '生化', gender: 'any', age_min_month: kind === 'child' ? 0 : 144, age_max_month: kind === 'child' ? 143 : 1200, low: '', high: '', text: '', source: kind === 'child' ? '儿科区间' : '自定义区间' })
    setError('')
  }
  function editRangeForm(row: ReferenceRange) {
    setRangeForm({
      id: row.id,
      item_code: row.item_code,
      category: row.category || '生化',
      gender: row.gender || 'any',
      age_min_month: row.age_min_month,
      age_max_month: row.age_max_month,
      low: row.low === null || row.low === undefined ? '' : String(row.low),
      high: row.high === null || row.high === undefined ? '' : String(row.high),
      text: row.text || '',
      source: row.source || '',
    })
  }
  async function saveRange(e: FormEvent) {
    e.preventDefault()
    if (!rangeForm.item_code.trim()) { setError('请填写项目编码（如 GLU / LDL_C）'); return }
    if (rangeForm.age_min_month > rangeForm.age_max_month) { setError('起始月龄不能大于结束月龄'); return }
    const low = rangeForm.low === '' ? null : Number(rangeForm.low)
    const high = rangeForm.high === '' ? null : Number(rangeForm.high)
    if ((low !== null && Number.isNaN(low)) || (high !== null && Number.isNaN(high))) { setError('下限 / 上限必须为数字'); return }
    if (low !== null && high !== null && low > high) { setError('下限不能大于上限'); return }
    const payload = { item_code: rangeForm.item_code.trim(), category: rangeForm.category, gender: rangeForm.gender, age_min_month: rangeForm.age_min_month, age_max_month: rangeForm.age_max_month, low, high, text: rangeForm.text, source: rangeForm.source }
    try {
      if (rangeForm.id) await api(`/reference-ranges/${rangeForm.id}`, jsonInit('PATCH', payload))
      else await api('/reference-ranges', jsonInit('POST', payload))
      setNotice(rangeForm.id ? '参考区间已更新' : '参考区间已添加')
      setRangeModal(null)
      await load('settings')
    } catch (err) { setError((err as Error).message) }
  }
  async function deleteRange(row: ReferenceRange) {
    setSysModal({
      kind: 'confirm', title: '删除参考区间', danger: true, confirmText: '删除',
      message: `确认删除参考区间「${row.item_code}」？不影响已入库的指标原值。`,
      onConfirm: () => { void deleteRangeConfirmed(row) },
    })
  }

  async function deleteRangeConfirmed(row: ReferenceRange) {
    try {
      await api(`/reference-ranges/${row.id}`, { method: 'DELETE' })
      setNotice('参考区间已删除')
      await load('settings')
    } catch (err) { setError((err as Error).message) }
  }

  function renderSettings() {
    const adultCount = referenceRanges.filter((r) => !isChildRange(r)).length
    const childCount = referenceRanges.filter(isChildRange).length
    const activeModel = modelConfigs.find((c) => c.is_active) ?? modelConfigs[0]
    const modelReady = !!activeModel?.ready
    const modelReason = activeModel?.ready_reason || (activeModel ? '' : '尚未添加模型配置')
    const up = updateStatus
    const hasNew = !!up?.has_update
    const upErr = up?.error || ''
    return <>
      <div className="page-head"><div><h1 className="page-title">系统设置</h1><p className="page-sub">参考区间 · 数据备份 · 模型配置 · 检查更新</p></div></div>

      {/* v0.3.7：家庭成员已独立为「家庭成员」菜单（数据管理），设置页保留 3 张卡 + 检查更新横条 */}
      <div className="set-grid">
        {/* ① 参考区间 */}
        <div className="card">
          <div className="set-card-head">
            <span className="set-ic"><Icon name="chart" /></span>
            <h2 className="card-title">参考区间</h2>
            <span className="spacer" />
            <span className="muted" style={{ fontSize: 11.5 }}>共 {adultCount + childCount} 条</span>
          </div>
          <div className="setting-row"><span className="grow"><span className="setting-label">成人区间</span><span className="setting-desc">按检验项目设置默认参考范围 · {adultCount} 条</span></span><button className="btn sm" onClick={() => openRangeModal('adult')}>管理</button></div>
          <div className="setting-row"><span className="grow"><span className="setting-label">儿科区间</span><span className="setting-desc">按年龄与性别选择，2 岁儿童不套用成人阈值 · {childCount} 条</span></span><button className="btn sm" onClick={() => openRangeModal('child')}>管理</button></div>
          <div className="setting-row"><span className="grow"><span className="setting-label">无法判定时</span><span className="setting-desc">缺少可靠区间时标记为无法判定</span></span><span className="tag">当前策略</span></div>
        </div>

        {/* ② 数据备份 */}
        <div className="card">
          <div className="set-card-head">
            <span className="set-ic"><Icon name="download" /></span>
            <h2 className="card-title">数据备份</h2>
          </div>
          <div className="setting-row"><span className="grow"><span className="setting-label">导出备份</span><span className="setting-desc">全部健康数据与原始报告打包成 zip，用于备份 / 换电脑迁移</span></span><a className="btn sm" href="/api/data/export"><Icon name="download" />导出</a></div>
          <div className="setting-row"><span className="grow"><span className="setting-label">导入备份（恢复）</span><span className="setting-desc">上传之前导出的 zip，<b>清空当前数据并还原</b>（不可撤销）</span></span>
            <button className="btn sm" onClick={() => backupFileRef.current?.click()}><Icon name="upload" />导入</button>
            <input ref={backupFileRef} type="file" accept=".zip" style={{ display: 'none' }} onChange={(e) => { const f = e.target.files?.[0]; e.target.value = ''; if (f) void doImportBackup(f) }} />
          </div>
          {backupBusy && <p className="muted" style={{ fontSize: 12, margin: '6px 0 0' }}>正在恢复备份，请稍候…</p>}
        </div>

        {/* ③ 模型配置 */}
        <div className="card">
          <div className="set-card-head">
            <span className="set-ic"><Icon name="message" /></span>
            <h2 className="card-title">模型配置</h2>
            <span className="spacer" />
            <span className={`tag ${modelReady ? 'accent' : 'warn'}`}>{modelReady ? '已就绪' : '未就绪'}</span>
          </div>
          <div className="setting-row"><span className="grow"><span className="setting-label">DeepSeek API Key</span><span className="setting-desc">{modelReady ? '已配置并就绪：密钥存储在本机 SQLite，不显示明文' : `未就绪：${modelReason || '请检查模型地址、模型名与 API Key'}`}</span></span></div>
          <div className="setting-row"><span className="grow"><span className="setting-label">去标识化</span><span className="setting-desc">剥离姓名、证件号、住址与医院名称</span></span><span className="tag">始终开启</span></div>
          <details style={{ marginTop: 4 }}><summary className="muted" style={{ cursor: 'pointer', fontSize: 12.5 }}>展开模型连接设置</summary>
            <div style={{ paddingTop: 10 }}>
              {modelConfigs.map((c) => <div key={c.id} className="model-row"><div className="model-row-main"><span className="row-title">{c.name} {c.is_active && <span className="tag accent">默认</span>}{!c.enabled && <span className="tag">已禁用</span>} <span className={`tag ${c.ready ? '' : 'warn'}`}>{c.ready ? '就绪' : '未就绪'}</span></span><span className="row-sub">{c.model} · 推理{(c.reasoning_effort || '') === '' ? '默认' : ({ none: '关闭', low: '低', medium: '中', high: '高' } as Record<string, string>)[c.reasoning_effort || 'none'] || c.reasoning_effort} · 密钥 {c.api_key_set ? c.api_key_masked : '未设置'}{!c.ready && c.ready_reason ? ` · ${c.ready_reason}` : ''}</span></div><div className="model-row-actions"><button className="btn sm" disabled={!c.is_active} onClick={() => activateModel(c)}>设为默认</button><button className="btn sm" onClick={() => testModel(c)} disabled={busy === 'model-test'}>测试</button><button className="btn sm" onClick={() => editModel(c)}>编辑</button><button className="btn sm danger" onClick={() => deleteModel(c)}>删除</button></div></div>)}
              {modelConfigs.length === 0 && <p className="muted" style={{ fontSize: 12.5 }}>还没有模型配置；未配置时问医生会提示需要先配置模型。</p>}
              {modelTest && <div className={modelTest.ok ? 'test-ok' : 'error'} style={{ marginTop: 8 }}>{modelTest.ok ? '✓ ' : '✗ '}{modelTest.message}{modelTest.latency_ms !== null && ` · ${modelTest.latency_ms} ms`}</div>}
              <button className="btn sm" style={{ marginTop: 10 }} onClick={startNewModel}><Icon name="plus" />新增模型</button>
            </div>
          </details>
        </div>
        {/* ④ 检查更新（参考 prototype/update-notice.html：三行标签/值 + 检查按钮 + 说明） */}
        <div className="card">
          <div className="set-card-head">
            <span className="set-ic"><Icon name="download" /></span>
            <h2 className="card-title">检查更新</h2>
            <span className="spacer" />
            {hasNew ? <span className="tag neg">有新版本</span>
              : upErr ? <span className="tag warn">无法检查</span>
              : <span className="tag accent">已是最新</span>}
          </div>
          <div className="up-row"><span className="up-k">当前版本</span><span className="up-v"><span className="mono">{up?.current || 'v0.3.5'}</span><span className="muted">本地已安装</span></span></div>
          <div className="up-row"><span className="up-k">最新版本</span><span className="up-v">
            {up?.latest ? <span className="mono">{up.latest}</span> : null}
            {hasNew ? <span className="up-status new"><span className="d" />有新版本</span>
              : upErr ? <span className="up-status err"><span className="d" />无法检查</span>
              : <span className="up-status ok"><span className="d" />已是最新</span>}
          </span></div>
          <div className="up-row"><span className="up-k">上次检查</span><span className="up-v muted">{up?.checked_at ? (() => { const d = new Date(up.checked_at); if (Number.isNaN(d.getTime())) return up.checked_at.replace('T', ' ').slice(0, 16); const p2 = (n: number) => String(n).padStart(2, '0'); return `${d.getFullYear()}-${p2(d.getMonth() + 1)}-${p2(d.getDate())} ${p2(d.getHours())}:${p2(d.getMinutes())}` })() : '—'}</span></div>
          <div className="up-row"><span className="up-k"></span><span className="up-v">
            <button className="btn sm accent" onClick={() => { void refreshUpdate(true) }} disabled={updateChecking}>{updateChecking ? '正在检查…' : '检查更新'}</button>
            {hasNew && <button className="btn sm" onClick={() => setUpdateModalOpen(true)}>更新说明</button>}
          </span></div>
          {hasNew && up?.zip_url && <div className="up-dl">
            <h4>新版本 {up.latest} 已发布 <span className="tag neg">有新版本</span></h4>
            <div className="file"><span className="name">{up.zip_name || `family-doctor-${up.latest}.zip`}</span>{up.zip_size > 0 && <span className="size">{up.zip_size >= 1048576 ? (up.zip_size / 1048576).toFixed(1) + ' MB' : Math.max(1, Math.round(up.zip_size / 1024)) + ' KB'}</span>}
              <span className="spacer" /><a className="btn sm accent" href={up.zip_url} target="_blank" rel="noreferrer"><Icon name="download" />下载 zip</a><a className="btn sm" href={up.html_url} target="_blank" rel="noreferrer">查看 Release</a></div>
            <ol><li>解压到新目录，把旧的 <code>.venv</code> 和 <code>data</code> 复制过去（<b>data 是健康数据，务必保留</b>）；</li><li>在新目录双击 <code>启动桌面版.bat</code>，确认版本号变成 <b>{up.latest}</b> 即可。</li></ol>
          </div>}
          <p className="up-note">{upErr ? '网络不可用或 GitHub 超时，稍后可重试' : '版本信息来自 GitHub Release（shuyinglp/family-doctor）；离线时自动降级为「无法检查」。'}</p>
        </div>
      </div>
    </>
  }

  // ── 复查管理（v0.3.7）────────────────────────────────────────────
  function openCkModal(mode: 'checkup' | 'recheck' = 'checkup') {
    setCkModalMode(mode)
    setCkModalOpen(true)
  }

  async function reloadFollowup(opts?: { page?: number }) {
    setFuLoading(true)
    try {
      const res = await listReminderPage({
        tab: fuTab,
        member_id: fuMember || undefined,
        q: fuQuery.trim() || undefined,
        page: opts?.page ?? fuPageNo,
        page_size: fuPageSize,
      })
      setFuPage(res)
      if (res.page !== fuPageNo) setFuPageNo(res.page)
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setFuLoading(false)
    }
  }

  // 首次/参数变化时拉取复查管理列表（服务端分页，前端只渲染）
  // 注意：依赖里不能放 fuLoading，否则 loading 变化 → 重新请求 → 再 loading，死循环
  useEffect(() => {
    if (page !== 'followup') return
    void reloadFollowup({ page: fuPageNo })
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [page, fuTab, fuMember, fuPageNo, fuPageSize, fuReload])

  // ── 报告校对（v0.3.7）：服务端分页 + 搜索 + 成员筛选 ──────────────
  async function reloadReports(opts?: { page?: number }) {
    setRpLoading(true)
    try {
      const res = await listReportsPage({
        member_id: rpMember || undefined,
        q: rpQuery.trim() || undefined,
        page: opts?.page ?? rpPageNo,
        page_size: rpPageSize,
      })
      setRpPage(res)
      if (res.page !== rpPageNo) setRpPageNo(res.page)
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setRpLoading(false)
    }
  }

  // 依赖里不能放 rpLoading，否则 loading 变化 → 重新请求 → 再 loading 死循环
  useEffect(() => {
    if (page !== 'reports') return
    void reloadReports({ page: rpPageNo })
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [page, rpMember, rpPageNo, rpPageSize, rpReload])

  // 搜索输入防抖：停止输入 250ms 后回到第 1 页并重新查询（走后端 SQL，不在前端过滤）
  useEffect(() => {
    if (page !== 'reports') return
    const t = window.setTimeout(() => { setRpPageNo(1); setRpReload((n) => n + 1) }, 250)
    return () => window.clearTimeout(t)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [rpQuery])

  function fuDueClass(row: ReminderRow): string {
    if (row.due_state === 'overdue') return 'neg'
    if (row.due_state === 'soon') return 'warn'
    return ''
  }

  function fuStateCell(row: ReminderRow) {
    if (row.due_state === 'done') return <span className="fu-st done"><span className="dot pos" />已完成</span>
    if (row.due_state === 'cancelled') return <span className="fu-st cancelled"><span className="dot" />已取消</span>
    if (row.due_state === 'overdue') return <><span className="fu-st overdue"><span className="dot neg" />已逾期</span><span className="fu-st-sub" style={{ whiteSpace: 'nowrap' }}>已逾期 {row.overdue_days} 天</span></>
    if (row.due_state === 'soon') return <><span className="fu-st soon"><span className="dot warn" />即将到期</span><span className="fu-st-sub">还有 {row.days_left} 天</span></>
    return <><span className="fu-st open"><span className="dot accent" />待复查</span><span className="fu-st-sub">还有 {row.days_left} 天</span></>
  }

  function renderFollowup() {
    const res = fuPage
    const counts = res?.counts ?? {}
    return <>
      <div className="page-head">
        <div>
          <h1 className="page-title">复查管理<button className="fu-help" aria-label="复查是怎么算完成的？" title="复查是怎么算完成的？" onClick={() => setSysModal({ kind: 'alert', title: '复查是怎么算完成的？', message: '点右上角「上传复查报告」→ 生成一条 常规体检 记录（就是一次体检），标题按报告里的主要内容归类写成「血常规复查 / 肝功能复查 / 泌尿系统复查」这类，并挂上这份报告；同一次复查可继续上传多份报告。\n\n报告解析入库后，系统用其中最新的指标自动匹配待复查项：匹配上即视为这次复查动作完成（不代表指标恢复正常，仍异常会继续留在「需要关注」里）；匹配不上会保留待复查并提示。\n\n没有数值的发现（结节、脂肪肝等）按报告文字匹配；实在匹配不到，可以手动点「完成」兜底。' })}><Icon name="help" /></button></h1>
          <p className="page-sub">全家复查一览 · 每条复查都有来源依据、到期提醒和复查结果</p>
        </div>
        <span className="spacer" />
        <button className="btn sm accent" onClick={() => openCkModal('recheck')}><Icon name="upload" />上传复查报告</button>
      </div>

      <div className="fu-toolbar">
        <div className="fu-tabs" id="fu-tabs">
          {([['all', '全部'], ['overdue', '已逾期'], ['soon', '即将到期'], ['open', '待复查'], ['done', '已完成'], ['cancelled', '已取消']] as [ReminderTab, string][]).map(([k, label]) => (
            <button key={k} className={`fu-tab ${fuTab === k ? 'active' : ''}`} onClick={() => { setFuTab(k); setFuPageNo(1) }}>
              {label} <span className={`fu-cnt ${k === 'overdue' ? 'neg' : k === 'soon' ? 'warn' : ''}`}>{counts[k] ?? 0}</span>
            </button>
          ))}
        </div>
        <span className="spacer" />
        <div className="fm-search" style={{ minWidth: 200 }}>
          <span className="ic"><Icon name="search" /></span>
          <input className="field" placeholder="搜索成员、项目、来源" aria-label="搜索复查" value={fuQuery} onChange={(e) => { setFuQuery(e.target.value); setFuPageNo(1) }} onKeyDown={(e) => { if (e.key === 'Enter') { setFuPageNo(1); void reloadFollowup({ page: 1 }) } }} />
        </div>
        <select className="field" style={{ minWidth: 120 }} aria-label="成员筛选" value={fuMember} onChange={(e) => { setFuMember(Number(e.target.value)); setFuPageNo(1) }}>
          <option value={0}>全部成员</option>
          {members.map((m) => <option key={m.id} value={m.id}>{m.name}</option>)}
        </select>
      </div>

      <div className="card fu-table-card">
        <div className="table-scroll">
          <table className="fu-table" id="fu-table">
            <colgroup>
              <col style={{ width: 64 }} />
              <col style={{ width: 96 }} />
              <col style={{ width: 200 }} />
              <col style={{ width: 280 }} />
              <col style={{ width: 92 }} />
              <col style={{ width: 150 }} />
              <col style={{ width: 100 }} />
            </colgroup>
            <thead>
              <tr>
                <th>状态</th>
                <th>成员</th>
                <th>项目类型</th>
                <th>来源依据</th>
                <th>到期日</th>
                <th>复查结果</th>
                <th>操作</th>
              </tr>
            </thead>
            <tbody>
              {(res?.items ?? []).map((row) => {
                const srcVal = row.baseline_value || ''
                const itemName = (row.content || '').replace(/结果.*$/, '').trim() || row.type
                const isClosed = row.due_state === 'done' || row.due_state === 'cancelled'
                return <tr key={row.id} className={row.due_state === 'overdue' ? 'overdue' : row.due_state === 'soon' ? 'soon' : isClosed ? 'done' : ''}>
                  <td>{fuStateCell(row)}</td>
                  <td><span className="fu-who"><span className="avatar">{avatarChar(row.member_name) || '未'}</span><span>{row.member_name || '—'}</span></span></td>
                  <td><span className="fu-proj" title={itemName}>{itemName}</span></td>
                  <td>
                    {(() => {
                      // v0.3.7 按原型两行：第 1 行「来源（日期 + 类型）」，第 2 行「项目名 数值↑ 参考区间」
                      // 非数值发现：第 2 行显示发现文本；没有来源指标时显示基线值或 —
                      const sc = row.source
                      const srcTop = [sc?.report_date, sc?.report_type].filter(Boolean).join(' ')
                      const hasObs = !!sc?.item_name
                      const valTxt = sc?.value_raw ? `${sc.value_raw}${sc.flag === 'high' ? ' ↑' : sc.flag === 'low' ? ' ↓' : ''}` : ''
                      const refTxt = sc?.ref_text ? `参考 ${sc.ref_text}` : ''
                      const line2 = hasObs
                        ? <>{sc!.item_name} <span className="up">{valTxt}</span> {refTxt && <span className="ref">{refTxt}</span>}</>
                        : (srcVal ? <span style={{ color: 'var(--text-2)' }}>{srcVal}</span> : <span className="muted">—</span>)
                      return <div className="fu-src">
                        {srcTop && <span className="fu-src-name">{srcTop}</span>}
                        <span className="fu-src-line">{line2}</span>
                      </div>
                    })()}
                  </td>
                  <td><span className={`fu-due ${fuDueClass(row)}`}>{row.due_date}</span></td>
                  <td>{row.due_state === 'done' && row.recheck
                    ? <div className="fu-res"><span className="cmp"><span className="base">{row.recheck.baseline || '—'}</span><span className="arrow">→</span><span className="now good">{row.recheck.value || '—'}</span></span>{row.recheck.report_id ? <><br /><button className="link-view" style={{ border: 0, background: 'none', padding: 0 }} onClick={() => { const r = reports.find((x) => x.id === row.recheck!.report_id); if (r) openViewer(r) }}>复查记录 →</button></> : null}</div>
                    : <span className="none">—</span>}</td>
                  <td>
                    <div className="fu-ops">
                      {isClosed
                        ? (row.due_state === 'done'
                          ? <button className="btn sm" onClick={() => { const r = row.recheck_report_id ? reports.find((x) => x.id === row.recheck_report_id) : null; if (r) openViewer(r); else setNotice('这条提醒没有关联复查记录（复查日期或来源报告未记录）') }}>查看复查记录</button>
                          : <button className="btn sm" onClick={() => void updateReminder(row as unknown as Reminder, { status: 'open' })}>重新打开</button>)
                        : <button className="btn sm" onClick={() => void updateReminder(row as unknown as Reminder, { status: 'done' })}>完成</button>}
                      <div className="fu-kebab-wrap">
                        <button className="fu-kebab" aria-label="更多操作" aria-expanded={fuMenuId === row.id} onClick={(e) => { e.stopPropagation(); setFuMenuId((id) => id === row.id ? null : row.id) }}>
                          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8"><circle cx="5" cy="12" r="1.2" /><circle cx="12" cy="12" r="1.2" /><circle cx="19" cy="12" r="1.2" /></svg>
                        </button>
                        <div className={`fu-menu${fuMenuId === row.id ? ' open' : ''}`} onClick={(e) => e.stopPropagation()}>
                          {isClosed
                            ? <button onClick={() => { setFuMenuId(null); void updateReminder(row as unknown as Reminder, { status: 'open' }) }}>重新打开</button>
                            : <>
                                <button onClick={() => { setFuMenuId(null); editReminderDue(row as unknown as Reminder) }}>编辑到期日</button>
                                <button onClick={() => { setFuMenuId(null); void updateReminder(row as unknown as Reminder, { status: 'cancelled' }) }}>取消复查</button>
                                <div className="sep" />
                              </>}
                          <button className="danger" onClick={() => { setFuMenuId(null); void deleteReminder(row as unknown as Reminder) }}>删除</button>
                        </div>
                      </div>
                    </div>
                  </td>
                </tr>
              })}
              {(fuLoading || fuPage === null) && <tr><td colSpan={7}><div className="fu-empty">加载中…</div></td></tr>}
              {!fuLoading && fuPage !== null && (res?.items ?? []).length === 0 && <tr><td colSpan={7}><div className="fu-empty"><b>这个筛选下没有复查</b>换一个状态看看，或点右上角「上传复查报告」</div></td></tr>}
            </tbody>
          </table>
        </div>
        <div className="fu-pager">
          <span className="fu-total">共 <b>{res?.total ?? 0}</b> 条 · 第 {res?.page ?? 1} / {res?.pages ?? 1} 页</span>
          <span className="spacer" />
          <div className="fu-pages">
            <span className="fu-size">每页 <select onChange={(e) => { setFuPageSize(Number(e.target.value)); setFuPageNo(1) }} value={fuPageSize}>{[8, 20, 50].map((n) => <option key={n} value={n}>{n}</option>)}</select> 条</span>
            <button className="pg" onClick={() => setFuPageNo((p) => Math.max(1, p - 1))} disabled={(res?.page ?? 1) <= 1} aria-label="上一页">‹</button>
            {(() => {
              const pages = res?.pages ?? 1
              const page = res?.page ?? 1
              const nums: (number | '…')[] = []
              if (pages <= 7) { for (let i = 1; i <= pages; i++) nums.push(i) }
              else {
                nums.push(1)
                if (page > 3) nums.push('…')
                for (let i = Math.max(2, page - 1); i <= Math.min(pages - 1, page + 1); i++) nums.push(i)
                if (page < pages - 2) nums.push('…')
                nums.push(pages)
              }
              return nums.map((n, i) => n === '…'
                ? <span key={`d-${i}`} className="pg-dots">…</span>
                : <button key={n} className={`pg ${n === page ? 'on' : ''}`} onClick={() => setFuPageNo(n)}>{n}</button>)
            })()}
            <button className="pg" onClick={() => setFuPageNo((p) => Math.min(res?.pages ?? 1, p + 1))} disabled={(res?.page ?? 1) >= (res?.pages ?? 1)} aria-label="下一页">›</button>
          </div>
        </div>
      </div>

    </>
  }

  // ── 家庭成员管理（v0.3.7）──────────────────────────────────────────
  function renderMembers() {
    const fmQueryLower = fmQuery.trim().toLowerCase()
    const fmRelations = Array.from(new Set(members.map((m) => (m.relation || '').trim()).filter(Boolean)))
    const shown = members.filter((m) => {
      if (fmRelation && (m.relation || '') !== fmRelation) return false
      return !fmQueryLower || m.name.toLowerCase().includes(fmQueryLower) || (m.relation || '').toLowerCase().includes(fmQueryLower)
    })
    return <>
      <div className="page-head">
        <div>
          <h1 className="page-title">家庭成员</h1>
          <p className="page-sub">共 <b>{members.length}</b> 位成员 · 点击卡片可编辑档案，删除前会提示影响范围</p>
        </div>
        <span className="spacer" />
        <button className="btn sm accent" onClick={addMember}><Icon name="plus" />添加成员</button>
      </div>

      <div className="fm-bar">
        <div className="fm-search">
          <span className="ic"><Icon name="search" /></span>
          <input className="field" placeholder="搜索成员姓名" aria-label="搜索成员" value={fmQuery} onChange={(e) => setFmQuery(e.target.value)} />
        </div>
        <select className="field" style={{ minWidth: 120 }} aria-label="关系筛选" value={fmRelation} onChange={(e) => setFmRelation(e.target.value)}>
          <option value="">全部关系</option>
          {fmRelations.map((r) => <option key={r} value={r}>{r}</option>)}
        </select>
        <span className="muted" style={{ fontSize: 12 }}>共 {shown.length} 位成员</span>
      </div>

      <div className="fm-grid">
        {shown.map((m) => {
          const repCount = reports.filter((r) => r.member_id === m.id).length
          const obsCount = observations.filter((o) => o.member_id === m.id).length
          // 原型：成员卡三格统计 = 报告 / 指标 / 复查（该成员的复查提醒条数，服务端按成员统计）
          const remCount = remCounts[String(m.id)] ?? 0
          return <div className="fm-card" key={m.id}>
            <div className="fm-card-top">
              <span className="avatar">{avatarChar(m.name)}</span>
              <div style={{ minWidth: 0 }}>
                <div className="fm-name">{m.name} {m.relation ? <span className={`tag${m.relation === '本人' ? ' accent' : ''}`} style={{ height: 18, fontSize: 10.5, verticalAlign: 2 }}>{m.relation}</span> : null}</div>
                <div className="fm-rel">{m.gender === 'male' ? '男' : m.gender === 'female' ? '女' : '性别未填'}{m.birth_date ? ` · ${ageText(m.birth_date)}` : ''}</div>
              </div>
            </div>
            <div className="fm-info">
              <span>{m.blood_type ? `${m.blood_type} 型` : '血型未填'}</span>
              {m.birth_date && <><span>·</span><span>出生 {m.birth_date}</span></>}
            </div>
            <div className="fm-stats">
              <span className="fm-stat"><b>{repCount}</b>份报告</span>
              <span className="fm-stat"><b>{obsCount}</b>项指标</span>
              <span className="fm-stat"><b>{remCount}</b>条复查</span>
            </div>
            <div className="fm-actions">
              <button className="btn sm" onClick={() => { setSelectedMember(m.id); setPage('member') }}>查看档案</button>
              <span className="spacer" />
              <button className="btn sm" onClick={() => editMember(m)} title="编辑档案" aria-label="编辑档案"><Icon name="edit" /></button>
              <button className="btn sm danger" onClick={() => void deleteMember(m)} title="删除成员" aria-label="删除成员"><Icon name="trash" /></button>
            </div>
          </div>
        })}
        {shown.length === 0 && <div className="fm-empty">没有匹配的成员</div>}
      </div>
    </>
  }

  function renderHealthData() {
    const focus = hrEditId
    return <HealthDataManage
      members={members.map((m) => ({ id: m.id, name: m.name }))}
      focusRecordId={focus}
      onChanged={() => { void load(page) }}
      onGoReports={() => setPage('reports')}
      onGoProof={(reportId) => {
        const rep = reports.find((x) => x.id === reportId)
        if (rep) openProof(rep)
        else void api<Report[]>('/reports').then((list) => { const f = list.find((x) => x.id === reportId); if (f) openProof(f) })
      }}
      onViewReport={(reportId) => {
        const rep = reports.find((x) => x.id === reportId)
        if (rep) openViewer(rep)
        else void api<Report[]>('/reports').then((list) => { const f = list.find((x) => x.id === reportId); if (f) openViewer(f) })
      }}
    />
  }

  const RENDERERS: Record<Page, () => ReactNode> = {
    dashboard: renderDashboard,
    member: renderMember,
    timeline: renderTimeline,
    trend: renderTrend,
    report: renderReport,
    reports: renderReports,
    proof: renderReports,
    ai: renderAI,
    visit: renderVisit,
    settings: renderSettings,
    healthdata: renderHealthData,
    followup: renderFollowup,
    members: renderMembers,
  }

  return <div className={`app${TOP_MEMBER_PAGES.includes(page) ? ' has-topbar' : ''}`}>
    <aside className={`sidebar${sbCollapsed ? ' collapsed' : ''}`}>
      <div className="brand">
        <span className="brand-mark" aria-hidden="true">
          <svg viewBox="0 0 40 40" className="brand-glyph">
            <defs>
              <linearGradient id="brandGrad" x1="0" y1="0" x2="1" y2="1">
                <stop offset="0%" stopColor="#3d8c76" />
                <stop offset="100%" stopColor="#1f5344" />
              </linearGradient>
            </defs>
            <rect width="40" height="40" rx="12" fill="url(#brandGrad)" />
            <path d="M20 9.6c-4.2-3.1-9.1-.9-9.1 3.6 0 3.1 2.4 5.6 5.5 8.6L20 24.8l3.6-3c3.1-3 5.5-5.5 5.5-8.6 0-4.5-4.9-6.7-9.1-3.6Z" fill="#fdfbf7" opacity=".96" />
            <path d="M20 13.4v7.2M16.4 17h7.2" stroke="#2f6b5a" strokeWidth="1.7" strokeLinecap="round" />
            <path d="M9.5 31.2h5.1l1.8-3.4 2.6 5.6 2.1-4.4h4.9l1.6-2.8 1.9 5.2 2.4-4.2h4.6" fill="none" stroke="#fdfbf7" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" opacity=".9" />
          </svg>
        </span>
        <div className="brand-text">
          <div className="brand-name">智能家庭健康管理</div>
          <div className="brand-sub">AI 家庭医生 Agent · 全家档案</div>
        </div>
        <button className="fold-btn" onClick={toggleSidebar} title={sbCollapsed ? '展开侧栏' : '收起侧栏'} aria-label={sbCollapsed ? '展开侧栏' : '收起侧栏'}>
          <svg viewBox="0 0 24 24"><path d="m14 6-6 6 6 6" strokeLinecap="round" strokeLinejoin="round" /></svg>
        </button>
      </div>
      {NAV_GROUPS.map((group) => <div key={group.label}>
        <div className="nav-section-label">{group.label}</div>
        <nav className="nav-group">{group.items.map((n) => <button key={n.id} className={`nav-item ${activeNav === n.id ? 'active' : ''}`} title={sbCollapsed ? n.label : undefined} onClick={() => { if (n.id === 'ai') { chatViewTokenRef.current += 1; chatSessionIdRef.current = 0; setChatSessionId(0); setChatMessages([]); setPendingQuestion(''); setError('') } if (n.id === 'healthdata') { setHrEditId(null); setHrPreselect(null) } setPage(n.id); if (n.id === 'ai' && page === 'ai') void load('ai') }}><Icon name={n.icon} /><span className="lbl">{n.label}</span></button>)}</nav>
      </div>)}
    </aside>
    <div className="main">
      {/* v0.3.0：设置页不显示顶栏（无成员切换需求，顶栏留白无意义） */}
      {/* 顶栏只在需要“切换当前查看成员”的页面显示（成员主页 / 健康时间线 / 综合报告 / 指标趋势 / 就诊准备）；
          问医生、上传/常规体检、健康记录、系统设置、报告校对 不依赖当前成员（各自有筛选或全家级），不显示顶栏 */}
      {TOP_MEMBER_PAGES.includes(page) && <header className="topbar">
        <div className="member-switch" role="group" aria-label="切换当前查看的成员">
          <span className="member-switch-label">当前查看：{members.find((m) => m.id === selectedMember)?.name ?? '—'} ▾</span>
          {members.map((m) => <button key={m.id} className={`avatar ${selectedMember === m.id ? 'accent' : ''}`} title={`切换到 ${m.name}`} aria-pressed={selectedMember === m.id} onClick={() => { setSelectedMember(m.id); setMetricTab('all'); setMetricQuery(''); setMetricOpen(false); setMemberSummaryOpen(false) }}>{avatarChar(m.name)}</button>)}
        </div>
        <span className="spacer" />
      </header>}
      <main className="page active">
        {error && <div className="error">{error}</div>}
        {notice && <div className="disclaimer" style={{ marginBottom: 16 }}>{notice}</div>}
        {pageLoading && <div className="page-loading" role="status" aria-live="polite"><span className="page-loading-spinner" />正在加载…</div>}
        {RENDERERS[page]()}
      </main>
      <footer className="footer-credit">
        {/* v0.3.6：页脚版本入口（有新版本时变成红点 + 徽标；点「查看」打开更新说明弹窗） */}
        <span className={`footer-ver${updateStatus?.has_update ? ' has-new' : ''}`}>
          <span className="dot" />
          {updateStatus?.current || 'v0.3.5'}
          {updateStatus?.has_update && <>
            <span className="badge">有新版本 {updateStatus.latest}</span>
            <button type="button" onClick={() => setUpdateModalOpen(true)}>查看</button>
          </>}
          {!updateStatus?.has_update && <button type="button" onClick={() => { void refreshUpdate(true); setPage('settings') }}>检查更新</button>}
        </span>
        <span className="footer-note">数据仅保存在本机 · 仅供健康管理参考，不构成医疗诊断</span>
        <a className="footer-gh" href="https://github.com/shuyinglp" target="_blank" rel="noreferrer">
          <svg className="footer-gh-icon" viewBox="0 0 16 16" aria-hidden="true"><path d="M8 0C3.58 0 0 3.58 0 8c0 3.54 2.29 6.53 5.47 7.59.4.07.55-.17.55-.38 0-.19-.01-.82-.01-1.49-2.01.37-2.53-.49-2.69-.94-.09-.23-.48-.94-.82-1.13-.28-.15-.68-.52-.01-.53.63-.01 1.08.58 1.23.82.72 1.21 1.87.87 2.33.66.07-.52.28-.87.51-1.07-1.78-.2-3.64-.89-3.64-3.95 0-.87.31-1.59.82-2.15-.08-.2-.36-1.02.08-2.12 0 0 .67-.21 2.2.82.64-.18 1.32-.27 2-.27s1.36.09 2 .27c1.53-1.04 2.2-.82 2.2-.82.44 1.1.16 1.92.08 2.12.51.56.82 1.27.82 2.15 0 3.07-1.87 3.75-3.65 3.95.29.25.54.73.54 1.48 0 1.07-.01 1.93-.01 2.2 0 .21.15.46.55.38A7.995 7.995 0 0 0 16 8c0-4.42-3.58-8-8-8z"/></svg>
          GitHub @shuyinglp
        </a>
      </footer>
    </div>
    <ConfirmModal spec={sysModal} onClose={() => setSysModal(null)} />
    <ReportViewer
      doc={previewDoc}
      onClose={() => setPreviewDoc(null)}
      showGotoProof={!!previewDoc?.reportId}
      onGotoProof={gotoProofFromViewer}
    />
    <CheckupUploadModal
      open={ckModalOpen}
      mode={ckModalMode}
      defaultMemberId={ckModalMode === 'recheck' && fuMember ? fuMember : (selectedMember || members[0]?.id || 0)}
      members={members.map((m) => ({ id: m.id, name: m.name }))}
      onClose={() => { setCkModalOpen(false); setCkModalMode('checkup') }}
      onDone={() => {
        if (ckModalMode === 'recheck') { setFuReload((n) => n + 1); void load('followup'); return }
        void load(page === 'dashboard' ? 'dashboard' : page === 'timeline' ? 'timeline' : 'member')
      }}
    />
    <HealthRecordModal
      open={hrModalOpen}
      memberId={selectedMember}
      memberName={members.find((m) => m.id === selectedMember)?.name ?? '成员'}
      preselectRecordId={hrPreselect}
      onClose={() => { setHrModalOpen(false); setHrPreselect(null); setHrEditId(null) }}
      onDone={() => { void load(page === 'member' ? 'member' : 'timeline') }}
    />
    {confirmExit.mounted && confirmShow && <div className={`drawer-backdrop${confirmExit.closing ? ' closing' : ''}`}>
      <div className="drawer member-drawer" style={{ maxWidth: 460 }} onClick={(e) => e.stopPropagation()}>
        <div className="drawer-head">
          <div>
            <strong>{confirmShow.kind === 'report' ? '删除报告' : '删除家庭成员'}</strong>
            <div className="muted" style={{ fontSize: 12 }}>此操作不可恢复，请确认影响范围</div>
          </div>
          <button className="drawer-x" onClick={() => setConfirmDelete(null)} aria-label="关闭">×</button>
        </div>
        <div className="member-form">
          <p style={{ margin: '0 0 8px' }}>将删除{confirmShow.title}及其关联数据：</p>
          <ul className="ul-reset" style={{ margin: '0 0 12px', padding: 0 }}>
            {confirmShow.items.map((it, i) => <li key={i} className="list-row" style={{ minHeight: 34, padding: '6px 0' }}><span className="grow">{it.label}</span><span className="num tag neg">{it.count}</span></li>)}
          </ul>
          <div className="disclaimer" style={{ marginBottom: 12 }}>删除后健康记录、综合报告、趋势与提醒中的相关记录会同步移除；参考区间与模型配置不受影响。</div>
          <div className="member-form-actions">
            <button className="btn sm danger" autoFocus onClick={() => confirmShow.onConfirm()}><Icon name="trash" />确认删除</button>
            <button className="btn sm" type="button" onClick={() => setConfirmDelete(null)}>取消</button>
          </div>
        </div>
      </div>
    </div>}
    {memberExit.mounted && <div className={`drawer-backdrop${memberExit.closing ? ' closing' : ''}`}>
      <div className="drawer member-drawer" onClick={(e) => e.stopPropagation()}>
        <div className="drawer-head">
          <div>
            <strong>{memberEditId ? '编辑档案' : '添加成员'}</strong>
            <div className="muted" style={{ fontSize: 12 }}>{memberEditId ? '修改成员基本资料，保存后所有页面同步' : '新增家庭成员档案'}</div>
          </div>
          <button className="drawer-x" onClick={closeMemberModal} aria-label="关闭">×</button>
        </div>
        <form className="member-form" onSubmit={saveMember}>
          <div className="member-form-grid">
            <label>姓名<input value={memberForm.name} onChange={(e) => setMemberForm({ ...memberForm, name: e.target.value })} required autoFocus /></label>
            <label>关系<input value={memberForm.relation} onChange={(e) => setMemberForm({ ...memberForm, relation: e.target.value })} placeholder="本人 / 父亲 / 子女" /></label>
            <label>性别<select value={memberForm.gender} onChange={(e) => setMemberForm({ ...memberForm, gender: e.target.value })}><option value="">未填写</option><option value="male">男</option><option value="female">女</option></select></label>
            <label>出生日期<input type="date" value={memberForm.birth_date} onChange={(e) => setMemberForm({ ...memberForm, birth_date: e.target.value })} /></label>
            <label>血型<input value={memberForm.blood_type} onChange={(e) => setMemberForm({ ...memberForm, blood_type: e.target.value })} placeholder="A / B / AB / O" /></label>
            <label>过敏史<input value={memberForm.allergies} onChange={(e) => setMemberForm({ ...memberForm, allergies: e.target.value })} placeholder="如 青霉素" /></label>
            <label style={{ gridColumn: '1 / -1' }}>备注<input value={memberForm.note} onChange={(e) => setMemberForm({ ...memberForm, note: e.target.value })} /></label>
          </div>
          <div className="member-form-actions">
            <button className="btn sm accent" type="submit"><Icon name="check" />保存成员</button>
            <button className="btn sm" type="button" onClick={closeMemberModal}>取消</button>
          </div>
        </form>
      </div>
    </div>}
    {modelExit.mounted && <div className={`drawer-backdrop${modelExit.closing ? ' closing' : ''}`}>
      <div className="drawer member-drawer" onClick={(e) => e.stopPropagation()}>
        <div className="drawer-head">
          <div>
            <strong>{modelForm.id ? '编辑模型' : '新增模型'}</strong>
            <div className="muted" style={{ fontSize: 12 }}>{modelForm.id ? '修改模型连接配置，保存后立即生效' : '添加一个大模型连接配置（OpenAI 兼容接口）'}</div>
          </div>
          <button className="drawer-x" onClick={() => setModelModalOpen(false)} aria-label="关闭">×</button>
        </div>
        <form className="member-form" onSubmit={saveModel}>
          <div className="member-form-grid">
            <label>预设<select value={modelForm.provider} onChange={(e) => { setModelForm({ ...modelForm, provider: e.target.value }); applyPreset(e.target.value) }}>{modelPresets.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}</select></label>
            <label>名称<input value={modelForm.name} onChange={(e) => setModelForm({ ...modelForm, name: e.target.value })} required autoFocus /></label>
            <label style={{ gridColumn: '1 / -1' }}>服务地址<input value={modelForm.base_url} onChange={(e) => setModelForm({ ...modelForm, base_url: e.target.value })} required placeholder="如 https://api.deepseek.com 或 https://api.openai.com/v1" /></label>
            <label style={{ gridColumn: '1 / -1' }}>模型名称
              <span style={{ display: 'flex', gap: 6, alignItems: 'center' }}>
                <input value={modelForm.model} onChange={(e) => setModelForm({ ...modelForm, model: e.target.value })} required placeholder="可从下方列表选择" style={{ flex: 1, minWidth: 0 }} />
                <button type="button" className="btn sm" onClick={() => void fetchModelList()} disabled={busy === 'model-list'} title="根据服务地址与 API Key 自动查询可用模型">{busy === 'model-list' ? '获取中…' : '获取模型'}</button>
              </span>
              {modelFetchMsg && <span className="muted" style={{ display: 'block', fontSize: 11, marginTop: 4 }}>{modelFetchMsg}</span>}
              {modelOptions.length > 0 && <select value={modelOptions.includes(modelForm.model) ? modelForm.model : ''} onChange={(e) => { if (e.target.value) setModelForm((f) => ({ ...f, model: e.target.value })) }} style={{ marginTop: 6, width: '100%' }} aria-label="可用模型列表">
                <option value="">— 选择可用模型（{modelOptions.length}）—</option>
                {modelOptions.map((m) => <option key={m} value={m}>{m}</option>)}
              </select>}
            </label>
            <label title="推理型模型（如 deepseek-v4-pro）默认会先「思考」很久再回答；关闭思考可提速数倍">推理强度<select value={modelForm.reasoning_effort} onChange={(e) => setModelForm({ ...modelForm, reasoning_effort: e.target.value })}>
              <option value="none">关闭（最快，推荐）</option>
              <option value="">默认（不传，由服务商决定）</option>
              <option value="low">低</option>
              <option value="medium">中</option>
              <option value="high">高（慢）</option>
            </select></label>
            <label>API Key<input type="password" value={modelForm.api_key} onChange={(e) => setModelForm({ ...modelForm, api_key: e.target.value })} placeholder={modelForm.id ? '留空表示不修改' : '仅保存在本机'} autoComplete="off" /></label>
            <label className="check-line" style={{ gridColumn: '1 / -1', flexDirection: 'row', alignItems: 'center', gap: 8 }}><input type="checkbox" checked={modelForm.enabled} onChange={(e) => setModelForm({ ...modelForm, enabled: e.target.checked })} style={{ width: 'auto', height: 'auto' }} /> 启用该模型配置</label>
          </div>
          {modelTest && <div className={modelTest.ok ? 'test-ok' : 'error'}>{modelTest.ok ? '✓ ' : '✗ '}{modelTest.message}{modelTest.latency_ms !== null && ` · ${modelTest.latency_ms} ms`}</div>}
          <div className="member-form-actions">
            <button type="button" className="btn sm" onClick={() => testModel()} disabled={busy === 'model-test'}>测试连接</button>
            <button type="submit" className="btn sm accent" disabled={busy === 'model-save'}><Icon name="check" />{modelForm.id ? '保存修改' : '保存模型'}</button>
            <button type="button" className="btn sm" onClick={() => setModelModalOpen(false)}>取消</button>
          </div>
        </form>
      </div>
    </div>}
    {rangeExit.mounted && <div className={`drawer-backdrop${rangeExit.closing ? ' closing' : ''}`}>
      <div className="drawer member-drawer" onClick={(e) => e.stopPropagation()}>
        <div className="drawer-head">
          <div>
            <strong>{rangeModal === 'child' ? '儿科参考区间' : '成人参考区间'}</strong>
            <div className="muted" style={{ fontSize: 12 }}>{rangeModal === 'child' ? '适用于儿童（年龄上限 ≤ 143 月龄）' : '适用于成人（144 月龄以上）'} · 修改只影响后续判定，不改已入库指标原值</div>
          </div>
          <button className="drawer-x" onClick={() => setRangeModal(null)} aria-label="关闭">×</button>
        </div>
        <div className="member-form">
          <div>
            {referenceRanges.filter((r) => (rangeModal === 'child' ? isChildRange(r) : !isChildRange(r))).map((r) => <div className="list-row" key={r.id}>
              <span className="grow"><span className="row-title">{r.item_code} <span className="muted" style={{ fontSize: 12 }}>{r.category} · {r.gender} · {r.age_min_month}–{r.age_max_month} 月</span></span><span className="row-sub">{r.text || (r.low !== null || r.high !== null ? `${r.low ?? '—'} – ${r.high ?? '—'}` : '—')}{r.source ? ` · ${r.source}` : ''}</span></span>
              <button className="btn sm" type="button" onClick={() => editRangeForm(r)}>编辑</button>
              <button className="btn sm danger" type="button" onClick={() => void deleteRange(r)}>删除</button>
            </div>)}
            {referenceRanges.filter((r) => (rangeModal === 'child' ? isChildRange(r) : !isChildRange(r))).length === 0 && <p className="muted">暂无该分组区间</p>}
          </div>
          <form className="member-form-grid" onSubmit={saveRange}>
            <label>项目编码<input value={rangeForm.item_code} onChange={(e) => setRangeForm({ ...rangeForm, item_code: e.target.value })} placeholder="如 GLU / LDL_C / HGB" required /></label>
            <label>类别<input value={rangeForm.category} onChange={(e) => setRangeForm({ ...rangeForm, category: e.target.value })} placeholder="生化 / 血常规" /></label>
            <label>性别<select value={rangeForm.gender} onChange={(e) => setRangeForm({ ...rangeForm, gender: e.target.value })}><option value="any">不分性别</option><option value="male">男</option><option value="female">女</option></select></label>
            <label>月龄下限<input type="number" value={rangeForm.age_min_month} onChange={(e) => setRangeForm({ ...rangeForm, age_min_month: Number(e.target.value) || 0 })} /></label>
            <label>月龄上限<input type="number" value={rangeForm.age_max_month} onChange={(e) => setRangeForm({ ...rangeForm, age_max_month: Number(e.target.value) || 0 })} /></label>
            <label>下限<input value={rangeForm.low} onChange={(e) => setRangeForm({ ...rangeForm, low: e.target.value })} placeholder="可空，如 3.9" /></label>
            <label>上限<input value={rangeForm.high} onChange={(e) => setRangeForm({ ...rangeForm, high: e.target.value })} placeholder="可空，如 6.1" /></label>
            <label>区间文本<input value={rangeForm.text} onChange={(e) => setRangeForm({ ...rangeForm, text: e.target.value })} placeholder="如 3.9–6.1" /></label>
            <label style={{ gridColumn: '1 / -1' }}>来源说明<input value={rangeForm.source} onChange={(e) => setRangeForm({ ...rangeForm, source: e.target.value })} /></label>
            <div className="member-form-actions" style={{ gridColumn: '1 / -1' }}>
              <button className="btn sm accent" type="submit"><Icon name="check" />{rangeForm.id ? '保存修改' : '添加区间'}</button>
              <button className="btn sm" type="button" onClick={() => setRangeForm({ ...rangeForm, id: 0, item_code: '', low: '', high: '', text: '', age_min_month: rangeModal === 'child' ? 0 : 144, age_max_month: rangeModal === 'child' ? 143 : 1200 })}>清空</button>
            </div>
          </form>
        </div>
      </div>
    </div>}
    {/* v0.3.6：新版本说明弹窗（页脚「查看」或设置页「查看更新说明」打开） */}
    {updateExit.mounted && updateStatus && <div className={`up-mask${updateExit.closing ? ' closing' : ''}`} role="dialog" aria-modal="true" aria-label="新版本说明">
      <div className="up-modal">
        <div className="up-modal-head">
          <h3>发现新版本 {updateStatus.latest}</h3>
          <button className="up-modal-x" onClick={() => setUpdateModalOpen(false)} aria-label="关闭">×</button>
        </div>
        <p className="up-modal-ver">当前 <span className="mono">{updateStatus.current}</span> → 最新 <span className="mono">{updateStatus.latest}</span>{updateStatus.published_at ? ` · 发布日期 ${updateStatus.published_at}` : ''}</p>
        {updateStatus.notes.length > 0 && <ul className="up-modal-notes">{updateStatus.notes.map((n, i) => <li key={i}>{n}</li>)}</ul>}
        <div className="up-modal-foot">
          {updateStatus.zip_url && <a className="btn sm accent" href={updateStatus.zip_url} target="_blank" rel="noreferrer"><Icon name="download" />下载 zip</a>}
          <a className="btn sm" href={updateStatus.html_url} target="_blank" rel="noreferrer">查看 Release</a>
          <span className="spacer" />
          <span className="up-modal-src">下载后手动解压，保留 data/ 与 .venv/</span>
          <button className="btn sm" onClick={() => setUpdateModalOpen(false)}>稍后再说</button>
        </div>
      </div>
    </div>}
  </div>
}
