from datetime import date, datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class MemberCreate(BaseModel):
    name: str = Field(min_length=1, max_length=64)
    relation: str = ""
    gender: str = ""
    birth_date: date | None = None
    blood_type: str | None = None
    allergies: str | None = None
    note: str | None = None


class MemberUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=64)
    relation: str | None = None
    gender: str | None = None
    birth_date: date | None = None
    blood_type: str | None = None
    allergies: str | None = None
    note: str | None = None
    archived: bool | None = None


class MemberOut(ORMModel):
    id: int
    name: str
    relation: str
    gender: str
    birth_date: date | None
    blood_type: str | None
    allergies: str | None
    note: str | None
    archived: bool
    created_at: datetime
    updated_at: datetime


class ReportOut(ORMModel):
    id: int
    member_id: int
    report_type: str
    # FR-13：类型识别来源与置信度（default 表示未识别 / 人工）
    report_type_source: str = "default"
    report_type_confidence: float | None = None
    hospital: str
    report_date: date | None
    original_name: str
    source_file: str
    file_hash: str
    page_count: int
    parse_status: str
    parse_error: str | None
    # v0.3.0：所属健康记录（每日体检/生病记录），为空=未归类
    record_id: int | None = None
    created_at: datetime
    # 待处理字段数：分组为 needs_confirm 且尚未确认（入库）的字段数；0=无待确认
    pending_confirm: int = 0


class ReportListOut(ReportOut):
    """报告表格行：在 ReportOut 上补充列表展示字段（全部由后端 SQL 聚合，前端不计数）。"""

    member_name: str = ""
    # 指标数：该报告下未被修订作废（superseded_by_id IS NULL）的 observation 条数
    metrics_count: int = 0


class ReportPageOut(BaseModel):
    """报告校对列表（服务端筛选 + 排序 + 分页；排序 created_at DESC, id DESC）。"""

    items: list[ReportListOut] = Field(default_factory=list)
    total: int = 0
    page: int = 1
    page_size: int = 8
    pages: int = 1


class ReportPatch(BaseModel):
    member_id: int
    report_type: str | None = None
    # v5.19：体检机构/地点（时间线「体检报告记录 · 机构」红框位置）
    hospital: str | None = None


class ObservationCreate(BaseModel):
    member_id: int
    report_id: int | None = None
    # v0.3.7：归属健康记录（手动测量填 record_id；报告解析填 report_id）
    record_id: int | None = None
    item_code: str = Field(min_length=1, max_length=64)
    item_name: str = Field(min_length=1, max_length=128)
    category: str = ""
    value_raw: str = Field(min_length=1, max_length=128)
    value_num: float | None = None
    unit: str = ""
    ref_low: float | None = None
    ref_high: float | None = None
    ref_text: str = ""
    ref_source: str = "report"
    flag: str = "unknown"
    confidence: float = 1.0
    page_no: int | None = None
    measured_at: date


class ObservationUpdate(BaseModel):
    value_raw: str | None = None
    value_num: float | None = None
    unit: str | None = None
    ref_text: str | None = None
    flag: str | None = None
    reason: str = ""


class ObservationOut(ORMModel):
    id: int
    member_id: int
    report_id: int | None
    # v0.3.7：归属健康记录 id（手动测量有值）
    record_id: int | None = None
    item_code: str
    item_name: str
    category: str
    value_raw: str
    value_num: float | None
    unit: str
    ref_low: float | None
    ref_high: float | None
    ref_text: str
    ref_source: str
    flag: str
    confidence: float
    page_no: int | None
    measured_at: date
    # FR-14：单位归一化结果（原文 value_num/unit 不变）
    analysis_value: float | None = None
    analysis_unit: str | None = None
    unit_convert_note: str = ""
    unit_source: str = "none"
    superseded_by_id: int | None


# ---------------------------------------------------------------------------
# 健康时间线 v2 DTO（字段与 design-v2.md §5 一一对应）
# 枚举与形态交叉校验在 model_validator 中完成，违规由 FastAPI 返回 422。
# ---------------------------------------------------------------------------

class ReportSummaryOut(ORMModel):
    """报告总结：AI 辅助提取，自动入档，可编辑，保留页码与原文片段。"""

    id: int
    report_id: int
    summary_type: str
    text: str
    source_page: int | None = None
    source_quote: str
    model: str
    source: str
    confidence: float
    edited: bool
    created_at: datetime
    updated_at: datetime


class ReportSummaryPatch(BaseModel):
    text: str = Field(min_length=1, max_length=4000)


class AbnormalItemOut(BaseModel):
    """报告里的单条异常指标（时间线异常胶囊用，最多 6 条）。"""

    name: str
    value: str
    unit: str = ""
    flag: str = "high"


class ReportBriefOut(ORMModel):
    """报告摘要：节点内联返回，避免前端为拿报告元信息二次请求。"""

    id: int
    report_type: str
    original_name: str
    report_date: date | None
    hospital: str
    page_count: int
    node_id: int
    abnormal_count: int
    file_url: str
    summaries: list[ReportSummaryOut] = Field(default_factory=list)
    # 用户体验5：时间线关键字搜索用——该报告的指标名清单
    item_names: list[str] = Field(default_factory=list)
    # v0.3.3 时间线异常胶囊：高/低异常指标清单（最多 6 条）
    abnormal_items: list[AbnormalItemOut] = Field(default_factory=list)
    # 段内报告清单专用：报告节点自身的日期与精度（供段时间轴渲染）
    node_event_date: date | None = None
    node_date_precision: str | None = None


class TimelineNodeOut(ORMModel):
    """统一节点输出：point 专有字段与 episode 专有字段按 node_kind 二选一有值。"""

    # 通用字段
    id: int
    node_kind: str
    member_id: int
    title: str
    summary: str
    location: str = ""
    source: str
    created_at: datetime
    # point 专有（episode 为 None）
    event_date: date | None = None
    date_precision: str | None = None
    event_type: str | None = None
    report_id: int | None = None
    parent_episode_id: int | None = None
    # point 报告节点：报告摘要与指标数（去重）
    report: ReportBriefOut | None = None
    observation_count: int = 0
    abnormal_count: int = 0
    # episode 专有（point 为 None）
    start_date: date | None = None
    end_date: date | None = None
    start_precision: str | None = None
    end_precision: str | None = None
    end_status: str | None = None
    episode_type: str | None = None
    # episode 派生：跨度与段内报告清单（去重、按 event_date 倒序）
    span_days: int | None = None
    report_count: int = 0
    reports: list[ReportBriefOut] = Field(default_factory=list)
    # U3：报告缺 report_date、节点日期取 created_at 时为真，前端据此标注"日期待确认"
    date_uncertain: bool = False
    # v0.3.0：用药节点明细（report_id 型用药 / 长期用药点）；时间线搜索用
    medications: list[dict] = Field(default_factory=list)
    med_names: list[str] = Field(default_factory=list)
    # v0.3.0：健康记录（一次生病/一次体检）相关
    record_id: int | None = None
    # 统一记录类型：sick（日常生病）/ checkup（常规体检）
    record_kind: str | None = None
    # 子类标签：hospitalized / medication / procedure / report
    tags: list[str] = Field(default_factory=list)
    is_hospitalized: bool = False
    # v0.3.1：住院起止日期（住院名称=生病标题，医院=location/hospital_field；空=未住院）
    hospital_start_date: date | None = None
    hospital_end_date: date | None = None
    hospital: str = ""
    procedures: list[dict] = Field(default_factory=list)
    # DB-06/07：体检测量（手动测量：checkup=同日期，sick=start_date~end_date 区间），与健康记录管理口径一致
    measurements: list[dict] = Field(default_factory=list)


class TimelineListOut(BaseModel):
    """GET /api/timeline 响应：扁平数组，已按 sort_key 倒序。"""

    total: int
    nodes: list[TimelineNodeOut]


class TrendPoint(BaseModel):
    date: date
    value: float
    flag: str
    observation_id: int
    report_id: int | None
    # FR-14：趋势统一用归一值；不可比记录不进趋势（unit_source='unknown'）
    analysis_value: float | None = None
    analysis_unit: str | None = None
    unit_source: str = "none"


class HealthStats(BaseModel):
    members: int
    reports: int
    observations: int
    attention: int


class ExtractedFieldOut(ORMModel):
    id: int
    job_id: int
    item_name: str
    value_raw: str
    unit: str
    ref_text: str
    flag: str
    confidence: float
    page_no: int | None
    confirmed: bool
    # FR-03-2 校对分组：needs_confirm / descriptive / confidence_label，前端据此分三组展示
    needs_confirm: bool = False
    descriptive: bool = False
    confidence_label: str = "高"
    group: str = "recognized"  # needs_confirm | recognized | descriptive | confirmed（已确认/已入库）
    # FR-14：换算提示（校对页展示"原文 mg/dL，已换算为 mmol/L"）
    analysis_unit: str | None = None
    unit_convert_note: str = ""
    unit_source: str = "none"


class ConfirmField(BaseModel):
    id: int
    item_name: str | None = None
    value_raw: str | None = None
    unit: str | None = None
    ref_text: str | None = None
    flag: str | None = None


class ConfirmPayload(BaseModel):
    fields: list[ConfirmField]
    # FR-03-1：校对页可修改检查日期，确认入库以该日期为 measured_at
    report_date: str | None = None


class ConfirmResult(BaseModel):
    """FR-03-4 入库即时反馈：入库条数 / 异常数 / 检查日期。"""
    report_id: int
    inserted: int
    abnormal: int
    measured_at: date | None



class ParseJobOut(ORMModel):
    id: int
    report_id: int
    stage: str
    status: str
    source: str
    error: str | None
    retry_count: int


class InsightOut(ORMModel):
    id: int
    member_id: int
    scope_start: date | None
    scope_end: date | None
    content: str
    evidence_json: str
    model: str
    created_at: datetime
    invalidated_at: datetime | None


class InsightRequest(BaseModel):
    member_ids: list[int] = Field(min_length=1)
    start: date | None = None
    end: date | None = None


class ChatRequest(BaseModel):
    question: str = Field(min_length=1)
    member_ids: list[int] = Field(min_length=1)
    # v4.7：AI 医生默认掌握全家所有成员信息；这里只用于「用户明确点名某人/多选」,
    # 不再作为上下文过滤条件（留空 = 全家）。
    explicit: bool = False
    # v4.8：所属会话；不传 = 新建一个会话
    session_id: int | None = None


class ChatMessageOut(ORMModel):
    id: int
    role: str
    content: str
    evidence_json: str
    session_id: int | None = None
    # v5.1：附件的原文件名/文件哈希（可在会话里回看、再导入）；内部存储路径不对外
    attachment_name: str | None = None
    attachment_file: str | None = None
    # 附件回看地址（/api/chat/attachments/{id}/file）与结构化 meta（复查建议/新报告/来源）
    attachment_url: str | None = None
    meta: dict[str, Any] = Field(default_factory=dict)
    # v5.9：POST /chat 立刻返回用户消息时，附带后台生成任务的标识（随后轮询该会话消息）
    job_id: str | None = None
    pending: bool = False
    created_at: datetime


class ChatSessionOut(BaseModel):
    """历史会话。"""
    id: int
    session_id: int | None = None
    title: str
    started_at: datetime
    updated_at: datetime
    count: int
    messages: list[dict]
    # v5.1：还没生成医生回答的会话（最后一条是用户消息，前端可接续/提醒）
    running_session_id: int | None = None


class VisitRequest(BaseModel):
    member_id: int
    visit_date: date | None = None
    department: str = ""
    # v5.1：从对话「整理成就诊摘要」时带来的补充问题清单（与档案生成的合并）
    extra_questions: list[str] = Field(default_factory=list)
    # v5.1：只要「重新生成档案问题清单」，不叠加对话带来的问题（用于成员切换后刷新）
    ignore_extra: bool = False


class VoiceChatRequest(BaseModel):
    """会话语音提问：把用户已经听写的文字记成一条 user 消息，不调用模型、不扣 token。"""

    session_id: int | None = None
    content: str = Field(min_length=1, max_length=8000)
    # v5.1：与 user 消息配对的附件（file 为上传后的 sha256 文件哈希）
    attachment: dict[str, Any] | None = None


class ReminderCreate(BaseModel):
    member_id: int
    type: str
    due_date: date
    content: str = ""
    status: str = "open"
    # v5.1：由医生建议转成的提醒记录来源消息（幂等去重用）
    source_message_id: int | None = None


class ReminderBatchItem(BaseModel):
    # 成员：传 member_name（医生建议里的成员姓名）或 member_id；都不传落第一个成员
    member_name: str = ""
    member_id: int | None = None
    type: str = "复查"
    due_date: date
    content: str = ""


class ReminderBatchCreate(BaseModel):
    """医生回答下的「一键加入复查提醒」：按消息里提取的建议批量创建（幂等去重）。"""

    message_id: int
    items: list[ReminderBatchItem] = Field(min_length=1)


class ReminderUpdate(BaseModel):
    type: str | None = None
    due_date: date | None = None
    content: str | None = None
    status: str | None = None


class ReminderOut(ORMModel):
    id: int
    member_id: int
    type: str
    due_date: date
    content: str
    status: str
    source_message_id: int | None = None
    source_kind: str = "manual"
    source_observation_id: int | None = None
    source_report_id: int | None = None
    baseline_value: str = ""
    recheck_observation_id: int | None = None
    recheck_report_id: int | None = None
    recheck_value: str = ""
    closed_at: datetime | None = None


class ReminderSourceOut(BaseModel):
    kind: str = "manual"
    report_id: int | None = None
    observation_id: int | None = None
    message_id: int | None = None
    item_code: str = ""
    baseline_value: str = ""
    # v0.3.7 来源依据展示：来源报告日期/类型 + 来源指标（项目名/数值/单位/参考区间/异常箭头）
    report_date: str = ""
    report_type: str = ""
    item_name: str = ""
    value_raw: str = ""
    unit: str = ""
    ref_text: str = ""
    flag: str = ""


class ReminderRecheckOut(BaseModel):
    report_id: int | None = None
    observation_id: int | None = None
    value: str = ""
    baseline: str = ""


class ReminderRowOut(ReminderOut):
    """复查管理表格行：在提醒字段上补充展示用的派生字段（全部由后端算好）。"""

    member_name: str = ""
    due_state: str = "normal"   # overdue / soon / normal / done / cancelled
    days_left: int | None = None
    overdue_days: int = 0
    # 到期展示（后端按同一个「今天」算好，前端直接显示，不再用 new Date() 重算）：
    due_class: str = "accent"        # 圆点颜色类：neg / warn / accent / done / muted
    due_text: str = ""               # 文案：已逾期 N 天 / 今天到期 / 还有 N 天
    due_class_text: str = "due-normal"   # 文字颜色类：due-neg / due-warn / due-normal / due-done / due-muted
    source: ReminderSourceOut | None = None
    recheck: ReminderRecheckOut | None = None


class ReminderSummaryOut(BaseModel):
    """复查提醒摘要（家庭总览 / 成员主页卡片用）：后端 SQL 统计 + 排序取前 N 条。"""

    total: int = 0
    overdue: int = 0
    soon: int = 0
    items: list[ReminderRowOut] = Field(default_factory=list)


class ReminderPageOut(BaseModel):
    items: list[ReminderRowOut] = Field(default_factory=list)
    total: int = 0
    page: int = 1
    page_size: int = 8
    pages: int = 1
    counts: dict[str, int] = Field(default_factory=dict)


class ReminderAutoSkipped(BaseModel):
    item_name: str = ""
    reason: str = ""


class ReminderAutoOut(BaseModel):
    created: list[ReminderOut] = Field(default_factory=list)
    skipped: list[ReminderAutoSkipped] = Field(default_factory=list)


class ReminderRecheckMatchOut(BaseModel):
    matched: list[dict[str, Any]] = Field(default_factory=list)
    unmatched: list[dict[str, Any]] = Field(default_factory=list)


class AttentionItemOut(BaseModel):
    """「需要关注」条目（家庭总览 / 成员主页卡片用，由后端 SQL 汇总）。"""

    member_id: int
    member_name: str = ""
    item_code: str = ""
    item_name: str = ""
    value_raw: str = ""
    unit: str = ""
    flag: str = ""              # high / low
    flag_text: str = ""         # 偏高 / 偏低
    arrow: str = ""             # ↑ / ↓
    ref_text: str = ""
    measured_at: str = ""
    severity: str = "mild"      # high（明显异常）/ mild（轻微偏离）
    severity_text: str = ""     # 明显异常 / 轻微偏离


class AttentionSummaryOut(BaseModel):
    """需要关注摘要：total = 全部需关注项数（不受 limit 影响）；items 为按严重度排序的前 limit 条。"""

    total: int = 0
    items: list[AttentionItemOut] = Field(default_factory=list)


class AttentionMemberCountOut(BaseModel):
    """成员卡用：某成员需关注项数 + 最严重的一条（供「最重要：xxx」展示）。"""

    count: int = 0
    top_item: str = ""   # 如「血清尿酸 473μmol/L」；无异常为空串
    latest_report_date: str = ""   # 该成员最新一份报告的日期（YYYY-MM-DD），无报告为空串


class LatestMetricItemOut(BaseModel):
    """成员主页「关键指标」行（最近一次体检的指标）。"""

    id: int
    item_code: str = ""
    item_name: str = ""
    value_raw: str = ""
    value_num: float | None = None
    unit: str = ""
    ref_low: float | None = None
    ref_high: float | None = None
    ref_text: str = ""
    flag: str = ""
    measured_at: str = ""


class LatestMetricsOut(BaseModel):
    """成员主页「关键指标」摘要：后端 SQL 取最近一次体检 + 筛选/搜索/分页，前端不再 filter/slice。"""

    measured_at: str = ""
    total: int = 0              # 最近一次体检全部指标数（= counts.all）
    abnormal: int = 0           # 其中异常数（= counts.abn）
    counts: dict[str, int] = Field(default_factory=dict)   # {"all": N, "abn": M}
    total_filtered: int = 0     # 当前 tab + q 命中的总数（不受 limit 截断）
    items: list[LatestMetricItemOut] = Field(default_factory=list)


class PendingReportOut(BaseModel):
    """待校对报告（家庭总览「待校对」待办条目用）。"""

    id: int
    member_id: int
    member_name: str = ""
    original_name: str = ""
    created_at: datetime | None = None


class PendingReportSummaryOut(BaseModel):
    total: int = 0
    items: list[PendingReportOut] = Field(default_factory=list)


class GrowthPoint(BaseModel):
    date: date
    month: float | None = None
    height: float | None = None
    weight: float | None = None
    head: float | None = None
    height_percentile: float | None = None
    weight_percentile: float | None = None
    head_percentile: float | None = None
    height_z: float | None = None
    weight_z: float | None = None
    head_z: float | None = None
    level: str = "unknown"
    reference_note: str = ""
    report_id: int | None = None
    kind: str | None = None
    value: float | None = None


class GrowthCurve(BaseModel):
    """某指标的 WHO 参考百分位线（0–60 月龄）。"""
    kind: str
    lines: dict[str, list[list[float]]] = Field(default_factory=dict)


class GrowthBundle(BaseModel):
    """儿童生长曲线整包：成员信息 + 测量点 + 三类参考线。"""
    model_config = ConfigDict(protected_namespaces=())
    member_id: int
    name: str | None = None
    gender: str | None = None
    birth_date: str | None = None
    age_months: float | None = None
    available: bool = False
    source: str = ""
    month_max: int = 60
    percentile_lines: list[int] = Field(default_factory=list)
    series: list[GrowthPoint] = Field(default_factory=list)
    curves: dict[str, GrowthCurve] = Field(default_factory=dict)
    reason: str | None = None


class WearableReading(BaseModel):
    date: date
    item_code: str
    value: float
    unit: str = ""


class WearableImport(BaseModel):
    member_id: int
    readings: list[WearableReading] = Field(min_length=1)


class MeasureItem(BaseModel):
    """v5.15：医生从对话整理出的测量数据（一键录入用）。"""
    member: str = ""
    member_id: int | None = None
    date: date
    name: str
    item_code: str = ""
    value: float
    unit: str = ""


class MeasureBatch(BaseModel):
    items: list[MeasureItem] = Field(min_length=1)


class ModelConfigCreate(BaseModel):
    name: str = Field(min_length=1, max_length=64)
    provider: str = "custom"
    base_url: str = Field(min_length=1, max_length=255)
    api_key: str = ""
    model: str = Field(min_length=1, max_length=128)
    temperature: float = Field(default=0.2, ge=0, le=2)
    # v5.11：推理强度（none / low / medium / high / ""=不传）
    reasoning_effort: str = Field(default="none", max_length=16)
    enabled: bool = True
    is_active: bool = False


class ModelConfigUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=64)
    provider: str | None = None
    base_url: str | None = None
    api_key: str | None = None
    model: str | None = None
    temperature: float | None = Field(default=None, ge=0, le=2)
    reasoning_effort: str | None = Field(default=None, max_length=16)
    enabled: bool | None = None
    is_active: bool | None = None


class ModelConfigOut(ORMModel):
    id: int
    name: str
    provider: str
    base_url: str
    api_key_set: bool
    api_key_masked: str
    model: str
    temperature: float
    reasoning_effort: str = "none"
    enabled: bool
    is_active: bool
    # F9：真实就绪状态（base_url/model/key 齐全且 enabled）+ 不可用原因
    ready: bool = False
    ready_reason: str = ""
    created_at: datetime
    updated_at: datetime


class ModelTestRequest(BaseModel):
    base_url: str
    api_key: str = ""
    model: str
    provider: str = "custom"


class ModelTestResult(BaseModel):
    ok: bool
    message: str
    latency_ms: int | None = None


class ModelListRequest(BaseModel):
    """按服务商地址查询可用模型清单（填 base_url + 可选 api_key）。

    config_id 用于编辑已保存配置时（API Key 留空）复用库里的密钥。
    """

    base_url: str
    api_key: str = ""
    config_id: int | None = None


class ModelListResult(BaseModel):
    ok: bool
    models: list[str] = []
    message: str = ""


# ── 参考区间（设置页「参考区间 · 管理」，FR-01/FR-08 支撑）───────────────
class ReferenceRangeCreate(BaseModel):
    item_code: str = Field(min_length=1, max_length=64)
    category: str = ""
    gender: str = "any"
    age_min_month: int = Field(default=0, ge=0, le=1200)
    age_max_month: int = Field(default=1200, ge=0, le=1200)
    low: float | None = None
    high: float | None = None
    text: str = ""
    source: str = ""


class ReferenceRangeUpdate(BaseModel):
    item_code: str | None = Field(default=None, min_length=1, max_length=64)
    category: str | None = None
    gender: str | None = None
    age_min_month: int | None = Field(default=None, ge=0, le=1200)
    age_max_month: int | None = Field(default=None, ge=0, le=1200)
    low: float | None = None
    high: float | None = None
    text: str | None = None
    source: str | None = None


class ReferenceRangeOut(ORMModel):
    id: int
    item_code: str
    category: str
    age_min_month: int
    age_max_month: int
    gender: str
    low: float | None
    high: float | None
    text: str
    source: str


# ── v4.2 健康数据库：体检报告非数值信息 + 人体健康画像 ────────────────
class ReportFindingOut(ORMModel):
    id: int
    report_id: int
    member_id: int
    kind: str      # advisory / exam_result / department / questionnaire
    organ: str     # 器官归类
    title: str
    detail: str
    value: str
    severity: str  # info / attention / important
    source_page: int | None
    source_quote: str
    source: str
    confidence: float


class HealthProfileOut(BaseModel):
    """成员健康画像：基础信息 + 器官分布 + 历史报告覆盖 + 非数值发现。"""

    member_id: int
    member_name: str
    relation: str
    birth_date: str | None
    gender: str
    age_text: str
    report_count: int
    report_dates: list[str]
    # v5.23：报告文件份数 / 仅手动录入的体检日期（儿童儿保测量没有报告文件也计入汇总）
    report_file_count: int = 0
    manual_dates: list[str] = []
    # 器官 → 问题列表（只含异常/需注意的）
    organs: list[dict]          # {organ, issues: [{title, detail, severity, date, report_id, source_page}], count}
    # 全部非数值发现（按 kind 分组）
    findings: list[dict]
    # 跨期对比（两期都有的问题：新增/持续/消失）
    diff: dict                  # {new: [], persisted: [], resolved: []}
    # 数值指标跨期（单位归一后可比的）
    numeric_changes: list[dict] = []
    # v4.3：关键指标综合对比表（按维度分组，各次报告结果 + 变化方向/异常）
    key_metrics: dict = {}


# ─────────────────────────── v0.3.0 用药记录（FR-MED） ───────────────────────────

class MedicationCreate(BaseModel):
    member_id: int
    name: str = Field(min_length=1, max_length=128)
    spec: str = ""
    form: str = ""
    dose: str = ""
    freq: str = ""
    route: str = ""
    days: int | None = None
    start_date: date | None = None
    end_date: date | None = None
    status: str = "ongoing"
    stop_reason: str = ""
    source: str = "manual"
    photo_hash: str = ""
    note: str = ""
    # 所属健康记录（用药是健康记录子记录，必填）
    record_id: int | None = None
    report_id: int | None = None


class MedicationBatchCreate(BaseModel):
    """拍照确认页：一次保存同一健康记录下的多种药。"""
    member_id: int
    record_id: int | None = None
    report_id: int | None = None
    photo_hash: str = ""
    medications: list[MedicationCreate]


class MedicationUpdate(BaseModel):
    name: str | None = None
    spec: str | None = None
    form: str | None = None
    dose: str | None = None
    freq: str | None = None
    route: str | None = None
    days: int | None = None
    start_date: date | None = None
    end_date: date | None = None
    status: str | None = None
    stop_reason: str | None = None
    source: str | None = None
    note: str | None = None


class MedicationStop(BaseModel):
    reason: str = ""
    status: str = "stopped"       # stopped / finished


class MedicationOut(ORMModel):
    id: int
    member_id: int
    name: str
    spec: str
    form: str
    dose: str
    freq: str
    route: str
    days: int | None
    start_date: date | None
    end_date: date | None
    status: str
    stop_reason: str
    source: str
    photo_hash: str
    note: str
    timeline_node_id: int | None = None
    record_id: int | None = None
    course_kind: str = ""
    course_title: str = ""
    symptoms: str = ""
    episode_id: int | None = None


class MedicationEventItemOut(BaseModel):
    """一组同病程的用药（「最近用药」卡片一行 = 一次事件 / 一组独立用药）。"""

    record_id: int | None = None      # 所属健康记录（病程）；None = 独立用药（没挂病程）
    kind: str = ""                    # sick / checkup / chronic（病程类型；独立用药为空）
    kind_label: str = ""              # 日常生病 / 常规体检 / 长期疾病
    title: str = ""                   # 病程标题（如「肠胃炎」）；独立用药为空（前端显示「独立用药」）
    start_date: str | None = None     # 病程开始日期
    end_date: str | None = None       # 病程结束日期（空 = 未结束）
    course_count: int = 0             # 该病程的总用药条数（不受 limit 截断；前端「+N 种」用）
    meds: list[MedicationOut] = Field(default_factory=list)   # 该病程下最多 limit 种药
    med_names: list[str] = Field(default_factory=list)


class MedicationSummaryOut(BaseModel):
    """用药摘要（成员主页「最近用药」卡片用）：按病程（健康记录）分组，后端 SQL 统计 + 排序取前 N 组。"""

    total: int = 0          # 该成员用药总条数
    ongoing: int = 0        # 在吃（status 推导为 ongoing）条数
    events: list[MedicationEventItemOut] = Field(default_factory=list)   # 前 N 组（一组 = 一次病程 / 独立用药）
    event_total: int = 0    # 分组总数（不受 limit 截断）


class MedicationParseResult(BaseModel):
    medications: list[dict] = []
    warnings: list[str] = []
    source: str = "rule"
    text_preview: str = ""
    photo_hash: str = ""


# ─────────────────────────── v0.3.0 健康记录（HealthRecord） ───────────────────────────

class HealthRecordCreate(BaseModel):
    member_id: int
    kind: str = "sick"            # sick / checkup / chronic
    title: str = ""
    symptoms: str = ""
    hospital: str = ""
    start_date: date | None = None
    end_date: date | None = None
    end_status: str | None = None
    is_hospitalized: bool = False
    # v0.3.1：住院起止日期（勾选住院后开始日期必填、医院必填；结束日期空=仍在住院）
    hospital_start_date: date | None = None
    hospital_end_date: date | None = None


class HealthRecordUpdate(BaseModel):
    title: str | None = None
    symptoms: str | None = None
    hospital: str | None = None
    start_date: date | None = None
    end_date: date | None = None
    end_status: str | None = None
    is_hospitalized: bool | None = None
    hospital_start_date: date | None = None
    hospital_end_date: date | None = None


class HealthRecordOut(ORMModel):
    id: int
    member_id: int
    kind: str
    title: str
    symptoms: str
    hospital: str
    start_date: date | None
    end_date: date | None
    end_status: str
    is_hospitalized: bool
    hospital_start_date: date | None = None
    hospital_end_date: date | None = None
    timeline_node_id: int | None = None
    report_count: int = 0
    medication_count: int = 0
    procedure_count: int = 0


class HealthRecordListOut(HealthRecordOut):
    """健康记录表格行：在 HealthRecordOut 上补成员名（服务端聚合，前端不查成员表）。"""

    member_name: str = ""


class HealthRecordPageOut(BaseModel):
    """健康记录列表（服务端筛选 + 排序 + 分页；排序 start_date DESC, id DESC）。"""

    items: list[HealthRecordListOut] = Field(default_factory=list)
    total: int = 0
    page: int = 1
    page_size: int = 8
    pages: int = 1
    # 外部跳转定位（?focus_id=）：服务端按同一排序算出该记录所在行/页，并告知是否在本页找到
    focus_found: bool = False


class ProcedureCreate(BaseModel):
    name: str = Field(min_length=1, max_length=128)
    procedure_date: date | None = None
    hospital: str = ""
    approach: str = ""
    doctor: str = ""
    note: str = ""


class ProcedureUpdate(BaseModel):
    name: str | None = None
    procedure_date: date | None = None
    hospital: str | None = None
    approach: str | None = None
    doctor: str | None = None
    note: str | None = None


class ProcedureOut(ORMModel):
    id: int
    member_id: int
    record_id: int
    name: str
    procedure_date: date | None
    hospital: str
    approach: str
    doctor: str
    note: str
    timeline_node_id: int | None = None


class RecordReportAttach(BaseModel):
    report_id: int


class HealthRecordDetailOut(BaseModel):
    id: int
    member_id: int
    kind: str
    title: str
    symptoms: str
    hospital: str
    start_date: date | None
    end_date: date | None
    end_status: str
    is_hospitalized: bool
    hospital_start_date: date | None = None
    hospital_end_date: date | None = None
    timeline_node_id: int | None = None
    reports: list[dict] = []
    measurements: list[dict] = []
    medications: list[dict] = []
    procedures: list[dict] = []


class ReportPreviewField(BaseModel):
    """预览解析字段（不入库，只用于「确认上传后把识别内容填进输入框」）。"""
    item_name: str
    value_raw: str = ""
    unit: str = ""
    ref_text: str = ""
    flag: str = ""
    needs_confirm: bool = False
    descriptive: bool = False


class ReportPreviewOut(BaseModel):
    """报告「确认上传」结果：解析并入库（默认不建健康记录，由保存时关联）。

    - report_id：已入库的报告 id（保存时用 /health-records/{id}/reports 关联）
    - parse_status：indexed（已入库）/ failed
    - fields / summary：解析出的指标与摘要（供前端提示与核对）
    """
    report_id: int | None = None
    parse_status: str = ""
    report_type: str = ""
    report_date: date | None = None
    hospital: str = ""
    page_count: int = 0
    fields: list[ReportPreviewField] = []
    summary: list[str] = []
    warnings: list[str] = []
    looks_like_sick: bool = False


class CheckupUploadResult(BaseModel):
    """「＋ 常规体检」快车道：上传体检报告 → 自动解析 → 自动确认入库（跳过人工校对）。

    - report：报告（parse_status 最终为 indexed/failed）
    - record：归属的「常规体检」健康记录（id/标题/日期/机构/指标数）
    - warnings：需要用户注意的点（如识别成非体检类型、缺检查日期、识别失败）
    """
    report: ReportOut
    record: HealthRecordOut | None = None
    inserted: int = 0
    abnormal: int = 0
    measured_at: date | None = None
    warnings: list[str] = []
