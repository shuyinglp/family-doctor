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
    past_surgeries: Mapped[str | None] = mapped_column(Text, nullable=True)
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
    region: Mapped[str | None] = mapped_column(String(64), nullable=True)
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
    region: Mapped[str | None] = mapped_column(String(64), nullable=True)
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


class TimelineEvent(Base):
    """v1 单点事件模型。

    DEPRECATED（自 v2 起）：仅供 0001 建旧表与回滚使用，代码冻结、不再写入。
    存量数据由 0006 迁移无损转入 ``timeline_nodes``；旧表保留为回滚备份。
    """

    __tablename__ = "timeline_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    member_id: Mapped[int] = mapped_column(ForeignKey("members.id", ondelete="CASCADE"), nullable=False, index=True)
    event_type: Mapped[str] = mapped_column(String(32), nullable=False)
    event_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(128), nullable=False)
    summary: Mapped[str] = mapped_column(Text, default="", nullable=False)
    report_id: Mapped[int | None] = mapped_column(ForeignKey("reports.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, nullable=False)

    member: Mapped[Member] = relationship()


# ---------------------------------------------------------------------------
# 健康时间线 v2：单表 + single-table inheritance（STI）
#   物理表 timeline_nodes，node_kind 判别列；
#   TimelineNode（根）→ PointEvent(point) / Episode(episode)。
#   CHECK 约束与索引见 TimelineNode.__table_args__，与 0006 迁移保持一致。
#
#   实现说明：SQLAlchemy 声明式在解析 __table_args__ 的 Index 时会立即按列名查列，
#   而 STI 子类的列此时尚未加入表，因此所有物理列统一声明在基类上（物理仍是单表）。
#   "point/episode 专有" 的语义由 CHECK 约束 + 条件默认值保证，不会串味。
# ---------------------------------------------------------------------------


def _point_precision_default(context: Any) -> str | None:
    """point 节点精度默认 'day'；episode 必须保持 NULL（形态互斥 CHECK）。"""
    node_kind = context.get_current_parameters().get("node_kind")
    return "day" if node_kind == "point" else None


def _episode_precision_default(context: Any) -> str | None:
    """episode 起止精度默认 'day'；point 必须保持 NULL（形态互斥 CHECK）。"""
    node_kind = context.get_current_parameters().get("node_kind")
    return "day" if node_kind == "episode" else None


class TimelineNode(Base):
    """时间线节点基类（STI 根，不直接实例化）。

    一张 ``timeline_nodes`` 表同时承载时间点与时间段两类节点，由 ``node_kind``
    判别列区分。全部物理列映射在基类上；两类节点的专有字段由 CHECK 约束保证
    互斥，由 PointEvent / Episode 子类在 ORM 层表达类型语义。
    """

    __tablename__ = "timeline_nodes"
    __table_args__ = (
        # §3.4-1 形态互斥：point 专有字段就位、episode 专有字段为空
        CheckConstraint(
            "node_kind <> 'point' OR ("
            "event_date IS NOT NULL AND "
            "start_date IS NULL AND end_date IS NULL AND end_status IS NULL AND "
            "episode_type IS NULL AND start_precision IS NULL AND end_precision IS NULL"
            ")",
            name="ck_tn_point_shape",
        ),
        # §3.4-1 形态互斥：episode 专有字段就位、point 专有字段为空
        CheckConstraint(
            "node_kind <> 'episode' OR ("
            "start_date IS NOT NULL AND end_status IS NOT NULL AND "
            "event_date IS NULL AND date_precision IS NULL AND event_type IS NULL AND "
            "report_id IS NULL AND parent_episode_id IS NULL"
            ")",
            name="ck_tn_episode_shape",
        ),
        # §3.4-2 end_status 与 end_date 合法组合（仅 episode 生效）
        CheckConstraint(
            "node_kind <> 'episode' OR ("
            "(end_status = 'ended_dated' AND end_date IS NOT NULL) OR "
            "(end_status IN ('ongoing', 'ended_unknown') AND end_date IS NULL)"
            ")",
            name="ck_tn_end_status_date",
        ),
        # §3.4-3 精度值域
        CheckConstraint(
            "date_precision IS NULL OR date_precision IN ('day','month','year')",
            name="ck_tn_date_precision",
        ),
        CheckConstraint(
            "start_precision IS NULL OR start_precision IN ('day','month','year')",
            name="ck_tn_start_precision",
        ),
        CheckConstraint(
            "end_precision IS NULL OR end_precision IN ('day','month','year')",
            name="ck_tn_end_precision",
        ),
        # §3.4-3 判别列值域
        CheckConstraint("node_kind IN ('point','episode')", name="ck_tn_node_kind"),
        # 1 个部分唯一索引（report ↔ 节点 1:1）+ 5 个普通索引
        Index(
            "uq_tn_report",
            "report_id",
            unique=True,
            sqlite_where=text("report_id IS NOT NULL"),
        ),
        Index("ix_tn_member", "member_id"),
        Index("ix_tn_kind", "node_kind"),
        Index("ix_tn_event_date", "event_date"),
        Index("ix_tn_start_date", "start_date"),
        Index("ix_tn_parent", "parent_episode_id"),
        {"sqlite_autoincrement": True},
    )

    # ---- 通用字段 ----
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    member_id: Mapped[int] = mapped_column(
        ForeignKey("members.id", ondelete="CASCADE"), nullable=False
    )
    node_kind: Mapped[str] = mapped_column(String(16), nullable=False)
    title: Mapped[str] = mapped_column(String(128), default="", nullable=False)
    summary: Mapped[str] = mapped_column(Text, default="", nullable=False)
    # v5.18：体检机构/地点（手动录入的测量没有 Report，地点单独存在节点上）
    location: Mapped[str] = mapped_column(String(128), default="", nullable=False)
    # v0.3.0：主轴节点所属健康记录（健康记录 = 一次生病/一次体检），子记录节点为空
    record_id: Mapped[int | None] = mapped_column(
        ForeignKey("health_records.id", ondelete="SET NULL"), nullable=True, index=True
    )
    source: Mapped[str] = mapped_column(String(16), default="auto", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.now, onupdate=datetime.now, nullable=False
    )
    # ---- point 专有字段（episode 行为 NULL，由 CHECK 保证）----
    event_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    date_precision: Mapped[str | None] = mapped_column(
        String(8), default=_point_precision_default, nullable=True
    )
    event_type: Mapped[str | None] = mapped_column(String(32), nullable=True)
    report_id: Mapped[int | None] = mapped_column(
        ForeignKey("reports.id", ondelete="CASCADE"), nullable=True
    )
    parent_episode_id: Mapped[int | None] = mapped_column(
        ForeignKey("timeline_nodes.id", ondelete="SET NULL"), nullable=True
    )
    # ---- episode 专有字段（point 行为 NULL，由 CHECK 保证）----
    start_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    end_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    start_precision: Mapped[str | None] = mapped_column(
        String(8), default=_episode_precision_default, nullable=True
    )
    end_precision: Mapped[str | None] = mapped_column(
        String(8), default=_episode_precision_default, nullable=True
    )
    end_status: Mapped[str | None] = mapped_column(String(24), nullable=True)
    episode_type: Mapped[str | None] = mapped_column(String(32), nullable=True)

    member: Mapped[Member] = relationship()

    __mapper_args__ = {
        "polymorphic_on": "node_kind",
        # 基类 identity 仅作占位，实际节点都落 point/episode，不产生该值行。
        "polymorphic_identity": "timeline_node",
    }


class PointEvent(TimelineNode):
    """时间点节点（node_kind='point'）。

    单日期 + 三级精度；报告型节点以 ``report_id`` 1:1 绑定 Report；
    ``parent_episode_id`` 单值归属某一 Episode（NULL 即零散节点）。
    """

    report: Mapped[Report | None] = relationship()
    parent_episode: Mapped["Episode | None"] = relationship(
        "Episode",
        foreign_keys=[TimelineNode.parent_episode_id],
        remote_side="TimelineNode.id",
        back_populates="child_nodes",
    )

    __mapper_args__ = {"polymorphic_identity": "point"}


class Episode(TimelineNode):
    """时间段节点（node_kind='episode'）。

    起止日期 + 三级精度 + ``end_status`` 三态；段内报告由 PointEvent 的
    ``parent_episode_id`` 反向聚合，段本身不直接挂报告（单一归属）。
    """

    child_nodes: Mapped[list["PointEvent"]] = relationship(
        "PointEvent",
        foreign_keys="PointEvent.parent_episode_id",
        back_populates="parent_episode",
    )

    __mapper_args__ = {"polymorphic_identity": "episode"}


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
    status: Mapped[str] = mapped_column(String(16), default="open", nullable=False)
    # v5.1：来源聊天消息（由医生建议一键转成）；同一消息重复点击时幂等去重
    source_message_id: Mapped[int | None] = mapped_column(Integer, nullable=True)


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
#   - 用药不单独存在：每一条 Medication 必须归属于一个 MedicationCourse
#     （kind='sick' 生病事件 / 'chronic' 慢病长期用药），不允许孤点。
#   - 长期用药挂在 chronic 课程下，可关联一个慢病名称（chronic_key）；
#     生病期间用药挂在 sick 课程下，可关联时间线病程段（episode_id）。
# ---------------------------------------------------------------------------


class MedicationCourse(Base):
    """一次生病 / 一个慢病：用药的归属容器，也是时间线用药节点的依据。"""

    __tablename__ = "medication_courses"
    __table_args__ = (
        Index("ix_mc_member", "member_id"),
        Index("ix_mc_episode", "episode_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    member_id: Mapped[int] = mapped_column(
        ForeignKey("members.id", ondelete="CASCADE"), nullable=False
    )
    # sick = 一次生病（可大病住院 / 小病感冒发烧 / 药店自购）；chronic = 慢病长期用药
    kind: Mapped[str] = mapped_column(String(16), nullable=False, default="sick")
    title: Mapped[str] = mapped_column(String(128), default="", nullable=False)
    # 症状/主诉（如「喉咙痛 · 低烧」），小病往往没有报告，靠它表达“为什么吃这个药”
    symptoms: Mapped[str] = mapped_column(String(128), default="", nullable=False)
    # 慢病名称（仅 chronic）或生病标准名（sick 也可复用），用于展示与去重
    chronic_key: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    start_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    end_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    # ongoing / ended_dated / ended_unknown（与时间线段一致语义）
    end_status: Mapped[str] = mapped_column(String(16), default="ongoing", nullable=False)
    # 关联时间线病程段（sick 大病用）；SET NULL 与时间线段一致
    episode_id: Mapped[int | None] = mapped_column(
        ForeignKey("timeline_nodes.id", ondelete="SET NULL"), nullable=True
    )
    # 关联门诊/处方报告（可选），保留“这次生病看了哪张单子”
    report_id: Mapped[int | None] = mapped_column(
        ForeignKey("reports.id", ondelete="SET NULL"), nullable=True
    )
    source: Mapped[str] = mapped_column(String(16), default="manual", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.now, onupdate=datetime.now, nullable=False
    )

    member: Mapped[Member] = relationship()
    medications: Mapped[list["Medication"]] = relationship(
        back_populates="course", cascade="all, delete-orphan"
    )


class Medication(Base):
    """一条用药：药名 + 剂量/频次 + 疗程 + 状态 + 出处。"""

    __tablename__ = "medications"
    __table_args__ = (
        Index("ix_med_member", "member_id"),
        Index("ix_med_course", "course_id"),
        Index("ix_med_name", "name"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    member_id: Mapped[int] = mapped_column(
        ForeignKey("members.id", ondelete="CASCADE"), nullable=False
    )
    # 非空：用药必须归属于某次生病/慢病（FR-MED-2 用药不单独存在）
    course_id: Mapped[int] = mapped_column(
        ForeignKey("medication_courses.id", ondelete="CASCADE"), nullable=False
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
    # 时间线节点（长期用药 = 开始日一个点；生病期间由 course.episode_id 归属）
    timeline_node_id: Mapped[int | None] = mapped_column(
        ForeignKey("timeline_nodes.id", ondelete="SET NULL"), nullable=True
    )
    # v0.3.0：所属健康记录（用药是健康记录的子记录；长期用药/旧数据可为空）
    record_id: Mapped[int | None] = mapped_column(
        ForeignKey("health_records.id", ondelete="SET NULL"), nullable=True, index=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.now, onupdate=datetime.now, nullable=False
    )

    member: Mapped[Member] = relationship()
    course: Mapped[MedicationCourse] = relationship(back_populates="medications")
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
        Index("ix_hr_node", "timeline_node_id"),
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
    # 关联时间线主轴节点（一次生病 = 病程段 Episode；一次体检 = 体检点 PointEvent）
    timeline_node_id: Mapped[int | None] = mapped_column(
        ForeignKey("timeline_nodes.id", ondelete="SET NULL"), nullable=True
    )
    # 关联旧 MedicationCourse（兼容，迁移用）
    legacy_course_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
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
    timeline_node_id: Mapped[int | None] = mapped_column(
        ForeignKey("timeline_nodes.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.now, onupdate=datetime.now, nullable=False
    )

    member: Mapped[Member] = relationship()
    record: Mapped[HealthRecord] = relationship(back_populates="procedures")
