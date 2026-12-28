"""用药记录服务（v0.3.0，FR-MED）。

核心约束（不可违背）：
  - **用药不单独存在**：每条 Medication 必须归属于一个 MedicationCourse
    （kind='sick' 生病事件 / 'chronic' 慢病长期用药）。没有归属 → 拒绝保存。
  - 时间线落位：
      * 长期用药（chronic）→ 开始日一个 PointEvent(event_type='medication')，
        标题「开始长期用药 · {药名}」，summary 带「长期」标记；幂等（不续期不重复）。
      * 生病期间用药（sick）→ 不单独占主轴；挂在对应病程段 Episode 内
        （PointEvent.parent_episode_id）或用当天 event_date 挂当天。
  - 记录口径：儿童（<14 岁）默认全记；成人默认选择性记（成员级可改）。
  - 拍照解析：本机 OCR（text_extract）→ 抽取药名/剂量/频次/疗程 → **只返回草稿，不落库**，
    确认后才 POST 保存。
"""

from __future__ import annotations

import json
import re
from datetime import date, datetime, timedelta

from fastapi import HTTPException
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from ..models import (
    Episode,
    HealthRecord,
    Medication,
    MedicationCourse,
    Member,
    PointEvent,
    TimelineNode,
)

COURSE_KINDS = ("sick", "chronic")
MED_STATUSES = ("ongoing", "finished", "stopped")
MED_SOURCES = ("prescription", "pharmacy", "manual")


# ─────────────────────────── v0.3.1：状态按日期推导（不再手动选） ───────────────────────────
def effective_status(med: Medication, today: date | None = None) -> str:
    """用药状态由日期推导（与住院同一套逻辑：填了结束日期 = 已结束，留空 = 仍在进行中）：

    - 填了结束日期（end_date 有值）→ 已用完（finished）；且 end_date ≤ 今天 才算（未来日期不会出现，写入时已校验）
    - 结束日期留空 → 在吃（ongoing）
    - 没填结束日期也没填开始日期 → 在吃
    - 历史手工标过「已停用」的保留 stopped（仅兼容旧数据；新流程不再产生）

    start_date / end_date 是**用药自己的日期**，不是生病的日期（两者可以不同）。
    中途停药：把结束日期改成停的那天即可。
    """
    if getattr(med, "status", None) == "stopped":
        return "stopped"
    end = getattr(med, "end_date", None)
    if end is None:
        return "ongoing"
    today = today or date.today()
    return "finished" if end <= today else "ongoing"

# 药名常见后缀（用于从 OCR 文本中截取药名片段）
_NAME_HINTS = (
    "片", "胶囊", "颗粒", "口服液", "糖浆", "混悬液", "混悬剂", "干混悬剂", "滴剂", "滴眼液",
    "喷雾剂", "吸入剂", "软膏", "乳膏", "凝胶", "注射液", "注射剂", "缓释片", "控释片",
    "肠溶片", "肠溶胶囊", "泡腾片", "含片", "贴剂", "栓", "散", "丸",
)


def _to_date(raw) -> date | None:
    if raw is None or raw == "":
        return None
    if isinstance(raw, date) and not isinstance(raw, datetime):
        return raw
    try:
        return datetime.strptime(str(raw)[:10], "%Y-%m-%d").date()
    except Exception:
        return None


def member_age_years(member: Member, today: date | None = None) -> int | None:
    if member.birth_date is None:
        return None
    today = today or date.today()
    years = today.year - member.birth_date.year
    if (today.month, today.day) < (member.birth_date.month, member.birth_date.day):
        years -= 1
    return max(years, 0)


# v0.3.0 定稿（2026-12-28）：取消「用药记录口径」——只要录入系统的用药，
# 智能医生上下文一律全带（不再按儿童/成人或成员设置做选择性过滤）。


# ─────────────────────────── 归属与查询 ───────────────────────────

def get_or_create_course(
    db: Session,
    member_id: int,
    kind: str,
    *,
    title: str = "",
    symptoms: str = "",
    start_date: date | None = None,
    end_date: date | None = None,
    episode_id: int | None = None,
    report_id: int | None = None,
    course_id: int | None = None,
) -> MedicationCourse:
    """按 id 取课程；或按（成员 + 类别 + 标题/慢病名）复用；否则新建。"""
    if course_id is not None:
        course = db.get(MedicationCourse, course_id)
        if course is None or course.member_id != member_id:
            raise HTTPException(status_code=404, detail="用药归属（生病/慢病）不存在")
        return course
    if kind not in COURSE_KINDS:
        raise HTTPException(status_code=422, detail=f"kind: 必须是 {list(COURSE_KINDS)} 之一")
    key = (title or symptoms or "").strip()
    if kind == "sick" and episode_id is not None:
        existing = (
            db.query(MedicationCourse)
            .filter(
                MedicationCourse.member_id == member_id,
                MedicationCourse.kind == "sick",
                MedicationCourse.episode_id == episode_id,
            )
            .first()
        )
        if existing:
            return existing
    if kind == "chronic" and key:
        existing = (
            db.query(MedicationCourse)
            .filter(
                MedicationCourse.member_id == member_id,
                MedicationCourse.kind == "chronic",
                MedicationCourse.chronic_key == key,
            )
            .first()
        )
        if existing:
            return existing
    if kind == "sick" and key and episode_id is None:
        # 同一次生病（同成员 + 同标题/症状）复用同一课程，避免“急性上呼吸道感染”出现多条
        existing = (
            db.query(MedicationCourse)
            .filter(
                MedicationCourse.member_id == member_id,
                MedicationCourse.kind == "sick",
                or_(MedicationCourse.title == title, MedicationCourse.symptoms == key)
                if title else MedicationCourse.symptoms == key,
            )
            .first()
        )
        if existing:
            return existing
    course = MedicationCourse(
        member_id=member_id,
        kind=kind,
        title=title or (key if kind == "chronic" else ""),
        symptoms=symptoms if kind == "sick" else "",
        chronic_key=key if kind == "chronic" else "",
        start_date=start_date,
        end_date=end_date,
        end_status="ongoing",
        episode_id=episode_id,
        report_id=report_id,
    )
    db.add(course)
    db.flush()
    return course


def course_medications(db: Session, course_id: int) -> list[Medication]:
    return (
        db.query(Medication)
        .filter(Medication.course_id == course_id)
        .order_by(Medication.id)
        .all()
    )


def list_medications(
    db: Session,
    member_id: int | None = None,
    course_id: int | None = None,
    status: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    q: str | None = None,
    limit: int = 200,
) -> list[Medication]:
    stmt = db.query(Medication).join(MedicationCourse, Medication.course_id == MedicationCourse.id)
    if member_id is not None:
        stmt = stmt.filter(Medication.member_id == member_id)
    if course_id is not None:
        stmt = stmt.filter(Medication.course_id == course_id)
    # v0.3.1：status 过滤改为按推导状态（effective_status），见 API 层；这里不再直接过滤
    if date_from is not None:
        stmt = stmt.filter(or_(Medication.start_date >= date_from, Medication.start_date.is_(None)))
    if date_to is not None:
        stmt = stmt.filter(Medication.start_date <= date_to)
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.filter(or_(Medication.name.ilike(like), Medication.note.ilike(like), MedicationCourse.title.ilike(like)))
    return stmt.order_by(Medication.start_date.desc().nullslast(), Medication.id.desc()).limit(min(max(limit, 1), 1000)).all()


def current_medications(db: Session, member_id: int) -> list[Medication]:
    """当前在用：按 effective_status 推导后仍为 ongoing 的药（日期内 + 无天数 + 未被手工停用）。"""
    rows = (
        db.query(Medication)
        .filter(Medication.member_id == member_id)
        .order_by(Medication.start_date.desc().nullslast(), Medication.id.desc())
        .all()
    )
    return [m for m in rows if effective_status(m) == "ongoing"]


# ─────────────────────────── 时间线落位 ───────────────────────────

def _sync_chronic_node(db: Session, med: Medication, course: MedicationCourse) -> PointEvent | None:
    """长期用药：在开始日落一个时间线点（幂等，不续期不重复）。"""
    event_date = med.start_date or course.start_date or date.today()
    existing = (
        db.query(PointEvent)
        .filter(
            PointEvent.member_id == med.member_id,
            PointEvent.event_type == "medication",
            PointEvent.report_id.is_(None),
            PointEvent.title == f"开始长期用药 · {med.name}",
        )
        .first()
    )
    summary = f"{med.dose or '—'} · {med.freq or '—'} · 长期 · 用于{course.title or course.chronic_key or '慢病'}"
    if existing is None:
        node = PointEvent(
            member_id=med.member_id,
            event_date=event_date,
            date_precision="day",
            event_type="medication",
            title=f"开始长期用药 · {med.name}",
            summary=summary,
            source="manual",
            report_id=None,
            parent_episode_id=None,
        )
        db.add(node)
        db.flush()
        return node
    existing.event_date = event_date
    existing.summary = summary
    return existing


def _ensure_sick_episode(db: Session, course: MedicationCourse, event_date: date) -> int | None:
    """生病期间用药必须有一个病程段可挂：没有就自动建一个「病程 · 进行中」时间段。

    - 优先复用 course.episode_id 指向的段；
    - 否则复用同成员、同标题、进行中且日期覆盖的段（幂等）；
    - 都没有 → 新建 Episode（illness / ongoing，start_date=event_date，标题=生病名或症状）。
    返回段 id（写回 course.episode_id）。
    """
    if course.episode_id is not None:
        ep = db.get(TimelineNode, course.episode_id)
        if ep is not None and ep.node_kind == "episode":
            return ep.id
    title = (course.title or course.symptoms or "生病").strip() or "生病"
    existing = (
        db.query(TimelineNode)
        .filter(
            TimelineNode.member_id == course.member_id,
            TimelineNode.node_kind == "episode",
            TimelineNode.episode_type == "illness",
            TimelineNode.title == title,
            TimelineNode.start_date <= event_date,
        )
        .order_by(TimelineNode.id.desc())
        .first()
    )
    if existing is None:
        ep = Episode(
            member_id=course.member_id,
            node_kind="episode",
            title=title,
            summary=(course.symptoms or ""),
            source="manual",
            start_date=event_date,
            start_precision="day",
            end_status="ongoing",
            episode_type="illness",
        )
        db.add(ep)
        db.flush()
        existing = ep
    course.episode_id = existing.id
    return existing.id


def _sync_sick_node(db: Session, med: Medication, course: MedicationCourse) -> PointEvent | None:
    """生病期间用药：挂在对应病程段内（没有段就自动建一个病程段，不占主轴）。"""
    event_date = med.start_date or course.start_date or date.today()
    in_episode = _ensure_sick_episode(db, course, event_date)
    existing = db.query(PointEvent).filter(PointEvent.id == med.timeline_node_id).first() if med.timeline_node_id else None
    title = f"用药 · {med.name}"
    summary = " · ".join([x for x in [med.dose, med.freq, (f"{med.days} 天" if med.days else ""), med.source] if x])
    if existing is None:
        node = PointEvent(
            member_id=med.member_id,
            event_date=event_date,
            date_precision="day",
            event_type="medication",
            title=title,
            summary=summary or course.title,
            source="manual",
            report_id=None,
            parent_episode_id=in_episode,
        )
        db.add(node)
        db.flush()
        return node
    existing.event_date = event_date
    existing.title = title
    existing.summary = summary or existing.summary
    existing.parent_episode_id = in_episode
    return existing


def sync_medication_node(db: Session, med: Medication) -> PointEvent | None:
    """按用药归属同步时间线节点，并把 node.id 写回 med.timeline_node_id。"""
    course = db.get(MedicationCourse, med.course_id)
    if course is None:
        return None
    if course.kind == "chronic":
        node = _sync_chronic_node(db, med, course)
    else:
        node = _sync_sick_node(db, med, course)
    if node is not None:
        med.timeline_node_id = node.id
    return node


def delete_medication_node(db: Session, med: Medication) -> None:
    """删除用药时同步删掉它独占的时间线节点（避免残留孤点）。"""
    if med.timeline_node_id is None:
        return
    others = db.query(func.count(Medication.id)).filter(
        Medication.timeline_node_id == med.timeline_node_id, Medication.id != med.id
    ).scalar()
    if not others:
        node = db.get(TimelineNode, med.timeline_node_id)
        if node is not None:
            db.delete(node)


# ─────────────────────────── 拍照解析（草稿） ───────────────────────────

# 本机规则：从 OCR 文本里粗提药名与剂量/频次/天数（没有模型时的兜底）
_DOSE_RE = re.compile(r"(\d+(?:\.\d+)?)\s*(ml|mL|毫升|mg|毫克|g|克|片|粒|袋|支|瓶|丸|滴)")
_FREQ_RE = re.compile(r"(每日|每天|一日)\s*(\d|[一二三四])\s*次|(\d)\s*次\s*/\s*日")
_DAYS_RE = re.compile(r"(?:疗程|连用|共|吃|服用)?\s*(\d{1,3})\s*天")
_NUMBER_CN = {"一": 1, "二": 2, "三": 3, "四": 4, "五": 5}


def _cn_to_int(ch: str) -> int | None:
    if ch.isdigit():
        return int(ch)
    return _NUMBER_CN.get(ch)


def parse_medication_text(text: str) -> list[dict]:
    """本机规则从 OCR/文本中抽药（兜底，无模型时也能用）。

    返回 [{name, spec, dose, freq, days, form, confidence, raw}]。
    """
    lines = [ln.strip() for ln in (text or "").splitlines() if ln.strip()]
    found: list[dict] = []
    seen: set[str] = set()
    for ln in lines:
        # 药名候选：命中剂型后缀的片段
        name = ""
        for h in _NAME_HINTS:
            m = re.search(r"([\u4e00-\u9fa5A-Za-z0-9·\-]{2,20}?" + h + r")", ln)
            if m:
                name = m.group(1)
                break
        if not name or name in seen:
            continue
        seen.add(name)
        rest = ln.replace(name, " ")
        dose = ""
        m = _DOSE_RE.search(ln)
        if m:
            dose = f"{m.group(1)}{m.group(2)}"
        freq = ""
        mf = _FREQ_RE.search(ln)
        if mf:
            if mf.group(2):
                n = _cn_to_int(mf.group(2))
                if n:
                    freq = f"每日 {n} 次"
            elif mf.group(3):
                freq = f"每日 {mf.group(3)} 次"
        days = None
        md = _DAYS_RE.search(ln)
        if md:
            try:
                days = int(md.group(1))
            except Exception:
                days = None
        form = next((h for h in ("干混悬剂", "混悬液", "口服液", "糖浆", "胶囊", "缓释片", "控释片", "肠溶片", "肠溶胶囊", "片", "颗粒", "滴剂", "软膏", "乳膏", "注射液", "喷雾剂", "泡腾片", "含片") if name.endswith(h)), "")
        conf = 0.6
        if dose and freq:
            conf = 0.8
        found.append({
            "name": name,
            "spec": "",
            "form": form,
            "dose": dose,
            "freq": freq,
            "days": days,
            "confidence": conf,
            "raw": ln[:200],
        })
    return found


_EXTRACT_SYSTEM = """你是药品处方/药盒照片的结构化助手。只从 OCR 文本中提取药物信息，不补充、不猜测、不诊断。
输出严格 JSON：{"medications":[{"name":"药名(通用名+规格，如 头孢克洛干混悬剂 0.125g)","spec":"","form":"剂型","dose":"单次剂量(如 1 袋/5ml)","freq":"频次(如 每日3次)","days":疗程天数整数或null,"confidence":0-1}],"warnings":["没读清的字段"]}
规则：
1. 只输出 JSON，不要 Markdown 代码块。
2. 药名以原文为准；OCR 不清时 confidence < 0.7 并写入 warnings。
3. 不提取姓名、证件号、电话等身份信息。
4. 没有药物时返回 {"medications":[],"warnings":["未识别到药物"]}。"""


def parse_medication_text_llm(text: str) -> list[dict]:
    """用已配置模型抽药（不可用/失败返回 []，由调用方回退本机规则）。"""
    try:
        from .llm import _parse_json, call_llm

        raw, _ = call_llm(_EXTRACT_SYSTEM, text[:12000], temperature=0)
        data = _parse_json(raw)
        items = data.get("medications", []) if isinstance(data, dict) else (data if isinstance(data, list) else [])
        out: list[dict] = []
        for it in items:
            if not isinstance(it, dict):
                continue
            name = str(it.get("name") or "").strip()
            if not name:
                continue
            days = it.get("days")
            try:
                days = int(days) if days not in (None, "") else None
            except Exception:
                days = None
            try:
                conf = float(it.get("confidence", 0.8))
            except Exception:
                conf = 0.8
            out.append({
                "name": name[:128],
                "spec": str(it.get("spec") or "")[:128],
                "form": str(it.get("form") or "")[:32],
                "dose": str(it.get("dose") or "")[:64],
                "freq": str(it.get("freq") or "")[:64],
                "days": days,
                "confidence": max(0.0, min(1.0, conf)),
                "raw": "",
            })
        return out
    except Exception:
        return []


def parse_uploaded_photo(relative_path: str) -> dict:
    """拍照解析：本机 OCR → 优先模型抽取 → 本机规则兜底。只返回草稿，不落库。"""
    from .text_extract import extract_text

    text, _pages = extract_text(relative_path)
    meds = parse_medication_text_llm(text) if text.strip() else []
    source = "llm" if meds else "rule"
    if not meds:
        meds = parse_medication_text(text)
    warnings = [m["name"] for m in meds if m.get("confidence", 0) < 0.7 or not m.get("dose") or not m.get("freq")]
    return {
        "text_preview": (text or "")[:600],
        "medications": meds,
        "warnings": warnings,
        "source": source,
    }


def build_medications_context(db: Session, member_ids: list[int], name_map: dict[str, str]) -> list[dict]:
    """给问医生用的用药上下文（脱敏：用成员代称，不带姓名）。

    每个成员：当前用药（进行中）+ 最近 8 条用药（含已停），带归属（生病/慢病）。
    """
    if not member_ids:
        return []
    out: list[dict] = []
    for mid in member_ids:
        member = db.get(Member, mid)
        if member is None:
            continue
        # name_map: 真实姓名 → 代称（成员A/B/C）；天然脱敏
        label = name_map.get(member.name, "")
        rows = (
            db.query(Medication)
            .filter(Medication.member_id == mid)
            .order_by(Medication.start_date.desc().nullslast(), Medication.id.desc())
            .limit(24)
            .all()
        )
        # v0.3.1：状态按日期推导（effective_status），在吃的排前面
        rows = sorted(rows, key=lambda m: (effective_status(m) != "ongoing",))
        items = []
        for m in rows:
            c = db.get(MedicationCourse, m.course_id)
            items.append({
                "name": m.name,
                "dose": m.dose,
                "freq": m.freq,
                "days": m.days,
                "start": m.start_date.isoformat() if m.start_date else None,
                "end": m.end_date.isoformat() if m.end_date else None,
                "status": effective_status(m),
                "kind": c.kind if c else "",
                "course": (c.title or c.symptoms) if c else "",
                # FR-MED-11：出处——处方/药店自购/手动，以及是否有拍照原图可追溯
                "source": m.source,
                "has_photo": bool(m.photo_hash),
            })
        if items:
            out.append({"member": label or member.name, "medications": items})
    return out


def migrate_orphan_sick_medications(db: Session, member_id: int | None = None) -> int:
    """历史数据迁移（一次性，幂等）：
    把「生病期间用药」里没有归属病程段（parent_episode_id 为空 / course.episode_id 为空）的记录，
    按 (成员, 生病标题) 聚合建/复用病程段并挂进去。返回迁移条数。
    """
    from sqlalchemy import and_

    courses = db.query(MedicationCourse).filter(MedicationCourse.kind == "sick")
    if member_id is not None:
        courses = courses.filter(MedicationCourse.member_id == member_id)
    moved = 0
    for course in courses.all():
        meds = db.query(Medication).filter(Medication.course_id == course.id).all()
        if not meds:
            continue
        for med in meds:
            if course.episode_id is not None:
                break
            event_date = med.start_date or course.start_date or date.today()
            ep_id = _ensure_sick_episode(db, course, event_date)
            node = db.get(PointEvent, med.timeline_node_id) if med.timeline_node_id else None
            if node is not None and node.parent_episode_id != ep_id:
                node.parent_episode_id = ep_id
                moved += 1
            elif node is None:
                # 没有节点的补一个（挂段内）
                n = PointEvent(
                    member_id=med.member_id, event_date=event_date, date_precision="day",
                    event_type="medication", title=f"用药 · {med.name}",
                    summary=" · ".join([x for x in [med.dose, med.freq, (f"{med.days} 天" if med.days else ""), med.source] if x]) or course.title,
                    source="manual", report_id=None, parent_episode_id=ep_id,
                )
                db.add(n)
                db.flush()
                med.timeline_node_id = n.id
                db.query(Medication).filter(Medication.id == med.id).update({"timeline_node_id": n.id})
                moved += 1
    return moved


def migrate_chronic_records(db: Session, member_id: int | None = None) -> int:
    """方案 C 迁移（幂等）：把旧「长期用药」(MedicationCourse.kind=chronic) 归到
    `HealthRecord(kind=chronic)` 健康记录下（一次慢病 = 一条健康记录，长期用药是它的子记录）。

    - 按 (成员, 慢病名) 找已有的 chronic 健康记录，没有就建一条（并派生「长期 / 持续中」病程段）；
    - 把该 course 下的所有用药 record_id 指向这条记录；
    - 旧的时间线长期用药点（开始长期用药 · X）作为子记录处理（不占主轴）。
    返回迁移的 course 数。
    """
    from .health_record import _ensure_record_node  # noqa: F401  (保持与健康记录服务一致)

    courses = db.query(MedicationCourse).filter(MedicationCourse.kind == "chronic")
    if member_id is not None:
        courses = courses.filter(MedicationCourse.member_id == member_id)
    moved = 0
    for course in courses.all():
        # 没有用药的空 chronic course 不建健康记录（避免删掉记录后迁移又凭空重建）
        if db.query(Medication).filter(Medication.course_id == course.id).count() == 0:
            continue
        name = (course.title or course.chronic_key or "").strip() or "长期性疾病"
        rec = (
            db.query(HealthRecord)
            .filter(
                HealthRecord.member_id == course.member_id,
                HealthRecord.kind == "chronic",
                HealthRecord.title == name,
            )
            .first()
        )
        if rec is None:
            rec = HealthRecord(
                member_id=course.member_id, kind="chronic", title=name,
                symptoms="", hospital="",
                start_date=course.start_date or date.today(),
                end_date=None, end_status="ongoing", is_hospitalized=False,
                source="manual", legacy_course_id=course.id,
            )
            db.add(rec)
            db.flush()
        if rec.timeline_node_id is None:
            node = _ensure_record_node(db, rec, rec.start_date)
            rec.timeline_node_id = node.id
            db.flush()
        elif rec.legacy_course_id is None:
            rec.legacy_course_id = course.id
        cnt = db.query(Medication).filter(Medication.course_id == course.id, Medication.record_id.is_(None)).update({"record_id": rec.id})
        if cnt:
            moved += 1
    if moved:
        db.flush()
    return moved
