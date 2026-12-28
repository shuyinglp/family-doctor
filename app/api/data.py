from datetime import datetime

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import StreamingResponse
from fastapi.encoders import jsonable_encoder
from sqlalchemy import func
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Member, Observation, Report, TimelineNode
from ..schemas import HealthStats
from ..services import backup as backup_svc
from ..services.purge import purge_all

router = APIRouter(prefix="/data", tags=["data"])


@router.get("/export")
def export_data(db: Session = Depends(get_db)):
    """导出全部数据（系统备份）：zip 包，含结构化数据（全部业务表）+ 原始报告文件。

    用于**备份与恢复**：导出后可用「导入备份」还原。不包含模型配置密钥与系统参考区间。
    """
    data = backup_svc.build_export_zip(db)
    filename = f"family-doctor-backup-{datetime.now().strftime('%Y%m%d-%H%M%S')}.zip"
    return StreamingResponse(
        iter([data]),
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.post("/import")
def import_data(file: UploadFile = File(...), db: Session = Depends(get_db)):
    """导入备份（恢复）：上传之前导出的 zip → 清空当前数据并写回。"""
    if not file or not file.filename:
        raise HTTPException(status_code=400, detail="请选择备份 zip 文件")
    raw = file.file.read()
    if not raw:
        raise HTTPException(status_code=400, detail="备份文件为空")
    result = backup_svc.import_backup_zip(db, raw)
    return result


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
