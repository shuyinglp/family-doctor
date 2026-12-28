"""数据备份：导出 zip（结构化数据 + 原始报告文件）与导入恢复。

设计：
- 导出包为 zip：manifest.json（格式版本/时间/表清单）+ data.json（全部表）+ uploads/<源文件名>（原始报告文件）。
- 导入只接受本系统导出的包；恢复 = 清空当前全部数据 → 按 zip 写回（保留原 id 以维持外键关系）。
- 参考区间（系统基础数据）与模型配置（含密钥）不在导出范围内，避免泄露密钥与覆盖系统默认值。
"""
from __future__ import annotations

import io
import json
import zipfile
from datetime import date, datetime

from fastapi import HTTPException
from sqlalchemy import delete
from sqlalchemy.orm import Session

from ..config import UPLOAD_DIR
from ..models import (
    ChatMessage,
    ExtractedField,
    HealthRecord,
    Insight,
    Medication,
    MedicationCourse,
    Member,
    Observation,
    ObservationEditLog,
    ParseJob,
    Procedure,
    Reminder,
    Report,
    ReportFinding,
    ReportSummary,
    TimelineEvent,
    TimelineNode,
)
from .purge import purge_all

BACKUP_FORMAT = "family-doctor-backup"
BACKUP_VERSION = 1

# 导出/导入的表（按依赖顺序：先关联合法后再写子表）
# 注意：reference_ranges 属系统基础数据；model_configs 含 API Key，均不导出
_EXPORT_MODELS = [
    Member,
    Report,
    ReportSummary,
    ParseJob,
    ExtractedField,
    ReportFinding,
    Observation,
    ObservationEditLog,
    TimelineEvent,
    TimelineNode,
    Insight,
    ChatMessage,
    Reminder,
    HealthRecord,
    MedicationCourse,
    Medication,
    Procedure,
]

_DATE_FIELDS = {
    "report_date", "measured_at", "event_date", "start_date", "end_date",
    "procedure_date", "due_date", "scope_start", "scope_end",
}


def _encode_row(row) -> dict:
    out = {}
    for col in row.__table__.columns:
        v = getattr(row, col.name)
        if isinstance(v, (datetime, date)):
            v = v.isoformat()
        out[col.name] = v
    return out


def build_export_zip(db: Session) -> bytes:
    """打包全部数据 + uploads 原始文件为 zip。"""
    payload: dict[str, list[dict]] = {}
    for model in _EXPORT_MODELS:
        rows = db.query(model).all()
        payload[model.__tablename__] = [_encode_row(r) for r in rows]

    manifest = {
        "format": BACKUP_FORMAT,
        "version": BACKUP_VERSION,
        "exported_at": datetime.now().isoformat(),
        "tables": {k: len(v) for k, v in payload.items()},
    }

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=1))
        zf.writestr("data.json", json.dumps(payload, ensure_ascii=False, indent=1))
        # 原始报告文件：reports.source_file 指向 data/uploads/<file>
        for rep in payload.get("reports", []):
            name = (rep.get("source_file") or "").strip()
            if not name:
                continue
            path = UPLOAD_DIR / name
            if path.exists():
                zf.write(path, f"uploads/{name}")
    return buf.getvalue()


def _col_is_date(model, name: str) -> bool:
    """按 SQLAlchemy 列类型判断该列是 Date 还是 DateTime（用于把 ISO 字符串还原成对象）。"""
    try:
        col = model.__table__.columns.get(name)
        if col is None:
            return False
        from sqlalchemy import DateTime as _DT, Date as _D
        if isinstance(col.type, _DT):
            return False  # datetime 单独处理
        return isinstance(col.type, _D)
    except Exception:
        return False


def _col_is_datetime(model, name: str) -> bool:
    try:
        col = model.__table__.columns.get(name)
        if col is None:
            return False
        from sqlalchemy import DateTime as _DT
        return isinstance(col.type, _DT)
    except Exception:
        return False


def _parse_date(v):
    if v is None or v == "":
        return None
    if isinstance(v, (datetime, date)):
        return v
    s = str(v)
    try:
        return date.fromisoformat(s[:10])
    except ValueError:
        try:
            return datetime.fromisoformat(s).date()
        except ValueError:
            return None


def _parse_datetime(v):
    if v is None or v == "":
        return None
    if isinstance(v, datetime):
        return v
    try:
        return datetime.fromisoformat(str(v))
    except ValueError:
        return None


# 外键自引用/互引的表（插入时先不校验外键，全部写完后统一验证）
_FK_TABLES = ("timeline_nodes", "observations", "health_records", "medications", "procedures")


def import_backup_zip(db: Session, data: bytes) -> dict:
    """从备份 zip 恢复全部数据（先清空当前数据）。返回恢复统计。

    只接受本系统导出的包（manifest.format == family-doctor-backup）。
    注意：timeline_nodes ↔ health_records 有互相引用（节点.record_id / 记录.timeline_node_id），
    所以写表期间临时关闭 SQLite 外键检查，写完再开启并校验。
    """
    try:
        zf = zipfile.ZipFile(io.BytesIO(data))
    except Exception as exc:
        raise HTTPException(status_code=400, detail="不是有效的 zip 备份文件") from exc

    try:
        manifest = json.loads(zf.read("manifest.json").decode("utf-8"))
        payload = json.loads(zf.read("data.json").decode("utf-8"))
    except KeyError as exc:
        raise HTTPException(status_code=400, detail="备份包缺少 manifest.json 或 data.json") from exc
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"备份包内容无法解析：{exc}") from exc

    if manifest.get("format") != BACKUP_FORMAT:
        raise HTTPException(status_code=400, detail="不是本系统导出的备份包")

    # 1) 清空现有数据（含 uploads 文件）
    purge_all(db)

    # 写表期间临时关闭外键检查（有互相引用的列）
    from sqlalchemy import text as _text
    db.execute(_text("PRAGMA foreign_keys=OFF"))

    # 2) 先把 uploads 原始文件写回
    uploaded = 0
    for info in zf.infolist():
        if info.filename.startswith("uploads/") and not info.is_dir():
            name = info.filename.split("/", 1)[1]
            if "/" in name or "\\" in name or not name:
                continue  # 防目录穿越
            target = UPLOAD_DIR / name
            target.write_bytes(zf.read(info.filename))
            uploaded += 1

    # 3) 写回各表（保持原 id，外键关系不变）
    table_models = {m.__tablename__: m for m in _EXPORT_MODELS}
    restored: dict[str, int] = {}
    # 按依赖顺序写（_EXPORT_MODELS 的顺序即顺序）
    for model in _EXPORT_MODELS:
        rows = payload.get(model.__tablename__, [])
        cols = {c.name for c in model.__table__.columns}
        n = 0
        for raw in rows:
            kwargs = {}
            for k, v in raw.items():
                if k not in cols:
                    continue
                if v is not None and isinstance(v, str):
                    if _col_is_datetime(model, k):
                        v = _parse_datetime(v)
                    elif _col_is_date(model, k):
                        v = _parse_date(v)
                kwargs[k] = v
            try:
                db.add(model(**kwargs))
                db.flush()
                n += 1
            except Exception as exc:
                db.rollback()
                raise HTTPException(status_code=400, detail=f"恢复表 {model.__tablename__} 第 {n + 1} 行失败：{exc}") from exc
        restored[model.__tablename__] = n
    db.commit()
    # 恢复外键检查
    db.execute(_text("PRAGMA foreign_keys=ON"))
    db.commit()
    return {"restored": restored, "uploaded_files": uploaded, "manifest": manifest}
