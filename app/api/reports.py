from datetime import date
from pathlib import Path
from urllib.parse import quote

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from ..config import UPLOAD_DIR
from ..db import get_db
from ..models import ExtractedField, Member, Observation, ParseJob, Report, ReportSummary, TimelineNode
from ..schemas import (
    ConfirmPayload,
    ConfirmResult,
    ExtractedFieldOut,
    ParseJobOut,
    ReportOut,
    ReportPatch,
    ReportSummaryOut,
    ReportSummaryPatch,
)
from ..services.parser import process_report
from ..services.report_type import normalize_report_type
from ..services.storage import remove_file, save_upload
from ..services.units import normalize_observation
from ..services.timeline import ensure_report_node
from ..services.values import (
    category_for, classify_field, is_descriptive, item_code_for,
    parse_reference, resolve_flag, to_number,
)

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
    report_type: str = Form(""),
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

    # FR-13：留空 = 自动识别；人工传值 = manual 并别名归一
    manual_type = normalize_report_type(report_type) if (report_type or "").strip() else ""
    report = Report(
        member_id=member_id,
        report_type=manual_type or "其他",
        report_type_source="manual" if manual_type else "default",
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


@router.patch("/{report_id}", response_model=ReportOut)
def patch_report(report_id: int, payload: ReportPatch, db: Session = Depends(get_db)):
    report = db.get(Report, report_id)
    if report is None:
        raise HTTPException(status_code=404, detail="报告不存在")
    if db.get(Member, payload.member_id) is None:
        raise HTTPException(status_code=404, detail="成员不存在")
    if report.parse_status == "indexed" and payload.member_id != report.member_id:
        raise HTTPException(status_code=409, detail="已入库报告不可修改归属成员")
    report.member_id = payload.member_id
    # FR-13：人工改类型 → source='manual'，重解析不覆盖；同步时间线节点的 event_type / title
    if payload.report_type is not None and payload.report_type.strip():
        normalized_type = normalize_report_type(payload.report_type)
        report.report_type = normalized_type
        report.report_type_source = "manual"
        report.report_type_confidence = 1.0
        node = db.query(TimelineNode).filter(TimelineNode.report_id == report_id).first()
        if node is not None:
            from ..services.timeline import _event_type_for_report
            node.event_type = _event_type_for_report(normalized_type)
            node.title = f"{normalized_type}记录"
    # v5.19：体检机构/地点（时间线节点「报告 · 机构」读取 Report.hospital）
    if payload.hospital is not None and payload.hospital.strip():
        report.hospital = payload.hospital.strip()[:128]
    db.query(TimelineNode).filter(TimelineNode.report_id == report_id).update({TimelineNode.member_id: payload.member_id})
    db.commit()
    db.refresh(report)
    return report


@router.delete("/{report_id}", status_code=204)
def delete_report(report_id: int, db: Session = Depends(get_db)):
    report = db.get(Report, report_id)
    if report is None:
        raise HTTPException(status_code=404, detail="报告不存在")
    from ..services.purge import purge_report

    purge_report(db, report_id)


@router.get("/{report_id}/impact")
def report_delete_impact(report_id: int, db: Session = Depends(get_db)):
    """删除报告前的影响范围：报告、指标、摘要、时间线节点各多少条会被清理。"""
    report = db.get(Report, report_id)
    if report is None:
        raise HTTPException(status_code=404, detail="报告不存在")
    return {
        "observations": db.query(Observation.id).filter(Observation.report_id == report_id).count(),
        "summaries": db.query(ReportSummary.id).filter(ReportSummary.report_id == report_id).count(),
        "nodes": db.query(TimelineNode.id).filter(TimelineNode.report_id == report_id).count(),
    }


@router.get("/{report_id}/summaries", response_model=list[ReportSummaryOut])
def list_report_summaries(report_id: int, db: Session = Depends(get_db)):
    if db.get(Report, report_id) is None:
        raise HTTPException(status_code=404, detail="报告不存在")
    order = {"overall": 0, "abnormal": 1, "followup": 2}
    rows = db.query(ReportSummary).filter(ReportSummary.report_id == report_id).all()
    return sorted(rows, key=lambda row: (order.get(row.summary_type, 9), row.id))


@router.patch("/{report_id}/summaries/{summary_id}", response_model=ReportSummaryOut)
def update_report_summary(report_id: int, summary_id: int, payload: ReportSummaryPatch, db: Session = Depends(get_db)):
    summary = (
        db.query(ReportSummary)
        .filter(ReportSummary.id == summary_id, ReportSummary.report_id == report_id)
        .first()
    )
    if summary is None:
        raise HTTPException(status_code=404, detail="报告总结不存在")
    summary.text = payload.text.strip()
    summary.edited = True
    db.commit()
    db.refresh(summary)
    return summary


@router.get("/{report_id}/fields", response_model=list[ExtractedFieldOut])
def get_extracted_fields(report_id: int, db: Session = Depends(get_db)):
    if db.get(Report, report_id) is None:
        raise HTTPException(status_code=404, detail="报告不存在")
    jobs = db.query(ParseJob.id).filter(ParseJob.report_id == report_id).all()
    job_ids = [row[0] for row in jobs]
    if not job_ids:
        return []
    fields = (
        db.query(ExtractedField)
        .filter(ExtractedField.job_id.in_(job_ids))
        .order_by(ExtractedField.id)
        .all()
    )
    # FR-03-2：排序 异常 → 标准 item_code → 数值型 → 页码；并补充分组标签
    def sort_key(f: ExtractedField):
        abnormal = 0 if f.flag in {"high", "low"} else 1
        numeric = 0 if to_number(f.value_raw) is not None else 1
        code = item_code_for(f.item_name)
        return (abnormal, 0 if code != "OTHER" else 1, code, numeric, f.page_no or 0, f.id)

    out = []
    for f in sorted(fields, key=sort_key):
        tags = classify_field(f.item_name, f.value_raw, f.unit, f.ref_text, f.flag, f.confidence)
        out.append(ExtractedFieldOut.model_validate(f).model_copy(update=tags))
    return out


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
    # HR-1：系统内内嵌查看，禁止下载。用 inline 并在需要下载时由前端单独处理。
    safe_name = quote(report.original_name)
    headers = {"Content-Disposition": f"inline; filename*=UTF-8''{safe_name}"}
    return FileResponse(path, media_type=media_type, headers=headers)


@router.post("/{report_id}/confirm", response_model=ConfirmResult)
def confirm_report(report_id: int, payload: ConfirmPayload, db: Session = Depends(get_db)):
    report = db.get(Report, report_id)
    if report is None:
        raise HTTPException(status_code=404, detail="报告不存在")

    # FR-03-1：校对页可改检查日期；确认入库以该日期为 measured_at。禁止静默回退导入当天。
    effective_date = report.report_date
    if payload.report_date:
        effective_date = _parse_date(payload.report_date)
        report.report_date = effective_date
    if effective_date is None:
        raise HTTPException(
            status_code=422,
            detail="检查日期缺失：请在校对页填写检查日期后再入库（不会自动使用导入当天）",
        )
    measured_at = effective_date

    job_ids = [row[0] for row in db.query(ParseJob.id).filter(ParseJob.report_id == report_id).all()]
    field_map = {}
    if job_ids:
        field_map = {
            row.id: row
            for row in db.query(ExtractedField).filter(ExtractedField.job_id.in_(job_ids)).all()
        }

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
    inserted = 0
    abnormal = 0
    for item in payload.fields:
        field = field_map.get(item.id)
        if field is None:
            continue
        name = item.item_name or field.item_name
        raw = item.value_raw or field.value_raw
        unit = item.unit if item.unit is not None else field.unit
        # FR-03-2 服务端拦截：描述性/非数值字段即使用户勾选也不生成指标
        if is_descriptive(name, raw, unit):
            field.confirmed = True
            continue
        if name in existing_names:
            field.confirmed = True
            continue
        existing_names.add(name)
        ref_text = item.ref_text if item.ref_text is not None else field.ref_text
        low, high = parse_reference(ref_text)
        flag = item.flag if item.flag in {"normal", "high", "low", "unknown"} else resolve_flag(to_number(raw), low, high)
        code = item_code_for(name)
        value_num = to_number(raw)
        # FR-14：单位归一（只写 analysis_* 新列，原文与 flag 不动）
        unit_norm = normalize_observation(code, value_num, unit)
        observation = Observation(
            member_id=report.member_id,
            report_id=report.id,
            item_code=code,
            item_name=name,
            category=category_for(name),
            value_raw=raw,
            value_num=value_num,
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
            analysis_value=unit_norm["analysis_value"],
            analysis_unit=unit_norm["analysis_unit"],
            unit_convert_note=unit_norm["unit_convert_note"],
            unit_source=unit_norm["unit_source"],
        )
        db.add(observation)
        db.flush()
        field.confirmed = True
        inserted += 1
        if flag in {"high", "low"}:
            abnormal += 1

    # 幂等更新报告节点摘要与指标计数；报告节点在上传时已生成
    ensure_report_node(db, report)
    report.parse_status = "indexed"
    db.commit()
    db.refresh(report)
    # FR-03-4：返回即时反馈数据
    return ConfirmResult(
        report_id=report.id,
        inserted=inserted,
        abnormal=abnormal,
        measured_at=measured_at,
    )
