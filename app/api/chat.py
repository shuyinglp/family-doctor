import re
import tempfile
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy import func
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import ChatMessage, Member
from ..schemas import ChatMessageOut, ChatRequest, ChatSessionOut
from ..services.ai import chat_answer
from ..services.text_extract import extract_text

router = APIRouter(prefix="/chat", tags=["chat"])


def _next_session_id(db: Session) -> int:
    current = db.query(func.max(ChatMessage.session_id)).scalar() or 0
    return current + 1


@router.post("", response_model=ChatMessageOut, status_code=201)
async def chat(
    question: str = Form(""),
    member_ids: str = Form("[]"),
    session_id: str = Form(""),
    explicit: str = Form("false"),
    file: UploadFile | None = File(None),
    db: Session = Depends(get_db),
):
    """发送一条问题（multipart/form-data）。

    v4.9：支持随消息附带图片 / 文件（截图问医生、上传报告让他解读或导入）。
    - 不带 file：等同以前的 JSON 调用；
    - 带 file：先用 OCR/文本提取拿到附件文字，作为 attachment 交给模型，再给回答。
    """
    import json as _json
    try:
        ids = [int(x) for x in _json.loads(member_ids or "[]")]
    except Exception:
        ids = []
    if not ids:
        raise HTTPException(status_code=422, detail="member_ids 不能为空")
    existing = db.query(Member.id).filter(Member.id.in_(ids)).all()
    if len(existing) != len(set(ids)):
        raise HTTPException(status_code=404, detail="成员不存在")
    q = (question or "").strip()
    attachment_text = ""
    attachment_name = ""
    if file is not None and file.filename:
        attachment_name = file.filename
        data = await file.read()
        attachment_text = _extract_attachment_text(file.filename, data)
        if not q:
            q = f"[发来一份文件：{file.filename}] 请帮我看看这份报告，解释一下主要结论和我需要注意的地方。"
    if not q:
        raise HTTPException(status_code=422, detail="请输入问题或附上文件")

    sid = int(session_id) if (session_id or "").strip() else 0
    sid = sid or _next_session_id(db)
    db.add(ChatMessage(role="user", content=q, evidence_json="[]", member_labels_json="{}", session_id=sid))
    db.commit()
    return chat_answer(db, q, ids, explicit=(explicit == "true"), session_id=sid,
                       attachment_text=attachment_text, attachment_name=attachment_name)


def _extract_attachment_text(filename: str, data: bytes) -> str:
    """把上传的附件转成文本：图片走 OCR、PDF 走文本+OCR、txt/md 直读。"""
    suffix = Path(filename).suffix.lower()
    if suffix in (".txt", ".md", ".csv", ".json"):
        try:
            return data.decode("utf-8", errors="ignore")[:20000]
        except Exception:
            return ""
    # 图片 / PDF：走统一文本抽取（内部自动 OCR）
    tmp_dir = Path(tempfile.mkdtemp(prefix="fd_chat_"))
    tmp_path = tmp_dir / ("upload" + suffix if suffix else "upload.png")
    tmp_path.write_bytes(data)
    try:
        # extract_text 接收相对 UPLOAD_DIR 的路径；这里用绝对路径构造相对它的路径不可行 → 直接调底层
        from ..config import UPLOAD_DIR
        rel = str(tmp_path)
        try:
            text, _pages = extract_text(rel)
            return (text or "")[:20000]
        except Exception:
            # 退路：如果是 PDF 用 pymupdf 直接取文本
            if suffix == ".pdf":
                import pymupdf
                doc = pymupdf.open(str(tmp_path))
                try:
                    return "\n".join((p.get_text() or "") for p in doc)[:20000]
                finally:
                    doc.close()
            return ""
    finally:
        try:
            tmp_path.unlink()
            tmp_dir.rmdir()
        except Exception:
            pass


@router.post("/ingest", status_code=201)
async def ingest_from_chat(
    background_tasks: BackgroundTasks,
    member_id: int = Form(...),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
):
    """在对话里直接「把这份报告导入档案」：复用报告导入管线（建报告 + 后台解析）。"""
    from ..models import Report
    from ..services.parser import process_report
    from ..services.storage import save_upload

    if db.get(Member, member_id) is None:
        raise HTTPException(status_code=404, detail="成员不存在")
    rel, file_hash = save_upload(file)
    if db.query(Report).filter(Report.file_hash == file_hash).first():
        raise HTTPException(status_code=409, detail="该文件已导入过")
    report = Report(
        member_id=member_id, report_type="其他", report_type_source="default",
        original_name=file.filename or rel, source_file=rel, file_hash=file_hash,
        parse_status="queued",
    )
    db.add(report)
    db.commit()
    db.refresh(report)
    background_tasks.add_task(process_report, report.id)
    return {"report_id": report.id, "status": report.parse_status, "original_name": report.original_name}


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
