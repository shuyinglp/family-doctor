"""健康记录 API（HealthRecord，v0.3.0 架构定稿）。

健康记录 = 一次生病 / 一次常规体检（时间线唯一一等实体）；
检测报告 / 用药 / 手术 是它的子记录。
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import HealthRecord, Medication, Procedure, Report
from ..schemas import (
    HealthRecordCreate,
    HealthRecordDetailOut,
    HealthRecordOut,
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
        timeline_node_id=rec.timeline_node_id, report_count=rc, medication_count=mc, procedure_count=pc,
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
    if rec.timeline_node_id is not None:
        from ..models import TimelineNode
        node = db.get(TimelineNode, rec.timeline_node_id)
        if node is not None and node.node_kind == "episode":
            node.end_status = "ended_dated"
            node.end_date = rec.end_date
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
    if proc.timeline_node_id is not None:
        from ..models import TimelineNode
        node = db.get(TimelineNode, proc.timeline_node_id)
        if node is not None:
            db.delete(node)
    db.delete(proc)
    db.commit()
    return {"ok": True}
