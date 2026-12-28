"""健康记录服务（HealthRecord，v0.3.0 架构定稿）。

唯一一等实体：健康记录 = 一次生病(kind=sick) 或 一次常规体检(kind=checkup)。
子记录：检测报告(Report.record_id) / 用药(Medication.record_id) / 手术(Procedure.record_id)。
时间线主轴只显示健康记录对应的节点（Episode / 体检点），子记录展开可见、不占主轴。

约定：
  - 生病健康记录 → 时间线 Episode(episode_type=illness/hospitalization 由 is_hospitalized 决定, end_status)
  - 体检健康记录 → 时间线 PointEvent(event_type=checkup, report_id 可空)
  - 子记录（检测/用药/手术）先建「子节点」挂在段内（parent_episode_id）或体检点下；
    用药另保留旧 MedicationCourse 关联（兼容旧接口）。
"""

from __future__ import annotations

from datetime import date, datetime

from fastapi import HTTPException
from sqlalchemy import or_
from sqlalchemy.orm import Session

from ..models import (
    Episode,
    HealthRecord,
    Medication,
    MedicationCourse,
    Member,
    PointEvent,
    Procedure,
    Report,
    TimelineNode,
)

HR_KINDS = ("sick", "checkup", "chronic")  # chronic = 长期性疾病（方案 C）

from .medication import effective_status as _eff_med_status  # noqa: E402  v0.3.1 用药状态按日期推导


def _to_date(raw) -> date | None:
    if raw is None or raw == "":
        return None
    if isinstance(raw, date) and not isinstance(raw, datetime):
        return raw
    try:
        return datetime.strptime(str(raw)[:10], "%Y-%m-%d").date()
    except Exception:
        return None


def _check_member(db: Session, member_id: int) -> Member:
    m = db.get(Member, member_id)
    if m is None:
        raise HTTPException(status_code=404, detail="成员不存在")
    return m


def _validate_dates(start: date | None, end: date | None) -> None:
    """健康记录日期校验：开始/结束日期都不能晚于今天；结束日期不能早于开始日期。"""
    today = date.today()
    if start is not None and start > today:
        raise HTTPException(status_code=422, detail="开始日期不能晚于今天")
    if end is not None and end > today:
        raise HTTPException(status_code=422, detail="结束日期不能晚于今天")
    if start is not None and end is not None and end < start:
        raise HTTPException(status_code=422, detail="结束日期不能早于开始日期")


def _validate_hospitalization(hospitalized: bool, hospital: str, hospital_start: date | None,
                              hospital_end: date | None) -> None:
    """住院字段校验（v0.3.1）：勾选住院后，医院与住院开始日期必填；
    住院开始/结束日期都不能晚于今天；住院结束不能早于开始。"""
    if not hospitalized:
        return
    if not (hospital or "").strip():
        raise HTTPException(status_code=422, detail="勾选了住院，请填写医院名称")
    if hospital_start is None:
        raise HTTPException(status_code=422, detail="勾选了住院，请填写住院开始日期")
    today = date.today()
    if hospital_start > today:
        raise HTTPException(status_code=422, detail="住院开始日期不能晚于今天")
    if hospital_end is not None:
        if hospital_end > today:
            raise HTTPException(status_code=422, detail="住院结束日期不能晚于今天")
        if hospital_end < hospital_start:
            raise HTTPException(status_code=422, detail="住院结束日期不能早于住院开始日期")


def _hospitalization_dict(rec: HealthRecord) -> dict:
    """住院信息（v0.3.1）：未住院时全部为空/False，方便各处直接输出。"""
    if not rec.is_hospitalized:
        return {"is_hospitalized": False, "hospital": "", "hospital_start_date": None, "hospital_end_date": None,
                "hospital_status": None}
    if rec.hospital_end_date is not None:
        status = "ended"
    elif rec.hospital_end_date is None:
        status = "ongoing"
    return {
        "is_hospitalized": True,
        "hospital": rec.hospital or "",
        "hospital_start_date": rec.hospital_start_date.isoformat() if rec.hospital_start_date else None,
        "hospital_end_date": rec.hospital_end_date.isoformat() if rec.hospital_end_date else None,
        "hospital_status": status,
    }


# 兼容旧的导入：健康记录与用药不单独存在规则一致
from ..models import MedicationCourse as _MC  # noqa: E402

# ─────────────────────────── 健康记录 CRUD ───────────────────────────

def create_record(db: Session, payload) -> HealthRecord:
    """新建一条健康记录（一次生病 / 一次体检 / 长期性疾病），并派生时间线主轴节点。"""
    kind = (getattr(payload, "kind", None) or "sick").strip()
    if kind not in HR_KINDS:
        raise HTTPException(status_code=422, detail=f"kind: 必须是 {list(HR_KINDS)} 之一")
    _check_member(db, payload.member_id)
    title = (getattr(payload, "title", "") or "").strip()
    if kind == "sick" and not title:
        title = (getattr(payload, "symptoms", "") or "").strip()
    if kind == "checkup" and not title:
        title = "常规体检"
    if kind == "chronic" and not title:
        raise HTTPException(status_code=422, detail="title: 长期性疾病名必填（如 高血压 / 糖尿病）")
    start = _to_date(getattr(payload, "start_date", None)) or date.today()
    end = _to_date(getattr(payload, "end_date", None))
    _validate_dates(start, end)
    if kind == "chronic":
        # 长期性疾病：一直进行中，不设结束日期
        end = None
    if kind in ("sick", "checkup"):
        # 有结束日期 = 已结束（ended_dated），无结束日期 = 进行中（ongoing）
        status = "ended_dated" if (end is not None or kind == "checkup") else "ongoing"
    else:
        status = "ongoing"
    hospitalized = bool(getattr(payload, "is_hospitalized", False)) and kind == "sick"
    hospital = (getattr(payload, "hospital", "") or "").strip()
    symptoms = (getattr(payload, "symptoms", "") or "").strip()
    hospital_start = _to_date(getattr(payload, "hospital_start_date", None)) if hospitalized else None
    hospital_end = _to_date(getattr(payload, "hospital_end_date", None)) if hospitalized else None
    _validate_hospitalization(hospitalized, hospital, hospital_start, hospital_end)

    rec = HealthRecord(
        member_id=payload.member_id, kind=kind, title=title, symptoms=symptoms,
        hospital=hospital, start_date=start,
        end_date=(end if end else (start if kind == "checkup" else None)),
        end_status=status, is_hospitalized=hospitalized,
        hospital_start_date=hospital_start, hospital_end_date=hospital_end, source="manual",
    )
    db.add(rec)
    db.flush()

    node = _ensure_record_node(db, rec, start)
    rec.timeline_node_id = node.id
    db.flush()
    return rec


def _ensure_record_node(db: Session, rec: HealthRecord, event_date: date | None = None) -> TimelineNode:
    """健康记录 → 时间线主轴节点（幂等）：生病=病程段 Episode；体检=体检点 PointEvent。"""
    if rec.timeline_node_id is not None:
        node = db.get(TimelineNode, rec.timeline_node_id)
        if node is not None:
            _update_record_node(node, rec)
            return node
    start = event_date or rec.start_date or date.today()
    if rec.kind == "chronic":
        # 方案 C：长期性疾病是进行中的病程段（episode_type=other 标记为长期）
        node = Episode(
            member_id=rec.member_id, title=rec.title or "长期性疾病",
            summary=rec.symptoms or "", location=rec.hospital or "",
            source="manual", start_date=start, start_precision="day",
            end_date=None, end_precision=None,
            end_status="ongoing", episode_type="other",
        )
        db.add(node)
        db.flush()
        node.record_id = rec.id
        return node
    if rec.kind == "checkup":
        node = PointEvent(
            member_id=rec.member_id, event_date=start, date_precision="day",
            event_type="checkup", title=rec.title or "常规体检",
            summary=rec.symptoms or "", location=rec.hospital or "",
            source="manual", report_id=None, parent_episode_id=None,
        )
        db.add(node)
        db.flush()
        node.record_id = rec.id
        return node
    node = Episode(
        member_id=rec.member_id, title=rec.title or rec.symptoms or "生病",
        summary=rec.symptoms or "", location=rec.hospital or "",
        source="manual", start_date=start, start_precision="day",
        end_date=rec.end_date, end_precision=("day" if rec.end_date else None),
        end_status=rec.end_status or "ongoing",
        episode_type=("hospitalization" if rec.is_hospitalized else "illness"),
    )
    db.add(node)
    db.flush()
    node.record_id = rec.id
    return node


def _update_record_node(node: TimelineNode, rec: HealthRecord) -> None:
    node.title = rec.title or rec.symptoms or node.title
    node.summary = rec.symptoms or node.summary
    node.location = rec.hospital or node.location
    if node.node_kind == "episode":
        if rec.start_date:
            node.start_date = rec.start_date
        if rec.kind == "chronic":
            # 长期性疾病：始终进行中、无结束日期、类型固定 other（不因编辑改成 illness/hospitalization）
            node.end_date = None
            node.end_status = "ongoing"
            node.episode_type = "other"
            return
        node.end_date = rec.end_date
        # 与时间线约束一致：ended_dated 必须有结束日期；日期为空时一律回到 ongoing，
        # 避免历史脏数据（已结束但无日期）在保存时触发 CHECK 约束 500。
        if rec.end_status == "ended_dated" and rec.end_date is None:
            node.end_status = "ongoing"
        else:
            node.end_status = rec.end_status or node.end_status
        node.episode_type = "hospitalization" if rec.is_hospitalized else "illness"


def update_record(db: Session, rec: HealthRecord, payload) -> HealthRecord:
    title_changed = False
    for field in ("title", "symptoms", "hospital"):
        v = getattr(payload, field, None)
        if v is not None:
            if field == "title" and (v or "").strip() and (v or "").strip() != (rec.title or "").strip():
                title_changed = True
            setattr(rec, field, v)
    if title_changed:
        # 用户手工改过标题 → 加锁，之后解析回填不再覆盖（用户起的名永远保留）
        rec.title_locked = True
    if getattr(payload, "start_date", None) is not None:
        rec.start_date = _to_date(payload.start_date)
    # 允许把结束日期清空（把“已结束”改回“进行中”）
    end_date_touched = "end_date" in getattr(payload, "__fields_set__", set())
    if end_date_touched:
        rec.end_date = _to_date(payload.end_date) if getattr(payload, "end_date", None) else None
    # 不填结束日期 = 进行中：状态由结束日期推导，不再需要单独勾选「已结束」。
    # 之前的 bug：勾了「已结束」但没填日期 → ended_dated + 空日期，触发时间线 CHECK 约束 500。
    if rec.kind in ("sick", "checkup"):
        # 生病/体检：结束日期有值=已结束，无值=进行中（不再依赖单独勾选「已结束」）
        rec.end_status = "ended_dated" if rec.end_date is not None else "ongoing"
    # 日期校验：开始/结束都不能晚于今天，结束不能早于开始（长期性疾病不设结束日期，仅校验开始日期）
    _validate_dates(rec.start_date, rec.end_date if rec.kind != "chronic" else None)
    # v0.3.1 住院属性：勾选住院 → 医院 + 住院开始日期必填，住院结束日期选填（空=仍在住院）
    fields_set = getattr(payload, "__fields_set__", set())
    if "is_hospitalized" in fields_set and getattr(payload, "is_hospitalized", None) is not None:
        rec.is_hospitalized = bool(payload.is_hospitalized)
    if "hospital_start_date" in fields_set:
        rec.hospital_start_date = _to_date(payload.hospital_start_date) if getattr(payload, "hospital_start_date", None) else None
    if "hospital_end_date" in fields_set:
        rec.hospital_end_date = _to_date(payload.hospital_end_date) if getattr(payload, "hospital_end_date", None) else None
    if rec.kind != "sick":
        # 只有生病记录才有住院属性
        rec.is_hospitalized = False
        rec.hospital_start_date = None
        rec.hospital_end_date = None
    elif not rec.is_hospitalized:
        # 取消住院 → 清掉住院起止
        rec.hospital_start_date = None
        rec.hospital_end_date = None
    else:
        _validate_hospitalization(True, rec.hospital, rec.hospital_start_date, rec.hospital_end_date)
    if rec.kind == "chronic":
        # 长期性疾病：不设结束日期，永远进行中
        rec.end_date = None
        rec.end_status = "ongoing"
        rec.is_hospitalized = False
    if rec.timeline_node_id is not None:
        node = db.get(TimelineNode, rec.timeline_node_id)
        if node is not None:
            _update_record_node(node, rec)
    db.flush()
    return rec


def delete_record(db: Session, rec: HealthRecord) -> None:
    """删除健康记录：保留子记录数据但解除关联？——按“删记录=删整条”处理（子记录级联）。"""
    db.query(Medication).filter(Medication.record_id == rec.id).update({"record_id": None})
    db.query(Report).filter(Report.record_id == rec.id).update({"record_id": None})
    db.query(Procedure).filter(Procedure.record_id == rec.id).delete()
    if rec.timeline_node_id is not None:
        node = db.get(TimelineNode, rec.timeline_node_id)
        if node is not None:
            # 子节点（挂段内的）一起删：只删 source=manual 的派生节点
            db.query(PointEvent).filter(PointEvent.parent_episode_id == rec.timeline_node_id).delete()
            db.delete(node)
    # 方案 C：删掉 chronic 记录时，它对应的旧 chronic course 也一并清掉（否则迁移每次会重建）
    if rec.kind == "chronic" and rec.legacy_course_id is not None:
        leftover = db.query(Medication).filter(Medication.record_id == rec.id).count()
        if leftover == 0:
            old = db.get(MedicationCourse, rec.legacy_course_id)
            if old is not None and old.kind == "chronic":
                db.delete(old)
    db.delete(rec)


def list_records(db: Session, member_id: int | None = None, kind: str | None = None, q: str | None = None) -> list[HealthRecord]:
    stmt = db.query(HealthRecord)
    if member_id is not None:
        stmt = stmt.filter(HealthRecord.member_id == member_id)
    if kind:
        stmt = stmt.filter(HealthRecord.kind == kind)
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.filter(or_(HealthRecord.title.ilike(like), HealthRecord.symptoms.ilike(like), HealthRecord.hospital.ilike(like)))
    return stmt.order_by(HealthRecord.start_date.desc().nullslast(), HealthRecord.id.desc()).all()


def build_health_records_context(db: Session, member_ids: list[int], name_map: dict[str, str]) -> list[dict]:
    """给问医生用的健康记录上下文（一次日常生病 / 一次常规体检，含子记录概要）。

    脱敏：成员用 name_map 里的代称（成员A/B/C），不带真实姓名。
    """
    if not member_ids:
        return []
    out: list[dict] = []
    for mid in member_ids:
        member = db.get(Member, mid)
        if member is None:
            continue
        label = name_map.get(member.name, member.name)
        rows = (
            db.query(HealthRecord)
            .filter(HealthRecord.member_id == mid)
            .order_by(HealthRecord.start_date.desc().nullslast(), HealthRecord.id.desc())
            .all()
        )
        if not rows:
            continue
        records = []
        for r in rows:
            meds = db.query(Medication).filter(Medication.record_id == r.id).all()
            procs = db.query(Procedure).filter(Procedure.record_id == r.id).all()
            report_count = db.query(Report).filter(Report.record_id == r.id).count()
            records.append({
                "kind": r.kind,  # sick=日常生病 / checkup=常规体检
                "title": r.title,
                "symptoms": r.symptoms,
                "hospital": r.hospital,
                "start_date": r.start_date.isoformat() if r.start_date else None,
                "end_date": r.end_date.isoformat() if r.end_date else None,
                "end_status": r.end_status,
                "is_hospitalized": bool(r.is_hospitalized),
                # v0.3.1：住院属性（住院名称=生病名称，医院=hospital；结束为空=仍在住院）
                "hospitalization": _hospitalization_dict(r),
                "report_count": report_count,
                "medications": [m.name for m in meds],
                "procedures": [p.name for p in procs],
            })
        out.append({"member": label, "records": records})
    return out


def record_detail(db: Session, rec: HealthRecord) -> dict:
    """健康记录 + 子记录（检测报告 / 用药 / 手术）。"""
    reports = db.query(Report).filter(Report.record_id == rec.id).order_by(Report.report_date.desc().nullslast(), Report.id.desc()).all()
    meds = db.query(Medication).filter(Medication.record_id == rec.id).order_by(Medication.id).all()
    procs = db.query(Procedure).filter(Procedure.record_id == rec.id).order_by(Procedure.procedure_date.desc().nullslast(), Procedure.id).all()
    return {
        "id": rec.id, "member_id": rec.member_id, "kind": rec.kind, "title": rec.title,
        "symptoms": rec.symptoms, "hospital": rec.hospital,
        "start_date": rec.start_date, "end_date": rec.end_date,
        "end_status": rec.end_status, "is_hospitalized": rec.is_hospitalized,
        "hospital_start_date": rec.hospital_start_date, "hospital_end_date": rec.hospital_end_date,
        "hospital_status": (_hospitalization_dict(rec)["hospital_status"]),
        "timeline_node_id": rec.timeline_node_id,
        "reports": [{"id": r.id, "report_type": r.report_type, "original_name": r.original_name,
                     "report_date": r.report_date, "hospital": r.hospital, "parse_status": r.parse_status} for r in reports],
        "medications": [{"id": m.id, "name": m.name, "spec": m.spec, "dose": m.dose, "freq": m.freq,
                         "days": m.days, "start_date": m.start_date,
                         "status": _eff_med_status(m),
                         "source": m.source,
                         "photo_hash": m.photo_hash} for m in meds],
        "procedures": [{"id": p.id, "name": p.name, "procedure_date": p.procedure_date, "hospital": p.hospital,
                        "approach": p.approach, "doctor": p.doctor, "note": p.note} for p in procs],
    }


# ─────────────────────────── 子记录：检测报告 / 手术 ───────────────────────────

def attach_report(db: Session, rec: HealthRecord, report_id: int) -> Report:
    rep = db.get(Report, report_id)
    if rep is None:
        raise HTTPException(status_code=404, detail="报告不存在")
    if rep.member_id != rec.member_id:
        raise HTTPException(status_code=422, detail="报告不属于该成员")
    rep.record_id = rec.id
    db.flush()
    return rep


def create_procedure(db: Session, rec: HealthRecord, payload) -> Procedure:
    name = (getattr(payload, "name", "") or "").strip()
    if not name:
        raise HTTPException(status_code=422, detail="手术名称必填")
    pdate = _to_date(getattr(payload, "procedure_date", None)) or rec.start_date
    # v0.3.1：手术日期与健康记录/住院/用药同一套规则——不能晚于今天
    if pdate is not None and pdate > date.today():
        raise HTTPException(status_code=422, detail="手术日期不能晚于今天")
    proc = Procedure(
        member_id=rec.member_id, record_id=rec.id, name=name, procedure_date=pdate,
        hospital=(getattr(payload, "hospital", "") or rec.hospital or "").strip(),
        approach=(getattr(payload, "approach", "") or "").strip(),
        doctor=(getattr(payload, "doctor", "") or "").strip(),
        note=(getattr(payload, "note", "") or "").strip(),
    )
    db.add(proc)
    db.flush()
    # 时间线：挂进生病段（子节点）；体检记录不挂手术
    if rec.kind == "sick" and rec.timeline_node_id is not None:
        node = PointEvent(
            member_id=rec.member_id, event_date=pdate or rec.start_date or date.today(),
            date_precision="day", event_type="surgery",
            title=f"手术 · {name}",
            summary=" · ".join([x for x in [proc.approach, proc.hospital] if x]) or "手术",
            source="manual", report_id=None,
            parent_episode_id=rec.timeline_node_id,
        )
        db.add(node)
        db.flush()
        node.record_id = rec.id
        proc.timeline_node_id = node.id
    db.flush()
    return proc


# ─────────────────────────── 子记录：用药（转为健康记录挂载） ───────────────────────────

def attach_medication(db: Session, rec: HealthRecord, med: Medication) -> Medication:
    """把用药挂到健康记录下（同时兼容旧 MedicationCourse 的 episode_id）。"""
    med.record_id = rec.id
    if rec.kind == "sick" and rec.timeline_node_id is not None:
        course = db.get(MedicationCourse, med.course_id) if med.course_id else None
        if course is not None and course.episode_id is None:
            course.episode_id = rec.timeline_node_id
        node = db.get(PointEvent, med.timeline_node_id) if med.timeline_node_id else None
        if node is not None:
            node.parent_episode_id = rec.timeline_node_id
    db.flush()
    return med
