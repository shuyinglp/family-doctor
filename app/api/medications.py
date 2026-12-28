"""用药记录 API（v0.3.0，FR-MED）。

路由顺序：静态路径（/parse、/search、/courses）放在 /{id} 之前。
"""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Medication, MedicationCourse, Member
from ..schemas import (
    MedicationBatchCreate,
    MedicationCourseCreate,
    MedicationCourseOut,
    MedicationCourseUpdate,
    MedicationCreate,
    MedicationOut,
    MedicationParseResult,
    MedicationStop,
    MedicationUpdate,
)
from ..services import medication as med_svc
from ..services.storage import save_upload

router = APIRouter(prefix="/medications", tags=["medications"])


def _course_out(db: Session, c: MedicationCourse) -> MedicationCourseOut:
    count = db.query(Medication).filter(Medication.course_id == c.id).count()
    data = MedicationCourseOut.model_validate(c).model_dump()
    data["medication_count"] = count
    return MedicationCourseOut(**data)


def _med_out(db: Session, m: Medication) -> MedicationOut:
    c = db.get(MedicationCourse, m.course_id)
    data = MedicationOut.model_validate(m).model_dump()
    # v0.3.1：状态按「开始日期 + 天数」自动推导（不再手动选）；中途停 = 把天数改小
    data["status"] = med_svc.effective_status(m)
    data["course_kind"] = c.kind if c else ""
    data["course_title"] = (c.title if c else "") or ""
    data["symptoms"] = (c.symptoms if c else "") or ""
    data["episode_id"] = c.episode_id if c else None
    return MedicationOut(**data)


def _record_for(db: Session, payload) -> "object | None":
    """找到/复用这条用药所属的健康记录（v0.3.0）：显式 record_id 优先，其次按 episode/title 匹配。"""
    from ..models import HealthRecord
    rid = getattr(payload, "record_id", None)
    if rid:
        rec = db.get(HealthRecord, rid)
        if rec is not None and rec.member_id == payload.member_id:
            return rec
    episode_id = getattr(payload, "episode_id", None)
    if episode_id:
        rec = db.query(HealthRecord).filter(
            HealthRecord.member_id == payload.member_id,
            HealthRecord.timeline_node_id == episode_id,
        ).first()
        if rec is not None:
            return rec
    title = (getattr(payload, "course_title", "") or "").strip()
    if title:
        kind = getattr(payload, "kind", None) or "sick"
        rec = db.query(HealthRecord).filter(
            HealthRecord.member_id == payload.member_id,
            HealthRecord.kind == kind,
            HealthRecord.title == title,
        ).first()
        if rec is not None:
            return rec
    return None


def _member_or_404(db: Session, member_id: int) -> Member:
    member = db.get(Member, member_id)
    if member is None:
        raise HTTPException(status_code=404, detail="成员不存在")
    return member


# ─────────────────────────── 课程（生病/慢病归属） ───────────────────────────

@router.get("/courses", response_model=list[MedicationCourseOut])
def list_courses(member_id: int | None = None, kind: str | None = None, db: Session = Depends(get_db)):
    q = db.query(MedicationCourse)
    if member_id is not None:
        q = q.filter(MedicationCourse.member_id == member_id)
    if kind:
        q = q.filter(MedicationCourse.kind == kind)
    rows = q.order_by(MedicationCourse.start_date.desc().nullslast(), MedicationCourse.id.desc()).all()
    return [_course_out(db, c) for c in rows]


@router.post("/courses", response_model=MedicationCourseOut)
def create_course(payload: MedicationCourseCreate, db: Session = Depends(get_db)):
    _member_or_404(db, payload.member_id)
    if payload.kind not in med_svc.COURSE_KINDS:
        raise HTTPException(status_code=422, detail=f"kind: 必须是 {list(med_svc.COURSE_KINDS)} 之一")
    course = med_svc.get_or_create_course(
        db, payload.member_id, payload.kind,
        title=payload.title, symptoms=payload.symptoms,
        start_date=payload.start_date, end_date=payload.end_date,
        episode_id=payload.episode_id, report_id=payload.report_id,
    )
    db.commit()
    db.refresh(course)
    return _course_out(db, course)


@router.patch("/courses/{course_id}", response_model=MedicationCourseOut)
def update_course(course_id: int, payload: MedicationCourseUpdate, db: Session = Depends(get_db)):
    course = db.get(MedicationCourse, course_id)
    if course is None:
        raise HTTPException(status_code=404, detail="用药归属不存在")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(course, k, v)
    db.commit()
    db.refresh(course)
    return _course_out(db, course)


# ─────────────────────────── 拍照解析（草稿，不落库） ───────────────────────────

@router.post("/parse", response_model=MedicationParseResult)
async def parse_photo(member_id: int = Form(...), file: UploadFile = File(...), db: Session = Depends(get_db)):
    """拍处方/药盒/药袋 → 本机 OCR + 抽取 → 返回草稿；确认后走 POST /medications 保存。"""
    _member_or_404(db, member_id)
    name = (file.filename or "").lower()
    if not any(name.endswith(ext) for ext in (".jpg", ".jpeg", ".png", ".webp", ".bmp", ".pdf")):
        raise HTTPException(status_code=422, detail="只支持图片（jpg/png/webp/bmp）或 PDF")
    rel, file_hash = save_upload(file)
    result = med_svc.parse_uploaded_photo(rel)
    result["photo_hash"] = rel
    return MedicationParseResult(**result)


# ─────────────────────────── 用药 CRUD ───────────────────────────

@router.get("", response_model=list[MedicationOut])
def list_medications(
    member_id: int | None = None,
    course_id: int | None = None,
    status: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    q: str | None = None,
    limit: int = 200,
    db: Session = Depends(get_db),
):
    rows = med_svc.list_medications(db, member_id, course_id, None, date_from, date_to, q, limit)
    if status:
        # v0.3.1：按推导后的状态筛选（开始日期+天数）
        rows = [m for m in rows if med_svc.effective_status(m) == status]
    return [_med_out(db, m) for m in rows]


@router.get("/search", response_model=list[MedicationOut])
def search_medications(q: str, member_id: int | None = None, db: Session = Depends(get_db)):
    rows = med_svc.list_medications(db, member_id=member_id, q=q, limit=100)
    return [_med_out(db, m) for m in rows]


def _validate_med_dates(start: date | None, end: date | None) -> None:
    """与住院/健康记录同一套日期规则：开始/结束日期都不能晚于今天，结束不能早于开始。"""
    today = date.today()
    if start is not None and start > today:
        raise HTTPException(status_code=422, detail="开始日期不能晚于今天")
    if end is not None and end > today:
        raise HTTPException(status_code=422, detail="结束日期不能晚于今天")
    if start is not None and end is not None and end < start:
        raise HTTPException(status_code=422, detail="结束日期不能早于开始日期")


@router.post("", response_model=MedicationOut)
def create_medication(payload: MedicationCreate, db: Session = Depends(get_db)):
    _member_or_404(db, payload.member_id)
    _validate_med_dates(payload.start_date, payload.end_date)
    kind = payload.kind or "sick"
    if payload.course_id is None and not (payload.course_title or payload.symptoms or payload.episode_id):
        raise HTTPException(status_code=422, detail="用药必须归属于一次生病或慢病（course_id / kind+course_title），不能单独存在")
    course = med_svc.get_or_create_course(
        db, payload.member_id, kind,
        title=payload.course_title, symptoms=payload.symptoms,
        start_date=payload.start_date, end_date=payload.end_date,
        episode_id=payload.episode_id, report_id=payload.report_id,
        course_id=payload.course_id,
    )
    record = _record_for(db, payload)
    med = Medication(
        member_id=payload.member_id,
        course_id=course.id,
        record_id=(record.id if record is not None else None),
        name=payload.name,
        spec=payload.spec, form=payload.form, dose=payload.dose, freq=payload.freq,
        route=payload.route, days=payload.days,
        start_date=payload.start_date or course.start_date,
        end_date=payload.end_date,
        status=payload.status, stop_reason=payload.stop_reason,
        source=payload.source, photo_hash=payload.photo_hash, note=payload.note,
    )
    db.add(med)
    db.flush()
    med_svc.sync_medication_node(db, med)
    db.commit()
    db.refresh(med)
    return _med_out(db, med)


@router.post("/batch", response_model=list[MedicationOut])
def create_medications_batch(payload: MedicationBatchCreate, db: Session = Depends(get_db)):
    """拍照确认页一次保存同一次生病/慢病下的多种药。"""
    _member_or_404(db, payload.member_id)
    for item in payload.medications:
        _validate_med_dates(item.start_date, item.end_date)
    if not payload.medications:
        raise HTTPException(status_code=422, detail="至少要有一种药")
    kind = payload.kind or "sick"
    if payload.course_id is None and not (payload.course_title or payload.symptoms or payload.episode_id):
        raise HTTPException(status_code=422, detail="用药必须归属于一次生病或慢病（course_title / episode_id），不能单独存在")
    course = med_svc.get_or_create_course(
        db, payload.member_id, kind,
        title=payload.course_title, symptoms=payload.symptoms,
        episode_id=payload.episode_id, report_id=payload.report_id,
        course_id=payload.course_id,
    )
    created: list[Medication] = []
    record = _record_for(db, payload)
    for item in payload.medications:
        med = Medication(
            member_id=payload.member_id,
            course_id=course.id,
            record_id=(record.id if record is not None else None),
            name=item.name,
            spec=item.spec, form=item.form, dose=item.dose, freq=item.freq,
            route=item.route, days=item.days,
            start_date=item.start_date or course.start_date,
            end_date=item.end_date,
            status=item.status, stop_reason=item.stop_reason,
            source=item.source or ("pharmacy" if payload.photo_hash else "manual"),
            photo_hash=payload.photo_hash or item.photo_hash, note=item.note,
        )
        db.add(med)
        db.flush()
        med_svc.sync_medication_node(db, med)
        created.append(med)
    db.commit()
    for m in created:
        db.refresh(m)
    return [_med_out(db, m) for m in created]


@router.get("/{med_id}/photo")
def medication_photo(med_id: int, db: Session = Depends(get_db)):
    """用药出处照片（拍照识别时保留的原图）；FR-MED-5 要求保留原图作为出处。"""
    from fastapi.responses import FileResponse
    from ..config import UPLOAD_DIR

    med = db.get(Medication, med_id)
    if med is None:
        raise HTTPException(status_code=404, detail="用药记录不存在")
    if not med.photo_hash:
        raise HTTPException(status_code=404, detail="该用药没有出处照片（手动录入）")
    path = UPLOAD_DIR / med.photo_hash
    if not path.exists():
        raise HTTPException(status_code=404, detail="出处照片文件不存在")
    suffix = path.suffix.lower()
    media_type = "application/pdf" if suffix == ".pdf" else f"image/{suffix.lstrip('.')}"
    return FileResponse(path, media_type=media_type, headers={"Content-Disposition": "inline"})


@router.get("/{med_id}", response_model=MedicationOut)
def get_medication(med_id: int, db: Session = Depends(get_db)):
    med = db.get(Medication, med_id)
    if med is None:
        raise HTTPException(status_code=404, detail="用药记录不存在")
    return _med_out(db, med)


@router.patch("/{med_id}", response_model=MedicationOut)
def update_medication(med_id: int, payload: MedicationUpdate, db: Session = Depends(get_db)):
    med = db.get(Medication, med_id)
    if med is None:
        raise HTTPException(status_code=404, detail="用药记录不存在")
    changes = payload.model_dump(exclude_unset=True)
    new_start = changes.get("start_date", med.start_date)
    new_end = changes.get("end_date", med.end_date)
    _validate_med_dates(new_start, new_end)
    for k, v in changes.items():
        setattr(med, k, v)
    db.flush()
    med_svc.sync_medication_node(db, med)
    db.commit()
    db.refresh(med)
    return _med_out(db, med)


@router.post("/{med_id}/stop", response_model=MedicationOut)
def stop_medication(med_id: int, payload: MedicationStop, db: Session = Depends(get_db)):
    """结束用药（v0.3.1，与住院同一套逻辑）：把结束日期设为停药那天（默认今天）。
    状态由结束日期自然推导为「已用完」——填了结束日期就结束，留空就还在吃。"""
    med = db.get(Medication, med_id)
    if med is None:
        raise HTTPException(status_code=404, detail="用药记录不存在")
    today = date.today()
    med.end_date = med.end_date or today
    med.status = "stopped"
    med.stop_reason = payload.reason
    db.commit()
    db.refresh(med)
    return _med_out(db, med)


@router.delete("/{med_id}")
def delete_medication(med_id: int, db: Session = Depends(get_db)):
    med = db.get(Medication, med_id)
    if med is None:
        raise HTTPException(status_code=404, detail="用药记录不存在")
    med_svc.delete_medication_node(db, med)
    db.delete(med)
    db.commit()
    return {"ok": True}
