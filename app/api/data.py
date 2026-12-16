from fastapi import APIRouter, Depends, HTTPException
from fastapi.encoders import jsonable_encoder
from sqlalchemy import func
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Member, Observation, Report, TimelineNode
from ..schemas import HealthStats
from ..services.purge import purge_all

router = APIRouter(prefix="/data", tags=["data"])


@router.get("/export")
def export_data(db: Session = Depends(get_db)):
    models = [
        Member,
        Report,
        Observation,
        TimelineNode,
    ]
    return {model.__tablename__: jsonable_encoder(db.query(model).all()) for model in models}


@router.delete("", status_code=204)
def delete_all_data(confirm: bool = False, db: Session = Depends(get_db)):
    if not confirm:
        raise HTTPException(status_code=400, detail="请传入 confirm=true 以确认删除全部数据")
    purge_all(db)


@router.get("/stats", response_model=HealthStats)
def get_stats(db: Session = Depends(get_db)):
    attention = (
        db.query(func.count(Observation.id))
        .filter(
            Observation.superseded_by_id.is_(None),
            Observation.flag.in_(["high", "low"]),
        )
        .scalar()
        or 0
    )
    return HealthStats(
        members=db.query(func.count(Member.id)).filter(Member.archived.is_(False)).scalar() or 0,
        reports=db.query(func.count(Report.id)).scalar() or 0,
        observations=db.query(func.count(Observation.id))
        .filter(Observation.superseded_by_id.is_(None))
        .scalar()
        or 0,
        attention=attention,
    )
