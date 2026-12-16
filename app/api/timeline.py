from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Member, TimelineEvent
from ..schemas import TimelineEventOut

router = APIRouter(prefix="/timeline", tags=["timeline"])


@router.get("", response_model=list[TimelineEventOut])
def list_events(
    member_id: int,
    event_type: str | None = None,
    limit: int = 100,
    db: Session = Depends(get_db),
):
    if db.get(Member, member_id) is None:
        raise HTTPException(status_code=404, detail="成员不存在")
    query = db.query(TimelineEvent).filter(TimelineEvent.member_id == member_id)
    if event_type:
        query = query.filter(TimelineEvent.event_type == event_type)
    return query.order_by(TimelineEvent.event_date.desc(), TimelineEvent.id.desc()).limit(limit).all()
