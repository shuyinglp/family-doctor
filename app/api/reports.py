from datetime import date

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Member, ParseJob, Report
from ..schemas import ReportOut
from ..services.storage import save_upload

router = APIRouter(prefix="/reports", tags=["reports"])


def _parse_date(value: str) -> date | None:
    if not value:
        return None
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="报告日期格式应为 YYYY-MM-DD") from exc


@router.get("", response_model=list[ReportOut])
def list_reports(member_id: int | None = None, db: Session = Depends(get_db)):
    query = db.query(Report)
    if member_id is not None:
        query = query.filter(Report.member_id == member_id)
    return query.order_by(Report.report_date.desc(), Report.id.desc()).all()


@router.post("", response_model=ReportOut, status_code=201)
def upload_report(
    member_id: int = Form(...),
    report_type: str = Form("其他"),
    hospital: str = Form(""),
    report_date: str = Form(""),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
):
    if db.get(Member, member_id) is None:
        raise HTTPException(status_code=404, detail="成员不存在")

    relative_name, file_hash = save_upload(file)
    if db.query(Report).filter(Report.file_hash == file_hash).first():
        from ..services.storage import remove_file

        remove_file(relative_name)
        raise HTTPException(status_code=409, detail="该文件已导入过")

    report = Report(
        member_id=member_id,
        report_type=report_type,
        hospital=hospital,
        report_date=_parse_date(report_date),
        original_name=file.filename or relative_name,
        source_file=relative_name,
        file_hash=file_hash,
        parse_status="uploaded",
    )
    db.add(report)
    db.flush()
    db.add(ParseJob(report_id=report.id, stage="queued", status="queued"))
    db.commit()
    db.refresh(report)
    return report


@router.get("/{report_id}/fields")
def get_extracted_fields(report_id: int, db: Session = Depends(get_db)):
    if db.get(Report, report_id) is None:
        raise HTTPException(status_code=404, detail="报告不存在")
    return []


@router.post("/{report_id}/confirm", response_model=ReportOut)
def confirm_report(report_id: int, db: Session = Depends(get_db)):
    report = db.get(Report, report_id)
    if report is None:
        raise HTTPException(status_code=404, detail="报告不存在")
    report.parse_status = "indexed"
    db.commit()
    db.refresh(report)
    return report
