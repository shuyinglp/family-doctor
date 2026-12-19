"""儿童生长曲线（v5.12）。

参考标准：WHO 儿童生长标准（2006/2007）0–5 岁 LMS 参数，按整数月龄 0–60 整理为
`data/who_growth_lms.json`（每项 [L, M, S]，男/女 × 身高/体重/头围）。

- 百分位 / z 分数按 WHO 的 LMS 方法计算：Z = ((value/M)^L − 1) / (L·S)（L=0 时取 ln）
- 头围用 OFC（occipito-frontal circumference）
- 仅用于家庭内部趋势观察，不作为医学诊断依据
"""

from __future__ import annotations

import json
import math
from datetime import date
from pathlib import Path
from statistics import NormalDist

from sqlalchemy.orm import Session

from ..models import Member, Observation

_DATA_PATH = Path(__file__).resolve().parent / "data" / "who_growth_lms.json"
_LMS: dict | None = None

MONTH_MAX = 60  # WHO 0-5 岁标准覆盖到 60 月龄
PERCENTILE_LINES = [3, 15, 50, 85, 97]  # 画图用的参考百分位线
CHILD_MONTH_LIMIT = 144  # 12 岁以下视为儿童（生长曲线只对儿童展示）


def _lms_table() -> dict:
    global _LMS
    if _LMS is None:
        with _DATA_PATH.open(encoding="utf-8") as fh:
            _LMS = json.load(fh)
    return _LMS


def _normalize_gender(gender: str | None) -> str:
    if gender in {"女", "F", "f", "female", "Female"}:
        return "female"
    return "male"


def age_months(birth_date: date, at: date) -> float:
    """月龄（按天数换算，保留小数）。"""
    return (at - birth_date).days / 30.4375


def _level(z: float | None) -> str:
    if z is None:
        return "unknown"
    if z < -2:
        return "low"
    if z > 2:
        return "high"
    return "normal"


_KIND_KEY = {"height": "height", "weight": "weight", "head": "ofc"}


def _lms_at(sex: str, kind: str, month: float) -> tuple[float, float, float] | None:
    table = _lms_table().get(sex, {}).get(_KIND_KEY.get(kind, kind))
    if not table:
        return None
    m = max(0.0, min(float(MONTH_MAX), float(month)))
    lo = int(math.floor(m))
    hi = min(MONTH_MAX, lo + 1)
    if lo == hi:
        L, M, S = table[lo]
        return L, M, S
    t = m - lo
    a, b = table[lo], table[hi]
    return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t)


def zscore(value: float | None, month: float, gender: str | None, kind: str) -> float | None:
    """WHO LMS z 分数。月龄超出 0–60 或没有数据时返回 None。"""
    if value is None or value <= 0:
        return None
    if month < 0 or month > MONTH_MAX:
        return None
    lms = _lms_at(_normalize_gender(gender), kind, month)
    if lms is None:
        return None
    L, M, S = lms
    if M <= 0 or S <= 0:
        return None
    if abs(L) < 1e-9:
        z = math.log(value / M) / S
    else:
        z = ((value / M) ** L - 1) / (L * S)
    return round(z, 2)


def percentile(value: float | None, month: float, gender: str | None, kind: str) -> float | None:
    """百分位（0–100）。z 超出 ±3 时以 0.1 / 99.9 截断，避免显示 0 或 100。"""
    z = zscore(value, month, gender, kind)
    if z is None:
        return None
    p = NormalDist().cdf(z) * 100
    return round(max(0.1, min(99.9, p)), 1)


def value_at_percentile(month: float, percentile_value: float, gender: str | None, kind: str) -> float | None:
    """某月龄的某百分位对应的值（画参考线用）。LMS 反算：M*(1+L*S*z)^(1/L)。"""
    lms = _lms_at(_normalize_gender(gender), kind, month)
    if lms is None:
        return None
    L, M, S = lms
    z = NormalDist().inv_cdf(max(0.0001, min(0.9999, percentile_value / 100.0)))
    if abs(L) < 1e-9:
        return round(M * math.exp(S * z), 3)
    return round(M * (1 + L * S * z) ** (1 / L), 3)


# 指标代码 → LMS 类型（身高/体重/头围）
_CODES = {"HEIGHT": "height", "WEIGHT": "weight", "HEAD_CIRC": "head"}
_NAME_HINT = {"头围": "head", "体重": "weight", "身高": "height", "身长": "height"}


def _kind_for(row: Observation) -> str | None:
    if row.item_code in _CODES:
        return _CODES[row.item_code]
    name = row.item_name or ""
    for hint, kind in _NAME_HINT.items():
        if hint in name:
            return kind
    return None


def growth_series(db: Session, member_id: int) -> list[dict]:
    """某儿童成员的历次生长测量（按日期升序），带 WHO 百分位与 z 分数。

    只给 0–60 月龄范围内的记录算百分位（WHO 0–5 岁标准）；超出范围的仍列出数值但无百分位。
    """
    member = db.get(Member, member_id)
    if member is None or member.birth_date is None:
        return []
    gender = _normalize_gender(member.gender)
    rows = (
        db.query(Observation)
        .filter(
            Observation.member_id == member_id,
            Observation.superseded_by_id.is_(None),
            Observation.value_num.is_not(None),
        )
        .order_by(Observation.measured_at)
        .all()
    )
    result: list[dict] = []
    for row in rows:
        kind = _kind_for(row)
        if kind is None:
            continue
        month = age_months(member.birth_date, row.measured_at)
        in_range = 0 <= month <= MONTH_MAX
        pct = percentile(row.value_num, month, gender, kind) if in_range else None
        z = zscore(row.value_num, month, gender, kind) if in_range else None
        result.append(
            {
                "date": row.measured_at,
                "month": round(month, 1),
                "height": row.value_num if kind == "height" else None,
                "weight": row.value_num if kind == "weight" else None,
                "head": row.value_num if kind == "head" else None,
                "height_percentile": pct if kind == "height" else None,
                "weight_percentile": pct if kind == "weight" else None,
                "head_percentile": pct if kind == "head" else None,
                "kind": kind,
                "value": row.value_num,
                "height_z": z if kind == "height" else None,
                "weight_z": z if kind == "weight" else None,
                "head_z": z if kind == "head" else None,
                "level": _level(z),
                "reference_note": (
                    f"月龄 {month:.0f} · WHO 儿童生长标准（0–5 岁）"
                    if in_range
                    else f"月龄 {month:.0f}，超出 WHO 0–5 岁参考范围"
                ),
                "report_id": row.report_id,
            }
        )
    return result


def growth_curves(gender: str | None, kind: str) -> dict:
    """某指标（height|weight|head）的参考百分位曲线，0–60 月龄（画图用）。"""
    sex = _normalize_gender(gender)
    lines: dict[str, list[list[float]]] = {}
    for p in PERCENTILE_LINES:
        pts: list[list[float]] = []
        for m in range(0, MONTH_MAX + 1):
            v = value_at_percentile(m, p, sex, kind)
            if v is not None:
                pts.append([m, v])
        lines[str(p)] = pts
    return {"kind": kind, "lines": lines}


def member_growth_bundle(db: Session, member_id: int) -> dict:
    """某成员生长曲线的全部数据：测量点 + 三类参考线 + 是否适用。"""
    member = db.get(Member, member_id)
    if member is None:
        return {"member_id": member_id, "available": False, "series": [], "curves": {}}
    if not member.birth_date or age_months(member.birth_date, date.today()) >= CHILD_MONTH_LIMIT:
        return {"member_id": member_id, "available": False, "series": [], "curves": {},
                "reason": "仅适用于 12 岁以下儿童"}
    series = growth_series(db, member_id)
    return {
        "member_id": member_id,
        "name": member.name,
        "gender": _normalize_gender(member.gender),
        "birth_date": member.birth_date.isoformat(),
        "age_months": round(age_months(member.birth_date, date.today()), 1),
        "available": True,
        "source": "WHO 儿童生长标准（2006/2007）0–5 岁 LMS",
        "month_max": MONTH_MAX,
        "percentile_lines": PERCENTILE_LINES,
        "series": series,
        "curves": {k: growth_curves(member.gender, k) for k in ("height", "weight", "head")},
    }
