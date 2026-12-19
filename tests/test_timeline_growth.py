"""v5.17 手动录入测量 → 时间线节点同步测试（v5.20 类型归为「体检」）。"""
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
    from app.models import PointEvent, Episode, TimelineNode  # noqa: F401
    db = _Session()
    for model in (Observation, PointEvent, Episode, Member):
        try:
            for row in db.query(model).all():
                db.delete(row)
        except Exception:
            pass
    db.commit()
    m = Member(name="小明", relation="子女", gender="male", birth_date=date(2024, 8, 1))
    db.add(m)
    db.commit()
    return db, m.id


def _add(db, mid, code, value, day):
    db.add(Observation(member_id=mid, report_id=None, item_code=code, item_name=code, value_raw=str(value),
                       value_num=value, unit="", measured_at=date.fromisoformat(day), flag="unknown"))
    db.commit()


def test_manual_measurements_create_growth_nodes():
    db, mid = _fresh()
    _add(db, mid, "HEIGHT", 53, "2024-08-31")
    _add(db, mid, "WEIGHT", 4.1, "2024-08-31")
    sync_growth_nodes(db, mid)
    db.commit()
    from app.models import PointEvent
    nodes = db.query(PointEvent).filter(PointEvent.member_id == mid).all()
    assert len(nodes) == 1
    n = nodes[0]
    assert n.event_type == "checkup" and n.title == "体检记录"
    assert "身高 53 cm" in n.summary and "体重 4.1 kg" in n.summary
    # 幂等：再同步一次不新增
    sync_growth_nodes(db, mid)
    db.commit()
    assert db.query(PointEvent).filter(PointEvent.member_id == mid).count() == 1
    db.close()


def test_growth_node_summary_updates_and_cleanup():
    db, mid = _fresh()
    _add(db, mid, "HEIGHT", 70, "2025-04-02")
    sync_growth_nodes(db, mid); db.commit()
    _add(db, mid, "WEIGHT", 9.7, "2025-04-02")
    sync_growth_nodes(db, mid); db.commit()
    from app.models import PointEvent
    n = db.query(PointEvent).filter(PointEvent.member_id == mid).first()
    assert "体重 9.7 kg" in n.summary
    # 删掉该日全部测量 → 节点被清理
    for o in db.query(Observation).filter(Observation.member_id == mid).all():
        db.delete(o)
    db.commit()
    sync_growth_nodes(db, mid); db.commit()
    assert db.query(PointEvent).filter(PointEvent.member_id == mid).count() == 0
    db.close()


def test_report_observations_not_turned_into_growth_nodes():
    """报告导入的指标（report_id 非空）不应被当手动生长测量。"""
    db, mid = _fresh()
    db.add(Observation(member_id=mid, report_id=999, item_code="HEIGHT", item_name="身高",
                       value_raw="80", value_num=80, unit="cm", measured_at=date(2025, 1, 1), flag="unknown"))
    db.commit()
    sync_growth_nodes(db, mid); db.commit()
    from app.models import PointEvent
    assert db.query(PointEvent).filter(PointEvent.member_id == mid).count() == 0
    db.close()


def test_legacy_growth_node_is_migrated_to_checkup():
    """v5.20：历史遗留「生长测量」(growth) 节点在同步时迁移为「体检」(checkup)，不自行编造类型。"""
    db, mid = _fresh()
    from app.models import PointEvent

    db.add(PointEvent(member_id=mid, event_date=date(2025, 2, 2), date_precision="day", event_type="growth",
                      title="生长测量", summary="身高 68.4 cm · 体重 8.65 kg", location="示例社区医院",
                      source="auto", report_id=None))
    _add(db, mid, "HEIGHT", 68.4, "2025-02-02")
    _add(db, mid, "WEIGHT", 8.65, "2025-02-02")
    db.commit()

    sync_growth_nodes(db, mid); db.commit()
    nodes = db.query(PointEvent).filter(PointEvent.member_id == mid).all()
    assert len(nodes) == 1
    n = nodes[0]
    assert n.event_type == "checkup"
    assert n.title == "体检记录"
    assert n.location == "示例社区医院"
    db.close()
