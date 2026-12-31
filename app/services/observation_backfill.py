"""v0.3.7：给历史手动测量回填 `record_id`（一次性，幂等）。

背景：`observations.record_id` 是本次新增的外键。历史手动词测量只有 member_id + measured_at，
旧逻辑靠「日期区间」归属健康记录，区间重叠时会串记录。本脚本按旧规则（只认 checkup/sick，
chronic 不认）把 record_id 补上；补完之后查询一律走外键。

用法：
    python -m app.services.observation_backfill --dry-run   # 只打印，不落库
    python -m app.services.observation_backfill             # 执行
"""

from __future__ import annotations

import sys
from datetime import date

from sqlalchemy.orm import Session

from ..db import SessionLocal
from ..models import HealthRecord, Observation


def _find_record_id(db: Session, o: Observation, records_by_member: dict[int, list[HealthRecord]]) -> int | None:
    """按旧日期规则找归属记录：checkup=同日、sick=区间内（chronic 不认）。"""
    if o.measured_at is None:
        return None
    for rec in records_by_member.get(o.member_id, []):
        if rec.start_date is None:
            continue
        if rec.kind == "checkup":
            if o.measured_at == rec.start_date:
                return rec.id
        elif rec.kind == "sick":
            if o.measured_at >= rec.start_date and (rec.end_date is None or o.measured_at <= rec.end_date):
                return rec.id
    return None


def backfill(db: Session, dry_run: bool = False) -> dict:
    """给 record_id 为空的手动测量（report_id 也空）按旧规则回填 record_id。"""
    records = db.query(HealthRecord).filter(HealthRecord.kind.in_(("checkup", "sick"))).all()
    by_member: dict[int, list[HealthRecord]] = {}
    for rec in records:
        by_member.setdefault(rec.member_id, []).append(rec)

    rows = (
        db.query(Observation)
        .filter(
            Observation.report_id.is_(None),
            Observation.record_id.is_(None),
            Observation.superseded_by_id.is_(None),
        )
        .order_by(Observation.id)
        .all()
    )
    filled = 0
    unmatched: list[int] = []
    for o in rows:
        rid = _find_record_id(db, o, by_member)
        if rid is None:
            unmatched.append(o.id)
            continue
        if not dry_run:
            o.record_id = rid
        filled += 1
        print(f"  obs {o.id} ({o.item_name} {o.measured_at}) -> record {rid}")
    if not dry_run:
        db.commit()
    return {"candidates": len(rows), "filled": filled, "unmatched": len(unmatched)}


def main() -> None:
    dry = "--dry-run" in sys.argv
    db = SessionLocal()
    try:
        res = backfill(db, dry_run=dry)
        print({"dry_run": dry, **res})
    finally:
        db.close()


if __name__ == "__main__":
    main()
