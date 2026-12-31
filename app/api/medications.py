"""用药记录 API（v0.3.0，FR-MED）。

用药是健康记录（HealthRecord）的子记录，通过 record_id 归属一次生病/慢病。
路由顺序：静态路径（/parse、/search）放在 /{id} 之前。
"""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import HealthRecord, Medication, Member
from ..schemas import (
    MedicationBatchCreate,
    MedicationCreate,
    MedicationOut,
    MedicationParseResult,
    MedicationStop,
    MedicationSummaryOut,
    MedicationUpdate,
)
from ..services import medication as med_svc
from ..services.storage import save_upload

router = APIRouter(prefix="/medications", tags=["medications"])


def _med_out(db: Session, m: Medication) -> MedicationOut:
    rec = db.get(HealthRecord, m.record_id) if m.record_id else None
    data = MedicationOut.model_validate(m).model_dump()
    # v0.3.1：状态按「开始日期 + 天数」自动推导（不再手动选）；中途停 = 把天数改小
    data["status"] = med_svc.effective_status(m)
    data["course_kind"] = rec.kind if rec else ""
    data["course_title"] = (rec.title if rec else "") or ""
    data["symptoms"] = (rec.symptoms if rec else "") or ""
    data["episode_id"] = rec.id if rec else None
    return MedicationOut(**data)


def _require_record(db: Session, member_id: int, record_id: int | None) -> HealthRecord:
    """用药必须挂到一条健康记录（必填 record_id，且必须属于该成员）。"""
    if record_id is None:
        raise HTTPException(status_code=422, detail="用药必须归属于一条健康记录（请指定 record_id）")
    rec = db.get(HealthRecord, record_id)
    if rec is None or rec.member_id != member_id:
        raise HTTPException(status_code=404, detail="所属健康记录不存在或不属于该成员")
    return rec


def _member_or_404(db: Session, member_id: int) -> Member:
    member = db.get(Member, member_id)
    if member is None:
        raise HTTPException(status_code=404, detail="成员不存在")
    return member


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

@router.get("/summary", response_model=MedicationSummaryOut)
def medication_summary(
    member_id: int,
    limit: int = 5,
    db: Session = Depends(get_db),
):
    """成员主页「最近用药」卡片：按病程（健康记录）分组，后端统计 + 排序取前 limit 组。

    - 分组：record_id 相同的药归一组（一次生病/慢病）；record_id 为空的药归「独立用药」组。
    - 组内：药按 ongoing 优先、start_date 倒序、id 倒序；每组最多返回 limit 个药（meds），
      course_count = 该组总用药数（不受 limit 截断，前端「+N 种」用）。
    - 组间排序：进行中（任一种药 ongoing）在前 → 组起始日期（病程 start_date 或组内最早用药 start_date）倒序 → record_id 倒序。
    - total = 用药总条数；ongoing = 在吃条数；event_total = 分组总数（不受 limit 截断）。
    """
    if db.get(Member, member_id) is None:
        raise HTTPException(status_code=404, detail="成员不存在")
    limit = max(1, min(50, limit or 5))
    all_rows = db.query(Medication).filter(Medication.member_id == member_id).all()
    status_of = {m.id: med_svc.effective_status(m) for m in all_rows}
    total = len(all_rows)
    ongoing = sum(1 for s in status_of.values() if s == "ongoing")

    # 按 record_id 分组（None = 独立用药组）
    groups: dict[int | None, list[Medication]] = {}
    for m in all_rows:
        groups.setdefault(m.record_id, []).append(m)

    records: dict[int, HealthRecord] = {}
    rec_ids = [rid for rid in groups if rid is not None]
    if rec_ids:
        records = {r.id: r for r in db.query(HealthRecord).filter(HealthRecord.id.in_(rec_ids)).all()}

    _KIND_LABEL = {"sick": "日常生病", "checkup": "常规体检", "chronic": "长期疾病"}

    def _med_sort_key(m: Medication):
        return (
            0 if status_of[m.id] == "ongoing" else 1,
            -(m.start_date.toordinal() if m.start_date else 0),
            -m.id,
        )

    def _group_start(rid: int | None, meds: list[Medication]) -> date:
        """组起始日期：优先病程 start_date，其次组内最早用药 start_date。"""
        rec = records.get(rid) if rid is not None else None
        if rec is not None and rec.start_date:
            return rec.start_date
        ds = [m.start_date for m in meds if m.start_date]
        return min(ds) if ds else date.min

    def _group_ongoing(meds: list[Medication]) -> bool:
        return any(status_of[m.id] == "ongoing" for m in meds)

    ordered_groups = sorted(
        groups.items(),
        key=lambda kv: (
            0 if _group_ongoing(kv[1]) else 1,
            -_group_start(kv[0], kv[1]).toordinal(),
            -(kv[0] or 0),
        ),
    )
    event_total = len(ordered_groups)

    events: list[dict] = []
    for rid, meds in ordered_groups[:limit]:
        meds_sorted = sorted(meds, key=_med_sort_key)
        rec = records.get(rid) if rid is not None else None
        events.append({
            "record_id": rid,
            "kind": rec.kind if rec else "",
            "kind_label": _KIND_LABEL.get(rec.kind, "") if rec else "",
            "title": (rec.title if rec else "") or "",
            "start_date": rec.start_date.isoformat() if (rec and rec.start_date) else None,
            "end_date": rec.end_date.isoformat() if (rec and rec.end_date) else None,
            "course_count": len(meds_sorted),
            "meds": [_med_out(db, m) for m in meds_sorted[:limit]],
            "med_names": [m.name for m in meds_sorted[:limit]],
        })

    return MedicationSummaryOut(
        total=total,
        ongoing=ongoing,
        events=events,
        event_total=event_total,
    )


@router.get("", response_model=list[MedicationOut])
def list_medications(
    member_id: int | None = None,
    record_id: int | None = None,
    status: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    q: str | None = None,
    limit: int = 200,
    db: Session = Depends(get_db),
):
    rows = med_svc.list_medications(db, member_id, record_id, None, date_from, date_to, q, limit)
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
    record = _require_record(db, payload.member_id, payload.record_id)
    med = Medication(
        member_id=payload.member_id,
        record_id=record.id,
        name=payload.name,
        spec=payload.spec, form=payload.form, dose=payload.dose, freq=payload.freq,
        route=payload.route, days=payload.days,
        start_date=payload.start_date or record.start_date,
        end_date=payload.end_date,
        status=payload.status, stop_reason=payload.stop_reason,
        source=payload.source, photo_hash=payload.photo_hash, note=payload.note,
    )
    db.add(med)
    db.flush()
    db.commit()
    db.refresh(med)
    return _med_out(db, med)


@router.post("/batch", response_model=list[MedicationOut])
def create_medications_batch(payload: MedicationBatchCreate, db: Session = Depends(get_db)):
    """拍照确认页一次保存同一健康记录下的多种药。"""
    _member_or_404(db, payload.member_id)
    for item in payload.medications:
        _validate_med_dates(item.start_date, item.end_date)
    if not payload.medications:
        raise HTTPException(status_code=422, detail="至少要有一种药")
    record = _require_record(db, payload.member_id, payload.record_id)
    created: list[Medication] = []
    for item in payload.medications:
        med = Medication(
            member_id=payload.member_id,
            record_id=record.id,
            name=item.name,
            spec=item.spec, form=item.form, dose=item.dose, freq=item.freq,
            route=item.route, days=item.days,
            start_date=item.start_date or record.start_date,
            end_date=item.end_date,
            status=item.status, stop_reason=item.stop_reason,
            source=item.source or ("pharmacy" if payload.photo_hash else "manual"),
            photo_hash=payload.photo_hash or item.photo_hash, note=item.note,
        )
        db.add(med)
        db.flush()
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
