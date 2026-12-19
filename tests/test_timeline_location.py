"""v5.18 时间线节点 location（体检机构）测试。"""
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402

from app.db import Base  # noqa: E402
from app.models import Member, Observation  # noqa: E402
from app.services.timeline import sync_growth_nodes  # noqa: E402

_engine = create_engine("sqlite:///:memory:")
_Session = sessionmaker(bind=_engine)


def _fresh():
    Base.metadata.create_all(_engine)
    from app.models import PointEvent, Episode
    db = _Session()
    for model in (Observation, PointEvent, Episode, Member):
        for row in db.query(model).all():
            db.delete(row)
    db.commit()
    m = Member(name="小明", relation="子女", gender="male", birth_date=date(2024, 8, 1))
    db.add(m)
    db.commit()
    return db, m.id


def test_location_is_set_on_growth_node():
    db, mid = _fresh()
    db.add(Observation(member_id=mid, report_id=None, item_code="HEIGHT", item_name="身高", value_raw="53",
                       value_num=53, unit="cm", measured_at=date(2024, 8, 31), flag="unknown"))
    db.commit()
    sync_growth_nodes(db, mid, locations={date(2024, 8, 31): "示例社区医院"})
    db.commit()
    from app.models import PointEvent
    n = db.query(PointEvent).filter(PointEvent.member_id == mid).first()
    assert n.location == "示例社区医院"
    # 重新同步不带 location → 已有 location 不被清掉
    sync_growth_nodes(db, mid)
    db.commit()
    assert n.location == "示例社区医院"
    db.close()
