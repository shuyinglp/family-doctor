from sqlalchemy import delete
from sqlalchemy.orm import Session

from ..models import (
    ChatMessage,
    ExtractedField,
    HealthRecord,
    Insight,
    Medication,
    Member,
    Observation,
    ObservationEditLog,
    ParseJob,
    Procedure,
    Reminder,
    Report,
    ReportSummary,
)
from .seed import seed_reference_ranges
from .storage import remove_file


def purge_member(db: Session, member_id: int) -> None:
    report_ids = [r[0] for r in db.query(Report.id).filter(Report.member_id == member_id).all()]
    observation_ids = [o[0] for o in db.query(Observation.id).filter(Observation.member_id == member_id).all()]
    job_ids = [j[0] for j in db.query(ParseJob.id).filter(ParseJob.report_id.in_(report_ids)).all()] if report_ids else []

    if job_ids:
        db.execute(delete(ExtractedField).where(ExtractedField.job_id.in_(job_ids)))
    if observation_ids:
        db.execute(delete(ObservationEditLog).where(ObservationEditLog.observation_id.in_(observation_ids)))
    db.execute(delete(Observation).where(Observation.member_id == member_id))
    # DB-06：先删子记录再删健康记录
    db.execute(delete(Procedure).where(Procedure.member_id == member_id))
    db.execute(delete(Medication).where(Medication.member_id == member_id))
    db.execute(delete(HealthRecord).where(HealthRecord.member_id == member_id))
    db.execute(delete(Insight).where(Insight.member_id == member_id))
    db.execute(delete(Reminder).where(Reminder.member_id == member_id))
    if job_ids:
        db.execute(delete(ParseJob).where(ParseJob.id.in_(job_ids)))
    if report_ids:
        db.execute(delete(ReportSummary).where(ReportSummary.report_id.in_(report_ids)))
    for report in db.query(Report).filter(Report.member_id == member_id).all():
        remove_file(report.source_file)
    db.execute(delete(Report).where(Report.member_id == member_id))
    db.execute(delete(Member).where(Member.id == member_id))
    db.commit()


def purge_report(db: Session, report_id: int) -> None:
    report = db.get(Report, report_id)
    if report is None:
        return
    job_ids = [r[0] for r in db.query(ParseJob.id).filter(ParseJob.report_id == report_id).all()]
    observation_ids = [r[0] for r in db.query(Observation.id).filter(Observation.report_id == report_id).all()]
    if job_ids:
        db.execute(delete(ExtractedField).where(ExtractedField.job_id.in_(job_ids)))
    if observation_ids:
        db.execute(delete(ObservationEditLog).where(ObservationEditLog.observation_id.in_(observation_ids)))
    # 证据里引用被删指标的结论一并作废，避免悬空引用
    for insight in db.query(Insight).all():
        evidence = insight.evidence_json or ""
        if any(str(oid) in evidence for oid in observation_ids):
            db.delete(insight)
    db.execute(delete(Observation).where(Observation.report_id == report_id))
    db.execute(delete(ReportSummary).where(ReportSummary.report_id == report_id))
    if job_ids:
        db.execute(delete(ParseJob).where(ParseJob.id.in_(job_ids)))
    remove_file(report.source_file)
    db.delete(report)
    db.commit()


def purge_all(db: Session) -> None:
    for report in db.query(Report).all():
        remove_file(report.source_file)
    for model in (
        ChatMessage,
        ExtractedField,
        ParseJob,
        ObservationEditLog,
        Observation,
        Procedure,
        Medication,
        HealthRecord,
        Insight,
        Reminder,
        ReportSummary,
        Report,
        Member,
    ):
        db.execute(delete(model))
    # 参考区间是系统基础数据，不属于用户健康档案，清理后需恢复
    seed_reference_ranges(db)
    db.commit()
