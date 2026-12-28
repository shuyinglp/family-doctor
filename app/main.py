from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from .api import (
    chat,
    data,
    growth,
    health_profile,
    health_records,
    insights,
    medications,
    members,
    models_config,
    observations,
    reference_ranges,
    reminders,
    reports,
    timeline,
    trends,
    visit,
    wearable,
)
from .config import BASE_DIR, settings
from .db import SessionLocal, init_db
from .services.model_config import seed_default_config
from .services.seed import seed_reference_ranges


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    db = SessionLocal()
    try:
        seed_reference_ranges(db)
        seed_default_config(db)
        try:
            from .services.medication import (
                migrate_chronic_records,
                migrate_orphan_sick_medications,
            )
            migrate_orphan_sick_medications(db)
            # 方案 C：旧「长期用药」归到 chronic 健康记录下（幂等）
            migrate_chronic_records(db)
            # 历史体检记录：主节点补挂 report_id（否则时间线看不到体检报告）
            from .services.reports_fixup import fixup_checkup_node_report_id
            fixup_checkup_node_report_id(db)
            db.commit()
        except Exception:
            db.rollback()
    finally:
        db.close()
    yield


app = FastAPI(title=settings.app_name, lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(members.router, prefix="/api")
app.include_router(reports.router, prefix="/api")
app.include_router(observations.router, prefix="/api")
app.include_router(timeline.router, prefix="/api")
app.include_router(trends.router, prefix="/api")
app.include_router(data.router, prefix="/api")
app.include_router(insights.router, prefix="/api")
app.include_router(chat.router, prefix="/api")
app.include_router(visit.router, prefix="/api")
app.include_router(reminders.router, prefix="/api")
app.include_router(reference_ranges.router, prefix="/api")
app.include_router(health_profile.router, prefix="/api")
app.include_router(growth.router, prefix="/api")
app.include_router(wearable.router, prefix="/api")
app.include_router(models_config.router, prefix="/api")
app.include_router(medications.router, prefix="/api")
app.include_router(health_records.router, prefix="/api")


@app.get("/api/health")
def health():
    return {"status": "ok", "version": settings.app_version}


dist = BASE_DIR / "frontend" / "dist"
if dist.is_dir():
    app.mount("/", StaticFiles(directory=dist, html=True), name="static")
