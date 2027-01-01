import json
from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import ChatMessage, Member, Observation, Report
from ..schemas import VisitRequest
from ..services.ai import build_context
from ..services.llm import _parse_json, call_llm

router = APIRouter(prefix="/visit", tags=["visit"])

SYSTEM = """你是就诊准备助手。只基于提供的数据生成清单和问题，不诊断、不给治疗方案。
输出严格 JSON：{"questions":["建议问医生的问题"]}。问题要具体、简短，最多 6 条。"""

# v5.1：从「问医生」对话整理成就诊摘要（返回可直接给医生看的文字 + 问题清单）
DIGEST_SYSTEM = """你是家庭健康档案的就诊摘要助手。只基于提供的数据整理成一份可直接交给医生看的简明摘要，不新增诊断、不开处方、不编造。
要求：
1. 摘要按「基本信息 / 本次就诊关注的问题 / 相关异常指标及变化 / 既往病史与过敏手术 / 目前用药或自查复查情况 / 想问医生的问题」分点，适合打印一页纸。
2. 数值写清日期与参考区间状态（偏高/偏低/正常）；没有数据的项目写“档案中无记录”。
3. 只使用数据里出现的事实；对话里患者自述的症状可写“患者自述：…”。
输出严格 JSON：{"digest":"摘要全文（分点纯文本）","questions":["建议向医生提出的问题"],"department":""}"""


def _chronic_names(db: Session, member_id: int) -> list[str]:
    """v0.3.0 方案 C：慢性病以「长期性疾病」健康记录为准（HealthRecord kind=chronic）。"""
    from ..models import HealthRecord
    rows = (
        db.query(HealthRecord.title)
        .filter(HealthRecord.member_id == member_id, HealthRecord.kind == "chronic")
        .order_by(HealthRecord.id)
        .all()
    )
    return [t[0] for t in rows if t[0]]


def _surgery_names(db: Session, member_id: int) -> list[str]:
    """DB-01：手术史统一查健康记录的手术子记录（Procedure），不再读 members.past_surgeries。"""
    from ..models import Procedure
    rows = (
        db.query(Procedure.name)
        .filter(Procedure.member_id == member_id)
        .order_by(Procedure.id)
        .all()
    )
    return [r[0] for r in rows if r[0]]


def _normalize_questions(raw) -> list[str]:
    out: list[str] = []
    for q in raw or []:
        s = str(q or "").strip().lstrip("0123456789").lstrip(".、)） ").strip()
        s = s.lstrip("-•* ").strip()
        if s and len(s) >= 4 and s not in out:
            out.append(s[:120])
    return out


@router.get("/pack")
def visit_pack(member_id: int = Query(..., ge=1), db: Session = Depends(get_db)):
    """v0.3.8：就诊资料单确定性聚合（零 LLM、只读、报告为唯一事实源）。"""
    from ..services.visit_pack import build_visit_pack

    try:
        return build_visit_pack(db, member_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/prepare")
def prepare_visit(payload: VisitRequest, db: Session = Depends(get_db)):
    member = db.get(Member, payload.member_id)
    if member is None:
        raise HTTPException(status_code=404, detail="成员不存在")

    reports = (
        db.query(Report)
        .filter(Report.member_id == payload.member_id)
        .order_by(Report.report_date.desc(), Report.id.desc())
        .limit(20)
        .all()
    )
    abnormal = (
        db.query(Observation)
        .filter(
            Observation.member_id == payload.member_id,
            Observation.superseded_by_id.is_(None),
            Observation.flag.in_(["high", "low"]),
        )
        .order_by(Observation.measured_at.desc())
        .limit(12)
        .all()
    )

    context = build_context(db, [payload.member_id])
    fallback = [f"{o.item_name}结果为{o.value_raw}{o.unit}，是否需要复查" for o in abnormal[:5]]
    fallback += ["下次复查建议间隔多久"]
    try:
        user = json.dumps(
            {
                "department": payload.department,
                "abnormal": [o for o in context["observations"] if o["flag"] in {"high", "low"}][:12],
            },
            ensure_ascii=False,
        )
        raw, _ = call_llm(SYSTEM, user)
        data = _parse_json(raw)
        questions = _normalize_questions(data.get("questions", []))[:6] or fallback
    except Exception:
        questions = fallback

    # v5.1：来自对话「整理成就诊摘要」的补充问题放最前面，并与档案生成的去重
    extra = [] if payload.ignore_extra else _normalize_questions(payload.extra_questions)[:8]
    merged: list[str] = []
    for q in extra + questions:
        if q and q not in merged:
            merged.append(q)
    merged = merged[:10]

    # v0.3.0：当前用药（长期用药 + 正在进行的生病用药）——医生第一句常问“现在吃什么药”
    try:
        from ..models import HealthRecord, Medication
        from ..services.medication import effective_status
        meds = [
            m for m in (
                db.query(Medication)
                .filter(Medication.member_id == payload.member_id)
                .order_by(Medication.start_date.desc().nullslast(), Medication.id.desc())
                .all()
            )
            if effective_status(m) == "ongoing"
        ]
        medications = []
        for m in meds:
            c = db.get(HealthRecord, m.record_id) if m.record_id else None
            medications.append({
                "id": m.id, "name": m.name, "dose": m.dose, "freq": m.freq,
                "days": m.days,
                "start": m.start_date.isoformat() if m.start_date else None,
                "kind": c.kind if c else "",
                "course": (c.title or c.symptoms) if c else "",
            })
        # FR-MED-12：显式分成两组——长期用药（慢病）与进行中的生病用药
        long_term = [x for x in medications if x["kind"] == "chronic"]
        sick_now = [x for x in medications if x["kind"] != "chronic"]
    except Exception:
        medications = []
        long_term = []
        sick_now = []

    return {
        "member_name": member.name,
        "visit_date": (payload.visit_date or date.today() + timedelta(days=7)).isoformat(),
        "department": payload.department,
        "medications": medications,
        "long_term_medications": long_term,
        "sick_medications": sick_now,
        "reports": [
            {"id": r.id, "name": r.original_name, "type": r.report_type, "date": r.report_date.isoformat() if r.report_date else None}
            for r in reports
        ],
        "changes": [
            {"item": o.item_name, "value": o.value_raw, "unit": o.unit, "flag": o.flag, "date": o.measured_at.isoformat()}
            for o in abnormal
        ],
        "questions": merged,
        "from_chat": bool(extra),
    }


def _member_knowledge(db: Session, member_id: int) -> dict:
    from ..services.knowledge import build_knowledge_context

    return build_knowledge_context(db, [member_id])


@router.post("/digest")
def digest_from_chat(payload: VisitRequest, db: Session = Depends(get_db)):
    """v5.1：把「问医生」对话整理成一份给医生看的就诊摘要（就诊准备页可直接打印）。

    - 只读对话与档案，生成可编辑的摘要文本与问题清单，不写入/修改任何报告数据；
    - 模型不可用或返回格式错误时，用档案事实拼一份最简兜底摘要。
    """
    member = db.get(Member, payload.member_id)
    if member is None:
        raise HTTPException(status_code=404, detail="成员不存在")
    reports = (
        db.query(Report)
        .filter(Report.member_id == member.id)
        .order_by(Report.report_date.desc(), Report.id.desc())
        .limit(10)
        .all()
    )
    abnormal = (
        db.query(Observation)
        .filter(
            Observation.member_id == member.id,
            Observation.superseded_by_id.is_(None),
            Observation.flag.in_(["high", "low"]),
        )
        .order_by(Observation.measured_at.desc())
        .limit(12)
        .all()
    )
    # 对话素材：最近 8 条消息（把成员真名替换为“本人”）
    msgs = db.query(ChatMessage).order_by(ChatMessage.id.desc()).limit(8).all()[::-1]
    dialog = [{"role": m.role, "content": (m.content or "").replace(member.name, "本人")[:1500]} for m in msgs]
    summary_request = next((m.content for m in reversed(msgs) if m.role == "user" and any(k in (m.content or "") for k in ("摘要", "给医生"))), "")
    last_answer = ""
    try:
        row = db.query(ChatMessage).filter(ChatMessage.role == "assistant").order_by(ChatMessage.id.desc()).first()
        last_answer = (row.content or "") if row else ""
    except Exception:
        last_answer = ""

    knowledge = _member_knowledge(db, member.id)
    chronic_names = _chronic_names(db, member.id)
    surgery_names = _surgery_names(db, member.id)
    data: dict = {}
    try:
        user_payload = {
            "member": {
                "name": "本人", "relation": member.relation, "gender": member.gender,
                "birth_date": member.birth_date.isoformat() if member.birth_date else None,
                "allergies": member.allergies, "chronic_conditions": "、".join(chronic_names),
                "past_surgeries": "、".join(surgery_names),
            },
            "abnormal": [
                {"item": o.item_name, "value": o.value_raw, "unit": o.unit, "flag": o.flag,
                 "date": o.measured_at.isoformat(), "ref": o.ref_text}
                for o in abnormal
            ],
            "reports": [
                {"type": r.report_type, "name": r.original_name, "date": r.report_date.isoformat() if r.report_date else None}
                for r in reports
            ],
            "knowledge": knowledge,
            "department": payload.department,
            "dialog": dialog,
            "summary_request": (summary_request or "")[:300],
            "last_answer": last_answer[:3000],
        }
        raw, _ = call_llm(DIGEST_SYSTEM, json.dumps(user_payload, ensure_ascii=False))
        parsed = _parse_json(raw)
        if isinstance(parsed, dict) and parsed.get("digest"):
            data = parsed
    except Exception:
        data = {}

    digest = str(data.get("digest") or "").strip()
    questions = _normalize_questions(data.get("questions", []))[:6]
    department = str(data.get("department") or payload.department or "").strip()
    if not digest:
        # 本地兜底：用档案事实拼一份最简摘要
        lines = [f"【基本信息】{member.name} · {member.relation or '家庭成员'}"]
        if member.allergies:
            lines.append(f"过敏史：{member.allergies}")
        if chronic_names:
            lines.append(f"慢性病：{'、'.join(chronic_names)}")
        if surgery_names:
            lines.append(f"既往手术：{'、'.join(surgery_names)}")
        if abnormal:
            lines.append("【相关异常指标】")
            for o in abnormal[:10]:
                lines.append(f"- {o.measured_at.isoformat()} {o.item_name} {o.value_raw}{o.unit}（{'偏高' if o.flag == 'high' else '偏低'}，参考 {o.ref_text or '—'}）")
        if last_answer:
            lines.append("【最近一次问医生的结论】")
            lines.append(last_answer[:1200])
        if not questions:
            questions = [f"{o.item_name}结果为{o.value_raw}{o.unit}，是否需要复查" for o in abnormal[:4]]
        digest = "\n".join(lines)

    return {
        "member_name": member.name,
        "digest": digest,
        "questions": questions,
        "department": department,
        "from_chat": True,
    }
