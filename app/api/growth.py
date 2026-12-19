from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Member
from ..schemas import GrowthBundle, GrowthPoint
from ..services.growth import growth_series, member_growth_bundle

router = APIRouter(prefix="/growth", tags=["growth"])


@router.get("", response_model=list[GrowthPoint])
def get_growth(member_id: int, db: Session = Depends(get_db)):
    """某成员的生长期望测量点（WHO 百分位/z 分数）。"""
    if db.get(Member, member_id) is None:
        raise HTTPException(status_code=404, detail="成员不存在")
    return growth_series(db, member_id)


@router.get("/curve", response_model=GrowthBundle)
def get_growth_curve(member_id: int, db: Session = Depends(get_db)):
    """儿童生长曲线整包：测量点 + 身高/体重/头围的 WHO 参考百分位线（0–60 月龄）。"""
    if db.get(Member, member_id) is None:
        raise HTTPException(status_code=404, detail="成员不存在")
    return member_growth_bundle(db, member_id)
