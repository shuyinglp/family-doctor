"""健康时间线 v2 服务层。

职责：报告节点生成（幂等）、节点查询聚合、CRUD、归段推荐、校验。
约定（design-v2.md §7）：
  - node_kind: point | episode
  - event_type: checkup/visit/lab/imaging/medication/vaccine/surgery
  - episode_type: hospitalization/illness/rehab/other
  - end_status: ongoing/ended_unknown/ended_dated
  - 精度: day | month | year；source: auto | manual
API 只返回一份数据；聚合/平铺是前端展示差异，本层不重复计数。
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Any, Iterable

from fastapi import HTTPException
from sqlalchemy import and_, case, event, func, or_, select
from sqlalchemy.orm import Session

from ..db import engine as _app_engine
from ..models import Episode, Medication, MedicationCourse, Member, Observation, PointEvent, Report, ReportSummary, TimelineNode
from ..schemas import TimelineNodeOut
from .medication import effective_status as _eff_med_status

# ---- 枚举常量（与前端 timeline/types.ts 保持一致）----
NODE_KINDS = ("point", "episode")
EVENT_TYPES = ("checkup", "visit", "lab", "imaging", "medication", "vaccine", "surgery")
# v5.20：历史遗留 event_type「growth」不再生成；查询时仍兼容按 checkup 返回（见 sync_growth_nodes）
EPISODE_TYPES = ("hospitalization", "illness", "rehab", "other")
END_STATUSES = ("ongoing", "ended_unknown", "ended_dated")
PRECISIONS = ("day", "month", "year")
SOURCES = ("auto", "manual")


@event.listens_for(_app_engine, "connect")
def _enable_sqlite_foreign_keys(dbapi_connection: Any, connection_record: Any) -> None:
    """启用 SQLite 外键约束，确保 report CASCADE / episode SET NULL 生效。

    SQLite 默认关闭外键；本模块被 api/timeline、api/observations、api/reports
    在应用启动最先导入，此处注册 connect 事件可覆盖全部业务连接。
    """
    cursor = dbapi_connection.cursor()
    try:
        cursor.execute("PRAGMA foreign_keys=ON")
    finally:
        cursor.close()


# 报告类型（中文自由文本）→ point 事件类型的保守映射，无法判断时归为 lab
_REPORT_TYPE_TO_EVENT_TYPE = (
    ("体检", "checkup"),
    ("门诊", "visit"),
    ("出院", "visit"),
    ("住院", "visit"),
    ("影像", "imaging"),
    ("检查影像", "imaging"),
    ("ct", "imaging"),
    ("核磁", "imaging"),
    ("mri", "imaging"),
    ("x光", "imaging"),
    ("超声", "imaging"),
    ("病理", "lab"),
    ("用药", "medication"),
    ("处方", "medication"),
    ("疫苗", "vaccine"),
    ("手术", "surgery"),
    ("检验", "lab"),
    ("化验", "lab"),
)

# TimelineNodeOut 中逐字段拷贝的通用字段
_COMMON_FIELDS = ("id", "node_kind", "member_id", "title", "summary", "location", "source", "created_at")
_POINT_FIELDS = ("event_date", "date_precision", "event_type", "report_id", "parent_episode_id")
_EPISODE_FIELDS = (
    "start_date", "end_date", "start_precision", "end_precision", "end_status", "episode_type",
)


def _fail(field: str, message: str) -> None:
    """抛出指明字段的 422 错误。"""
    raise HTTPException(status_code=422, detail=f"{field}: {message}")


def _event_type_for_report(report_type: str | None) -> str:
    """把报告类型文本映射为合法的 point event_type（默认 lab）。"""
    normalized = (report_type or "").strip().lower()
    for keyword, event_type in _REPORT_TYPE_TO_EVENT_TYPE:
        if keyword in normalized:
            return event_type
    return "lab"


def validate_node(node: TimelineNode) -> None:
    """校验节点形态与枚举值域（DB CHECK 之外的业务校验，错误返回 422）。

    Args:
        node: 待校验的 TimelineNode / PointEvent / Episode 实例。

    Raises:
        HTTPException: 字段不合法时抛出 422，detail 指明字段名。
    """
    if node.node_kind not in NODE_KINDS:
        _fail("node_kind", f"必须是 {list(NODE_KINDS)} 之一")
    if node.source not in SOURCES:
        _fail("source", f"必须是 {list(SOURCES)} 之一")

    if node.node_kind == "point":
        if node.event_date is None:
            _fail("event_date", "时间点节点必填")
        if node.date_precision not in PRECISIONS:
            _fail("date_precision", f"必须是 {list(PRECISIONS)} 之一")
        if node.event_type not in EVENT_TYPES:
            _fail("event_type", f"必须是 {list(EVENT_TYPES)} 之一")
        for field in _EPISODE_FIELDS:
            if getattr(node, field) is not None:
                _fail(field, "时间点节点不得携带时间段专有字段")
        return

    # episode：start_date 可空（U9），其余字段受 end_status 约束
    if node.start_date is None and node.end_date is not None:
        _fail("start_date", "存在 end_date 时开始日期不能为空")
    if node.start_precision not in PRECISIONS:
        _fail("start_precision", f"必须是 {list(PRECISIONS)} 之一")
    if node.end_precision not in PRECISIONS:
        _fail("end_precision", f"必须是 {list(PRECISIONS)} 之一")
    if node.end_status not in END_STATUSES:
        _fail("end_status", f"必须是 {list(END_STATUSES)} 之一")
    if node.episode_type not in EPISODE_TYPES:
        _fail("episode_type", f"必须是 {list(EPISODE_TYPES)} 之一")
    if node.end_status == "ended_dated":
        if node.end_date is None:
            _fail("end_date", "end_status=ended_dated 时必填")
    elif node.end_date is not None:
        _fail("end_date", f"end_status={node.end_status} 时必须为空")
    if node.end_date is not None and node.end_date < node.start_date:
        _fail("end_date", "结束日期不能早于开始日期")
    for field in _POINT_FIELDS:
        if getattr(node, field) is not None:
            _fail(field, "时间段节点不得携带时间点专有字段")


def _check_parent_episode(db: Session, parent_episode_id: int | None) -> None:
    """归属锚点只能指向存在的 episode 节点。"""
    if parent_episode_id is None:
        return
    target = db.get(TimelineNode, parent_episode_id)
    if target is None:
        raise HTTPException(status_code=404, detail="归属时间段不存在")
    if target.node_kind != "episode":
        _fail("parent_episode_id", "只能归属到时间段节点")


def ensure_report_node(db: Session, report: Report) -> PointEvent:
    """按 report_id 查重，幂等地生成/更新报告型时间点节点。

    时间线日期只认报告正文确认的 report_date；report_date 为空时才按 U3
    暂用 created_at 日期，并由前端标记“日期待确认”。后续解析/校对补齐
    report_date 后，这里会立即把已存在的节点改回报告日期。

    Args:
        db: 数据库会话（调用方负责 commit）。
        report: 已 flush 并持有 id 的报告对象。

    Returns:
        对应的 PointEvent（新建或已存在）。
    """
    node = (
        db.query(PointEvent)
        .filter(PointEvent.report_id == report.id)
        .first()
    )
    if node is None:
        event_date = report.report_date or report.created_at.date()
        node = PointEvent(
            member_id=report.member_id,
            event_date=event_date,
            date_precision="day",
            event_type=_event_type_for_report(report.report_type),
            title=f"{report.report_type}记录" if report.report_type else "检验记录",
            summary="",
            source="auto",
            report_id=report.id,
            parent_episode_id=None,
        )
        validate_node(node)
        db.add(node)
        db.flush()
    else:
        # 解析/校对回填 report_date 后，覆盖上传时暂用的导入日期。
        if report.report_date is not None and node.event_date != report.report_date:
            node.event_date = report.report_date
        if node.member_id != report.member_id:
            node.member_id = report.member_id

    # 指标数变化时更新摘要，保持与 v1 外观一致（"N 项指标"）
    count = (
        db.query(func.count(Observation.id))
        .filter(
            Observation.report_id == report.id,
            Observation.superseded_by_id.is_(None),
        )
        .scalar()
        or 0
    )
    node.summary = f"{count} 项指标"
    return node


# v5.17：手动录入的测量（report_id 为空、指标为身高/体重/头围等）也应在时间线上有记录。
# 按「成员 + 测量日期」聚合为一个节点（幂等：节点由 _sync_growth_nodes 派生，随数据变化更新/清理）。
# v5.20：用户反馈「这不是生长测量，就是体检」——类型不能自己编造：
#   手动录入的测量（体重/身高/头围等）归到「体检」(event_type=checkup)，标题也不用「生长测量」，
#   改为「体检记录 · 身高体重头围」；location 仍显示在副标题（体检机构）。
_GROWTH_CODES = ("WEIGHT", "HEIGHT", "HEAD_CIRC")
_GROWTH_TITLE = "体检记录"
_GROWTH_TYPE = "checkup"
# 历史遗留的「生长测量」类型（v5.17 生成），统一迁移为体检
_LEGACY_GROWTH_TYPE = "growth"


def sync_growth_nodes(db: Session, member_id: int | None = None, locations: dict[date, str] | None = None) -> None:
    """把「手动录入的测量数据」（report_id 为空）同步为时间线上的「体检」节点（幂等）。

    - 每个（成员, 测量日期）一个节点；summary 如「身高 53 cm · 体重 4.1 kg · 头围 34 cm」；
    - location：体检机构/地点（用户口述「在 XX 医院体检」时写入；按日期或全量）；
    - 已存在则更新摘要；数据被删/改后对应节点也同步移除；
    - 只处理 report_id IS NULL 的观测（报告导入的由 ensure_report_node 负责）。
    - 类型固定为「体检」(checkup)——不自行编造「生长测量」等其他类型；用户若明确说是别的类型，
      通过对话更改节点类型（已有 timeline 编辑接口）。
    """
    q = db.query(Observation).filter(
        Observation.report_id.is_(None),
        Observation.superseded_by_id.is_(None),
        Observation.item_code.in_(_GROWTH_CODES),
    )
    if member_id is not None:
        q = q.filter(Observation.member_id == member_id)
    rows = q.order_by(Observation.measured_at).all()
    grouped: dict[tuple[int, date], dict[str, float]] = {}
    for o in rows:
        if o.value_num is None:
            continue
        key = (o.member_id, o.measured_at)
        grouped.setdefault(key, {})[o.item_code] = o.value_num

    existing = (
        db.query(PointEvent)
        .filter(
            PointEvent.event_type.in_((_GROWTH_TYPE, _LEGACY_GROWTH_TYPE)),
            PointEvent.report_id.is_(None),
            # v0.3.0：健康记录节点（生病/体检）不是手动测量派生的，不参与清理
            PointEvent.record_id.is_(None),
        )
    )
    if member_id is not None:
        existing = existing.filter(PointEvent.member_id == member_id)
    by_key: dict[tuple[int, date], PointEvent] = {}
    for n in existing.all():
        # 历史「生长测量」节点：同一 (成员, 日期) 只保留一条（优先已迁移为 checkup 的）
        k = (n.member_id, n.event_date)
        prev = by_key.get(k)
        if prev is not None:
            if prev.event_type == _LEGACY_GROWTH_TYPE and n.event_type == _GROWTH_TYPE:
                db.delete(prev)
                by_key[k] = n
            else:
                db.delete(n)
            continue
        by_key[k] = n

    def _summary(vals: dict[str, float]) -> str:
        parts = []
        if "HEIGHT" in vals:
            parts.append(f"身高 {vals['HEIGHT']:g} cm")
        if "WEIGHT" in vals:
            parts.append(f"体重 {vals['WEIGHT']:g} kg")
        if "HEAD_CIRC" in vals:
            parts.append(f"头围 {vals['HEAD_CIRC']:g} cm")
        return " · ".join(parts)

    loc_map = locations or {}
    for key, vals in grouped.items():
        node = by_key.get(key)
        summary = _summary(vals)
        loc = loc_map.get(key[1], "")
        if node is None:
            node = PointEvent(
                member_id=key[0], event_date=key[1], date_precision="day", event_type=_GROWTH_TYPE,
                title=_GROWTH_TITLE, summary=summary, location=loc, source="auto", report_id=None,
            )
            validate_node(node)
            db.add(node)
        else:
            if node.summary != summary:
                node.summary = summary
            # v5.20：标题/类型不保留历史「生长测量」——统一为体检（不自行编造类型）
            if node.title != _GROWTH_TITLE:
                node.title = _GROWTH_TITLE
            if node.event_type != _GROWTH_TYPE:
                node.event_type = _GROWTH_TYPE
            if loc and node.location != loc:
                node.location = loc
    # 数据已删的节点清理掉
    for key, node in by_key.items():
        if key not in grouped:
            db.delete(node)
    db.flush()


def _med_item(m: Medication) -> dict[str, Any]:
    """时间线里的一条用药明细。"""
    return {
        "id": m.id,
        "name": m.name,
        "spec": m.spec,
        "form": m.form,
        "dose": m.dose,
        "freq": m.freq,
        "days": m.days,
        "start_date": m.start_date.isoformat() if m.start_date else None,
        "end_date": m.end_date.isoformat() if m.end_date else None,
        "status": _eff_med_status(m),
        "source": m.source,
        "course_id": m.course_id,
    }


def _report_brief(db: Session, report_ids: Iterable[int]) -> dict[int, dict[str, Any]]:
    """一次取报告元信息 + 指标数/异常数（SQL2 + SQL4），避免 N+1。"""
    ids = sorted({rid for rid in report_ids if rid is not None})
    if not ids:
        return {}

    stats: dict[int, tuple[int, int]] = {}
    for row in db.execute(
        select(
            Observation.report_id,
            func.count(Observation.id),
            func.sum(case((Observation.flag.in_(["high", "low"]), 1), else_=0)),
        )
        .where(
            Observation.report_id.in_(ids),
            Observation.superseded_by_id.is_(None),
        )
        .group_by(Observation.report_id)
    ).all():
        stats[row[0]] = (int(row[1] or 0), int(row[2] or 0))

    summary_map: dict[int, list[dict[str, Any]]] = {rid: [] for rid in ids}
    # 用户体验5：时间线按指标名搜索——把每份报告的指标名一并带上（去重、截断），前端据此过滤
    item_names_map: dict[int, list[str]] = {rid: [] for rid in ids}
    for row in db.execute(
        select(Observation.report_id, Observation.item_name)
        .where(
            Observation.report_id.in_(ids),
            Observation.superseded_by_id.is_(None),
            Observation.item_name.is_not(None),
        )
        .order_by(Observation.id)
    ).all():
        names = item_names_map.setdefault(row[0], [])
        if row[1] and row[1] not in names:
            names.append(row[1])
    # v0.3.3 时间线异常胶囊：每份报告的高/低异常指标（名称 + 原文值 + 单位 + 方向），最多 6 条
    abnormal_items_map: dict[int, list[dict[str, Any]]] = {rid: [] for rid in ids}
    for row in db.execute(
        select(
            Observation.report_id,
            Observation.item_name,
            Observation.value_raw,
            Observation.unit,
            Observation.flag,
        )
        .where(
            Observation.report_id.in_(ids),
            Observation.superseded_by_id.is_(None),
            Observation.flag.in_(["high", "low"]),
        )
        .order_by(Observation.report_id, Observation.id)
    ).all():
        items = abnormal_items_map.setdefault(row[0], [])
        if len(items) < 6:
            items.append({"name": row[1], "value": row[2], "unit": row[3] or "", "flag": row[4]})
    summary_order = {"overall": 0, "abnormal": 1, "followup": 2}
    for row in db.execute(select(ReportSummary).where(ReportSummary.report_id.in_(ids))).scalars().all():
        summary_map[row.report_id].append({
            "id": row.id,
            "report_id": row.report_id,
            "summary_type": row.summary_type,
            "text": row.text,
            "source_page": row.source_page,
            "source_quote": row.source_quote,
            "model": row.model,
            "source": row.source,
            "confidence": row.confidence,
            "edited": row.edited,
            "created_at": row.created_at,
            "updated_at": row.updated_at,
        })
    for rows in summary_map.values():
        rows.sort(key=lambda item: (summary_order.get(item["summary_type"], 9), item["id"]))

    briefs: dict[int, dict[str, Any]] = {}
    for report in db.execute(select(Report).where(Report.id.in_(ids))).scalars().all():
        observation_count, abnormal_count = stats.get(report.id, (0, 0))
        briefs[report.id] = {
            "id": report.id,
            "report_type": report.report_type,
            "original_name": report.original_name,
            "report_date": report.report_date,
            "hospital": report.hospital,
            "page_count": report.page_count,
            "node_id": None,  # 由 query_nodes 按 report_id → node_id 回填
            "abnormal_count": abnormal_count,
            "observation_count": observation_count,
            "file_url": f"/api/reports/{report.id}/file",
            "summaries": summary_map.get(report.id, []),
            "item_names": item_names_map.get(report.id, []),
            "abnormal_items": abnormal_items_map.get(report.id, []),
        }
    return briefs


def _reverse_aggregate(db: Session, episodes: Iterable[TimelineNode]) -> dict[int, list[PointEvent]]:
    """SQL3：按 parent_episode_id 反向聚合段内节点（一次查询，非 N+1）。"""
    episode_ids = [ep.id for ep in episodes]
    if not episode_ids:
        return {}
    grouped: dict[int, list[PointEvent]] = {eid: [] for eid in episode_ids}
    children = (
        db.query(PointEvent)
        .filter(PointEvent.parent_episode_id.in_(episode_ids))
        .order_by(PointEvent.event_date.desc(), PointEvent.id.desc())
        .all()
    )
    for child in children:
        grouped.setdefault(child.parent_episode_id, []).append(child)
    return grouped


def _span_days(node: TimelineNode) -> int | None:
    """段跨度天数：ongoing 算到今天；ended_unknown / 缺日期为 None。"""
    if node.start_date is None:
        return None
    if node.end_status == "ongoing":
        return (date.today() - node.start_date).days
    if node.end_status == "ended_dated" and node.end_date is not None:
        return (node.end_date - node.start_date).days
    return None


def query_nodes(db: Session, filters: dict[str, Any] | None = None) -> list[TimelineNodeOut]:
    """一次查询返回两类节点 + 段内聚合 + 报告摘要 + file_url（design §6.2 SQL1–SQL4）。

    sort_key = event_date(point) / start_date(episode)，倒序，NULL 排最后，同键 id 倒序。
    计数以 report_id 去重；聚合/平铺不改变返回数据。
    """
    filters = filters or {}
    conditions: list[Any] = []

    member_id = filters.get("member_id")
    if member_id is not None:
        conditions.append(TimelineNode.member_id == member_id)
    node_kind = filters.get("node_kind")
    if node_kind:
        conditions.append(TimelineNode.node_kind == node_kind)
    # v0.3.0：统一主语是健康记录（一次生病 / 一次体检），record_kind 在内存里按统一口径过滤（见下）
    # event_type 仅保留兼容（旧调用方传入）；时间线主筛选不再暴露旧的 7 类 event_type。
    record_kind = filters.get("record_kind")
    event_type = filters.get("event_type")
    if event_type and not record_kind:
        conditions.append(
            and_(TimelineNode.node_kind == "point", TimelineNode.event_type == event_type)
        )
    episode_type = filters.get("episode_type")
    if episode_type:
        conditions.append(
            and_(TimelineNode.node_kind == "episode", TimelineNode.episode_type == episode_type)
        )
    node_id = filters.get("node_id")
    if node_id is not None:
        conditions.append(TimelineNode.id == node_id)

    date_from = filters.get("date_from")
    if date_from is not None:
        conditions.append(
            or_(
                and_(TimelineNode.node_kind == "point", TimelineNode.event_date >= date_from),
                and_(TimelineNode.node_kind == "episode", TimelineNode.start_date >= date_from),
            )
        )
    date_to = filters.get("date_to")
    if date_to is not None:
        conditions.append(
            or_(
                and_(TimelineNode.node_kind == "point", TimelineNode.event_date <= date_to),
                and_(TimelineNode.node_kind == "episode", TimelineNode.start_date <= date_to),
            )
        )

    limit = int(filters.get("limit") or 200)
    sort_key = func.coalesce(TimelineNode.event_date, TimelineNode.start_date)
    stmt = (
        select(TimelineNode)
        .where(*conditions)
        .order_by(sort_key.desc(), TimelineNode.id.desc())
        .limit(limit)
    )
    # v5.17：查询前同步「手动录入测量 → 体检节点」（幂等；覆盖历史数据与直接改库的情况）
    # v5.20：同时把历史「生长测量」(growth) 迁移为「体检」(checkup)
    try:
        sync_growth_nodes(db, filters.get("member_id"))
        try:
            from .medication import migrate_chronic_records, migrate_orphan_sick_medications
            migrate_orphan_sick_medications(db, filters.get("member_id"))
            # 方案 C：旧长期用药归到 chronic 健康记录下（幂等）
            migrate_chronic_records(db, filters.get("member_id"))
            from .reports_fixup import fixup_checkup_node_report_id
            fixup_checkup_node_report_id(db)
        except Exception:
            pass
        db.commit()
    except Exception:
        db.rollback()
    nodes = list(db.execute(stmt).scalars().all())

    # SQL3：段内报告节点独立于筛选条件取全，保证 node_kind=episode 时 reports 仍完整
    episodes = [n for n in nodes if n.node_kind == "episode"]
    children_by_parent = _reverse_aggregate(db, episodes)
    all_children = [child for children in children_by_parent.values() for child in children]

    # v0.3.0：主轴只保留「健康记录」= 健康记录节点（record_id 非空 / episode 段 / 体检时间点）
    # + 独立的旧手动节点（体温等）。子记录节点（用药 / 手术 / 挂在病程段或健康记录下的检查报告点）
    # 一律收进所属健康记录卡片，不占主轴——只按节点形态判定，避免依赖 record_id 残留成孤点。
    child_episode_ids = {n.id for n in nodes if n.node_kind == "episode"}

    # 带 report_id 的节点是“报告节点”，它若已挂在某条健康记录下（owner 记录的 timeline_node_id 指向它）
    # 就不再单独占主轴——否则一条体检记录会同时显示成「常规体检」+「体检报告记录」两张卡。
    from ..models import HealthRecord as _HealthRecord
    _hr_node_ids = {
        r.timeline_node_id
        for r in db.query(_HealthRecord).filter(_HealthRecord.timeline_node_id.is_not(None)).all()
    }

    def _is_main_node(n: TimelineNode) -> bool:
        if n.node_kind == "episode":
            return True
        # 子记录类型（用药 / 手术）一律是健康记录卡片里的子项，不占主轴。
        # 必须先判：create_procedure / attach_medication 派生节点时也会写 record_id=rec.id，
        # 不能让下面的 record_id 分支提前放行。
        if n.event_type in ("medication", "surgery"):
            return False
        # 报告节点若本身就是某条健康记录的主节点（record.timeline_node_id == n.id）→ 主轴保留，由记录卡片代表
        if n.id in _hr_node_ids:
            return True
        if n.record_id is not None and n.report_id is None:
            return True
        if n.node_kind == "point" and n.report_id is not None:
            # 报告节点但不是任何健康记录的主节点：挂在病程段下 / 挂在某条健康记录下（record_id 指向别的记录）→ 子记录
            if n.parent_episode_id in child_episode_ids:
                return False
            if n.record_id is not None:
                return False
        return True

    nodes = [n for n in nodes if _is_main_node(n)]
    report_ids = {n.report_id for n in nodes if n.report_id is not None}
    child_episode_ids = {n.id for n in nodes if n.node_kind == "episode"}
    children_by_parent = {eid: kids for eid, kids in children_by_parent.items() if eid in child_episode_ids}
    all_children = [child for kids in children_by_parent.values() for child in kids]
    # 段内报告节点（挂在病程段下的报告点）的简报也要取，供卡片「段内报告」展示
    report_ids |= {c.report_id for c in all_children if c.report_id is not None}
    briefs = _report_brief(db, report_ids)

    # v0.3.0：用药聚合（生病段内用药 + point 节点用药），以及按药名搜索用
    meds_by_node: dict[int, list[dict[str, Any]]] = {}
    meds_by_episode: dict[int, list[dict[str, Any]]] = {}
    med_names_by_node: dict[int, list[str]] = {}
    med_names_by_episode: dict[int, list[str]] = {}
    node_ids = [n.id for n in nodes]
    episode_ids_all = [n.id for n in nodes if n.node_kind == "episode"]
    if node_ids:
        for m in db.query(Medication).filter(Medication.timeline_node_id.in_(node_ids)).all():
            item = _med_item(m)
            meds_by_node.setdefault(m.timeline_node_id, []).append(item)
            if m.name:
                med_names_by_node.setdefault(m.timeline_node_id, []).append(m.name)
    if episode_ids_all:
        # 段内用药：通过 course.episode_id 关联，或用药节点 parent_episode_id 指向该段
        child_med_node_ids = [c.id for c in all_children if c.node_kind == "point"]
        for m in db.query(Medication).filter(Medication.timeline_node_id.in_(child_med_node_ids or [-1])).all():
            node_to_ep = {c.id: c.parent_episode_id for c in all_children if c.node_kind == "point"}
            ep_id = node_to_ep.get(m.timeline_node_id)
            if ep_id:
                meds_by_episode.setdefault(ep_id, []).append(_med_item(m))
                if m.name:
                    med_names_by_episode.setdefault(ep_id, []).append(m.name)
        for course in db.query(MedicationCourse).filter(MedicationCourse.episode_id.in_(episode_ids_all)).all():
            for m in db.query(Medication).filter(Medication.course_id == course.id).all():
                ep_id = course.episode_id
                existing_ids = {x["id"] for x in meds_by_episode.get(ep_id, [])}
                if m.id not in existing_ids:
                    meds_by_episode.setdefault(ep_id, []).append(_med_item(m))
                    if m.name:
                        med_names_by_episode.setdefault(ep_id, []).append(m.name)

    # v0.3.0：健康记录聚合（主轴节点 → 健康记录；子记录：手术 + 绑定 record 的用药）
    from ..models import HealthRecord, Procedure
    hr_by_node: dict[int, HealthRecord] = {}
    procs_by_record: dict[int, list[dict]] = {}
    meds_by_record: dict[int, list[dict]] = {}
    node_ids_all = [n.id for n in nodes]
    if node_ids_all:
        for hr in db.query(HealthRecord).filter(HealthRecord.timeline_node_id.in_(node_ids_all)).all():
            hr_by_node[hr.timeline_node_id] = hr
        hr_ids = [hr.id for hr in hr_by_node.values()]
        if hr_ids:
            for p in db.query(Procedure).filter(Procedure.record_id.in_(hr_ids)).all():
                procs_by_record.setdefault(p.record_id, []).append({
                    "id": p.id, "name": p.name,
                    "procedure_date": p.procedure_date.isoformat() if p.procedure_date else None,
                    "hospital": p.hospital, "approach": p.approach,
                })
            for m in db.query(Medication).filter(Medication.record_id.in_(hr_ids)).all():
                meds_by_record.setdefault(m.record_id, []).append(_med_item(m))

    # v0.3.0：统一记录类型（record_kind）与子类标签（tags）过滤。
    # 主轴只保留「健康记录」：有 HealthRecord 用其 kind（sick/checkup）；旧数据按节点形态归类
    # （episode / illness·hospitalization 段 → sick；其余 report/手动体检时间点 → checkup）。
    # 兼容：旧 event_type 过滤仍按原语义生效。
    def _record_kind(node: TimelineNode) -> str:
        hr = hr_by_node.get(node.id)
        if hr is not None:
            return hr.kind or "sick"
        if node.node_kind == "episode":
            # 方案 C：长期性疾病病程段（episode_type=other 且 ongoing 无结束日）→ chronic
            if node.episode_type == "other" and node.start_date is not None and node.end_status == "ongoing":
                return "chronic"
            return "sick"
        if node.event_type == "checkup":
            return "checkup"
        return "sick" if node.event_type in ("visit", "medication", "surgery", "lab", "imaging", "vaccine") else "checkup"

    def _node_tags(node: TimelineNode) -> set[str]:
        """节点具备的子类标签：住院 / 用药 / 手术 / 报告。"""
        tags: set[str] = set()
        hr = hr_by_node.get(node.id)
        if hr is not None and hr.is_hospitalized:
            tags.add("hospitalized")
        if node.node_kind == "episode" and node.episode_type == "hospitalization":
            tags.add("hospitalized")
        if meds_by_node.get(node.id) or meds_by_episode.get(node.id):
            tags.add("medication")
        if hr is not None and meds_by_record.get(hr.id):
            tags.add("medication")
        if procs_by_record.get(hr.id if hr is not None else -1):
            tags.add("procedure")
        if node.node_kind == "point" and node.event_type == "surgery":
            tags.add("procedure")
        if node.report_id is not None or any(c.report_id is not None for c in children_by_parent.get(node.id, [])):
            tags.add("report")
        return tags

    # 关键字搜索：q 命中标题/摘要/药名/指标名
    q = filters.get("q")
    if q:
        ql = str(q).strip().lower()
        def _hit(node: TimelineNode) -> bool:
            hay = [node.title or "", node.summary or "", node.location or ""]
            if node.node_kind == "point" and node.report_id is not None:
                b = briefs.get(node.report_id) or {}
                hay += [b.get("hospital") or "", b.get("original_name") or "", b.get("report_type") or ""]
                hay += [x for x in (b.get("item_names") or [])]
            hay += med_names_by_node.get(node.id, [])
            hay += med_names_by_episode.get(node.id, [])
            _hr = hr_by_node.get(node.id)
            if _hr is not None:
                hay += [_hr.title or "", _hr.symptoms or "", _hr.hospital or ""]
                hay += [x.get("name") or "" for x in procs_by_record.get(_hr.id, [])]
                hay += [m.get("name") or "" for m in meds_by_record.get(_hr.id, [])]
            return ql in " ".join(str(x) for x in hay).lower()
        nodes = [n for n in nodes if _hit(n)]

    # 统一筛选放在 q 之后：保证 q + record_kind + tags 叠加生效
    if record_kind in ("sick", "checkup", "chronic"):
        nodes = [n for n in nodes if _record_kind(n) == record_kind]
    tag_filter = filters.get("tags")
    if isinstance(tag_filter, str):
        tag_filter = [tag_filter]
    tag_filter = [t for t in (tag_filter or []) if t]
    if tag_filter:
        wanted = set(tag_filter)
        nodes = [n for n in nodes if wanted & _node_tags(n)]

    report_to_node: dict[int, int] = {}
    for item in nodes + all_children:
        if item.report_id is not None:
            report_to_node[item.report_id] = item.id
    for report_id, brief in briefs.items():
        brief["node_id"] = report_to_node.get(report_id)

    results: list[TimelineNodeOut] = []
    for node in nodes:
        payload: dict[str, Any] = {field: getattr(node, field) for field in _COMMON_FIELDS}
        hr = hr_by_node.get(node.id)
        payload["record_id"] = hr.id if hr is not None else None
        payload["record_kind"] = _record_kind(node)
        payload["tags"] = sorted(_node_tags(node))
        payload["is_hospitalized"] = bool(hr.is_hospitalized) if hr is not None else False
        # v0.3.1：住院属性（住院名称=生病标题；医院=hospital；结束为空=仍在住院）
        payload["hospital"] = (hr.hospital or "") if (hr is not None and hr.is_hospitalized) else ""
        payload["hospital_start_date"] = hr.hospital_start_date if (hr is not None and hr.is_hospitalized) else None
        payload["hospital_end_date"] = hr.hospital_end_date if (hr is not None and hr.is_hospitalized) else None
        payload["procedures"] = procs_by_record.get(hr.id, []) if hr is not None else []
        if node.node_kind == "point":
            payload.update({field: getattr(node, field) for field in _POINT_FIELDS})
            brief = dict(briefs[node.report_id]) if node.report_id in briefs else None
            payload["report"] = brief
            payload["observation_count"] = brief.get("observation_count", 0) if brief else 0
            payload["abnormal_count"] = brief.get("abnormal_count", 0) if brief else 0
            # U3：报告本身没有 report_date 时，节点日期取自 created_at，标记为待确认
            payload["date_uncertain"] = bool(
                brief is not None and brief.get("report_date") is None
            )
            p_meds = list(meds_by_node.get(node.id, []))
            if hr is not None:
                seen_p = {m["id"] for m in p_meds}
                for m in meds_by_record.get(hr.id, []):
                    if m["id"] not in seen_p:
                        p_meds.append(m)
                        seen_p.add(m["id"])
            payload["medications"] = p_meds
            payload["med_names"] = [m["name"] for m in p_meds if m.get("name")]
        else:
            payload.update({field: getattr(node, field) for field in _EPISODE_FIELDS})
            children = children_by_parent.get(node.id, [])
            distinct_report_ids = sorted({c.report_id for c in children if c.report_id is not None})
            report_items: list[dict[str, Any]] = []
            for child in children:
                if child.report_id is None or child.report_id not in briefs:
                    continue
                item = dict(briefs[child.report_id])
                item["node_event_date"] = child.event_date
                item["node_date_precision"] = child.date_precision
                report_items.append(item)
            payload["reports"] = report_items
            payload["report_count"] = len(distinct_report_ids)
            payload["abnormal_count"] = sum(
                briefs[rid]["abnormal_count"] for rid in distinct_report_ids if rid in briefs
            )
            payload["span_days"] = _span_days(node)
            payload["date_uncertain"] = False
            ep_meds = list(meds_by_episode.get(node.id, []))
            if hr is not None:
                extra = meds_by_record.get(hr.id, [])
                seen = {m["id"] for m in ep_meds}
                for m in extra:
                    if m["id"] not in seen:
                        ep_meds.append(m)
                        seen.add(m["id"])
            names = list(med_names_by_episode.get(node.id, []))
            for m in ep_meds:
                if m.get("name") and m["name"] not in names:
                    names.append(m["name"])
            payload["medications"] = ep_meds
            payload["med_names"] = names
        results.append(TimelineNodeOut(**payload))
    return results


def create_node(db: Session, payload: Any) -> TimelineNode:
    """创建手动节点：强制 source='manual'，不接受客户端传入 report_id。"""
    node_kind = payload.node_kind
    if node_kind not in NODE_KINDS:
        _fail("node_kind", f"必须是 {list(NODE_KINDS)} 之一")

    member_id = getattr(payload, "member_id", None)
    if member_id is None:
        _fail("member_id", "创建节点必须指定 member_id")
    if db.get(Member, member_id) is None:
        raise HTTPException(status_code=404, detail="成员不存在")
    common = dict(
        member_id=member_id,
        title=payload.title,
        summary=payload.summary or "",
        source="manual",
    )

    if node_kind == "point":
        node = PointEvent(
            **common,
            event_date=payload.event_date,
            date_precision=payload.date_precision or "day",
            event_type=payload.event_type,
            parent_episode_id=payload.parent_episode_id,
        )
    else:
        node = Episode(
            **common,
            start_date=payload.start_date,
            end_date=payload.end_date,
            start_precision=payload.start_precision or "day",
            end_precision=payload.end_precision or "day",
            end_status=payload.end_status,
            episode_type=payload.episode_type,
        )
        if payload.parent_episode_id is not None:
            _fail("parent_episode_id", "时间段节点不可归属到其他时间段")

    if getattr(payload, "report_id", None) is not None:
        _fail("report_id", "报告节点只能由报告入库链路生成")
    _check_parent_episode(db, getattr(payload, "parent_episode_id", None))
    validate_node(node)
    db.add(node)
    db.flush()
    db.refresh(node)
    return node


def update_node(db: Session, node_id: int, payload: Any) -> TimelineNode:
    """编辑节点（含归属变更）；所有字段可选，合并后做完整校验。"""
    node = db.get(TimelineNode, node_id)
    if node is None:
        raise HTTPException(status_code=404, detail="节点不存在")

    changes = payload.model_dump(exclude_unset=True)
    changes.pop("node_kind", None)
    changes.pop("source", None)
    changes.pop("report_id", None)

    if node.node_kind == "episode" and changes.get("parent_episode_id") is not None:
        _fail("parent_episode_id", "时间段节点不可归属到其他时间段")
    if node.node_kind == "point":
        for field in _EPISODE_FIELDS:
            if field in changes and changes[field] is not None:
                _fail(field, "时间点节点不得携带时间段专有字段")
    else:
        for field in _POINT_FIELDS:
            if field in changes and changes[field] is not None:
                _fail(field, "时间段节点不得携带时间点专有字段")

    for field, value in changes.items():
        if not hasattr(node, field):
            continue
        setattr(node, field, value)

    _check_parent_episode(db, getattr(node, "parent_episode_id", None))
    validate_node(node)
    node.updated_at = datetime.now()
    db.flush()
    db.refresh(node)
    return node


def delete_node(db: Session, node_id: int) -> None:
    """删除节点：报告节点禁删（409）；段删除由 FK SET NULL 让子节点回零散区。"""
    node = db.get(TimelineNode, node_id)
    if node is None:
        raise HTTPException(status_code=404, detail="节点不存在")
    if node.node_kind == "point" and node.report_id is not None:
        raise HTTPException(status_code=409, detail="报告节点不可单独删除，请删除对应报告")
    db.delete(node)
    db.flush()


def episode_candidates(db: Session, member_id: int, report_date: date) -> list[Episode]:
    """推荐覆盖 report_date 的时间段（含 ongoing；ended_unknown 按 U8 也参与）。"""
    return list(
        db.query(Episode)
        .filter(
            Episode.member_id == member_id,
            or_(Episode.start_date.is_(None), Episode.start_date <= report_date),
            or_(
                Episode.end_status == "ongoing",
                Episode.end_status == "ended_unknown",
                and_(Episode.end_status == "ended_dated", Episode.end_date >= report_date),
            ),
        )
        .order_by(Episode.start_date.desc(), Episode.id.desc())
        .all()
    )
