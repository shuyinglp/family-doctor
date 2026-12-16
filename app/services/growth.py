from datetime import date
from statistics import NormalDist

from sqlalchemy.orm import Session

from ..models import Member, Observation

MONTHS = [0, 3, 6, 12, 18, 24, 36]

# 近似参考值，仅用于家庭内部趋势观察，不作为医学诊断依据
REFS = {
    "male": {
        "height": ([49.9, 61.4, 67.6, 75.7, 82.3, 86.5, 96.1], [1.8, 2.0, 2.2, 2.4, 2.6, 2.7, 3.0]),
        "weight": ([3.3, 6.4, 7.9, 9.6, 10.9, 12.2, 14.3], [0.5, 0.7, 0.9, 1.0, 1.1, 1.3, 1.6]),
        "head": ([34.5, 40.5, 43.3, 46.1, 47.8, 48.3, 49.6], [1.2, 1.2, 1.3, 1.3, 1.3, 1.3, 1.3]),
    },
    "female": {
        "height": ([49.1, 59.8, 65.7, 74.0, 80.7, 84.9, 94.5], [1.7, 1.9, 2.1, 2.3, 2.5, 2.6, 2.9]),
        "weight": ([3.2, 5.9, 7.3, 8.9, 10.2, 11.5, 13.7], [0.5, 0.7, 0.8, 1.0, 1.1, 1.3, 1.5]),
        "head": ([33.9, 39.5, 42.2, 44.9, 46.5, 47.2, 48.5], [1.1, 1.2, 1.2, 1.2, 1.2, 1.2, 1.2]),
    },
}


def age_months(birth_date: date, at: date) -> int:
    return (at.year - birth_date.year) * 12 + (at.month - birth_date.month)


def _normalize_gender(gender: str | None) -> str:
    if gender in {"女", "F", "f", "female", "Female"}:
        return "female"
    return "male"


def percentile(value: float, month: int, gender: str | None, kind: str) -> float | None:
    if month > MONTHS[-1] or month < 0:
        return None
    medians, sds = REFS[_normalize_gender(gender)][kind]
    for i in range(len(MONTHS) - 1):
        if MONTHS[i] <= month <= MONTHS[i + 1]:
            ratio = (month - MONTHS[i]) / (MONTHS[i + 1] - MONTHS[i])
            median = medians[i] + (medians[i + 1] - medians[i]) * ratio
            sd = sds[i] + (sds[i + 1] - sds[i]) * ratio
            return round(NormalDist().cdf((value - median) / sd) * 100, 1)
    return None


def growth_series(db: Session, member_id: int) -> list[dict]:
    member = db.get(Member, member_id)
    if member is None or member.birth_date is None:
        return []
    gender = _normalize_gender(member.gender)
    codes = {"HEIGHT": "height", "WEIGHT": "weight", "HEAD_CIRC": "head"}
    rows = (
        db.query(Observation)
        .filter(
            Observation.member_id == member_id,
            Observation.item_code.in_(codes.keys()),
            Observation.superseded_by_id.is_(None),
            Observation.value_num.is_not(None),
        )
        .order_by(Observation.measured_at)
        .all()
    )
    result = []
    for row in rows:
        month = age_months(member.birth_date, row.measured_at)
        kind = codes[row.item_code]
        result.append(
            {
                "date": row.measured_at,
                "height": row.value_num if kind == "height" else None,
                "weight": row.value_num if kind == "weight" else None,
                "head": row.value_num if kind == "head" else None,
                "height_percentile": percentile(row.value_num, month, gender, "height") if kind == "height" else None,
                "weight_percentile": percentile(row.value_num, month, gender, "weight") if kind == "weight" else None,
                "head_percentile": percentile(row.value_num, month, gender, "head") if kind == "head" else None,
                "reference_note": f"月龄 {month}，近似参考标准，仅供家庭观察",
            }
        )
    return result
