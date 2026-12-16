import json
from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Member, Observation, Report
from ..schemas import VisitRequest
from ..services.ai import build_context
from ..services.llm import _parse_json, call_llm

router = APIRouter(prefix="/visit", tags=["visit"])

SYSTEM = """你是就诊准备助手。只基于提供的数据生成清单和问题，不诊断、不给治疗方案。
输出严格 JSON：{"questions":["建议问医生的问题"]}。问题要具体、简短，最多 6 条。"""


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
        questions = [str(q) for q in data.get("questions", []) if str(q).strip()][:6] or fallback
    except Exception:
        questions = fallback

    return {
        "member_name": member.name,
        "visit_date": (payload.visit_date or date.today() + timedelta(days=7)).isoformat(),
        "department": payload.department,
        "reports": [
            {"id": r.id, "name": r.original_name, "type": r.report_type, "date": r.report_date.isoformat() if r.report_date else None}
            for r in reports
        ],
        "changes": [
            {"item": o.item_name, "value": o.value_raw, "unit": o.unit, "flag": o.flag, "date": o.measured_at.isoformat()}
            for o in abnormal
        ],
        "questions": questions,
    }
