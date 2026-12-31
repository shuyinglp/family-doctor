from datetime import date
from pathlib import Path
from urllib.parse import quote

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from ..config import UPLOAD_DIR
from ..db import SessionLocal, get_db
from ..models import ExtractedField, HealthRecord, Member, Observation, ParseJob, Report, ReportSummary
from ..schemas import (
    CheckupUploadResult,
    ConfirmField,
    ConfirmPayload,
    ConfirmResult,
    ExtractedFieldOut,
    HealthRecordOut,
    ParseJobOut,
    PendingReportSummaryOut,
    ReportListOut,
    ReportOut,
    ReportPageOut,
    ReportPatch,
    ReportPreviewField,
    ReportPreviewOut,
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


def _pending_confirm_counts(db: Session, report_ids: list[int]) -> dict[int, int]:
    """每份报告「需确认且尚未确认」的字段数（未入库的需确认项）。
    已确认的字段（用户校对后入库/自动入库）不再计入。"""
    if not report_ids:
        return {}
    rows = (
        db.query(ParseJob.report_id, ExtractedField)
        .join(ExtractedField, ExtractedField.job_id == ParseJob.id)
        .filter(ParseJob.report_id.in_(report_ids), ExtractedField.confirmed.is_(False))
        .all()
    )
    counts: dict[int, int] = {rid: 0 for rid in report_ids}
    for rid, f in rows:
        tags = classify_field(f.item_name, f.value_raw, f.unit, f.ref_text, f.flag, f.confidence)
        # 与校对页分组口径一致：描述性字段归 descriptive，不算「待确认」
        if tags.get("needs_confirm") and not tags.get("descriptive"):
            counts[rid] = counts.get(rid, 0) + 1
    return counts


@router.get("", response_model=list[ReportOut])
def list_reports(member_id: int | None = None, db: Session = Depends(get_db)):
    """报告列表（兼容旧调用方，返回数组；按 report_date 倒序）。

    报告校对页的表格请用 /reports/page（服务端分页 + 搜索 + created_at 倒序）。
    """
    query = db.query(Report)
    if member_id is not None:
        query = query.filter(Report.member_id == member_id)
    reports = query.order_by(Report.report_date.desc(), Report.id.desc()).all()
    counts = _pending_confirm_counts(db, [r.id for r in reports])
    out = []
    for r in reports:
        item = ReportOut.model_validate(r)
        # 报告未解析完成时不计待确认（正在识别中）
        out.append(item.model_copy(update={"pending_confirm": counts.get(r.id, 0) if r.parse_status not in ("queued", "running") else 0}))
    return out


@router.get("/page", response_model=ReportPageOut)
def list_reports_page(
    member_id: int | None = None,
    q: str = "",
    page: int = 1,
    page_size: int = 8,
    db: Session = Depends(get_db),
):
    """报告校对列表（v0.3.7）：服务端筛选 + 排序 + 分页。

    - 排序：created_at DESC, id DESC（最新上传在最前）；
    - member_id：只查该成员；q：模糊搜 original_name / hospital / report_type；
    - 每行附 member_name、metrics_count（未被修订作废的 observation 数）、pending_confirm；
    - 前端不排序、不计数、不截断：total 为筛选后的总条数，items 为当前页。
    """
    page_size = max(1, min(50, page_size or 8))
    page = max(1, page or 1)

    query = db.query(Report)
    if member_id is not None:
        if db.get(Member, member_id) is None:
            raise HTTPException(status_code=404, detail="成员不存在")
        query = query.filter(Report.member_id == member_id)
    kw = (q or "").strip()
    if kw:
        like = f"%{kw}%"
        query = query.filter(
            or_(
                Report.original_name.ilike(like),
                Report.hospital.ilike(like),
                Report.report_type.ilike(like),
            )
        )

    total = query.count()
    pages = max(1, (total + page_size - 1) // page_size)
    page = min(page, pages)
    rows = (
        query.order_by(Report.created_at.desc(), Report.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )

    ids = [r.id for r in rows]
    counts = _pending_confirm_counts(db, ids)

    # 指标数：该报告下未被修订作废的观察值（superseded_by_id IS NULL），group by report_id
    metrics_map: dict[int, int] = {}
    if ids:
        metric_rows = (
            db.query(Observation.report_id, func.count(Observation.id))
            .filter(
                Observation.report_id.in_(ids),
                Observation.superseded_by_id.is_(None),
            )
            .group_by(Observation.report_id)
            .all()
        )
        metrics_map = {rid: int(cnt) for rid, cnt in metric_rows}

    member_ids = {r.member_id for r in rows}
    member_names: dict[int, str] = {}
    if member_ids:
        member_names = {
            m.id: m.name for m in db.query(Member).filter(Member.id.in_(member_ids)).all()
        }

    items = []
    for r in rows:
        item = ReportListOut.model_validate(r)
        items.append(
            item.model_copy(
                update={
                    "pending_confirm": counts.get(r.id, 0)
                    if r.parse_status not in ("queued", "running")
                    else 0,
                    "metrics_count": metrics_map.get(r.id, 0),
                    "member_name": member_names.get(r.member_id, ""),
                }
            )
        )
    return ReportPageOut(items=items, total=total, page=page, page_size=page_size, pages=pages)


@router.get("/pending-summary", response_model=PendingReportSummaryOut)
def pending_reports_summary(
    member_id: int | None = None,
    limit: int = 3,
    db: Session = Depends(get_db),
):
    """待校对报告摘要（家庭总览「待校对」待办用）：后端 SQL 统计 + 按录入时间倒序取前 limit 份。

    待校对 = parse_status 不在 indexed / failed（即 queued / running / parsed 等尚未入库状态）。
    不传 member_id = 全家；传 member_id = 只看该成员。前端要显示几条，SQL 就 LIMIT 几条。
    """
    limit = max(1, min(50, limit or 3))
    base = db.query(Report).filter(Report.parse_status.notin_(("indexed", "failed")))
    if member_id is not None:
        base = base.filter(Report.member_id == member_id)
    total = base.count()
    rows = base.order_by(Report.created_at.desc(), Report.id.desc()).limit(limit).all()
    mids = {r.member_id for r in rows}
    names = {m.id: m.name for m in db.query(Member).filter(Member.id.in_(mids)).all()} if mids else {}
    items = [
        {
            "id": r.id,
            "member_id": r.member_id,
            "member_name": names.get(r.member_id, ""),
            "original_name": r.original_name or "",
            "created_at": r.created_at,
        }
        for r in rows
    ]
    return {"total": int(total), "items": items}


@router.post("/preview", response_model=ReportPreviewOut)
def preview_report(
    member_id: int = Form(...),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
):
    """「确认上传」：解析并入库（不建健康记录），返回识别内容供前端填进输入框。

    流程约定（v0.3.0）：
      选文件 → 确认上传（本接口：解析+入库+返回结果，弹窗锁定）→ 核对 → 保存（建/选健康记录并关联）；
    保存时不再重新解析。

    - report 落库并同步解析（_ingest_report_now，默认可信字段自动确认），parse_status=indexed；
    - record_id 留空：由保存时调用 /health-records/{id}/reports 关联到具体健康记录；
    - 若解析失败：返回 warnings，parse_status=failed，报告保留在「报告与校对」待处理。
    """
    if db.get(Member, member_id) is None:
        raise HTTPException(status_code=404, detail="成员不存在")

    relative_name, file_hash = save_upload(file)
    existing = db.query(Report).filter(Report.file_hash == file_hash).first()
    if existing is not None:
        remove_file(relative_name)
        raise HTTPException(status_code=409, detail="该文件已导入过")

    report = Report(
        member_id=member_id,
        report_type="其他",
        report_type_source="default",
        hospital="",
        report_date=None,
        original_name=file.filename or relative_name,
        source_file=relative_name,
        file_hash=file_hash,
        parse_status="queued",
    )
    db.add(report)
    db.flush()
    ensure_report_node(db, report)
    db.add(ParseJob(report_id=report.id, stage="queued", status="queued"))
    db.commit()
    db.refresh(report)

    # 同步解析 + 自动确认默认可信字段（只在这里解析一次）
    report = _ingest_report_now(report, db)
    rid = report.id
    warnings: list[str] = []
    if report.report_date is None:
        warnings.append("报告里没识别到检查日期，请手工补上后再保存。")
    looks_like_sick = _looks_like_sick_report(report)

    # 解析出的字段与摘要（从已入库的抽取结果读，避免重复解析）
    fields_out: list[ReportPreviewField] = []
    job_ids = [r[0] for r in db.query(ParseJob.id).filter(ParseJob.report_id == rid).all()]
    rows = (
        db.query(ExtractedField)
        .filter(ExtractedField.job_id.in_(job_ids or [-1]))
        .order_by(ExtractedField.id)
        .all()
    )
    for f in rows:
        tags = classify_field(f.item_name, f.value_raw, f.unit, f.ref_text, f.flag, f.confidence)
        fields_out.append(ReportPreviewField(
            item_name=f.item_name, value_raw=f.value_raw or "", unit=f.unit or "",
            ref_text=f.ref_text or "", flag=f.flag or "",
            needs_confirm=bool(tags.get("needs_confirm")), descriptive=bool(tags.get("descriptive")),
        ))
    summaries = [r.text for r in db.query(ReportSummary).filter(ReportSummary.report_id == rid).all() if r.text]

    if report.parse_status == "failed":
        warnings.append("报告识别失败，未入库；请到「报告与校对」查看或重新上传。")

    return ReportPreviewOut(
        report_id=rid,
        parse_status=report.parse_status,
        report_type=report.report_type or "",
        report_date=report.report_date,
        hospital=report.hospital or "",
        page_count=report.page_count or 0,
        fields=fields_out,
        summary=summaries[:5],
        warnings=warnings,
        looks_like_sick=looks_like_sick,
    )


@router.post("/preview-async", status_code=201)
def preview_report_async(
    background: BackgroundTasks,
    member_id: int = Form(...),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
):
    """「确认上传」异步版：立即建报告并返回 report_id，后台解析 + 自动确认（不建健康记录）。

    前端拿到 report_id 后轮询 GET /reports/{id}/job 显示真实解析阶段；
    完成后用 GET /reports/{id}/preview 取识别内容填表单。
    """
    if db.get(Member, member_id) is None:
        raise HTTPException(status_code=404, detail="成员不存在")
    relative_name, file_hash = save_upload(file)
    if db.query(Report).filter(Report.file_hash == file_hash).first():
        remove_file(relative_name)
        raise HTTPException(status_code=409, detail="该文件已导入过")
    report = Report(
        member_id=member_id, report_type="其他", report_type_source="default",
        hospital="", report_date=None,
        original_name=file.filename or relative_name,
        source_file=relative_name, file_hash=file_hash, parse_status="queued",
    )
    db.add(report); db.flush()
    ensure_report_node(db, report)
    db.add(ParseJob(report_id=report.id, stage="queued", status="queued"))
    db.commit(); db.refresh(report)
    background.add_task(_background_preview_flow, report.id)
    return {"report_id": report.id, "job_stage": "queued"}


def _background_preview_flow(report_id: int) -> None:
    """后台：解析 → 自动确认默认可信字段（不建健康记录，record_id 留空由保存时关联）。"""
    db = SessionLocal()
    try:
        r = db.get(Report, report_id)
        if r is not None:
            r.parse_status = "running"
            db.query(ParseJob).filter(ParseJob.report_id == report_id).update(
                {ParseJob.status: "running", ParseJob.stage: "extracting_text"})
            db.commit()
    finally:
        db.close()
    process_report(report_id)
    db2 = SessionLocal()
    try:
        report = db2.get(Report, report_id)
        if report is not None and report.parse_status != "failed" and report.report_date is not None:
            try:
                confirm_report_fields(report, report.report_date.isoformat(), db2, only_default=True)
            except Exception:
                db2.rollback()
            r2 = db2.get(Report, report_id)
            if r2 is not None and r2.parse_status not in ("failed", "indexed"):
                r2.parse_status = "indexed"
                db2.commit()
    finally:
        db2.close()


@router.get("/preview/{report_id}", response_model=ReportPreviewOut)
def get_preview_result(report_id: int, db: Session = Depends(get_db)):
    """异步确认上传完成后，取识别内容（供填进表单）。"""
    report = db.get(Report, report_id)
    if report is None:
        raise HTTPException(status_code=404, detail="报告不存在")
    warnings: list[str] = []
    if report.report_date is None:
        warnings.append("报告里没识别到检查日期，请手工补上后再保存。")
    looks_like_sick = _looks_like_sick_report(report)
    job_ids = [r[0] for r in db.query(ParseJob.id).filter(ParseJob.report_id == report_id).all()]
    fields_out = []
    rows = db.query(ExtractedField).filter(ExtractedField.job_id.in_(job_ids or [-1])).order_by(ExtractedField.id).all()
    for f in rows:
        tags = classify_field(f.item_name, f.value_raw, f.unit, f.ref_text, f.flag, f.confidence)
        fields_out.append(ReportPreviewField(
            item_name=f.item_name, value_raw=f.value_raw or "", unit=f.unit or "",
            ref_text=f.ref_text or "", flag=f.flag or "",
            needs_confirm=bool(tags.get("needs_confirm")), descriptive=bool(tags.get("descriptive")),
        ))
    summaries = [r.text for r in db.query(ReportSummary).filter(ReportSummary.report_id == report_id).all() if r.text]
    if report.parse_status == "failed":
        warnings.append("报告识别失败，未入库；请到「报告与校对」查看或重新上传。")
    return ReportPreviewOut(
        report_id=report_id, parse_status=report.parse_status,
        report_type=report.report_type or "", report_date=report.report_date,
        hospital=report.hospital or "", page_count=report.page_count or 0,
        fields=fields_out, summary=summaries[:5], warnings=warnings, looks_like_sick=looks_like_sick,
    )


@router.post("", response_model=ReportOut, status_code=201)
def upload_report(
    background: BackgroundTasks,
    member_id: int = Form(...),
    report_type: str = Form(""),
    hospital: str = Form(""),
    report_date: str = Form(""),
    # v0.3.0：可选归属——record_id 挂到指定健康记录（如生病下的检测报告）；kind=sick 时必须给 record_id
    record_id: int | None = Form(None),
    kind: str = Form(""),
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
    # DB-06：报告不单独生成节点，归属健康记录后由 query_nodes 聚合展示
    ensure_report_node(db, report)
    db.add(ParseJob(report_id=report.id, stage="queued", status="queued"))
    # v0.3.0：上传报告归属——
    #   ① 显式 record_id：挂到指定健康记录（如「生病」下的「检测报告」子记录）；
    #   ② kind=sick 但没给 record_id：拒绝（生病报告不能落成常规体检）；
    #   ③ 否则默认 = 创建一条「常规体检」健康记录，报告是它的子记录。
    from ..models import HealthRecord
    if (kind or "").strip() == "sick" and not record_id:
        raise HTTPException(status_code=422, detail="生病期间的报告必须指定所属健康记录（record_id），不能记成常规体检")
    if record_id:
        rec = db.get(HealthRecord, record_id)
        if rec is None or rec.member_id != member_id:
            raise HTTPException(status_code=404, detail="健康记录不存在或不属于该成员")
        report.record_id = rec.id
        ensure_report_node(db, report)
    # 注意：常规体检快车道（/reports/checkup）依赖「不带 record_id 的普通上传自动建 checkup 记录」，
    # 因此这里保留该行为；「增加健康记录」走的是 /reports/checkup 之外的另一个入口——
    # 它在确认上传时自己建/选好记录并通过 record_id 上传，不会走到这个 else 分支。
    else:
        try:
            rec = HealthRecord(
                member_id=member_id, kind="checkup",
                title=(report.original_name or "常规体检").rsplit(".", 1)[0][:60] or "常规体检",
                hospital=report.hospital or "",
                start_date=report.report_date or date.today(),
                end_date=report.report_date or date.today(),
                end_status="ended_dated", source="auto",
            )
            db.add(rec)
            db.flush()
            report.record_id = rec.id
        except Exception:
            pass
    db.commit()
    db.refresh(report)
    # v0.3.0：健康记录里「＋ 添加报告 / 弹窗上传」与「常规体检」保持一致：
    #   带 record_id 的报告 → 同步解析 + 自动确认默认可信字段（不再停在“待校对”，否则时间线 0 项指标）。
    if record_id:
        return _ingest_report_now(report, db)
    background.add_task(process_report, report.id)
    return report


_SICK_REPORT_HINTS = ("出院小结", "出院记录", "入院记录", "门诊病历", "住院病历", "住院", "出院", "门急诊", "急诊病历")


def _looks_like_sick_report(report: "Report") -> bool:
    """正文/文件名里是否带明显的“生病/住院”痕迹（用于常规体检快车道防误归档）。"""
    hay = " ".join(x for x in (report.original_name or "", report.hospital or "") if x)
    try:
        from ..config import UPLOAD_DIR
        from ..services.text_extract import extract_text
        txt, _ = extract_text(report.source_file)
        hay += " " + (txt or "")[:2000]
    except Exception:
        pass
    return any(k in hay for k in _SICK_REPORT_HINTS)


# ─────────────────────────── v0.3.0「＋ 常规体检」快车道 ───────────────────────────

def confirm_report_fields(report: Report, report_date: str | None, db: Session, only_default: bool = True) -> ConfirmResult:
    """把报告已抽取的字段确认入库（供「常规体检」快车道自动确认；跳过人工校对）。

    only_default=True 时：只确认默认勾选的字段（非描述性、非低置信度待确认）；
    否则确认全部非描述性字段。复用 confirm_report 的字段映射与幂等逻辑。
    """
    job_ids = [row[0] for row in db.query(ParseJob.id).filter(ParseJob.report_id == report.id).all()]
    fields = db.query(ExtractedField).filter(ExtractedField.job_id.in_(job_ids or [-1])).order_by(ExtractedField.id).all() if job_ids else []
    payload_fields: list[ConfirmField] = []
    for f in fields:
        if only_default:
            tags = classify_field(f.item_name, f.value_raw, f.unit, f.ref_text, f.flag, f.confidence)
            if tags.get("needs_confirm") or tags.get("descriptive"):
                continue
        else:
            if is_descriptive(f.item_name, f.value_raw, f.unit):
                continue
        payload_fields.append(ConfirmField(id=f.id, item_name=f.item_name, value_raw=f.value_raw,
                                           unit=f.unit, ref_text=f.ref_text, flag=f.flag))
    if not payload_fields:
        return ConfirmResult(report_id=report.id, inserted=0, abnormal=0, measured_at=report.report_date)
    payload = ConfirmPayload(fields=payload_fields, report_date=report_date or (report.report_date.isoformat() if report.report_date else None))
    return confirm_report(report.id, payload, db)


def _ingest_report_now(report: "Report", db: Session):
    """同步解析 + 自动确认默认可信字段（与「常规体检」快车道一致）。

    用于「健康记录 → 添加报告」：解析完立刻把默认可信字段入库，避免用户看到「0 项指标 / 待确认」。
    低置信度、描述性字段、识别失败等仍留给「报告与校对」人工处理。
    """
    rid = report.id
    try:
        _r = db.get(Report, rid)
        if _r is not None:
            _r.parse_status = "running"
            db.query(ParseJob).filter(ParseJob.report_id == rid).update({ParseJob.status: "running", ParseJob.stage: "extracting_text"})
            db.commit()
        process_report(rid)
    except Exception:
        db.rollback()
    report = db.get(Report, rid)
    if report is None:
        raise HTTPException(status_code=500, detail="报告解析后丢失")
    if report.parse_status == "failed":
        return report
    report_date = report.report_date
    if report_date is None:
        # 缺日期：不自动确认（日期是时间线锚点，交由「报告与校对」补）
        return report
    try:
        result = confirm_report_fields(report, report_date.isoformat(), db, only_default=True)
    except HTTPException:
        result = None
    except Exception:
        db.rollback()
        result = None
    # 记录（checkup）回填标题/日期/机构
    rec_id = getattr(report, "record_id", None)
    if rec_id:
        from ..models import HealthRecord
        rec = db.get(HealthRecord, rec_id)
        if rec is not None and rec.kind == "checkup":
            try:
                _finish_checkup_record(db, rec, report)
                db.commit()
            except Exception:
                db.rollback()
    # 没有可确认指标 → 标已入库，避免卡在待校对
    inserted = getattr(result, "inserted", 0) if result is not None else 0
    report = db.get(Report, rid)
    if report is not None and report.parse_status != "indexed" and not inserted:
        report.parse_status = "indexed"
        db.commit()
    db.refresh(report)
    return report


def _can_backfill_checkup_title(rec) -> bool:
    """是否允许回填当前这条体检记录的标题。

    - 用户手工改过标题（title_locked=True）→ 永不覆盖；
    - 其余情况（系统自动建的 / 用户没改过的）→ 允许按解析结果回填。
    只作用于当前这条记录（report.record_id 指向的那条），不会触碰其他记录。
    """
    if getattr(rec, "title_locked", False):
        return False
    return True


def _finish_checkup_record(db: Session, rec, report=None) -> None:
    """解析完成后回填「常规体检」健康记录的标题/日期/机构，并同步时间线节点。

    标题只在「用户没改过」（仍是空 / 系统自动生成的「机构 日期 体检」样式）时才回填；
    用户自己起的标题（如「年度体检」）不会被覆盖。
    参数是健康记录本身（HealthRecord）；report 不传时取 rec.id 关联的最新一份。
    """
    if rec is None:
        return
    if not isinstance(rec, HealthRecord):
        rec = db.get(HealthRecord, getattr(rec, "id", rec))
    if rec is None:
        return
    if report is None:
        report = (
            db.query(Report)
            .filter(Report.record_id == rec.id)
            .order_by(Report.id.desc())
            .first()
        )
    if report is None:
        return
    # 标题：只在用户没改过时回填（体检机构 + 日期，缺则用文件名）
    when = report.report_date.isoformat() if report.report_date else ""
    hosp = (report.hospital or "").strip()
    base = (report.original_name or "体检").rsplit(".", 1)[0]
    # v0.3.7 复查：复查记录（标题锁为「复查」/ 来源 recheck）→ 按报告内容归类命名
    #   如「血常规复查」「肝功能复查」「泌尿系统复查」；两类都多时「血常规 · 肝功能 复查」
    is_recheck = getattr(rec, "source", "") == "recheck" or (rec.title or "").strip() == "复查"
    if is_recheck:
        try:
            from ..services.recheck_title import recheck_title_for
            rec.title = recheck_title_for(db, report)
        except Exception:
            rec.title = "复查"
        rec.title_locked = True
    elif _can_backfill_checkup_title(rec):
        # v0.3.7：标题规则改为「机构 + 体检」——日期由 start_date 单独字段显示，不再拼进标题
        if hosp:
            rec.title = f"{hosp} 体检"
        elif when:
            rec.title = f"{base} 体检"
        else:
            rec.title = "体检"
    # 机构 / 日期：系统自动建的记录（快车道，上传时还没识别过日期）允许回填；
    # 用户手工建/改过的记录（title_locked 或 manual 且已填日期）不覆盖。
    auto_rec = getattr(rec, "source", "") == "auto"
    if hosp and (auto_rec or not (rec.hospital or "").strip()):
        rec.hospital = hosp
    if report.report_date and (auto_rec or rec.start_date is None) and not getattr(rec, "title_locked", False):
        rec.start_date = report.report_date
        rec.end_date = report.report_date
        rec.end_status = "ended_dated"
    db.flush()


def _finalize_checkup_async(report_id: int) -> None:
    """后台解析完成后：自动确认默认可信字段 + 回填当前体检记录标题/日期/机构（只动 record_id 指向的那条）。"""
    db = SessionLocal()
    try:
        report = db.get(Report, report_id)
        if report is None or report.parse_status == "failed":
            return
        if report.report_date is None:
            return
        try:
            confirm_report_fields(report, report.report_date.isoformat(), db, only_default=True)
        except Exception:
            db.rollback()
        rec_id = getattr(report, "record_id", None)
        if rec_id:
            from ..models import HealthRecord
            rec = db.get(HealthRecord, rec_id)
            if rec is not None and rec.kind == "checkup":
                try:
                    _finish_checkup_record(db, rec, report)
                    db.commit()
                except Exception:
                    db.rollback()
        report = db.get(Report, report_id)
        if report is not None and report.parse_status not in ("failed", "indexed"):
            report.parse_status = "indexed"
            db.commit()
        if report is not None:
            db.refresh(report)
        # v0.3.7：复查闭环——解析/确认完成后按指标匹配待复查项
        try:
            from ..services.reminder_match import match_reminder_by_report
            match_reminder_by_report(db, report_id)
        except Exception:
            db.rollback()
    finally:
        db.close()


@router.post("/checkup-async", status_code=201)
def upload_checkup_async(
    background: BackgroundTasks,
    member_id: int = Form(...),
    file: UploadFile = File(...),
    mode: str = Form("checkup"),
    db: Session = Depends(get_db),
):
    """「＋ 常规体检」异步快车道：立即建报告并返回 report_id，解析在后台跑。

    前端拿到 report_id 后可轮询 GET /reports/{id}/job 显示真实解析阶段，
    解析完（indexed/failed）再展示结果。
    """
    report = upload_report(background, member_id=member_id, report_type="体检报告",
                           hospital="", report_date="", record_id=None, kind="", file=file, db=db)
    report_id = report.id
    # upload_report 已经为「不带 record_id」建了 checkup 记录并设了 report.record_id；这里拿记录 id
    from ..models import HealthRecord
    rid = getattr(report, "record_id", None)
    rec = db.get(HealthRecord, rid) if rid else None
    if (mode or "").strip() == "recheck" and rec is not None:
        # 复查：标题先占位、解析完成按内容归类；title_locked 防止体检标题回填覆盖
        rec.title = "复查"
        rec.title_locked = True
        rec.source = "recheck"
        db.add(rec)
        db.commit()
    background.add_task(_background_checkup_flow, report_id)
    return {
        "report_id": report_id,
        "record": _record_out(db, rec),
        "job_stage": "queued",
    }


def _background_checkup_flow(report_id: int) -> None:
    """后台：跑解析 → 自动确认 → 回填当前记录。"""
    db = SessionLocal()
    try:
        r = db.get(Report, report_id)
        if r is not None:
            r.parse_status = "running"
            db.query(ParseJob).filter(ParseJob.report_id == report_id).update(
                {ParseJob.status: "running", ParseJob.stage: "extracting_text"})
            db.commit()
    finally:
        db.close()
    process_report(report_id)
    _finalize_checkup_async(report_id)


@router.post("/checkup", response_model=CheckupUploadResult, status_code=201)
def upload_checkup_report(
    background: BackgroundTasks,
    member_id: int = Form(...),
    file: UploadFile = File(...),
    mode: str = Form("checkup"),
    db: Session = Depends(get_db),
):
    """「＋ 常规体检」快车道：上传体检报告 → 直接在服务端解析并自动确认入库（跳过人工校对）。

    与普通上传（POST /api/reports）的区别：不进入 awaiting_review 等人工校对，
    识别完成即确认入库并生成「常规体检」健康记录；识别失败或识别成非体检类型时给 warning。
    """
    report = upload_report(background, member_id=member_id, report_type="体检报告",
                           hospital="", report_date="", record_id=None, kind="", file=file, db=db)
    report_id = report.id
    warnings: list[str] = []
    if (mode or "").strip() == "recheck":
        _r0 = db.get(Report, report_id)
        rid0 = getattr(_r0, "record_id", None) if _r0 is not None else None
        from ..models import HealthRecord as _HR
        rec0 = db.get(_HR, rid0) if rid0 else None
        if rec0 is not None:
            rec0.title = "复查"
            rec0.title_locked = True
            rec0.source = "recheck"
            db.add(rec0)
            db.commit()

    # 1) 同步解析（后台任务在这里直接跑，不排队等前端）
    #    注意：upload_report 已建好 queued 的 ParseJob，这里把状态置为 running 才能真正执行
    try:
        _r = db.get(Report, report_id)
        if _r is not None:
            _r.parse_status = "running"
            db.query(ParseJob).filter(ParseJob.report_id == report_id).update({ParseJob.status: "running", ParseJob.stage: "extracting_text"})
            db.commit()
        process_report(report_id)
    except Exception as exc:
        warnings.append(f"解析异常：{str(exc)[:80]}")

    report = db.get(Report, report_id)
    if report is None:
        raise HTTPException(status_code=500, detail="报告解析后丢失")
    rid = getattr(report, "record_id", None)
    from ..models import HealthRecord

    rec = db.get(HealthRecord, rid) if rid else None

    # 2) 识别失败 → 保留待校对，让用户去报告与校对页处理
    if report.parse_status == "failed":
        warnings.append("报告识别失败，未自动入库；请到「报告与校对」查看或重新上传。")
        return CheckupUploadResult(
            report=ReportOut.model_validate(report), record=_record_out(db, rec),
            warnings=warnings,
        )

    # 3) 类型识别成非体检类（检验单/出院小结/门诊病历…）→ 不自动确认，提示改挂到生病记录
    #    本入口是「常规体检」快车道（report_type 手动指定为体检报告），
    #    若正文/文件名明显是生病/住院类报告，不自动入库，交给用户决定（改挂生病记录 / 去校对）。
    if _looks_like_sick_report(report):
        warnings.append(
            "这份报告看起来是生病/住院期间的报告（如出院小结、门诊病历、检验单），不属于常规体检。"
            "如需记到某次生病，请到「健康时间线 → 增加健康记录 → 生病 → 检测报告」；"
            "当前未自动入库，可到「报告与校对」处理。"
        )
        return CheckupUploadResult(
            report=ReportOut.model_validate(report), record=_record_out(db, rec),
            warnings=warnings,
        )

    # 4) 缺检查日期 → 不确认，提示去校对补日期
    if report.report_date is None:
        _apply_recheck_title_for_record(db, report)
        warnings.append("报告里没识别到检查日期，未自动入库；请到「报告与校对」补上日期后确认。")
        return CheckupUploadResult(
            report=ReportOut.model_validate(report), record=_record_out(db, rec),
            warnings=warnings,
        )

    # 5) 自动确认（只确认默认勾选的字段：非描述性且非低置信度待确认）
    result = ConfirmResult(report_id=report.id, inserted=0, abnormal=0, measured_at=report.report_date)
    try:
        result = confirm_report_fields(report, report.report_date.isoformat(), db, only_default=True)
    except HTTPException as exc:
        warnings.append(str(exc.detail))
    except Exception as exc:
        warnings.append(f"自动确认失败：{str(exc)[:80]}")

    # 5.5) 回填「常规体检」健康记录的标题/日期/机构（必须在使用刚刷新的 report 之前拿到最新字段）
    rec = db.get(HealthRecord, rid) if rid else None
    if rec is not None:
        try:
            _finish_checkup_record(db, rec, report)
            db.commit()
        except Exception:
            db.rollback()

    # 没有可确认的指标（如影像/摘要型报告，或 OCR 未读成表格行）→ 标记已入库，避免卡在校对页
    # 之后仍可在「报告与校对」里继续校对补充。
    if report.parse_status != "indexed" and not result.inserted:
        report.parse_status = "indexed"
        db.commit()

    db.refresh(report)
    rec = db.get(HealthRecord, rid) if rid else None
    if rec is not None:
        try:
            _finish_checkup_record(db, rec, report)
            db.commit()
        except Exception:
            db.rollback()
    elif rid:
        rec = db.get(HealthRecord, rid)

    if report.parse_status != "indexed" and not warnings:
        warnings.append("报告未能自动确认入库，请到「报告与校对」查看。")

    # v0.3.7：复查标题按报告内容归类；并跑一次待复查项匹配
    _apply_recheck_title_for_record(db, report)
    if not warnings and report.parse_status == "indexed":
        try:
            from ..services.reminder_match import match_reminder_by_report
            match_reminder_by_report(db, report_id)
        except Exception:
            db.rollback()

    return CheckupUploadResult(
        report=ReportOut.model_validate(report),
        record=_record_out(db, rec),
        inserted=getattr(result, "inserted", 0),
        abnormal=getattr(result, "abnormal", 0),
        measured_at=getattr(result, "measured_at", None),
        warnings=warnings,
    )


def _apply_recheck_title_for_record(db: Session, report: Report) -> None:
    """v0.3.7：若报告所属记录是复查（source=recheck / 标题「复查」），按报告内容归类改名。"""
    try:
        rid = getattr(report, "record_id", None)
        if not rid:
            return
        from ..models import HealthRecord
        rec = db.get(HealthRecord, rid)
        if rec is None:
            return
        if (getattr(rec, "source", "") or "") != "recheck" and (rec.title or "").strip() != "复查":
            return
        # 以 db 里已确认的指标为准（confirm_report 之后才会走到这里）
        from ..services.recheck_title import recheck_title_for
        rec.title = recheck_title_for(db, report)
        rec.title_locked = True
        db.commit()
    except Exception:
        db.rollback()


def _record_out(db: Session, rec) -> "HealthRecordOut | None":
    """健康记录输出（复用 /health-records 的统一输出）。"""
    if rec is None:
        return None
    try:
        from .health_records import _out as hr_out
        return hr_out(db, rec)
    except Exception:
        return None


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
    # v5.19：体检机构/地点（时间线读 Report.hospital）
    if payload.hospital is not None and payload.hospital.strip():
        report.hospital = payload.hospital.strip()[:128]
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


@router.get("/{report_id}", response_model=ReportOut)
def get_report(report_id: int, db: Session = Depends(get_db)):
    """单份报告详情（解析状态 / 日期 / 机构 / 归属记录）。"""
    report = db.get(Report, report_id)
    if report is None:
        raise HTTPException(status_code=404, detail="报告不存在")
    item = ReportOut.model_validate(report)
    if report.parse_status in ("queued", "running"):
        return item
    counts = _pending_confirm_counts(db, [report.id])
    return item.model_copy(update={"pending_confirm": counts.get(report.id, 0)})


@router.get("/{report_id}/impact")
def report_delete_impact(report_id: int, db: Session = Depends(get_db)):
    """删除报告前的影响范围：报告、指标、摘要、时间线节点各多少条会被清理。"""
    report = db.get(Report, report_id)
    if report is None:
        raise HTTPException(status_code=404, detail="报告不存在")
    return {
        "observations": db.query(Observation.id).filter(Observation.report_id == report_id).count(),
        "summaries": db.query(ReportSummary.id).filter(ReportSummary.report_id == report_id).count(),
        # DB-06：节点即健康记录，报告不再单独占节点 → 0（保留字段兼容前端）
        "nodes": 0,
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
        # 已确认的字段不再属于「需确认」：group=confirmed，needs_confirm=False，
        # 前端据此显示「已确认」状态（入库后重新查看不会被再次当成待确认）。
        if f.confirmed:
            tags = {**tags, "group": "confirmed", "needs_confirm": False}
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
    # v0.3.7：报告入库后，按指标自动匹配待复查项（复查闭环）
    try:
        from ..services.reminder_match import match_reminder_by_report
        match_reminder_by_report(db, report.id)
    except Exception:
        db.rollback()
    # FR-03-4：返回即时反馈数据
    return ConfirmResult(
        report_id=report.id,
        inserted=inserted,
        abnormal=abnormal,
        measured_at=measured_at,
    )
