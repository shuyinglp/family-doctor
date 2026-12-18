from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import ReferenceRange
from ..schemas import ReferenceRangeCreate, ReferenceRangeOut, ReferenceRangeUpdate

router = APIRouter(prefix="/reference-ranges", tags=["reference-ranges"])


@router.get("", response_model=list[ReferenceRangeOut])
def list_reference_ranges(db: Session = Depends(get_db)):
    """全部参考区间，按类别 → 项目编码排序。"""
    return (
        db.query(ReferenceRange)
        .order_by(ReferenceRange.category, ReferenceRange.item_code, ReferenceRange.id)
        .all()
    )


@router.post("", response_model=ReferenceRangeOut, status_code=201)
def create_reference_range(payload: ReferenceRangeCreate, db: Session = Depends(get_db)):
    row = ReferenceRange(
        item_code=payload.item_code.strip(),
        category=payload.category,
        age_min_month=payload.age_min_month,
        age_max_month=payload.age_max_month,
        gender=payload.gender,
        low=payload.low,
        high=payload.high,
        text=payload.text,
        source=payload.source,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


@router.patch("/{range_id}", response_model=ReferenceRangeOut)
def update_reference_range(range_id: int, payload: ReferenceRangeUpdate, db: Session = Depends(get_db)):
    row = db.get(ReferenceRange, range_id)
    if row is None:
        raise HTTPException(status_code=404, detail="参考区间不存在")
    changes = payload.model_dump(exclude_unset=True)
    for field, value in changes.items():
        setattr(row, field, value)
    if row.low is not None and row.high is not None and row.low > row.high:
        raise HTTPException(status_code=422, detail="下限不能大于上限")
    db.commit()
    db.refresh(row)
    return row


@router.delete("/{range_id}", status_code=204)
def delete_reference_range(range_id: int, db: Session = Depends(get_db)):
    row = db.get(ReferenceRange, range_id)
    if row is None:
        raise HTTPException(status_code=404, detail="参考区间不存在")
    db.delete(row)
    db.commit()
