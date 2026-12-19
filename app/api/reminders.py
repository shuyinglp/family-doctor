from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import ChatMessage, Member, Observation, Reminder
from ..schemas import ReminderBatchCreate, ReminderCreate, ReminderOut, ReminderUpdate

router = APIRouter(prefix="/reminders", tags=["reminders"])


@router.get("", response_model=list[ReminderOut])
def list_reminders(member_id: int | None = None, db: Session = Depends(get_db)):
    query = db.query(Reminder)
    if member_id is not None:
        query = query.filter(Reminder.member_id == member_id)
    return query.order_by(Reminder.due_date, Reminder.id).all()


@router.post("", response_model=ReminderOut, status_code=201)
def create_reminder(payload: ReminderCreate, db: Session = Depends(get_db)):
    if db.get(Member, payload.member_id) is None:
        raise HTTPException(status_code=404, detail="成员不存在")
    reminder = Reminder(**payload.model_dump())
    db.add(reminder)
    db.commit()
    db.refresh(reminder)
    return reminder


@router.post("/from-message", response_model=list[ReminderOut], status_code=201)
def reminders_from_message(payload: ReminderBatchCreate, db: Session = Depends(get_db)):
    """v5.1：把医生回答里的复查建议一键转成「复查提醒」。

    - 幂等：同一 source_message_id + 同成员 + 同内容 + 同到期日只建一次，重复点击直接返回已有记录；
    - 成员：按姓名匹配（先完全匹配，再「包含」匹配，再 member_id）；都没命中则 422 提示。
    """
    msg = db.get(ChatMessage, payload.message_id)
    if msg is None or msg.role != "assistant":
        raise HTTPException(status_code=404, detail="消息不存在或不是医生回答")
    members = db.query(Member).filter(Member.archived.is_(False)).order_by(Member.id).all()
    if not members:
        raise HTTPException(status_code=422, detail="还没有家庭成员，请先添加成员")
    by_name = {m.name: m for m in members}
    by_id = {m.id: m for m in members}

    def _pick_member(item) -> Member | None:
        name = (item.member_name or "").strip()
        if name in by_name:
            return by_name[name]
        for m in members:
            if name and (name in m.name or m.name in name):
                return m
        if item.member_id and item.member_id in by_id:
            return by_id[item.member_id]
        return None

    result: list[Reminder] = []
    unknown: list[str] = []
    for item in payload.items:
        member = _pick_member(item)
        if member is None:
            unknown.append(item.member_name or str(item.member_id))
            continue
        exists = (
            db.query(Reminder)
            .filter(
                Reminder.source_message_id == payload.message_id,
                Reminder.member_id == member.id,
                Reminder.due_date == item.due_date,
                Reminder.content == item.content,
            )
            .first()
        )
        if exists:
            result.append(exists)
            continue
        reminder = Reminder(
            member_id=member.id, type=item.type or "复查", due_date=item.due_date,
            content=item.content, status="open", source_message_id=payload.message_id,
        )
        db.add(reminder)
        result.append(reminder)
    db.commit()
    for r in result:
        db.refresh(r)
    if not result:
        raise HTTPException(status_code=422, detail=f"成员不存在：{'、'.join(unknown)}")
    return result


@router.post("/auto", response_model=list[ReminderOut])
def auto_reminders(member_id: int, db: Session = Depends(get_db)):
    member = db.get(Member, member_id)
    if member is None:
        raise HTTPException(status_code=404, detail="成员不存在")
    abnormal = (
        db.query(Observation)
        .filter(
            Observation.member_id == member_id,
            Observation.superseded_by_id.is_(None),
            Observation.flag.in_(["high", "low"]),
        )
        .order_by(Observation.measured_at.desc())
        .limit(10)
        .all()
    )
    created = []
    for obs in abnormal:
        due = obs.measured_at + timedelta(days=90)
        content = f"{obs.item_name}结果{obs.value_raw}{obs.unit}，建议复查"
        exists = (
            db.query(Reminder)
            .filter(Reminder.member_id == member_id, Reminder.due_date == due, Reminder.content == content)
            .first()
        )
        if exists:
            continue
        reminder = Reminder(member_id=member_id, type="复查", due_date=due, content=content, status="open")
        db.add(reminder)
        created.append(reminder)
    db.commit()
    for reminder in created:
        db.refresh(reminder)
    return created


@router.patch("/{reminder_id}", response_model=ReminderOut)
def update_reminder(reminder_id: int, payload: ReminderUpdate, db: Session = Depends(get_db)):
    reminder = db.get(Reminder, reminder_id)
    if reminder is None:
        raise HTTPException(status_code=404, detail="提醒不存在")
    for key, value in payload.model_dump(exclude_unset=True).items():
        if value is not None:
            setattr(reminder, key, value)
    db.commit()
    db.refresh(reminder)
    return reminder


@router.delete("/{reminder_id}", status_code=204)
def delete_reminder(reminder_id: int, db: Session = Depends(get_db)):
    reminder = db.get(Reminder, reminder_id)
    if reminder is None:
        raise HTTPException(status_code=404, detail="提醒不存在")
    db.delete(reminder)
    db.commit()
