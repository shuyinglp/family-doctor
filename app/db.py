from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from .config import DATA_DIR, DATABASE_URL, UPLOAD_DIR

DATA_DIR.mkdir(parents=True, exist_ok=True)
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

engine = create_engine(
    DATABASE_URL,
    connect_args={"check_same_thread": False},
    future=True,
)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)


class Base(DeclarativeBase):
    pass


def get_db():
    db: Session = SessionLocal()
    try:
        yield db
    finally:
        db.close()


# v0.3.0：给已有库自动补齐新增列（轻量迁移）。
# 说明：已有用户库是旧版本建的表，create_all 不会 ALTER 已有表，
# 因此这里按“模型里定义、库里缺少”的列自动 ADD COLUMN，避免升级后接口 500。
_ADDED_COLUMNS = (
    ("timeline_nodes", "record_id", "INTEGER"),
    ("reports", "record_id", "INTEGER"),
    ("medications", "record_id", "INTEGER"),
    ("health_records", "title_locked", "BOOLEAN NOT NULL DEFAULT 0"),
    # v0.3.1：住院起止日期（一次生病可只住院其中一段时间）
    ("health_records", "hospital_start_date", "DATE"),
    ("health_records", "hospital_end_date", "DATE"),
)


def _ensure_columns() -> None:
    from sqlalchemy import inspect, text

    insp = inspect(engine)
    existing_tables = set(insp.get_table_names())
    with engine.begin() as conn:
        for table, column, ddl in _ADDED_COLUMNS:
            if table not in existing_tables:
                continue
            cols = {c["name"] for c in insp.get_columns(table)}
            if column not in cols:
                conn.execute(text(f'ALTER TABLE "{table}" ADD COLUMN "{column}" {ddl}'))


def init_db() -> None:
    from . import models  # noqa: F401

    Base.metadata.create_all(bind=engine)
    _ensure_columns()
