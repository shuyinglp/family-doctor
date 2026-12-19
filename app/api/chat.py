from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import ChatMessage, Member
from ..schemas import ChatMessageOut, ChatRequest, ChatSessionOut
from ..services.ai import chat_answer

router = APIRouter(prefix="/chat", tags=["chat"])


@router.post("", response_model=ChatMessageOut, status_code=201)
def chat(payload: ChatRequest, db: Session = Depends(get_db)):
    existing = db.query(Member.id).filter(Member.id.in_(payload.member_ids)).all()
    if len(existing) != len(set(payload.member_ids)):
        raise HTTPException(status_code=404, detail="成员不存在")
    db.add(ChatMessage(role="user", content=payload.question, evidence_json="[]", member_labels_json="{}"))
    db.commit()
    # v4.7：上下文默认包含全家所有成员（不再按前端所选成员过滤）
    return chat_answer(db, payload.question, payload.member_ids, explicit=payload.explicit)


@router.get("/messages", response_model=list[ChatMessageOut])
def list_messages(limit: int = 200, db: Session = Depends(get_db)):
    return db.query(ChatMessage).order_by(ChatMessage.id.desc()).limit(limit).all()[::-1]


@router.delete("/messages", status_code=204)
def clear_messages(db: Session = Depends(get_db)):
    """清空全部聊天记录（历史抽屉里的「清空历史」）。"""
    db.query(ChatMessage).delete()
    db.commit()


@router.get("/sessions", response_model=list[ChatSessionOut])
def list_sessions(db: Session = Depends(get_db)):
    """按时间把消息切成历史会话：两条用户提问相差 > 6 小时，或中间隔了 12 小时以上，就算新会话。"""
    rows = db.query(ChatMessage).order_by(ChatMessage.id.asc()).all()
    sessions: list[dict] = []
    cur: dict | None = None
    for m in rows:
        if m.role == "user":
            if cur is None or (m.created_at - cur["_last_at"]).total_seconds() > 6 * 3600:
                cur = {"id": cur["id"] + 1 if cur else 1, "title": m.content[:40], "started_at": m.created_at,
                       "updated_at": m.created_at, "count": 0, "messages": [], "_last_at": m.created_at}
                sessions.append(cur)
        if cur is None:
            cur = {"id": 1, "title": "(未分类)", "started_at": m.created_at, "updated_at": m.created_at,
                   "count": 0, "messages": [], "_last_at": m.created_at}
            sessions.append(cur)
        cur["messages"].append({"id": m.id, "role": m.role, "content": m.content, "created_at": m.created_at})
        cur["count"] += 1
        cur["updated_at"] = m.created_at
        cur["_last_at"] = m.created_at
    for s_ in sessions:
        s_.pop("_last_at", None)
    return list(reversed(sessions))
