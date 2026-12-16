from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import ChatMessage, Member
from ..schemas import ChatMessageOut, ChatRequest
from ..services.ai import chat_answer

router = APIRouter(prefix="/chat", tags=["chat"])


@router.post("", response_model=ChatMessageOut, status_code=201)
def chat(payload: ChatRequest, db: Session = Depends(get_db)):
    existing = db.query(Member.id).filter(Member.id.in_(payload.member_ids)).all()
    if len(existing) != len(set(payload.member_ids)):
        raise HTTPException(status_code=404, detail="成员不存在")
    db.add(ChatMessage(role="user", content=payload.question, evidence_json="[]", member_labels_json="{}"))
    db.commit()
    return chat_answer(db, payload.question, payload.member_ids)


@router.get("/messages", response_model=list[ChatMessageOut])
def list_messages(limit: int = 50, db: Session = Depends(get_db)):
    return db.query(ChatMessage).order_by(ChatMessage.id.desc()).limit(limit).all()[::-1]
