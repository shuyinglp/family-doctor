from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Member
from ..schemas import GrowthPoint
from ..services.growth import growth_series

router = APIRouter(prefix="/growth", tags=["growth"])


@router.get("", response_model=list[GrowthPoint])
def get_growth(member_id: int, db: Session = Depends(get_db)):
    if db.get(Member, member_id) is None:
        raise HTTPException(status_code=404, detail="成员不存在")
    return growth_series(db, member_id)
