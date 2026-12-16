from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Insight, Member
from ..schemas import InsightOut, InsightRequest
from ..services.ai import generate_summary

router = APIRouter(prefix="/insights", tags=["insights"])


@router.post("", response_model=InsightOut, status_code=201)
def create_insight(payload: InsightRequest, db: Session = Depends(get_db)):
    existing = db.query(Member.id).filter(Member.id.in_(payload.member_ids)).all()
    if len(existing) != len(set(payload.member_ids)):
        raise HTTPException(status_code=404, detail="成员不存在")
    return generate_summary(db, payload.member_ids, payload.start, payload.end)


@router.get("", response_model=list[InsightOut])
def list_insights(member_id: int, db: Session = Depends(get_db)):
    return (
        db.query(Insight)
        .filter(Insight.member_id == member_id, Insight.invalidated_at.is_(None))
        .order_by(Insight.created_at.desc())
        .limit(20)
        .all()
    )
