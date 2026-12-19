"""v5.23：综合报告（健康画像）把「手动录入的体检数据」也算进汇总。

儿童儿保体检只有手动录入的身高/体重/头围（report_id 为空、没有报告文件），
之前 report_count 只数 Report → 综合报告页头显示「由 0 次体检报告汇总」并提示「还没有体检报告数据」。
"""
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402

from app.db import Base  # noqa: E402
from app.models import Member, Observation  # noqa: E402
from app.services.health_profile import build_health_profile  # noqa: E402

_engine = create_engine("sqlite:///:memory:")
_Session = sessionmaker(bind=_engine)


def _fresh():
    Base.metadata.create_all(_engine)
    db = _Session()
    for row in db.query(Observation).all():
        db.delete(row)
    for row in db.query(Member).all():
        db.delete(row)
    db.commit()
    m = Member(name="小明", relation="子女", gender="male", birth_date=date(2024, 8, 1))
    db.add(m)
    db.commit()
    return db, m.id


def _add(db, mid, code, name, value, day):
    db.add(Observation(member_id=mid, report_id=None, item_code=code, item_name=name, category="一般检查",
                       value_raw=str(value), value_num=value, unit="cm" if code != "WEIGHT" else "kg",
                       measured_at=date.fromisoformat(day), flag="unknown"))


def test_manual_measurements_count_as_checkups():
    db, mid = _fresh()
    _add(db, mid, "HEIGHT", "身高", 53, "2024-08-31")
    _add(db, mid, "WEIGHT", "体重", 4.1, "2024-08-31")
    _add(db, mid, "HEAD_CIRC", "头围", 34, "2024-08-31")
    _add(db, mid, "HEIGHT", "身高", 65.5, "2024-12-19")
    _add(db, mid, "WEIGHT", "体重", 8.0, "2024-12-19")
    _add(db, mid, "HEAD_CIRC", "头围", 41, "2024-12-19")
    db.commit()

    hp = build_health_profile(db, mid)
    # 两次体检（按日期），而不是 0 次报告
    assert hp["report_count"] == 2
    assert hp["report_dates"] == ["2024-08-31", "2024-12-19"]
    assert hp["report_file_count"] == 0
    km = hp["key_metrics"]
    codes = {r["code"]: r for r in km["rows"]}
    assert {"HEIGHT", "WEIGHT", "HEAD_CIRC"} <= set(codes)
    assert [c["value"] for c in codes["HEAD_CIRC"]["cells"]] == [34.0, 41.0]
    db.close()
