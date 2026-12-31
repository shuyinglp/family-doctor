from datetime import date, datetime

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import case, delete, or_
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import HealthRecord, Insight, Member, Observation, ObservationEditLog, ReferenceRange, Report
from ..schemas import (
    AttentionSummaryOut,
    LatestMetricsOut,
    MeasureBatch,
    ObservationCreate,
    ObservationOut,
    ObservationUpdate,
)
from ..services.attention import list_attention
from ..services.timeline import ensure_report_node
from ..services.units import normalize_observation

router = APIRouter(prefix="/observations", tags=["observations"])


def _to_number(raw: str) -> float | None:
    text = raw.strip().replace("，", ",")
    for prefix in ("<", ">", "≤", "≥"):
        if text.startswith(prefix):
            text = text[1:].strip()
            break
    try:
        return float(text)
    except ValueError:
        return None


def _age_months(birth_date: date | None, at: date) -> int | None:
    if birth_date is None:
        return None
    return (at.year - birth_date.year) * 12 + (at.month - birth_date.month)


def _resolve_flag(value_num: float | None, low: float | None, high: float | None) -> str:
    if value_num is None or (low is None and high is None):
        return "unknown"
    if high is not None and value_num > high:
        return "high"
    if low is not None and value_num < low:
        return "low"
    return "normal"


def _sync_timeline(db: Session, observation: Observation) -> None:
    """v1 兼容入口：委托 services.timeline.ensure_report_node。

    手动录入的指标（report_id 为空）按 U2 首版不生成节点。
    """
    if observation.report_id is None:
        return
    report = db.get(Report, observation.report_id)
    if report is None:
        return
    ensure_report_node(db, report)


@router.get("", response_model=list[ObservationOut])
def list_observations(
    member_id: int,
    item_code: str | None = None,
    limit: int = 200,
    db: Session = Depends(get_db),
):
    query = db.query(Observation).filter(
        Observation.member_id == member_id,
        Observation.superseded_by_id.is_(None),
    )
    if item_code:
        query = query.filter(Observation.item_code == item_code)
    return query.order_by(Observation.measured_at.desc(), Observation.id.desc()).limit(limit).all()


@router.get("/attention", response_model=AttentionSummaryOut)
def attention_summary(
    member_id: int | None = None,
    limit: int = 5,
    db: Session = Depends(get_db),
):
    """「需要关注」摘要（家庭总览 / 成员主页卡片共用）。

    不传 member_id = 全家；传 member_id = 只看该成员。前端要显示几条，SQL 就 LIMIT 几条，
    total 单独 COUNT，前端不计数、不截断。
    """
    return list_attention(db, member_id=member_id, limit=limit)


@router.get("/attention/member-counts")
def attention_member_counts(db: Session = Depends(get_db)):
    """按成员统计「需要关注」项数 + 最严重的一条 + 最新报告日期（家庭总览成员卡用）。

    口径与 /observations/attention 一致：flag ∈ {high, low}、按 (member, item_code) 去重取最新；
    排序：明显异常在前，同级别按 measured_at 倒序、id 倒序。最严重一条 = 该成员排序后的第一条。
    返回 {"<member_id>": {"count": N, "top_item": "...", "latest_report_date": "YYYY-MM-DD"}}。
    所有成员都会出现（没有异常时 count=0），方便前端直接取值而不用兜底判断。
    """
    from sqlalchemy import func as _func

    from ..models import Observation as _Obs
    from ..models import Report as _Report
    from ..services.attention import _latest_abnormal_per_item, _severity_rank_expr

    # 先给每个成员建槽（count=0 / top_item="" / latest_report_date=""）
    out: dict[str, dict] = {
        str(m.id): {"count": 0, "top_item": "", "latest_report_date": ""}
        for m in db.query(Member).all()
    }

    # 最新报告日期（按成员取 report_date 最大值，SQL GROUP BY）
    latest_rows = (
        db.query(_Report.member_id, _func.max(_Report.report_date))
        .filter(_Report.report_date.isnot(None))
        .group_by(_Report.member_id)
        .all()
    )
    for mid, d in latest_rows:
        if str(mid) in out and d is not None:
            out[str(mid)]["latest_report_date"] = d.isoformat()

    ranked = _latest_abnormal_per_item(
        db.query(_Obs).filter(_Obs.superseded_by_id.is_(None), _Obs.flag.in_(("high", "low")))
    )
    sev = _severity_rank_expr(ranked)
    rows = (
        db.query(ranked)
        .filter(ranked.c.rn == 1)
        .order_by(
            ranked.c.member_id.asc(),
            sev.asc(),
            ranked.c.measured_at.desc(),
            ranked.c.id.desc(),
        )
        .all()
    )
    for r in rows:
        mid = str(r.member_id)
        slot = out.setdefault(mid, {"count": 0, "top_item": "", "latest_report_date": ""})
        if slot["count"] == 0:
            slot["top_item"] = f"{r.item_name} {r.value_raw}{r.unit or ''}"
        slot["count"] += 1
    return out


@router.get("/latest-summary", response_model=LatestMetricsOut)
def latest_metrics_summary(
    member_id: int,
    tab: str = "all",
    q: str = "",
    limit: int = 8,
    db: Session = Depends(get_db),
):
    """成员主页「关键指标」卡片：最近一次体检的全部指标 → 后端排序 / 筛选 / 搜索 / 截断。

    - measured_at：该成员最新一次测量日期（max(measured_at)）
    - total / abnormal：最近一次体检的全部 / 异常指标数（SQL 聚合，Tab 上的数字直接显示）
    - items：当前 tab（all/abn）+ q（搜指标名/参考区间）命中的前 limit 条（异常优先，再按 id 升序）
    - total_filtered：当前 tab + q 命中的总数（不受 limit 截断），供「展开全部 N 项」
    """
    from sqlalchemy import func as _func

    if db.get(Member, member_id) is None:
        raise HTTPException(status_code=404, detail="成员不存在")
    if tab not in ("all", "abn"):
        raise HTTPException(status_code=422, detail="tab: 必须是 all 或 abn")
    limit = max(1, min(200, limit or 8))

    base = db.query(Observation).filter(
        Observation.member_id == member_id,
        Observation.superseded_by_id.is_(None),
    )
    latest = (
        db.query(_func.max(Observation.measured_at))
        .filter(Observation.member_id == member_id, Observation.superseded_by_id.is_(None))
        .scalar()
    )
    if latest is None:
        return LatestMetricsOut(measured_at="", total=0, abnormal=0, counts={"all": 0, "abn": 0}, total_filtered=0, items=[])

    day_q = base.filter(Observation.measured_at == latest)
    total = day_q.count()
    abnormal = day_q.filter(Observation.flag.in_(("high", "low"))).count()

    # 异常优先（high/low 在前），同组按 id 升序 —— 与前端原排序口径一致
    abn_first = case((Observation.flag.in_(("high", "low")), 0), else_=1)
    ordered = day_q.order_by(abn_first.asc(), Observation.id.asc())
    if tab == "abn":
        ordered = ordered.filter(Observation.flag.in_(("high", "low")))
    qs = (q or "").strip()
    if qs:
        like = f"%{qs}%"
        ordered = ordered.filter(or_(Observation.item_name.ilike(like), Observation.ref_text.ilike(like)))
    total_filtered = ordered.count()
    rows = ordered.limit(limit).all()

    items = [
        {
            "id": o.id,
            "item_code": o.item_code or "",
            "item_name": o.item_name or "",
            "value_raw": o.value_raw or "",
            "value_num": o.value_num,
            "unit": o.unit or "",
            "ref_low": o.ref_low,
            "ref_high": o.ref_high,
            "ref_text": o.ref_text or "",
            "flag": o.flag or "",
            "measured_at": o.measured_at.isoformat() if o.measured_at else "",
        }
        for o in rows
    ]
    return LatestMetricsOut(
        measured_at=latest.isoformat(),
        total=total,
        abnormal=abnormal,
        counts={"all": total, "abn": abnormal},
        total_filtered=total_filtered,
        items=items,
    )


@router.post("", response_model=ObservationOut, status_code=201)
def create_observation(payload: ObservationCreate, db: Session = Depends(get_db)):
    member = db.get(Member, payload.member_id)
    if member is None:
        raise HTTPException(status_code=404, detail="成员不存在")

    low, high, ref_source = payload.ref_low, payload.ref_high, payload.ref_source
    if ref_source == "reference_table" and (low is None and high is None):
        months = _age_months(member.birth_date, payload.measured_at)
        filters = [
            ReferenceRange.item_code == payload.item_code,
            ReferenceRange.gender.in_(["any", member.gender or "any"]),
        ]
        if months is not None:
            filters.extend(
                [
                    ReferenceRange.age_min_month <= months,
                    ReferenceRange.age_max_month >= months,
                ]
            )
        range_row = db.query(ReferenceRange).filter(*filters).first()
        if range_row:
            low, high = range_row.low, range_row.high
        else:
            ref_source = "none"

    # v0.3.7：record_id 归属健康记录（手动测量）；校验记录存在且属于同一成员
    record_id = payload.record_id
    if record_id is not None:
        rec = db.get(HealthRecord, record_id)
        if rec is None:
            raise HTTPException(status_code=404, detail="健康记录不存在")
        if rec.member_id != payload.member_id:
            raise HTTPException(status_code=400, detail="健康记录不属于该成员")

    value_num = payload.value_num if payload.value_num is not None else _to_number(payload.value_raw)
    unit_norm = normalize_observation(payload.item_code, value_num, payload.unit)
    observation = Observation(
        member_id=payload.member_id,
        report_id=payload.report_id,
        record_id=record_id,
        item_code=payload.item_code,
        item_name=payload.item_name,
        category=payload.category,
        value_raw=payload.value_raw,
        value_num=value_num,
        unit=payload.unit,
        ref_low=low,
        ref_high=high,
        ref_text=payload.ref_text,
        ref_source=ref_source,
        flag=payload.flag if payload.flag != "unknown" else _resolve_flag(value_num, low, high),
        confidence=payload.confidence,
        page_no=payload.page_no,
        measured_at=payload.measured_at,
        analysis_value=unit_norm["analysis_value"],
        analysis_unit=unit_norm["analysis_unit"],
        unit_convert_note=unit_norm["unit_convert_note"],
        unit_source=unit_norm["unit_source"],
    )
    db.add(observation)
    db.flush()
    _sync_timeline(db, observation)
    db.commit()
    db.refresh(observation)
    return observation


@router.patch("/{observation_id}", response_model=ObservationOut)
def update_observation(observation_id: int, payload: ObservationUpdate, db: Session = Depends(get_db)):
    old = db.get(Observation, observation_id)
    if old is None or old.superseded_by_id is not None:
        raise HTTPException(status_code=404, detail="指标不存在或已被修订")

    fields = payload.model_dump(exclude_unset=True, exclude={"reason"})
    values = {
        "value_raw": old.value_raw,
        "value_num": old.value_num,
        "unit": old.unit,
        "ref_text": old.ref_text,
        "flag": old.flag,
    }
    values.update({k: v for k, v in fields.items() if v is not None})
    if "value_raw" in fields and "value_num" not in fields:
        values["value_num"] = _to_number(values["value_raw"])
    if "value_raw" in fields or "value_num" in fields:
        values["flag"] = _resolve_flag(values["value_num"], old.ref_low, old.ref_high)

    new_unit_norm = normalize_observation(old.item_code, values["value_num"], values["unit"])
    new = Observation(
        member_id=old.member_id,
        report_id=old.report_id,
        record_id=old.record_id,
        item_code=old.item_code,
        item_name=old.item_name,
        category=old.category,
        value_raw=values["value_raw"],
        value_num=values["value_num"],
        unit=values["unit"],
        ref_low=old.ref_low,
        ref_high=old.ref_high,
        ref_text=values["ref_text"],
        ref_source=old.ref_source,
        flag=values["flag"],
        confidence=old.confidence,
        page_no=old.page_no,
        measured_at=old.measured_at,
        analysis_value=new_unit_norm["analysis_value"],
        analysis_unit=new_unit_norm["analysis_unit"],
        unit_convert_note=new_unit_norm["unit_convert_note"],
        unit_source=new_unit_norm["unit_source"],
    )
    db.add(new)
    db.flush()
    old.superseded_by_id = new.id
    db.add(
        ObservationEditLog(
            observation_id=old.id,
            old_value=old.value_raw,
            new_value=new.value_raw,
            reason=payload.reason,
        )
    )
    db.query(Insight).filter(Insight.member_id == old.member_id).update({"invalidated_at": datetime.now()})
    db.commit()
    db.refresh(new)
    return new


@router.post("/measure-batch", response_model=list[ObservationOut], status_code=201)
def save_measure_batch(payload: MeasureBatch, db: Session = Depends(get_db)):
    """v5.15：把「医生从对话里整理出的测量数据」一键落库（体重/身高/头围/血压/血糖等）。

    - 幂等：同成员 + 同日期 + 同指标 + 同数值已存在则跳过（返回已有的）；
    - 儿童不套用成人参考区间（用儿科区间），与 wearable 一致。
    """
    from ..services.ai import _save_measurements

    members = db.query(Member).all()
    name_map = {m.name: m.name for m in members}
    member_names = [m.name for m in members]
    raw = []
    for it in payload.items:
        raw.append({
            "member": it.member or "",
            "date": it.date.isoformat(),
            "name": it.name,
            "value": it.value,
            "unit": it.unit,
        })
    out: list[dict] = []
    ids = _save_measurements(db, raw, name_map, member_names, default_member="", auto_save=True, out=out)
    if not ids and not any(o.get("already") for o in out):
        raise HTTPException(status_code=422, detail="没有可保存的有效测量数据（检查成员、日期、指标名与数值）")
    result_ids = [o["observation_id"] for o in out if o.get("observation_id")]
    rows = db.query(Observation).filter(Observation.id.in_(result_ids)).all()
    by_id = {r.id: r for r in rows}
    return [by_id[i] for i in result_ids if i in by_id]


@router.delete("/{observation_id}", status_code=204)
def delete_observation(observation_id: int, db: Session = Depends(get_db)):
    observation = db.get(Observation, observation_id)
    if observation is None:
        raise HTTPException(status_code=404, detail="指标不存在")
    db.execute(delete(ObservationEditLog).where(ObservationEditLog.observation_id == observation_id))
    mid = observation.member_id
    db.delete(observation)
    db.flush()
    # v5.17：删除手动测量后同步时间线（移除空的体检节点）
    try:
        from ..services.timeline import sync_growth_nodes
        sync_growth_nodes(db, mid)
    except Exception:
        pass
    db.commit()
