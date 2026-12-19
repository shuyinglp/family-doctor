from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import ChatMessage, Member
from ..schemas import ChatMessageOut, ChatRequest, ChatSessionOut
from ..services.ai import chat_answer

router = APIRouter(prefix="/chat", tags=["chat"])


def _next_session_id(db: Session) -> int:
    current = db.query(func.max(ChatMessage.session_id)).scalar() or 0
    return current + 1


@router.post("", response_model=ChatMessageOut, status_code=201)
def chat(payload: ChatRequest, db: Session = Depends(get_db)):
    existing = db.query(Member.id).filter(Member.id.in_(payload.member_ids)).all()
    if len(existing) != len(set(payload.member_ids)):
        raise HTTPException(status_code=404, detail="成员不存在")
    # v4.8：一次会话；不传 session_id 则新建
    session_id = payload.session_id or _next_session_id(db)
    db.add(ChatMessage(role="user", content=payload.question, evidence_json="[]",
                       member_labels_json="{}", session_id=session_id))
    db.commit()
    # v4.7：上下文默认包含全家所有成员（不再按前端所选成员过滤）
    return chat_answer(db, payload.question, payload.member_ids, explicit=payload.explicit,
                       session_id=session_id)


@router.get("/messages", response_model=list[ChatMessageOut])
def list_messages(limit: int = 200, session_id: int | None = None, db: Session = Depends(get_db)):
    q = db.query(ChatMessage)
    if session_id is not None:
        q = q.filter(ChatMessage.session_id == session_id)
    return q.order_by(ChatMessage.id.desc()).limit(limit).all()[::-1]


@router.delete("/messages", status_code=204)
def clear_messages(session_id: int | None = None, db: Session = Depends(get_db)):
    """清空全部聊天记录；传 session_id 则只清该会话。"""
    q = db.query(ChatMessage)
    if session_id is not None:
        q = q.filter(ChatMessage.session_id == session_id)
    q.delete()
    db.commit()


def _split_sessions(rows: list[ChatMessage]) -> list[dict]:
    """把消息切分成会话：
    - 有 session_id 的按 session_id 分组；
    - 旧数据（session_id 为空）按时间切：两条用户提问相隔 > 6 小时算新会话。
    """
    from datetime import datetime as _dt
    sessions: list[dict] = []
    by_sid: dict[int, dict] = {}
    legacy: list[ChatMessage] = []
    for m in rows:
        if m.session_id is not None:
            s = by_sid.get(m.session_id)
            if s is None:
                s = {"session_id": m.session_id, "messages": [], "_last_user": None}
                by_sid[m.session_id] = s
            s["messages"].append(m)
        else:
            legacy.append(m)

    # 旧数据按时间切
    cur: dict | None = None
    for m in legacy:
        if m.role == "user":
            if cur is None or (m.created_at - cur["_last"]).total_seconds() > 6 * 3600:
                cur = {"session_id": None, "messages": [], "_first": m.created_at, "_last": m.created_at}
                sessions.append(cur)
        if cur is None:
            cur = {"session_id": None, "messages": [], "_first": m.created_at, "_last": m.created_at}
            sessions.append(cur)
        cur["messages"].append(m)
        cur["_last"] = m.created_at

    ordered = sorted(list(by_sid.values()) + sessions, key=lambda s: s["messages"][0].created_at)
    out: list[dict] = []
    for s in ordered:
        msgs = s["messages"]
        title = next((m.content for m in msgs if m.role == "user"), msgs[0].content if msgs else "")
        out.append({
            "session_id": s["session_id"],
            "title": (title or "").strip()[:60],
            "started_at": msgs[0].created_at,
            "updated_at": msgs[-1].created_at,
            "count": len(msgs),
            "messages": [{"id": m.id, "role": m.role, "content": m.content,
                          "session_id": m.session_id, "created_at": m.created_at} for m in msgs],
        })
    return out


@router.get("/sessions", response_model=list[ChatSessionOut])
def list_sessions(db: Session = Depends(get_db)):
    """历史会话列表（新的在前）。"""
    rows = db.query(ChatMessage).order_by(ChatMessage.id.asc()).all()
    sessions = _split_sessions(rows)
    for i, s in enumerate(sessions):
        s["id"] = i + 1
    return list(reversed(sessions))


@router.post("/sessions/{session_id}/delete", status_code=204)
def delete_session(session_id: int, db: Session = Depends(get_db)):
    """删除一个会话（按 session_id；兼容 session_id 为空的旧会话请用 /messages 清空）。"""
    deleted = db.query(ChatMessage).filter(ChatMessage.session_id == session_id).delete()
    db.commit()
    if deleted == 0:
        raise HTTPException(status_code=404, detail="会话不存在")
