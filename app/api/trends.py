from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Observation
from ..schemas import TrendPoint

router = APIRouter(prefix="/trends", tags=["trends"])


@router.get("/{item_code}", response_model=list[TrendPoint])
def get_trend(item_code: str, member_id: int, db: Session = Depends(get_db)):
    rows = (
        db.query(Observation)
        .filter(
            Observation.member_id == member_id,
            Observation.item_code == item_code,
            Observation.superseded_by_id.is_(None),
            Observation.value_num.is_not(None),
        )
        .order_by(Observation.measured_at.asc())
        .all()
    )
    if not rows:
        raise HTTPException(status_code=404, detail="该指标暂无趋势数据")
    # FR-14：趋势统一用归一值；unit_source='unknown'（不可比）不混入同一曲线
    comparable_rows = [row for row in rows if row.unit_source != "unknown" and row.analysis_value is not None]
    if not comparable_rows:
        raise HTTPException(status_code=404, detail="该指标单位未识别，暂不可比")
    units = {row.analysis_unit for row in comparable_rows}
    if len(units) > 1:
        raise HTTPException(status_code=409, detail="该指标存在多个基准单位，暂不可比")
    return [
        TrendPoint(
            date=row.measured_at,
            value=row.analysis_value if row.analysis_value is not None else row.value_num,
            flag=row.flag,
            observation_id=row.id,
            report_id=row.report_id,
            analysis_value=row.analysis_value,
            analysis_unit=row.analysis_unit,
            unit_source=row.unit_source,
        )
        for row in comparable_rows
    ]
