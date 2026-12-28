from datetime import datetime

from sqlalchemy.orm import Session

from ..db import SessionLocal
from ..models import ExtractedField, ParseJob, PointEvent, Report, ReportSummary
from .date_extract import extract_report_date, extract_report_location
from .deident import deidentify
from .llm import extract_fields, extract_summaries
from .local_extract import extract_fields_local, extract_summaries_local
from .report_type import detect_report_type, should_extract_indicators
from .text_extract import extract_text
from .timeline import ensure_report_node


def save_report_summaries(
    db: Session,
    report_id: int,
    rows: list[dict],
    source: str,
    model: str,
) -> None:
    """报告总结自动入档；保留用户手工编辑过的条目，不覆盖人工结果。"""
    existing = {
        row.summary_type: row
        for row in db.query(ReportSummary).filter(ReportSummary.report_id == report_id).all()
    }
    kept: set[str] = set()
    for row in rows:
        summary_type = row.get("summary_type")
        text = str(row.get("text") or "").strip()
        if summary_type not in {"overall", "abnormal", "followup"} or not text:
            continue
        kept.add(summary_type)
        item = existing.get(summary_type)
        if item is not None:
            if item.edited:
                continue
            item.text = text[:500]
            item.source_page = row.get("source_page")
            item.source_quote = str(row.get("source_quote") or "")[:120]
            item.model = model
            item.source = source
            try:
                item.confidence = max(0.0, min(1.0, float(row.get("confidence", 0.8))))
            except (TypeError, ValueError):
                item.confidence = 0.8
            continue
        db.add(ReportSummary(
            report_id=report_id,
            summary_type=summary_type,
            text=text[:500],
            source_page=row.get("source_page"),
            source_quote=str(row.get("source_quote") or "")[:120],
            model=model,
            source=source,
            confidence=max(0.0, min(1.0, float(row.get("confidence", 0.8) or 0.8))),
            edited=False,
        ))
    for summary_type, item in existing.items():
        if summary_type not in kept and not item.edited:
            db.delete(item)
    db.flush()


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
        # FR-03-1：解析阶段自动识别检查日期；上传时未手填才写入识别值，不覆盖用户填写。
        if report.report_date is None:
            detected_date = extract_report_date(text, report.original_name)
            if detected_date is not None:
                report.report_date = detected_date
        # 报告正文的机构/地点填回报告，供时间线卡片展示与同院归段使用。
        if not report.hospital:
            report.hospital = extract_report_location(text)
        # FR-13：报告类型自动识别（仅在未人工指定 / 未识别时执行；manual 不覆盖）
        if report.report_type_source != "manual" and (
            not report.report_type or report.report_type == "其他" or report.report_type_source == "default"
        ):
            detected_type, type_source, type_conf = detect_report_type(text, report.original_name)
            report.report_type = detected_type
            report.report_type_source = type_source
            report.report_type_confidence = type_conf
            # 类型定下来后同步时间线 event_type（映射在 ensure_report_node 内）
            node = db.query(PointEvent).filter(PointEvent.report_id == report.id).first()
            if node is not None:
                from .timeline import _event_type_for_report
                node.event_type = _event_type_for_report(report.report_type)
                node.title = f"{report.report_type}记录" if report.report_type else "检验记录"
        # 报告日期/地点一旦识别，立即同步时间线节点；时间线只认报告日期。
        ensure_report_node(db, report)
        job.stage = "extracting_fields"
        db.commit()

        clean_text = deidentify(text)
        # 抽取策略：影像 / 病理 / 出院小结 / 门诊只写摘要，不生成数值指标（FR-13）
        if should_extract_indicators(report.report_type):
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
        else:
            # 非指标类报告：跳过字段抽取，只走摘要通道
            source = "local"

        # 报告总结：配置模型优先；模型不可用或未提取到内容时回退本地规则。
        job.stage = "summarizing"
        db.commit()
        summary_rows: list[dict] = []
        summary_source = "llm"
        summary_model = ""
        try:
            summary_rows, summary_model = extract_summaries(clean_text)
        except Exception:
            summary_rows = []
        if not summary_rows:
            summary_rows = extract_summaries_local(clean_text)
            summary_source = "local"
            summary_model = "local-fallback"
        save_report_summaries(db, report.id, summary_rows, summary_source, summary_model)

        # v4.2 健康数据库：抽取非数值类体检数据（主检建议/影像结论/科室小结/问卷）
        try:
            from .profile_extract import extract_profile_findings, save_findings
            findings = extract_profile_findings(text)
            save_findings(db, report, findings)
        except Exception:
            pass  # 非数值抽取失败不阻断解析主流程

        job.stage = "confirming"
        db.commit()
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
