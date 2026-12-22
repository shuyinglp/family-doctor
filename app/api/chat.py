import hashlib
import json
import re
import tempfile
import uuid
from dataclasses import dataclass
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import func
from sqlalchemy.orm import Session

from ..config import CHAT_ATTACH_DIR, UPLOAD_DIR
from ..db import get_db
from ..models import ChatMessage, Member, Report
from ..schemas import ChatMessageOut, ChatRequest, ChatSessionOut, VoiceChatRequest
from ..services.ai import chat_answer
from ..services.storage import save_upload
from ..services.text_extract import extract_text

router = APIRouter(prefix="/chat", tags=["chat"])

# v5.9：会话级「正在生成回答」的任务登记（进程内；单进程本机部署足够）。
# 关键：POST /chat 只负责把用户消息落库并立刻返回，模型回答交给后台任务生成；
# 这样切换会话/新建对话都不再依赖那个挂起多秒的 HTTP 请求，历史会话永远从服务端读真实状态。
@dataclass
class _ChatJob:
    session_id: int
    question: str
    member_ids: list[int]
    explicit: bool
    attachment_text: str
    attachment_name: str
    attachment_file: str | None
    attachment_kind: str
    started_at: float = 0.0
    error: str = ""


_JOBS: dict[str, _ChatJob] = {}          # job_id -> 任务（仅运行中）
_ACTIVE_BY_SESSION: dict[int, str] = {}   # session_id -> job_id（同一会话同一时刻只允许一个）
_JOB_ERRORS: dict[str, str] = {}          # 最近一次失败（供前端提示）

_ATTACH_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif", ".pdf", ".txt", ".md", ".csv", ".json"}
_MAX_ATTACH_BYTES = 20 * 1024 * 1024


def _next_session_id(db: Session) -> int:
    current = db.query(func.max(ChatMessage.session_id)).scalar() or 0
    return current + 1


def _safe_attachment_name(filename: str) -> str:
    name = Path(filename or "upload").name
    return name[:200] or "upload"


def _save_chat_attachments(filename: str, data: bytes) -> dict:
    """把随消息发送的附件存到本机 data/chat_attachments（v5.1，会话里可回看/再导入）。"""
    CHAT_ATTACH_DIR.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256(data).hexdigest()
    suffix = Path(filename).suffix.lower()
    if suffix not in _ATTACH_EXTS:
        suffix = ""
    stored = f"{digest}{suffix}"
    target = CHAT_ATTACH_DIR / stored
    if not target.exists():
        target.write_bytes(data)
    kind = "pdf" if suffix == ".pdf" else "image" if suffix in {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif"} else "text"
    return {
        "name": _safe_attachment_name(filename),
        "file": digest,
        "path": stored,
        "kind": kind,
        "size": len(data),
    }


def _attach_by_file(file_digest: str, name_hint: str = "") -> dict | None:
    """按 chat_attachments 里的文件哈希找附件（用于同会话里继续追问该附件）。"""
    if not file_digest or not re.fullmatch(r"[0-9a-f]{64}", file_digest):
        return None
    CHAT_ATTACH_DIR.mkdir(parents=True, exist_ok=True)
    for p in CHAT_ATTACH_DIR.iterdir():
        if p.is_file() and p.name.startswith(file_digest):
            suffix = p.suffix.lower()
            kind = "pdf" if suffix == ".pdf" else "image" if suffix in {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif"} else "text"
            name = _safe_attachment_name(name_hint) if name_hint else p.name
            return {"path": p.name, "kind": kind, "name": name}
    return None


def _attachment_url(row: ChatMessage) -> str | None:
    return f"/api/chat/attachments/{row.id}/file" if row.attachment_file else None


def _meta_of(m: ChatMessage) -> dict:
    try:
        meta = json.loads(m.meta_json or "{}")
        return meta if isinstance(meta, dict) else {}
    except Exception:
        return {}


def _msg_out(m: ChatMessage) -> ChatMessageOut:
    """统一出口：补上附件 URL 与结构化 meta（ChatMessageOut 不直接暴露存储路径）。

    注意：历史消息（/sessions 里返回的）也要带上这些字段，前端才能渲染「回看原图 / 依据 / 复查提醒」。
    """
    out = ChatMessageOut.model_validate(m)
    out.attachment_url = _attachment_url(m)
    out.meta = _meta_of(m)
    return out


@router.post("", response_model=ChatMessageOut, status_code=201)
async def chat(
    background_tasks: BackgroundTasks,
    question: str = Form(""),
    member_ids: str = Form("[]"),
    session_id: str = Form(""),
    explicit: str = Form("false"),
    attachment_file: str = Form(""),
    attachment_name: str = Form(""),
    stream: str = Form(""),          # v5.9："1" = 立刻返回用户消息，回答后台生成（默认走这个）
    file: UploadFile | None = File(None),
    db: Session = Depends(get_db),
):
    """发送一条问题（multipart/form-data）。

    v4.9：支持随消息附带图片 / 文件（截图问医生、上传报告让他解读或导入）。
    - 不带 file：等同以前的 JSON 调用；
    - 带 file：先用 OCR/文本提取拿到附件文字，作为 attachment 交给模型，再给回答。
    v5.1：附件原文件存到本机 data/chat_attachments 并在消息上记 attachment_file，
    前端可回看原图、同会话里继续追问同一附件（attachment_file 传文件哈希）。
    """
    try:
        ids = [int(x) for x in json.loads(member_ids or "[]")]
    except Exception:
        ids = []
    if ids:
        existing = db.query(Member.id).filter(Member.id.in_(ids)).all()
        if len(existing) != len(set(ids)):
            raise HTTPException(status_code=404, detail="成员不存在")
    else:
        # 家庭成员为空时也允许提问（例如用户还没添加成员）：自动取当前全部成员（可能为空）
        ids = [row[0] for row in db.query(Member.id).order_by(Member.id).all()]
    q = (question or "").strip()
    attachment_text = ""
    att_name = attachment_name.strip()
    attachment_file = attachment_file.strip()
    attachment_path = ""
    attachment_kind = ""
    if file is not None and file.filename:
        data = await file.read()
        if len(data) > _MAX_ATTACH_BYTES:
            raise HTTPException(status_code=413, detail="附件不能超过 20MB")
        info = _save_chat_attachments(file.filename, data)
        att_name = info["name"]
        attachment_file = info["file"]
        attachment_path = info["path"]
        attachment_kind = info["kind"]
        attachment_text = _extract_attachment_text(file.filename, data)
        if not q:
            q = f"[发来一份文件：{file.filename}] 请帮我看看这份报告，解释一下主要结论和我需要注意的地方。"
    elif attachment_file:
        # 继续追问同一会话里的附件（没有重新上传）：复用已保存的原文件
        info = _attach_by_file(attachment_file, name_hint=att_name)
        if info is not None:
            path = CHAT_ATTACH_DIR / info["path"]
            try:
                data = path.read_bytes()
                attachment_text = _extract_attachment_text(info["name"], data)
            except Exception:
                attachment_text = ""
            att_name = info["name"]
            attachment_path = path.name
            attachment_kind = info["kind"]
    if not q:
        raise HTTPException(status_code=422, detail="请输入问题或附上文件")

    sid = int(session_id) if (session_id or "").strip() else 0
    sid = sid or _next_session_id(db)
    if sid in _ACTIVE_BY_SESSION:
        raise HTTPException(status_code=409, detail="该对话还在生成回答，请稍候或换个对话")
    user_msg = ChatMessage(
        role="user", content=q, evidence_json="[]", member_labels_json="{}", session_id=sid,
        attachment_name=att_name or None,
        attachment_file=attachment_file or None,
        attachment_path=attachment_path or None,
    )
    db.add(user_msg)
    db.commit()
    db.refresh(user_msg)

    # v5.9：默认「先返回、后台生成」——HTTP 立刻返回用户消息（带 session_id），
    # 模型思考放到后台任务里，前端按 session_id 轮询消息；切换会话/新建对话完全不受影响。
    if (stream or "1").strip() != "0":
        job = _ChatJob(
            session_id=sid, question=q, member_ids=list(ids), explicit=(explicit == "true"),
            attachment_text=attachment_text, attachment_name=att_name,
            attachment_file=attachment_file or None, attachment_kind=attachment_kind,
            started_at=__import__("time").time(),
        )
        job_id = uuid.uuid4().hex
        _JOBS[job_id] = job
        _ACTIVE_BY_SESSION[sid] = job_id
        background_tasks.add_task(_run_chat_job, job_id)
        out = _msg_out(user_msg).model_dump(mode="json")
        out["job_id"] = job_id
        out["pending"] = True
        return out

    # 兼容旧行为（stream=0）：同步等回答
    answer = _finish_chat(db, q, ids, explicit=(explicit == "true"), session_id=sid,
                          attachment_text=attachment_text, attachment_name=att_name,
                          attachment_file=attachment_file or None, attachment_kind=attachment_kind)
    return _msg_out(answer)


def _finish_chat(db: Session, q: str, ids: list[int], explicit: bool, session_id: int,
                 attachment_text: str, attachment_name: str, attachment_file: str | None,
                 attachment_kind: str) -> ChatMessage:
    answer = chat_answer(db, q, ids, explicit=explicit, session_id=session_id,
                         attachment_text=attachment_text, attachment_name=attachment_name,
                         attachment_file=attachment_file, attachment_kind=attachment_kind)
    if attachment_file and attachment_name:
        meta = _load_meta(answer)
        meta["attachment_file"] = attachment_file
        meta["attachment_name"] = attachment_name
        answer.meta_json = json.dumps(meta, ensure_ascii=False)
        db.commit()
        db.refresh(answer)
    return answer


def _run_chat_job(job_id: str) -> None:
    """后台任务：生成回答并落库。注意用独立的 DB session（请求的 session 已关闭）。"""
    job = _JOBS.get(job_id)
    if job is None:
        return
    from ..db import SessionLocal

    db = SessionLocal()
    try:
        _finish_chat(db, job.question, job.member_ids, explicit=job.explicit, session_id=job.session_id,
                     attachment_text=job.attachment_text, attachment_name=job.attachment_name,
                     attachment_file=job.attachment_file, attachment_kind=job.attachment_kind)
    except Exception as exc:  # 失败也要释放占位，前端能看到错误
        job.error = str(exc)[:300]
        _JOB_ERRORS[job_id] = job.error
    finally:
        db.close()
        _ACTIVE_BY_SESSION.pop(job.session_id, None)
        _JOBS.pop(job_id, None)


def _load_meta(m: ChatMessage) -> dict:
    try:
        meta = json.loads(m.meta_json or "{}")
        return meta if isinstance(meta, dict) else {}
    except Exception:
        return {}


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


@router.post("/voice", response_model=ChatMessageOut, status_code=201)
def add_voice_message(payload: VoiceChatRequest, db: Session = Depends(get_db)):
    """v5.1：记一条语音提问（用户已听写确认的文字），与随后 /chat 的回答组成一轮；不调用模型。"""
    sid = payload.session_id
    if not sid:
        running = list(_ACTIVE_BY_SESSION.keys())
        if running:
            sid = running[0]
        else:
            sid = _next_session_id(db)
    att = payload.attachment or {}
    name = str(att.get("name") or "").strip()[:200] or None
    digest = str(att.get("file") or "").strip()[:64] or None
    msg = ChatMessage(
        role="user", content=payload.content.strip(), evidence_json="[]", member_labels_json="{}",
        session_id=sid, attachment_name=name, attachment_file=digest,
        attachment_path=(_attach_by_file(digest) or {}).get("path") if digest else None,
    )
    db.add(msg)
    db.commit()
    db.refresh(msg)
    return _msg_out(msg)


def _running_sessions(db: Session) -> list[int]:
    """尚未得到医生回答的会话（最后一条是 user 消息）。"""
    last_ids = (
        db.query(func.max(ChatMessage.id).label("mid"))
        .filter(ChatMessage.session_id.isnot(None))
        .group_by(ChatMessage.session_id)
        .all()
    )
    if not last_ids:
        return []
    rows = db.query(ChatMessage).filter(ChatMessage.id.in_([r.mid for r in last_ids])).order_by(ChatMessage.id.desc()).all()
    active = [m.session_id for m in rows if m.role == "user" and m.session_id is not None]
    # v5.9：后台任务在跑（还没落库回答）的会话也算「生成中」；历史遗留的单条 user 会话（无后台任务）不算
    return [s for s in active if s in _ACTIVE_BY_SESSION]


@router.post("/ingest", status_code=201)
async def ingest_from_chat(
    background_tasks: BackgroundTasks,
    member_id: int = Form(...),
    file: UploadFile | None = File(None),
    attachment_file: str = Form(""),
    db: Session = Depends(get_db),
):
    """在对话里直接「把这份报告导入档案」：复用报告导入管线（建报告 + 后台解析）。

    v5.1：支持传 file（重新上传）或 attachment_file（会话里已保存的附件哈希）。
    """
    from ..services.parser import process_report

    if db.get(Member, member_id) is None:
        raise HTTPException(status_code=404, detail="成员不存在")

    if file is not None and file.filename:
        rel, file_hash = save_upload(file)
        name = file.filename
    elif attachment_file:
        if not re.fullmatch(r"[0-9a-f]{64}", attachment_file):
            raise HTTPException(status_code=422, detail="附件标识无效")
        info = _attach_by_file(attachment_file)
        if info is None:
            raise HTTPException(status_code=404, detail="会话附件已不存在，请重新上传")
        path = CHAT_ATTACH_DIR / info["path"]
        data = path.read_bytes()
        file_hash = hashlib.sha256(data).hexdigest()
        rel = f"{file_hash}{path.suffix}"
        target = UPLOAD_DIR / rel
        if not target.exists():
            target.write_bytes(data)
        name = info["name"]
    else:
        raise HTTPException(status_code=422, detail="请上传文件")

    if db.query(Report).filter(Report.file_hash == file_hash).first():
        raise HTTPException(status_code=409, detail="该文件已导入过")
    report = Report(
        member_id=member_id, report_type="其他", report_type_source="default",
        original_name=name or rel, source_file=rel, file_hash=file_hash,
        parse_status="queued",
    )
    db.add(report)
    db.commit()
    db.refresh(report)
    background_tasks.add_task(process_report, report.id)
    return {"report_id": report.id, "status": report.parse_status, "original_name": report.original_name}


@router.post("/messages/{message_id}/attach", response_model=ChatMessageOut)
async def attach_to_message(message_id: int, file: UploadFile = File(...), db: Session = Depends(get_db)):
    """给已存在的一条 user 消息补挂附件（语音提问后追加原图，让回答能解释这张图）。"""
    msg = db.get(ChatMessage, message_id)
    if msg is None or msg.role != "user":
        raise HTTPException(status_code=404, detail="消息不存在")
    data = await file.read()
    if len(data) > _MAX_ATTACH_BYTES:
        raise HTTPException(status_code=413, detail="附件不能超过 20MB")
    info = _save_chat_attachments(file.filename, data)
    msg.attachment_name = info["name"]
    msg.attachment_file = info["file"]
    msg.attachment_path = info["path"]
    db.commit()
    db.refresh(msg)
    return _msg_out(msg)


@router.get("/messages/{message_id}", response_model=ChatMessageOut)
def get_message(message_id: int, db: Session = Depends(get_db)):
    msg = db.get(ChatMessage, message_id)
    if msg is None:
        raise HTTPException(status_code=404, detail="消息不存在")
    return _msg_out(msg)


@router.get("/attachments/{message_id}/file")
def get_attachment(message_id: int, db: Session = Depends(get_db)):
    msg = db.get(ChatMessage, message_id)
    if msg is None or not msg.attachment_path:
        raise HTTPException(status_code=404, detail="附件不存在")
    path = CHAT_ATTACH_DIR / msg.attachment_path
    if not path.exists():
        raise HTTPException(status_code=404, detail="附件文件已不存在")
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        media = "application/pdf"
    elif suffix in {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif"}:
        media = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp", ".bmp": "image/bmp", ".gif": "image/gif"}.get(suffix, "application/octet-stream")
    else:
        media = "text/plain; charset=utf-8"
    return FileResponse(path, media_type=media, filename=msg.attachment_name or path.name, content_disposition_type="inline")


@router.get("/search")
def search_chats(q: str = "", limit: int = 30, db: Session = Depends(get_db)):
    """v5.2：全局搜索历史对话（用户问题与医生回答），返回命中的会话与片段。"""
    kw = (q or "").strip()
    if not kw:
        return []
    like = f"%{kw}%"
    rows = (
        db.query(ChatMessage)
        .filter(ChatMessage.content.like(like))
        .order_by(ChatMessage.id.desc())
        .limit(200)
        .all()
    )
    out: list[dict] = []
    seen: dict[int, dict] = {}
    for m in rows:
        sid = m.session_id or 0
        if sid in seen:
            continue
        title = next((x.content for x in db.query(ChatMessage).filter(ChatMessage.session_id == m.session_id).order_by(ChatMessage.id).limit(1).all()), m.content)
        item = {
            "session_id": m.session_id,
            "title": (title or "").strip()[:60],
            "message_id": m.id,
            "role": m.role,
            "snippet": (m.content or "")[:160],
            "created_at": m.created_at.isoformat(),
        }
        seen[sid] = item
        out.append(item)
        if len(out) >= limit:
            break
    return out


@router.post("/messages/{message_id}/regen", response_model=ChatMessageOut, status_code=201)
def regenerate_answer(message_id: int, db: Session = Depends(get_db)):
    """v5.2：对某条回答「重新生成」——用该回答之前的问题（含附件）再问一次。旧回答保留，新回答接在后面。"""
    msg = db.get(ChatMessage, message_id)
    if msg is None or msg.role != "assistant":
        raise HTTPException(status_code=404, detail="只能对医生回答重新生成")
    # 找到同会话里这条回答之前最近的一条用户消息
    prev = (
        db.query(ChatMessage)
        .filter(ChatMessage.session_id == msg.session_id, ChatMessage.role == "user", ChatMessage.id < msg.id)
        .order_by(ChatMessage.id.desc())
        .first()
    )
    if prev is None:
        raise HTTPException(status_code=422, detail="找不到对应的问题")
    from ..models import Member as _M

    ids = [m.id for m in db.query(_M.id).order_by(_M.id).all()]
    attachment_text = ""
    if prev.attachment_path:
        path = CHAT_ATTACH_DIR / prev.attachment_path
        if path.exists():
            try:
                attachment_text = _extract_attachment_text(prev.attachment_name or path.name, path.read_bytes())
            except Exception:
                attachment_text = ""
    # 重新生成时，先把「旧回答」从会话历史里临时摘掉（否则模型会看到自己上一次的回答而照抄），生成后再恢复
    old_session = msg.session_id
    old_meta = msg.meta_json
    try:
        msg.session_id = -1
        db.commit()
        answer = chat_answer(db, prev.content, ids, explicit=False, session_id=old_session,
                             attachment_text=attachment_text, attachment_name=prev.attachment_name or "",
                             attachment_file=prev.attachment_file, attachment_kind="")
    finally:
        msg.session_id = old_session
        msg.meta_json = old_meta
        db.commit()
    meta = _load_meta(answer)
    if prev.attachment_file:
        meta["attachment_file"] = prev.attachment_file
        meta["attachment_name"] = prev.attachment_name
    meta["regenerated"] = True
    answer.meta_json = json.dumps(meta, ensure_ascii=False)
    db.commit()
    db.refresh(answer)
    return _msg_out(answer)


@router.get("/jobs/{job_id}")
def get_job(job_id: str):
    """v5.10：查询后台生成任务状态。active=true 仍在生成；结束后 error 若非空表示失败。"""
    job = _JOBS.get(job_id)
    if job is None:
        return {"job_id": job_id, "active": False, "error": _JOB_ERRORS.pop(job_id, None)}
    return {"job_id": job_id, "active": True, "session_id": job.session_id, "error": None}


@router.get("/pending")
def list_pending_sessions():
    """v5.10：当前正在生成回答的会话 id 列表（进程内）。"""
    return {"sessions": list(_ACTIVE_BY_SESSION.keys())}


@router.get("/messages", response_model=list[ChatMessageOut])
def list_messages(limit: int = 200, session_id: int | None = None, db: Session = Depends(get_db)):
    q = db.query(ChatMessage)
    if session_id is not None:
        q = q.filter(ChatMessage.session_id == session_id)
    return [_msg_out(m) for m in q.order_by(ChatMessage.id.desc()).limit(limit).all()[::-1]]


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
            "messages": [_msg_out(m).model_dump(mode="json") for m in msgs],
        })
    return out


@router.get("/sessions", response_model=list[ChatSessionOut])
def list_sessions(db: Session = Depends(get_db)):
    """历史会话列表（新的在前）。running_session_id：还没回答完的会话。"""
    rows = db.query(ChatMessage).order_by(ChatMessage.id.asc()).all()
    sessions = _split_sessions(rows)
    running = _running_sessions(db)
    for i, s in enumerate(sessions):
        s["id"] = i + 1
        if s["session_id"] in running:
            s["running_session_id"] = s["session_id"]
    return list(reversed(sessions))


@router.get("/suggestions")
def get_suggestions(db: Session = Depends(get_db)):
    """v5.24：问医生页空态推荐问题——按当前家庭档案动态生成（成员/体检/异常/提醒变化即更新）。"""
    from ..services.chat_suggestions import build_suggested_questions

    return build_suggested_questions(db)


@router.post("/sessions/{session_id}/delete", status_code=204)
def delete_session(session_id: int, db: Session = Depends(get_db)):
    """删除一个会话（按 session_id；兼容 session_id 为空的旧会话请用 /messages 清空）。"""
    deleted = db.query(ChatMessage).filter(ChatMessage.session_id == session_id).delete()
    db.commit()
    if deleted == 0:
        raise HTTPException(status_code=404, detail="会话不存在")
