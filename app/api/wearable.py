from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Member, Observation, ReferenceRange
from ..schemas import WearableImport
from ..services.growth import age_months
from ..services.values import category_for, resolve_flag

router = APIRouter(prefix="/wearable", tags=["wearable"])

NAMES = {
    "GLU": "空腹血糖",
    "BP_SYS": "收缩压",
    "BP_DIA": "舒张压",
    "HR": "心率",
    "WEIGHT": "体重",
    "HEIGHT": "身高",
    "HEAD_CIRC": "头围",
}

# 12 岁以下按儿童处理，禁止套用成人参考区间（儿科安全约束）
CHILD_MAX_MONTH = 143


def _normalize_gender(gender: str | None) -> str:
    if gender in {"男", "M", "m", "male", "Male"}:
        return "male"
    if gender in {"女", "F", "f", "female", "Female"}:
        return "female"
    return ""


def _resolve_range(db: Session, item_code: str, months: int | None, gender: str | None) -> ReferenceRange | None:
    """按项目、年龄与性别匹配参考区间；儿童只使用儿科区间，绝不套用成人阈值。"""
    filters = [ReferenceRange.item_code == item_code]
    allowed_genders = [g for g in (_normalize_gender(gender), "any") if g]
    filters.append(ReferenceRange.gender.in_(allowed_genders) if allowed_genders else ReferenceRange.gender == "any")

    if months is not None and 0 <= months <= CHILD_MAX_MONTH:
        # 儿科区间：上限不超过儿童月龄段，避免命中跨成人的通用区间
        filters.extend(
            [
                ReferenceRange.age_min_month <= months,
                ReferenceRange.age_max_month <= CHILD_MAX_MONTH,
            ]
        )
    else:
        # 成人或年龄未知：排除上限止于儿童段的区间，保留覆盖成人的区间
        filters.append(ReferenceRange.age_max_month > CHILD_MAX_MONTH)
    return db.query(ReferenceRange).filter(*filters).first()


@router.post("/import", response_model=list[int])
def import_readings(payload: WearableImport, db: Session = Depends(get_db)):
    member = db.get(Member, payload.member_id)
    if member is None:
        raise HTTPException(status_code=404, detail="成员不存在")

    ids = []
    for reading in payload.readings:
        months = age_months(member.birth_date, reading.date) if member.birth_date else None
        ref = _resolve_range(db, reading.item_code, months, member.gender)
        observation = Observation(
            member_id=payload.member_id,
            report_id=None,
            item_code=reading.item_code,
            item_name=NAMES.get(reading.item_code, reading.item_code),
            category=category_for(NAMES.get(reading.item_code, "")),
            value_raw=str(reading.value),
            value_num=reading.value,
            unit=reading.unit,
            ref_low=ref.low if ref else None,
            ref_high=ref.high if ref else None,
            ref_text=ref.text if ref else "",
            ref_source="reference_table" if ref else "none",
            flag=resolve_flag(reading.value, ref.low if ref else None, ref.high if ref else None),
            confidence=1.0,
            measured_at=reading.date,
        )
        db.add(observation)
        db.flush()
        ids.append(observation.id)
    db.commit()
    return ids
