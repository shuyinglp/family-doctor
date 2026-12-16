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
    return [
        TrendPoint(
            date=row.measured_at,
            value=row.value_num,
            flag=row.flag,
            observation_id=row.id,
            report_id=row.report_id,
        )
        for row in rows
    ]
