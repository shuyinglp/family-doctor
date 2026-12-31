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

from datetime import date
from typing import Any, Iterable

from sqlalchemy import and_, case, event, func, or_, select
from sqlalchemy.orm import Session

from ..db import engine as _app_engine
from ..models import HealthRecord, Medication, Member, Observation, Procedure, Report, ReportSummary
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

def _event_type_for_report(report_type: str | None) -> str:
    """把报告类型文本映射为合法的 point event_type（默认 lab）。"""
    normalized = (report_type or "").strip().lower()
    for keyword, event_type in _REPORT_TYPE_TO_EVENT_TYPE:
        if keyword in normalized:
            return event_type
    return "lab"


def ensure_report_node(db: Session, report: Report) -> HealthRecord | None:
    """DB-06：报告不再单独生成时间线节点，统一归属健康记录。

    - 报告已挂到健康记录（report.record_id）→ 把日期/机构同步回体检记录的 start_date 等；
    - 没挂（刚上传、还没选记录）→ 返回 None，等保存时建记录并关联 report.record_id。

    时间线日期只认报告正文确认的 report_date；为空时体检记录用 created_at 日期兜底
    （U3 日期待确认语义）。
    """
    rec = db.get(HealthRecord, report.record_id) if report.record_id else None
    if rec is None:
        return None
    if rec.kind == "checkup":
        if report.report_date is not None:
            rec.start_date = report.report_date
            rec.end_date = report.report_date
            rec.end_status = "ended_dated"
        if report.hospital and not (rec.hospital or "").strip():
            rec.hospital = report.hospital
    return rec


# v5.17：手动录入的测量（report_id 为空、指标为身高/体重/头围等）也应在时间线上有记录。
# DB-06：时间线唯一数据源是健康记录 —— 每个（成员, 测量日期）对应一条 checkup 健康记录。
_GROWTH_CODES = ("WEIGHT", "HEIGHT", "HEAD_CIRC")
_GROWTH_TITLE = "体检记录"


def _measure_summary_for(db: Session, member_id: int, measured: date | None) -> str:
    """用手动测量（同成员同日、report_id 空）拼「身高 / 体重 / 头围」摘要。"""
    if measured is None:
        return ""
    rows = (
        db.query(Observation)
        .filter(
            Observation.member_id == member_id,
            Observation.report_id.is_(None),
            Observation.superseded_by_id.is_(None),
            Observation.measured_at == measured,
            Observation.item_code.in_(_GROWTH_CODES),
            Observation.value_num.is_not(None),
        )
        .order_by(Observation.id)
        .all()
    )
    vals: dict[str, float] = {}
    for o in rows:
        vals.setdefault(o.item_code, o.value_num)
    parts = []
    if "HEIGHT" in vals:
        parts.append(f"身高 {vals['HEIGHT']:g} cm")
    if "WEIGHT" in vals:
        parts.append(f"体重 {vals['WEIGHT']:g} kg")
    if "HEAD_CIRC" in vals:
        parts.append(f"头围 {vals['HEAD_CIRC']:g} cm")
    return " · ".join(parts)


def sync_growth_nodes(db: Session, member_id: int | None = None, locations: dict[date, str] | None = None) -> None:
    """把「手动录入的测量数据」（report_id 为空）同步为 checkup 健康记录（幂等）。

    DB-06：健康记录是时间线唯一数据源 —— 每个（成员, 测量日期）对应一条 kind='checkup'
    的健康记录（start_date=end_date=测量日，hospital=地点）。数据被删/改后对应记录也同步移除
    （只清理「来源=手动测量」的记录：无报告、无用药、无手术、标题为体检记录）。
    """
    # v0.3.7：带 record_id 的手动测量已归属某条健康记录，不再按日期另建 checkup 节点
    q = db.query(Observation).filter(
        Observation.report_id.is_(None),
        Observation.record_id.is_(None),
        Observation.superseded_by_id.is_(None),
        Observation.item_code.in_(_GROWTH_CODES),
    )
    if member_id is not None:
        q = q.filter(Observation.member_id == member_id)
    rows = q.order_by(Observation.measured_at).all()
    days: set[tuple[int, date]] = set()
    for o in rows:
        if o.value_num is None or o.measured_at is None:
            continue
        days.add((o.member_id, o.measured_at))

    existing = db.query(HealthRecord).filter(HealthRecord.kind == "checkup")
    if member_id is not None:
        existing = existing.filter(HealthRecord.member_id == member_id)
    by_key: dict[tuple[int, date], HealthRecord] = {}
    for rec in existing.all():
        if rec.start_date is None:
            continue
        by_key.setdefault((rec.member_id, rec.start_date), rec)

    loc_map = locations or {}
    for key in days:
        rec = by_key.get(key)
        loc = loc_map.get(key[1], "")
        if rec is None:
            rec = HealthRecord(
                member_id=key[0], kind="checkup", title=_GROWTH_TITLE,
                symptoms="", hospital=loc, start_date=key[1], end_date=key[1],
                end_status="ended_dated", is_hospitalized=False, source="auto",
            )
            db.add(rec)
            by_key[key] = rec
        elif loc and not (rec.hospital or "").strip():
            rec.hospital = loc
    # 测量已删的体检记录清理掉（只清无任何子记录、且不是用户手工建的）
    for key, rec in by_key.items():
        if key in days:
            continue
        if rec.source == "manual" or rec.title_locked:
            continue
        if (rec.hospital or "").strip() != "" and not loc_map:
            # 有地点（用户口述过）的记录保留，避免误删
            continue
        has_children = (
            db.query(Report.id).filter(Report.record_id == rec.id).first() is not None
            or db.query(Medication.id).filter(Medication.record_id == rec.id).first() is not None
            or db.query(Procedure.id).filter(Procedure.record_id == rec.id).first() is not None
        )
        if not has_children:
            db.delete(rec)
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
        "record_id": m.record_id,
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


def _span_days_record(rec: HealthRecord) -> int | None:
    """段跨度天数（按健康记录）：ongoing 算到今天；ended_unknown / 缺日期为 None。"""
    if rec.start_date is None:
        return None
    if rec.end_status == "ongoing":
        return (date.today() - rec.start_date).days
    if rec.end_status == "ended_dated" and rec.end_date is not None:
        return (rec.end_date - rec.start_date).days
    return None


def _node_kind_of(rec: HealthRecord) -> str:
    """健康记录 → 节点形态：体检(checkup)恒为时间点；生病/长期疾病为时间段。"""
    return "point" if rec.kind == "checkup" else "episode"


def _event_type_of_record(rec: HealthRecord, report: Report | None) -> str:
    if rec.kind == "checkup":
        return "checkup"
    if rec.kind == "chronic":
        return "chronic"
    # 生病：报告/就诊之类默认按 visit 展示（兼容旧 event_type 查询）
    if report is not None and report.report_type:
        et = _event_type_for_report(report.report_type)
        return et if et in ("lab", "imaging", "visit", "surgery") else "visit"
    return "visit"


def _episode_type_of(rec: HealthRecord) -> str:
    if rec.kind == "chronic":
        return "other"
    if rec.kind == "sick" and rec.is_hospitalized:
        return "hospitalization"
    return "illness"


def _records_query(db: Session, filters: dict[str, Any]):
    """按过滤条件取 HealthRecord 查询对象（query_nodes / query_total 共用，保证口径一致）。"""
    q_stmt = db.query(HealthRecord)
    member_id = filters.get("member_id")
    if member_id is not None:
        q_stmt = q_stmt.filter(HealthRecord.member_id == member_id)
    node_id = filters.get("node_id")
    if node_id is not None:
        q_stmt = q_stmt.filter(HealthRecord.id == node_id)
    date_from = filters.get("date_from")
    if date_from is not None:
        q_stmt = q_stmt.filter(HealthRecord.start_date >= date_from)
    date_to = filters.get("date_to")
    if date_to is not None:
        q_stmt = q_stmt.filter(HealthRecord.start_date <= date_to)
    record_kind = filters.get("record_kind")
    if record_kind in ("sick", "checkup", "chronic"):
        q_stmt = q_stmt.filter(HealthRecord.kind == record_kind)
    return q_stmt


def query_total(db: Session, filters: dict[str, Any] | None = None) -> int:
    """时间线节点总数（与 query_nodes 同口径，不受 limit 截断）。"""
    filters = filters or {}
    return int(_records_query(db, filters).count())


def query_nodes(db: Session, filters: dict[str, Any] | None = None) -> list[TimelineNodeOut]:
    """健康时间线（DB-06 阶段 A）：**以 HealthRecord 为唯一数据源**。

    - 一次常规体检（checkup）→ 时间点（node_kind='point'，event_date=start_date，event_type='checkup'）
    - 一次生病（sick）/ 长期疾病（chronic）→ 时间段（node_kind='episode'，start_date/end_date/end_status）
    - 子记录（报告/用药/手术）通过 record_id 归属健康记录，收进记录卡片，不占主轴。
    返回契约（TimelineNodeOut）保持不变，旧 timeline_nodes 表不再参与查询。
    """
    filters = filters or {}

    # 过滤条件统一走 _records_query（与 query_total 同口径）：member_id / node_id / date_from / date_to / record_kind
    q_stmt = _records_query(db, filters)
    record_kind = filters.get("record_kind")
    limit = int(filters.get("limit") or 200)
    records = list(
        q_stmt.order_by(
            func.coalesce(HealthRecord.start_date, HealthRecord.created_at).desc(),
            HealthRecord.id.desc(),
        ).limit(limit).all()
    )

    rec_ids = [r.id for r in records]
    reports_by_rec: dict[int, list[Report]] = {}
    meds_by_rec: dict[int, list[dict[str, Any]]] = {}
    procs_by_rec: dict[int, list[dict[str, Any]]] = {}
    meas_by_rec: dict[int, list[dict[str, Any]]] = {}
    if rec_ids:
        # v0.3.7：体检测量按外键 `record_id` 归属健康记录（不再按日期区间猜，避免区间重叠时串记录）。
        # 兜底：旧数据（record_id 为空）仍按历史规则认领——checkup 同成员同日期、sick 区间内；
        # chronic 不认领（无测量入口，且「开始日→至今」会吸走生病记录的测量）。
        member_ids = {r.member_id for r in records}
        manual_obs = (
            db.query(Observation)
            .filter(
                Observation.member_id.in_(member_ids),
                Observation.report_id.is_(None),
                Observation.superseded_by_id.is_(None),
                Observation.measured_at.is_not(None),
            )
            .order_by(Observation.measured_at.desc(), Observation.id)
            .all()
        )
        obs_by_member: dict[int, list[Observation]] = {}
        obs_by_record: dict[int, list[Observation]] = {}
        for o in manual_obs:
            if o.record_id is not None:
                obs_by_record.setdefault(o.record_id, []).append(o)
            else:
                obs_by_member.setdefault(o.member_id, []).append(o)
        for rec in records:
            rows: list[Observation] = list(obs_by_record.get(rec.id, []))
            if rec.kind in ("checkup", "sick") and rec.start_date is not None:
                for o in obs_by_member.get(rec.member_id, []):
                    if o.measured_at is None:
                        continue
                    if rec.kind == "checkup":
                        if o.measured_at == rec.start_date:
                            rows.append(o)
                    else:
                        if o.measured_at >= rec.start_date and (rec.end_date is None or o.measured_at <= rec.end_date):
                            rows.append(o)
            if rows:
                seen: set[int] = set()
                uniq: list[Observation] = []
                for o in sorted(rows, key=lambda x: (x.measured_at, x.id), reverse=True):
                    if o.id in seen:
                        continue
                    seen.add(o.id)
                    uniq.append(o)
                meas_by_rec[rec.id] = [
                    {
                        "id": o.id, "item_code": o.item_code, "item_name": o.item_name,
                        "value_raw": o.value_raw, "value_num": o.value_num, "unit": o.unit,
                        "flag": o.flag, "measured_at": o.measured_at.isoformat() if o.measured_at else None,
                    }
                    for o in uniq
                ]
    if rec_ids:
        for rep in db.query(Report).filter(Report.record_id.in_(rec_ids)).order_by(Report.id).all():
            reports_by_rec.setdefault(rep.record_id, []).append(rep)
        for m in db.query(Medication).filter(Medication.record_id.in_(rec_ids)).order_by(Medication.id).all():
            meds_by_rec.setdefault(m.record_id, []).append(_med_item(m))
        for p in db.query(Procedure).filter(Procedure.record_id.in_(rec_ids)).order_by(Procedure.id).all():
            procs_by_rec.setdefault(p.record_id, []).append({
                "id": p.id, "name": p.name,
                "procedure_date": p.procedure_date.isoformat() if p.procedure_date else None,
                "hospital": p.hospital, "approach": p.approach,
            })
    briefs = _report_brief(db, [r.id for reps in reports_by_rec.values() for r in reps])
    # 报告节点的 node_id：DB-06 起节点就是健康记录本身，报告所属记录即其 node_id
    for reps in reports_by_rec.values():
        for rp in reps:
            if rp.id in briefs and rp.record_id is not None:
                briefs[rp.id]["node_id"] = rp.record_id
    obs_counts: dict[int, int] = {}
    if reports_by_rec:
        for rec in records:
            reps = reports_by_rec.get(rec.id) or []
            obs_counts[rec.id] = sum((briefs.get(rp.id) or {}).get("observation_count", 0) for rp in reps)

    out: list[TimelineNodeOut] = []
    q = filters.get("q")
    ql = str(q).strip().lower() if q else ""
    tag_filter = filters.get("tags")
    if isinstance(tag_filter, str):
        tag_filter = [tag_filter]
    wanted_tags = set(t for t in (tag_filter or []) if t)
    event_type = filters.get("event_type")
    episode_type = filters.get("episode_type")

    for rec in records:
        kind = rec.kind or "sick"
        if record_kind in ("sick", "checkup", "chronic") and kind != record_kind:
            continue
        nkind = _node_kind_of(rec)
        if filters.get("node_kind") and nkind != filters["node_kind"]:
            continue
        reps = reports_by_rec.get(rec.id) or []
        rep_briefs = [(r, briefs.get(r.id)) for r in reps if r.id in briefs]
        meds = meds_by_rec.get(rec.id, [])
        procs = procs_by_rec.get(rec.id, [])
        primary = rep_briefs[0][1] if rep_briefs else None
        et = _event_type_of_record(rec, reps[0] if reps else None)
        if event_type and et != event_type:
            continue
        ept = _episode_type_of(rec)
        if episode_type and ept != episode_type:
            continue

        title = rec.title or rec.symptoms or ("常规体检" if kind == "checkup" else "生病")
        summary = rec.symptoms or ""
        if kind == "checkup":
            msum = _measure_summary_for(db, rec.member_id, rec.start_date)
            if msum:
                summary = msum
            elif primary is not None:
                cnt = (primary or {}).get("observation_count") or 0
                if cnt:
                    summary = f"{cnt} 项指标"
        location = rec.hospital or ""
        report_items = []
        for rp, b in rep_briefs:
            if b is None:
                continue
            item = dict(b)
            item["node_event_date"] = rp.report_date or rec.start_date
            item["node_date_precision"] = "day"
            report_items.append(item)

        tags: set[str] = set()
        if rec.is_hospitalized and kind == "sick":
            tags.add("hospitalized")
        if meds:
            tags.add("medication")
        if procs:
            tags.add("procedure")
        if report_items:
            tags.add("report")
        if wanted_tags and not (wanted_tags & tags):
            continue
        if ql:
            hay = [title, summary, location, rec.symptoms or ""]
            hay += [m.get("name") or "" for m in meds]
            hay += [p.get("name") or "" for p in procs]
            for b in report_items:
                hay += [b.get("hospital") or "", b.get("original_name") or "", b.get("report_type") or ""]
                hay += [x for x in (b.get("item_names") or [])]
            if ql not in " ".join(str(x) for x in hay).lower():
                continue

        payload: dict[str, Any] = {
            "id": rec.id,
            "node_kind": nkind,
            "member_id": rec.member_id,
            "title": title,
            "summary": summary,
            "location": location,
            "source": rec.source or "manual",
            "created_at": rec.created_at,
            "record_id": rec.id,
            "record_kind": kind if kind in ("sick", "checkup", "chronic") else "sick",
            "tags": sorted(tags),
            "is_hospitalized": bool(rec.is_hospitalized) if kind == "sick" else False,
            "hospital": (rec.hospital or "") if (kind == "sick" and rec.is_hospitalized) else "",
            "hospital_start_date": rec.hospital_start_date if (kind == "sick" and rec.is_hospitalized) else None,
            "hospital_end_date": rec.hospital_end_date if (kind == "sick" and rec.is_hospitalized) else None,
            "procedures": procs,
            "medications": meds,
            "med_names": [m["name"] for m in meds if m.get("name")],
            "measurements": meas_by_rec.get(rec.id, []),
        }
        if nkind == "point":
            payload.update({
                "event_date": rec.start_date,
                "date_precision": "day",
                "event_type": et,
                "report_id": (rep_briefs[0][0].id if rep_briefs else None),
                "parent_episode_id": None,
                "report": primary,
                "observation_count": obs_counts.get(rec.id, 0),
                "abnormal_count": sum((b or {}).get("abnormal_count", 0) for _, b in rep_briefs),
                "date_uncertain": bool(primary is not None and primary.get("report_date") is None),
            })
        else:
            payload.update({
                "start_date": rec.start_date,
                "end_date": rec.end_date,
                "start_precision": "day",
                "end_precision": "day",
                "end_status": rec.end_status or "ongoing",
                "episode_type": ept,
                "span_days": _span_days_record(rec),
                "report_count": len({it["id"] for it in report_items}),
                "reports": report_items,
                "report_id": None,
                "abnormal_count": sum(it.get("abnormal_count", 0) for it in report_items),
                "date_uncertain": False,
            })
        out.append(TimelineNodeOut(**payload))
    return out


def episode_candidates(db: Session, member_id: int, report_date: date) -> list[HealthRecord]:
    """推荐覆盖 report_date 的健康记录（生病/长期疾病，含 ongoing 与 ended_unknown）。"""
    return list(
        db.query(HealthRecord)
        .filter(
            HealthRecord.member_id == member_id,
            HealthRecord.kind.in_(("sick", "chronic")),
            or_(HealthRecord.start_date.is_(None), HealthRecord.start_date <= report_date),
            or_(
                HealthRecord.end_status == "ongoing",
                HealthRecord.end_status == "ended_unknown",
                and_(HealthRecord.end_status == "ended_dated", HealthRecord.end_date >= report_date),
            ),
        )
        .order_by(HealthRecord.start_date.desc(), HealthRecord.id.desc())
        .all()
    )
