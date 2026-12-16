from datetime import date
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from ..config import UPLOAD_DIR
from ..db import get_db
from ..models import ExtractedField, Member, Observation, ParseJob, Report
from ..schemas import ConfirmPayload, ExtractedFieldOut, ParseJobOut, ReportOut
from ..services.parser import process_report
from ..services.storage import remove_file, save_upload
from ..services.timeline import ensure_report_node
from ..services.values import item_code_for, category_for, parse_reference, resolve_flag, to_number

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
    background: BackgroundTasks,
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
        parse_status="queued",
    )
    db.add(report)
    db.flush()
    # 报告入库即生成报告型时间点节点（report_id 1:1，重复调用幂等）
    ensure_report_node(db, report)
    db.add(ParseJob(report_id=report.id, stage="queued", status="queued"))
    db.commit()
    db.refresh(report)
    background.add_task(process_report, report.id)
    return report


@router.get("/{report_id}/fields", response_model=list[ExtractedFieldOut])
def get_extracted_fields(report_id: int, db: Session = Depends(get_db)):
    if db.get(Report, report_id) is None:
        raise HTTPException(status_code=404, detail="报告不存在")
    jobs = db.query(ParseJob.id).filter(ParseJob.report_id == report_id).all()
    job_ids = [row[0] for row in jobs]
    if not job_ids:
        return []
    return (
        db.query(ExtractedField)
        .filter(ExtractedField.job_id.in_(job_ids))
        .order_by(ExtractedField.id)
        .all()
    )


@router.get("/{report_id}/job", response_model=ParseJobOut)
def get_parse_job(report_id: int, db: Session = Depends(get_db)):
    job = (
        db.query(ParseJob)
        .filter(ParseJob.report_id == report_id)
        .order_by(ParseJob.id.desc())
        .first()
    )
    if job is None:
        raise HTTPException(status_code=404, detail="解析任务不存在")
    return job


@router.get("/{report_id}/file")
def report_file(report_id: int, db: Session = Depends(get_db)):
    report = db.get(Report, report_id)
    if report is None:
        raise HTTPException(status_code=404, detail="报告不存在")
    path = UPLOAD_DIR / report.source_file
    if not path.exists():
        raise HTTPException(status_code=404, detail="原始文件不存在")
    suffix = path.suffix.lower()
    media_type = "application/pdf" if suffix == ".pdf" else f"image/{suffix.lstrip('.')}"
    return FileResponse(path, media_type=media_type, filename=report.original_name)


@router.post("/{report_id}/confirm", response_model=ReportOut)
def confirm_report(report_id: int, payload: ConfirmPayload, db: Session = Depends(get_db)):
    report = db.get(Report, report_id)
    if report is None:
        raise HTTPException(status_code=404, detail="报告不存在")

    job_ids = [row[0] for row in db.query(ParseJob.id).filter(ParseJob.report_id == report_id).all()]
    field_map = {}
    if job_ids:
        field_map = {
            row.id: row
            for row in db.query(ExtractedField).filter(ExtractedField.job_id.in_(job_ids)).all()
        }

    measured_at = report.report_date or date.today()
    # 幂等：同一报告同一天同一项目只入库一次，避免重复点击或重名行触发唯一约束
    existing_names = {
        row[0]
        for row in db.query(Observation.item_name)
        .filter(
            Observation.member_id == report.member_id,
            Observation.report_id == report.id,
            Observation.measured_at == measured_at,
        )
        .all()
    }
    for item in payload.fields:
        field = field_map.get(item.id)
        if field is None:
            continue
        name = item.item_name or field.item_name
        if name in existing_names:
            field.confirmed = True
            continue
        existing_names.add(name)
        raw = item.value_raw or field.value_raw
        unit = item.unit if item.unit is not None else field.unit
        ref_text = item.ref_text if item.ref_text is not None else field.ref_text
        low, high = parse_reference(ref_text)
        flag = item.flag if item.flag in {"normal", "high", "low", "unknown"} else resolve_flag(to_number(raw), low, high)
        observation = Observation(
            member_id=report.member_id,
            report_id=report.id,
            item_code=item_code_for(name),
            item_name=name,
            category=category_for(name),
            value_raw=raw,
            value_num=to_number(raw),
            unit=unit,
            ref_low=low,
            ref_high=high,
            ref_text=ref_text,
            ref_source="report" if low is not None or high is not None else "none",
            flag=flag,
            confidence=field.confidence,
            page_no=field.page_no,
            region=field.region,
            measured_at=measured_at,
        )
        db.add(observation)
        db.flush()
        field.confirmed = True

    # 幂等更新报告节点摘要与指标计数；报告节点在上传时已生成
    ensure_report_node(db, report)
    report.parse_status = "indexed"
    db.commit()
    db.refresh(report)
    return report
