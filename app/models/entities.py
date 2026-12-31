from datetime import date, datetime
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..db import Base


class Member(Base):
    __tablename__ = "members"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(64), nullable=False)
    relation: Mapped[str] = mapped_column(String(32), default="")
    gender: Mapped[str] = mapped_column(String(8), default="")
    birth_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    blood_type: Mapped[str | None] = mapped_column(String(8), nullable=True)
    allergies: Mapped[str | None] = mapped_column(Text, nullable=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    archived: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, onupdate=datetime.now, nullable=False)


class Report(Base):
    __tablename__ = "reports"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    member_id: Mapped[int] = mapped_column(ForeignKey("members.id", ondelete="CASCADE"), nullable=False, index=True)
    report_type: Mapped[str] = mapped_column(String(32), default="其他", nullable=False)
    # FR-13：类型识别来源（auto|llm|manual|default）与置信度（浮动值，缺省空）
    report_type_source: Mapped[str] = mapped_column(String(16), default="default", nullable=False)
    report_type_confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    hospital: Mapped[str] = mapped_column(String(128), default="", nullable=False)
    report_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    original_name: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    source_file: Mapped[str] = mapped_column(String(255), nullable=False)
    file_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True, index=True)
    page_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    parse_status: Mapped[str] = mapped_column(String(32), default="uploaded", nullable=False)
    parse_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    # v0.3.0：所属健康记录（检测报告是健康记录的子记录）；为空=尚未归类
    record_id: Mapped[int | None] = mapped_column(
        ForeignKey("health_records.id", ondelete="SET NULL"), nullable=True, index=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, onupdate=datetime.now, nullable=False)

    member: Mapped[Member] = relationship()


class ReportSummary(Base):
    """报告叙述性结构化结果：总结/异常解读/复查建议，自动入档，可编辑可追溯。"""

    __tablename__ = "report_summaries"
    __table_args__ = (
        UniqueConstraint("report_id", "summary_type", name="uq_report_summary"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    report_id: Mapped[int] = mapped_column(ForeignKey("reports.id", ondelete="CASCADE"), nullable=False, index=True)
    summary_type: Mapped[str] = mapped_column(String(32), nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    source_page: Mapped[int | None] = mapped_column(Integer, nullable=True)
    source_quote: Mapped[str] = mapped_column(Text, default="", nullable=False)
    model: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    source: Mapped[str] = mapped_column(String(16), default="llm", nullable=False)
    confidence: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    edited: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, onupdate=datetime.now, nullable=False)


class ParseJob(Base):
    __tablename__ = "parse_jobs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    report_id: Mapped[int] = mapped_column(ForeignKey("reports.id", ondelete="CASCADE"), nullable=False, index=True)
    stage: Mapped[str] = mapped_column(String(32), default="queued", nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="queued", nullable=False)
    source: Mapped[str] = mapped_column(String(16), default="llm", nullable=False)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    retry_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    started_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class ExtractedField(Base):
    __tablename__ = "extracted_fields"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    job_id: Mapped[int] = mapped_column(ForeignKey("parse_jobs.id", ondelete="CASCADE"), nullable=False, index=True)
    item_name: Mapped[str] = mapped_column(String(128), nullable=False)
    value_raw: Mapped[str] = mapped_column(String(128), nullable=False)
    unit: Mapped[str] = mapped_column(String(32), default="", nullable=False)
    ref_text: Mapped[str] = mapped_column(String(128), default="", nullable=False)
    flag: Mapped[str] = mapped_column(String(16), default="unknown", nullable=False)
    confidence: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    page_no: Mapped[int | None] = mapped_column(Integer, nullable=True)
    confirmed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class ReferenceRange(Base):
    __tablename__ = "reference_ranges"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    item_code: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    category: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    age_min_month: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    age_max_month: Mapped[int] = mapped_column(Integer, default=1200, nullable=False)
    gender: Mapped[str] = mapped_column(String(8), default="any", nullable=False)
    low: Mapped[float | None] = mapped_column(Float, nullable=True)
    high: Mapped[float | None] = mapped_column(Float, nullable=True)
    text: Mapped[str] = mapped_column(String(128), default="", nullable=False)
    source: Mapped[str] = mapped_column(String(128), default="", nullable=False)


class Observation(Base):
    __tablename__ = "observations"
    # 用 item_name 而非 item_code 判重：多数项目会归一到 OTHER，用 item_code 会误判为重复
    __table_args__ = (UniqueConstraint("member_id", "report_id", "item_name", "measured_at", name="uq_observation"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    member_id: Mapped[int] = mapped_column(ForeignKey("members.id", ondelete="CASCADE"), nullable=False, index=True)
    report_id: Mapped[int | None] = mapped_column(ForeignKey("reports.id", ondelete="SET NULL"), nullable=True)
    # v0.3.7：归属健康记录（手动测量时 report_id 为空、record_id 有值；报告解析时 report_id 有值）。
    # 归属判断统一走这个外键，不再按「member_id + 日期区间」猜（区间重叠时会串记录）。
    record_id: Mapped[int | None] = mapped_column(ForeignKey("health_records.id", ondelete="SET NULL"), nullable=True, index=True)
    item_code: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    item_name: Mapped[str] = mapped_column(String(128), nullable=False)
    category: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    value_raw: Mapped[str] = mapped_column(String(128), nullable=False)
    value_num: Mapped[float | None] = mapped_column(Float, nullable=True)
    unit: Mapped[str] = mapped_column(String(32), default="", nullable=False)
    ref_low: Mapped[float | None] = mapped_column(Float, nullable=True)
    ref_high: Mapped[float | None] = mapped_column(Float, nullable=True)
    ref_text: Mapped[str] = mapped_column(String(128), default="", nullable=False)
    ref_source: Mapped[str] = mapped_column(String(16), default="none", nullable=False)
    flag: Mapped[str] = mapped_column(String(16), default="unknown", nullable=False)
    confidence: Mapped[float] = mapped_column(Float, default=1.0, nullable=False)
    page_no: Mapped[int | None] = mapped_column(Integer, nullable=True)
    measured_at: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    # FR-14：单位归一化结果（原文 value_num/unit 保持唯一事实源，归一结果写这些列）
    analysis_value: Mapped[float | None] = mapped_column(Float, nullable=True)
    analysis_unit: Mapped[str | None] = mapped_column(String(16), nullable=True)
    unit_convert_note: Mapped[str] = mapped_column(String(128), default="", nullable=False)
    unit_source: Mapped[str] = mapped_column(String(16), default="none", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, onupdate=datetime.now, nullable=False)
    superseded_by_id: Mapped[int | None] = mapped_column(ForeignKey("observations.id", ondelete="SET NULL"), nullable=True)

    member: Mapped[Member] = relationship()
    report: Mapped[Report | None] = relationship()


class ObservationEditLog(Base):
    __tablename__ = "observation_edit_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    observation_id: Mapped[int] = mapped_column(ForeignKey("observations.id", ondelete="CASCADE"), nullable=False, index=True)
    old_value: Mapped[str] = mapped_column(String(128), nullable=False)
    new_value: Mapped[str] = mapped_column(String(128), nullable=False)
    reason: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, nullable=False)


class Insight(Base):
    __tablename__ = "insights"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    member_id: Mapped[int] = mapped_column(ForeignKey("members.id", ondelete="CASCADE"), nullable=False, index=True)
    scope_start: Mapped[date | None] = mapped_column(Date, nullable=True)
    scope_end: Mapped[date | None] = mapped_column(Date, nullable=True)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    evidence_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    model: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, nullable=False)
    invalidated_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class ChatMessage(Base):
    __tablename__ = "chat_messages"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    role: Mapped[str] = mapped_column(String(16), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    evidence_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    member_labels_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    # v4.8：一次对话会话（类 ChatGPT 的会话列表）；空 = 旧数据按时间自动归组
    session_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    # v5.1：结构化元数据（JSON）：复查提醒建议 reminders、新报告识别 need_ingest、来源引用 sources
    meta_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    # v5.1：附件（原文件留档，可在会话里回看/再导入）：attachment_name / attachment_file / attachment_path
    attachment_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    attachment_file: Mapped[str | None] = mapped_column(String(255), nullable=True)
    attachment_path: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, nullable=False)


class Reminder(Base):
    __tablename__ = "reminders"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    member_id: Mapped[int] = mapped_column(ForeignKey("members.id", ondelete="CASCADE"), nullable=False, index=True)
    type: Mapped[str] = mapped_column(String(32), nullable=False)
    due_date: Mapped[date] = mapped_column(Date, nullable=False)
    content: Mapped[str] = mapped_column(Text, default="", nullable=False)
    # open / done / cancelled
    status: Mapped[str] = mapped_column(String(16), default="open", nullable=False)
    # v5.1：来源聊天消息（由医生建议一键转成）；同一消息重复点击时幂等去重
    source_message_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # v0.3.7 复查管理：来源（manual / auto / chat / report）与依据（来源指标 / 来源报告 / 基线值）
    source_kind: Mapped[str] = mapped_column(String(16), default="manual", nullable=False)
    source_observation_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    source_report_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    baseline_value: Mapped[str] = mapped_column(String(128), default="", nullable=False)
    # v0.3.7 复查闭环：复查结果（新报告的指标 / 复查报告 / 复查值）
    recheck_observation_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    recheck_report_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    recheck_value: Mapped[str] = mapped_column(String(128), default="", nullable=False)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class ModelConfig(Base):
    """大模型连接配置。密钥只存本机 SQLite，接口返回时脱敏。"""

    __tablename__ = "model_configs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(64), nullable=False)
    provider: Mapped[str] = mapped_column(String(32), default="custom", nullable=False)
    base_url: Mapped[str] = mapped_column(String(255), nullable=False)
    api_key: Mapped[str] = mapped_column(Text, default="", nullable=False)
    model: Mapped[str] = mapped_column(String(128), nullable=False)
    temperature: Mapped[float] = mapped_column(Float, default=0.2, nullable=False)
    # v5.11：推理强度（推理型模型默认会产生很长思考链，耗时十几秒以上）。
    # "none" = 关闭思考（最快，普通问答足够）；"" = 不传该参数（由服务商默认，可能很慢）
    reasoning_effort: Mapped[str] = mapped_column(String(16), default="none", nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, onupdate=datetime.now, nullable=False)


class ReportFinding(Base):
    """体检报告里的非数值信息（v4.2 健康数据库）：主检建议 / 影像结论 / 科室小结 / 问卷答案。

    与 Observation（数值指标）互补——体检报告除了指标，还有：
      - 主检报告「医师建议」：肺结节影、脂肪肝、双肾结晶……
      - 影像/彩超/DR 结论：颈动脉正常、胸部 CT、颈椎 DR……
      - 健康体检问卷：吸烟/饮酒/睡眠/运动/饮食/家族史……
      - 各科室小结：内科、外科、眼耳鼻喉……
    每条都带来源页码，可点回原件（HR-1）。
    """

    __tablename__ = "report_findings"
    __table_args__ = (
        UniqueConstraint("report_id", "kind", "organ", "title", name="uq_report_finding"),
        Index("ix_finding_member", "member_id"),
        Index("ix_finding_report", "report_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    report_id: Mapped[int] = mapped_column(ForeignKey("reports.id", ondelete="CASCADE"), nullable=False)
    member_id: Mapped[int] = mapped_column(ForeignKey("members.id", ondelete="CASCADE"), nullable=False)
    # finding 类型：advisory(主检建议) / exam_result(影像等检查结论) / department(科室小结) / questionnaire(问卷答案)
    kind: Mapped[str] = mapped_column(String(16), nullable=False, default="advisory")
    # 器官归类（头/眼/耳鼻喉/口腔/颈/胸腔/心脏/甲状腺/肝/胆/胰/脾/肾/胃肠/脊柱/泌尿生殖/其他）
    organ: Mapped[str] = mapped_column(String(24), nullable=False, default="其他")
    title: Mapped[str] = mapped_column(String(128), nullable=False)      # 问题名（肺结节影 / 脂肪肝 / 吸烟）
    detail: Mapped[str] = mapped_column(Text, default="", nullable=False)  # 原文描述 / 建议
    value: Mapped[str] = mapped_column(String(128), default="", nullable=False)  # 问卷的答案等
    severity: Mapped[str] = mapped_column(String(16), default="info", nullable=False)  # info / attention / important
    source_page: Mapped[int | None] = mapped_column(Integer, nullable=True)
    source_quote: Mapped[str] = mapped_column(Text, default="", nullable=False)
    source: Mapped[str] = mapped_column(String(16), default="rule", nullable=False)  # rule / llm
    confidence: Mapped[float] = mapped_column(Float, default=0.8, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, nullable=False)

    member: Mapped[Member] = relationship()
    report: Mapped[Report] = relationship()


# ---------------------------------------------------------------------------
# v0.3.0：用药记录（FR-MED）
#   - 用药是健康记录（HealthRecord）的子记录：通过 record_id 归属一次生病/慢病健康记录。
# ---------------------------------------------------------------------------


class Medication(Base):
    """一条用药：药名 + 剂量/频次 + 疗程 + 状态 + 出处。"""

    __tablename__ = "medications"
    __table_args__ = (
        Index("ix_med_member", "member_id"),
        Index("ix_med_name", "name"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    member_id: Mapped[int] = mapped_column(
        ForeignKey("members.id", ondelete="CASCADE"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(128), nullable=False)      # 药名（通用名）
    spec: Mapped[str] = mapped_column(String(128), default="", nullable=False)  # 规格
    form: Mapped[str] = mapped_column(String(32), default="", nullable=False)   # 剂型
    dose: Mapped[str] = mapped_column(String(64), default="", nullable=False)   # 单次剂量
    freq: Mapped[str] = mapped_column(String(64), default="", nullable=False)   # 频次
    route: Mapped[str] = mapped_column(String(32), default="", nullable=False)  # 服用方式
    days: Mapped[int | None] = mapped_column(Integer, nullable=True)            # 疗程天数
    start_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    end_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    # ongoing（在吃）/ finished（已吃完）/ stopped（已停用）
    status: Mapped[str] = mapped_column(String(16), default="ongoing", nullable=False)
    stop_reason: Mapped[str] = mapped_column(String(128), default="", nullable=False)
    # prescription（处方识别）/ pharmacy（药店自购）/ manual（手动）
    source: Mapped[str] = mapped_column(String(16), default="manual", nullable=False)
    # 原图出处（uploads 下的相对路径 hash），保留可追溯
    photo_hash: Mapped[str] = mapped_column(String(128), default="", nullable=False)
    note: Mapped[str] = mapped_column(Text, default="", nullable=False)
    # v0.3.0：所属健康记录（用药是健康记录的子记录；长期用药/旧数据可为空）
    record_id: Mapped[int | None] = mapped_column(
        ForeignKey("health_records.id", ondelete="SET NULL"), nullable=True, index=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.now, onupdate=datetime.now, nullable=False
    )

    member: Mapped[Member] = relationship()
    record: Mapped["HealthRecord | None"] = relationship(back_populates="medications")


# ---------------------------------------------------------------------------
# v0.3.0（架构定稿）：健康记录 HealthRecord —— 时间线上唯一的一等实体
#   一次生病(sick) 或 一次常规体检(checkup)。
#   检测报告(report)、用药(medication)、手术(procedure) 都是它的子记录。
#   住院/门诊 等只是它的标签（is_hospitalized）。
#   时间线节点上 record_id 指向所属健康记录（时间线主轴只显示健康记录）。
# ---------------------------------------------------------------------------


class HealthRecord(Base):
    """健康记录 = 一次生病 或 一次常规体检（时间线主轴节点）。"""

    __tablename__ = "health_records"
    __table_args__ = (
        Index("ix_hr_member", "member_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    member_id: Mapped[int] = mapped_column(
        ForeignKey("members.id", ondelete="CASCADE"), nullable=False
    )
    # sick = 一次生病；checkup = 一次常规体检
    kind: Mapped[str] = mapped_column(String(16), nullable=False, default="sick")
    title: Mapped[str] = mapped_column(String(128), default="", nullable=False)
    # 生病：症状/主诉；体检：体检类型（年度/入职/儿保…）
    symptoms: Mapped[str] = mapped_column(String(128), default="", nullable=False)
    hospital: Mapped[str] = mapped_column(String(128), default="", nullable=False)
    start_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    end_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    # ongoing / ended_dated / ended_unknown（体检：完成）
    end_status: Mapped[str] = mapped_column(String(16), default="ongoing", nullable=False)
    # 生病标签：是否住院（住院只是生病的一个标签，不是单独类型）
    is_hospitalized: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    # v0.3.1：住院起止日期。一次生病可能只在其中一段时间住院（病 1 个月、住院 1 周）；
    # 住院名称=生病名称，医院=hospital；hospital_end_date 为空=仍在住院。
    hospital_start_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    hospital_end_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    # v0.3.0：用户手工改过标题 → 解析回填不得再覆盖（区分「系统自动建、还没被改过」与「用户起过名」）
    title_locked: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    source: Mapped[str] = mapped_column(String(16), default="manual", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.now, onupdate=datetime.now, nullable=False
    )

    member: Mapped[Member] = relationship()
    medications: Mapped[list["Medication"]] = relationship(
        back_populates="record", cascade="all, delete-orphan"
    )
    procedures: Mapped[list["Procedure"]] = relationship(
        back_populates="record", cascade="all, delete-orphan"
    )


class Procedure(Base):
    """手术记录（健康记录的子记录之一）。"""

    __tablename__ = "procedures"
    __table_args__ = (
        Index("ix_proc_member", "member_id"),
        Index("ix_proc_record", "record_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    member_id: Mapped[int] = mapped_column(
        ForeignKey("members.id", ondelete="CASCADE"), nullable=False
    )
    record_id: Mapped[int] = mapped_column(
        ForeignKey("health_records.id", ondelete="CASCADE"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(128), nullable=False)       # 手术名称
    procedure_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    hospital: Mapped[str] = mapped_column(String(128), default="", nullable=False)
    approach: Mapped[str] = mapped_column(String(64), default="", nullable=False)  # 术式（腹腔镜…）
    doctor: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    note: Mapped[str] = mapped_column(Text, default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.now, onupdate=datetime.now, nullable=False
    )

    member: Mapped[Member] = relationship()
    record: Mapped[HealthRecord] = relationship(back_populates="procedures")
