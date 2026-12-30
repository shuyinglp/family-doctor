from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import HealthRecord, Member, Observation, Reminder, Report
from ..schemas import MemberCreate, MemberOut, MemberUpdate
from ..services.purge import purge_member

router = APIRouter(prefix="/members", tags=["members"])


@router.get("/{member_id}/impact")
def member_delete_impact(member_id: int, db: Session = Depends(get_db)):
    """删除成员前的影响范围：列出会被级联清理的各表数量。"""
    if db.get(Member, member_id) is None:
        raise HTTPException(status_code=404, detail="成员不存在")
    return {
        "reports": [r[0] for r in db.query(Report.id).filter(Report.member_id == member_id).all()],
        "observations": [o[0] for o in db.query(Observation.id).filter(Observation.member_id == member_id).all()],
        "nodes": {"total": db.query(func.count(HealthRecord.id)).filter(HealthRecord.member_id == member_id).scalar() or 0},
        "reminders": [r[0] for r in db.query(Reminder.id).filter(Reminder.member_id == member_id).all()],
    }


@router.get("", response_model=list[MemberOut])
def list_members(include_archived: bool = False, db: Session = Depends(get_db)):
    query = db.query(Member)
    if not include_archived:
        query = query.filter(Member.archived.is_(False))
    return query.order_by(Member.id).all()


@router.post("", response_model=MemberOut, status_code=201)
def create_member(payload: MemberCreate, db: Session = Depends(get_db)):
    member = Member(**payload.model_dump())
    db.add(member)
    db.commit()
    db.refresh(member)
    return member


@router.patch("/{member_id}", response_model=MemberOut)
def update_member(member_id: int, payload: MemberUpdate, db: Session = Depends(get_db)):
    member = db.get(Member, member_id)
    if member is None:
        raise HTTPException(status_code=404, detail="成员不存在")
    changes = payload.model_dump(exclude_unset=True)
    for key, value in changes.items():
        setattr(member, key, value)
    db.commit()
    db.refresh(member)
    return member


@router.delete("/{member_id}", status_code=204)
def delete_member(member_id: int, db: Session = Depends(get_db)):
    if db.get(Member, member_id) is None:
        raise HTTPException(status_code=404, detail="成员不存在")
    purge_member(db, member_id)
