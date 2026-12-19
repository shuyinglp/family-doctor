from datetime import date, datetime

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import delete
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Insight, Member, Observation, ObservationEditLog, ReferenceRange, Report
from ..schemas import MeasureBatch, ObservationCreate, ObservationOut, ObservationUpdate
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
    """v1 兼容入口：委托 services.timeline.ensure_report_node，不再写 TimelineEvent。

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

    value_num = payload.value_num if payload.value_num is not None else _to_number(payload.value_raw)
    unit_norm = normalize_observation(payload.item_code, value_num, payload.unit)
    observation = Observation(
        member_id=payload.member_id,
        report_id=payload.report_id,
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
        region=payload.region,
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
        region=old.region,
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
    # v5.17：删除手动测量后同步时间线（移除空的生长测量节点）
    try:
        from ..services.timeline import sync_growth_nodes
        sync_growth_nodes(db, mid)
    except Exception:
        pass
    db.commit()
