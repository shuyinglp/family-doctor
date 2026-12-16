from datetime import datetime

from sqlalchemy.orm import Session

from ..db import SessionLocal
from ..models import ExtractedField, ParseJob, Report
from .deident import deidentify
from .llm import extract_fields
from .local_extract import extract_fields_local
from .text_extract import extract_text


def process_report(report_id: int) -> None:
    db: Session = SessionLocal()
    try:
        report = db.get(Report, report_id)
        if report is None or report.parse_status in {"awaiting_review", "indexed"}:
            return
        job = (
            db.query(ParseJob)
            .filter(ParseJob.report_id == report_id)
            .order_by(ParseJob.id.desc())
            .first()
        )
        if job is None:
            job = ParseJob(report_id=report_id, stage="queued", status="queued")
            db.add(job)
            db.flush()

        job.status = "running"
        job.stage = "extracting_text"
        job.started_at = datetime.now()
        db.commit()

        text, pages = extract_text(report.source_file)
        report.page_count = pages
        job.stage = "llm"
        db.commit()

        clean_text = deidentify(text)
        # 优先用大模型抽取；未配置模型或调用失败时自动回退本地规则，保证无模型也能识别报告
        source = "llm"
        try:
            fields = extract_fields(clean_text)
        except Exception:
            fields = extract_fields_local(clean_text)
            source = "local"

        for item in fields:
            db.add(
                ExtractedField(
                    job_id=job.id,
                    item_name=item["item_name"],
                    value_raw=item["value_raw"],
                    unit=item["unit"],
                    ref_text=item["ref_text"],
                    flag=item["flag"],
                    confidence=item["confidence"],
                    page_no=item["page_no"],
                    confirmed=False,
                )
            )

        job.stage = "awaiting_review"
        job.status = "awaiting_review"
        job.source = source
        job.finished_at = datetime.now()
        report.parse_status = "awaiting_review"
        db.commit()
    except Exception as exc:
        try:
            if "job" in locals() and job is not None:
                job.status = "failed"
                job.error = str(exc)[:1000]
                job.finished_at = datetime.now()
            if "report" in locals() and report is not None:
                report.parse_status = "failed"
                report.parse_error = str(exc)[:1000]
            db.commit()
        except Exception:
            db.rollback()
    finally:
        db.close()
