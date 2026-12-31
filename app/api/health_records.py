"""健康记录 API（HealthRecord，v0.3.0 架构定稿）。

健康记录 = 一次生病 / 一次常规体检（时间线唯一一等实体）；
检测报告 / 用药 / 手术 是它的子记录。
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import HealthRecord, Medication, Member, Procedure, Report
from ..schemas import (
    HealthRecordCreate,
    HealthRecordDetailOut,
    HealthRecordListOut,
    HealthRecordOut,
    HealthRecordPageOut,
    HealthRecordUpdate,
    ProcedureCreate,
    ProcedureOut,
    ProcedureUpdate,
    RecordReportAttach,
)
from ..services import health_record as hr_svc

router = APIRouter(prefix="/health-records", tags=["health-records"])


def _out(db: Session, rec: HealthRecord) -> HealthRecordOut:
    rc = db.query(Report).filter(Report.record_id == rec.id).count()
    mc = db.query(Medication).filter(Medication.record_id == rec.id).count()
    pc = db.query(Procedure).filter(Procedure.record_id == rec.id).count()
    return HealthRecordOut(
        id=rec.id, member_id=rec.member_id, kind=rec.kind, title=rec.title,
        symptoms=rec.symptoms, hospital=rec.hospital, start_date=rec.start_date,
        end_date=rec.end_date, end_status=rec.end_status, is_hospitalized=rec.is_hospitalized,
        hospital_start_date=rec.hospital_start_date, hospital_end_date=rec.hospital_end_date,
        timeline_node_id=None, report_count=rc, medication_count=mc, procedure_count=pc,
    )


def _get(db: Session, record_id: int) -> HealthRecord:
    rec = db.get(HealthRecord, record_id)
    if rec is None:
        raise HTTPException(status_code=404, detail="健康记录不存在")
    return rec


@router.get("", response_model=list[HealthRecordOut])
def list_records(member_id: int | None = None, kind: str | None = None, q: str | None = None, db: Session = Depends(get_db)):
    rows = hr_svc.list_records(db, member_id=member_id, kind=kind, q=q)
    return [_out(db, r) for r in rows]


@router.get("/page", response_model=HealthRecordPageOut)
def list_records_page(
    member_id: int | None = None,
    kind: str | None = None,
    q: str | None = None,
    page: int = 1,
    page_size: int = 8,
    focus_id: int | None = None,
    db: Session = Depends(get_db),
):
    """健康记录表格（v0.3.7）：服务端筛选 + 排序 + 分页。

    - 排序：start_date DESC（空值最后）, id DESC（与 /health-records 同口径）；
    - member_id / kind / q 服务端筛选；q 模糊搜 title / symptoms / hospital；
    - 每行附 member_name 与 报告/用药/手术 计数（一次分组查询，避免 N+1）；
    - 前端不排序、不计数、不截断：total 为筛选后的总条数，items 为当前页；
    - focus_id：外部跳转定位（如健康历程「去健康记录」携带 record_id）。服务端按同一排序
      算出该记录所在页码并直接返回该页（page 以它为准），focus_found 告知是否在结果里，
      避免前端翻不到页、定位不到。
    """
    page_size = max(1, min(50, page_size or 8))
    page = max(1, page or 1)

    query = db.query(HealthRecord)
    if member_id is not None:
        if db.get(Member, member_id) is None:
            raise HTTPException(status_code=404, detail="成员不存在")
        query = query.filter(HealthRecord.member_id == member_id)
    if kind:
        query = query.filter(HealthRecord.kind == kind)
    kw = (q or "").strip()
    if kw:
        like = f"%{kw}%"
        query = query.filter(
            or_(
                HealthRecord.title.ilike(like),
                HealthRecord.symptoms.ilike(like),
                HealthRecord.hospital.ilike(like),
            )
        )

    total = query.count()

    # 外部跳转定位：按同一排序（start_date DESC NULLS LAST, id DESC）算出该记录排第几行 → 落在第几页
    focus_found = False
    if focus_id is not None:
        target = query.filter(HealthRecord.id == focus_id).first()
        if target is not None:
            focus_found = True
            same = HealthRecord
            if target.start_date is not None:
                before = query.filter(
                    or_(
                        same.start_date > target.start_date,
                        (same.start_date == target.start_date) & (same.id > target.id),
                    )
                ).count()
            else:
                # 空日期排在最后：先数有日期的，再在同为空日期的里按 id 倒序数
                before = query.filter(or_(same.start_date.isnot(None), same.id > target.id)).count()
            page = before // page_size + 1

    pages = max(1, (total + page_size - 1) // page_size)
    page = min(page, pages)
    rows = (
        query.order_by(HealthRecord.start_date.desc().nullslast(), HealthRecord.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )

    ids = [r.id for r in rows]

    def _count_by_record(model) -> dict[int, int]:
        if not ids:
            return {}
        return {
            rid: int(cnt)
            for rid, cnt in db.query(model.record_id, func.count(model.id))
            .filter(model.record_id.in_(ids))
            .group_by(model.record_id)
            .all()
        }

    rc_map = _count_by_record(Report)
    mc_map = _count_by_record(Medication)
    pc_map = _count_by_record(Procedure)

    member_ids = {r.member_id for r in rows}
    member_names: dict[int, str] = {}
    if member_ids:
        member_names = {
            m.id: m.name for m in db.query(Member).filter(Member.id.in_(member_ids)).all()
        }

    items = [
        HealthRecordListOut.model_validate(r).model_copy(
            update={
                "member_name": member_names.get(r.member_id, ""),
                "report_count": rc_map.get(r.id, 0),
                "medication_count": mc_map.get(r.id, 0),
                "procedure_count": pc_map.get(r.id, 0),
            }
        )
        for r in rows
    ]
    return HealthRecordPageOut(items=items, total=total, page=page, page_size=page_size, pages=pages, focus_found=focus_found)


@router.post("", response_model=HealthRecordOut)
def create_record(payload: HealthRecordCreate, db: Session = Depends(get_db)):
    rec = hr_svc.create_record(db, payload)
    db.commit()
    db.refresh(rec)
    return _out(db, rec)


@router.get("/{record_id}", response_model=HealthRecordDetailOut)
def get_record(record_id: int, db: Session = Depends(get_db)):
    rec = _get(db, record_id)
    return hr_svc.record_detail(db, rec)


@router.patch("/{record_id}", response_model=HealthRecordOut)
def update_record(record_id: int, payload: HealthRecordUpdate, db: Session = Depends(get_db)):
    rec = _get(db, record_id)
    hr_svc.update_record(db, rec, payload)
    db.commit()
    db.refresh(rec)
    return _out(db, rec)


@router.delete("/{record_id}")
def delete_record(record_id: int, db: Session = Depends(get_db)):
    rec = _get(db, record_id)
    hr_svc.delete_record(db, rec)
    db.commit()
    return {"ok": True}


@router.post("/{record_id}/end", response_model=HealthRecordOut)
def end_record(record_id: int, db: Session = Depends(get_db)):
    """结束这次健康记录（生病：标记已结束）。"""
    rec = _get(db, record_id)
    from datetime import date as _date
    rec.end_status = "ended_dated"
    rec.end_date = rec.end_date or _date.today()
    db.commit()
    db.refresh(rec)
    return _out(db, rec)


# ─────────────────────────── 子记录：检测报告 ───────────────────────────

@router.post("/{record_id}/reports", response_model=HealthRecordDetailOut)
def attach_report(record_id: int, payload: RecordReportAttach, db: Session = Depends(get_db)):
    rec = _get(db, record_id)
    hr_svc.attach_report(db, rec, payload.report_id)
    db.commit()
    return hr_svc.record_detail(db, rec)


@router.delete("/{record_id}/reports/{report_id}", response_model=HealthRecordDetailOut)
def detach_report(record_id: int, report_id: int, db: Session = Depends(get_db)):
    """把某份报告从这条健康记录移出（解绑）：report.record_id 置空，报告保留在「报告与校对」。

    不删报告本身（删单份报告在「报告与校对」）。
    """
    rec = _get(db, record_id)
    rep = db.get(Report, report_id)
    if rep is None or rep.record_id != rec.id:
        raise HTTPException(status_code=404, detail="这份报告不属于该健康记录")
    rep.record_id = None
    db.commit()
    return hr_svc.record_detail(db, rec)


# ─────────────────────────── 子记录：手术 ───────────────────────────

@router.post("/{record_id}/procedures", response_model=ProcedureOut)
def create_procedure(record_id: int, payload: ProcedureCreate, db: Session = Depends(get_db)):
    rec = _get(db, record_id)
    proc = hr_svc.create_procedure(db, rec, payload)
    db.commit()
    db.refresh(proc)
    return ProcedureOut.model_validate(proc)


@router.get("/{record_id}/procedures", response_model=list[ProcedureOut])
def list_procedures(record_id: int, db: Session = Depends(get_db)):
    _get(db, record_id)
    rows = db.query(Procedure).filter(Procedure.record_id == record_id).order_by(Procedure.id).all()
    return [ProcedureOut.model_validate(p) for p in rows]


@router.patch("/{record_id}/procedures/{proc_id}", response_model=ProcedureOut)
def update_procedure(record_id: int, proc_id: int, payload: ProcedureUpdate, db: Session = Depends(get_db)):
    proc = db.get(Procedure, proc_id)
    if proc is None or proc.record_id != record_id:
        raise HTTPException(status_code=404, detail="手术记录不存在")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(proc, k, v)
    db.commit()
    db.refresh(proc)
    return ProcedureOut.model_validate(proc)


@router.delete("/{record_id}/procedures/{proc_id}")
def delete_procedure(record_id: int, proc_id: int, db: Session = Depends(get_db)):
    proc = db.get(Procedure, proc_id)
    if proc is None or proc.record_id != record_id:
        raise HTTPException(status_code=404, detail="手术记录不存在")
    db.delete(proc)
    db.commit()
    return {"ok": True}
