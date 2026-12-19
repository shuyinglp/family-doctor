from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Member
from ..schemas import HealthProfileOut
from ..services.health_profile import build_health_profile

router = APIRouter(prefix="/health-profile", tags=["health-profile"])


@router.get("/{member_id}", response_model=HealthProfileOut)
def get_health_profile(member_id: int, db: Session = Depends(get_db)):
    """成员健康画像：基本信息 + 器官分布 + 跨期对比 + 全部报告发现。"""
    if db.get(Member, member_id) is None:
        raise HTTPException(status_code=404, detail="成员不存在")
    return build_health_profile(db, member_id)
