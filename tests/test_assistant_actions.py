"""v5.16 智能医生可执行动作测试：重点覆盖「口述测量数据缺日期 → 医生反问，不落库」等。"""
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402

# 用内存 SQLite 建表，避免碰本机真实数据
from app.db import Base  # noqa: E402
from app.models import Member, Observation, ReferenceRange, Reminder  # noqa: E402
from app.services.assistant_actions import _member_for, execute_actions  # noqa: E402

_engine = create_engine("sqlite:///:memory:")
_Session = sessionmaker(bind=_engine)


def _fresh():
    """每次返回一个干净的测试库：两位成员（张三、小明）。"""
    Base.metadata.create_all(_engine)
    db = _Session()
    for t in db.query(Observation).all():
        db.delete(t)
    for t in db.query(Reminder).all():
        db.delete(t)
    for t in db.query(ReferenceRange).all():
        db.delete(t)
    for t in db.query(Member).all():
        db.delete(t)
    db.add_all([
        Member(name="张三", relation="本人", gender="male", birth_date=date(1988, 2, 28)),
        Member(name="小明", relation="子女", gender="male", birth_date=date(2024, 8, 1)),
    ])
    db.commit()
    return db


NAME_MAP = {"张三": "成员A", "小明": "成员B"}
NAMES = ["张三", "小明"]


def test_missing_date_measurement_does_not_save():
    """口述测量数据没给日期 → save_measurements 必须失败（不能瞎填日期落库），提示医生反问。"""
    db = _fresh()
    receipts = execute_actions(
        db,
        [{"type": "save_measurements", "items": [{"member": "小明", "name": "体重", "value": 10.2, "unit": "kg"}]}],
        name_map=NAME_MAP, member_names=NAMES,
    )
    assert len(receipts) == 1
    assert receipts[0]["type"] == "save_measurements"
    assert receipts[0]["ok"] is False
    assert "日期" in receipts[0]["message"] or "有效" in receipts[0]["message"]
    # 库里绝不能多出观测
    assert db.query(Observation).count() == 0
    db.close()


def test_missing_date_partial_items_only_valid_ones_saved():
    """3 条里只有 1 条带日期 → 仅那条落库（另外两条缺日期被拒绝），并返回有效条数提示。"""
    db = _fresh()
    receipts = execute_actions(
        db,
        [{"type": "save_measurements", "items": [
            {"member": "小明", "name": "体重", "value": 10.2, "unit": "kg"},           # 缺日期
            {"member": "小明", "date": "2026-08-01", "name": "身高", "value": 80, "unit": "cm"},
            {"member": "小明", "date": "", "name": "头围", "value": 47, "unit": "cm"},   # 空日期
        ]}],
        name_map=NAME_MAP, member_names=NAMES,
    )
    assert receipts[0]["ok"] is True
    items = receipts[0]["items"]
    saved = [i for i in items if i.get("saved")]
    unsaved = [i for i in items if not i.get("saved")]
    assert len(saved) == 1 and saved[0]["name"] == "身高"
    assert len(unsaved) == 2
    assert db.query(Observation).count() == 1
    db.close()


def test_measurement_with_date_saves_with_idempotency():
    db = _fresh()
    payload = [{"type": "save_measurements", "items": [
        {"member": "小明", "date": "2025-02-02", "name": "体重", "value": 8.65, "unit": "kg"},
    ]}]
    r1 = execute_actions(db, payload, name_map=NAME_MAP, member_names=NAMES)[0]
    assert r1["ok"] is True
    assert db.query(Observation).count() == 1
    # 重复执行同一条 → 不重复插入（already / 0 新增）
    r2 = execute_actions(db, payload, name_map=NAME_MAP, member_names=NAMES)[0]
    assert r2["ok"] is True
    assert db.query(Observation).count() == 1
    db.close()


def test_add_reminder_missing_date_asks():
    """加提醒没给日期（due_date 和 interval_months 都没有）→ 失败，不落库。"""
    db = _fresh()
    r = execute_actions(db, [{"type": "add_reminder", "member": "小明", "content": "复查血常规"}],
                        name_map=NAME_MAP, member_names=NAMES)[0]
    assert r["ok"] is False
    assert "日期" in r["message"]
    assert db.query(Reminder).count() == 0
    db.close()


def test_add_reminder_with_interval_months():
    db = _fresh()
    r = execute_actions(db, [{"type": "add_reminder", "member": "小明", "content": "复查血常规", "interval_months": 3}],
                        name_map=NAME_MAP, member_names=NAMES, today=date(2026, 12, 19))[0]
    assert r["ok"] is True
    assert db.query(Reminder).count() == 1
    db.close()


def test_unknown_member_does_not_guess():
    """成员对不上（多成员且名字认不出）→ 失败，不会落到第一个成员。"""
    db = _fresh()
    r = execute_actions(db, [{"type": "add_reminder", "member": "张三", "content": "复查", "due_date": "2027-01-01"}],
                        name_map=NAME_MAP, member_names=NAMES)[0]
    assert r["ok"] is False
    assert db.query(Reminder).count() == 0
    db.close()


def test_update_member_and_unknown_field():
    db = _fresh()
    r = execute_actions(db, [{"type": "update_member", "member": "小明", "fields": {"blood_type": "A", "evil": "x"}}],
                        name_map=NAME_MAP, member_names=NAMES)[0]
    assert r["ok"] is True
    assert r["fields"] == ["blood_type"]
    m = db.query(Member).filter_by(name="小明").first()
    assert m.blood_type == "A"
    db.close()


def test_measurement_revision_supersedes_old_value():
    """v5.22：同成员+同日期+同指标改数值 → 修订旧记录（旧值 superseded），不产生两个点。"""
    db = _fresh()
    from app.models import Member as _M
    mid = db.query(_M).filter(_M.name == "小明").one().id
    db.add(Observation(member_id=mid, report_id=None, item_code="HEAD_CIRC", item_name="头围", category="其他",
                       value_raw="45.0", value_num=45.0, unit="cm", measured_at=date(2025, 4, 2), flag="unknown"))
    db.commit()

    r = execute_actions(db, [{"type": "save_measurements", "items": [
        {"member": "小明", "date": "2025-04-02", "name": "头围", "value": 43, "unit": "cm"},
    ]}], name_map=NAME_MAP, member_names=NAMES)[0]
    assert r["ok"] is True
    active = (db.query(Observation)
              .filter(Observation.member_id == mid, Observation.item_code == "HEAD_CIRC", Observation.superseded_by_id.is_(None))
              .all())
    assert len(active) == 1
    assert active[0].value_num == 43
    all_rows = db.query(Observation).filter(Observation.item_code == "HEAD_CIRC").all()
    assert len(all_rows) == 2
    old = next(o for o in all_rows if o.value_num == 45)
    assert old.superseded_by_id == active[0].id
    db.close()


def test_measurement_does_not_revise_report_value():
    """报告导入的值（report_id 非空）不因对话录入被 supersede（报告仍是唯一事实源）。"""
    from app.models import Report
    db = _fresh()
    from app.models import Member as _M
    mid = db.query(_M).filter(_M.name == "小明").one().id
    rep = Report(member_id=mid, report_type="体检", hospital="X", report_date=date(2025, 4, 2),
                 original_name="a.pdf", source_file="a.pdf", file_hash="hx")
    db.add(rep)
    db.flush()
    db.add(Observation(member_id=mid, report_id=rep.id, item_code="HEAD_CIRC", item_name="头围", category="其他",
                       value_raw="45.0", value_num=45.0, unit="cm", measured_at=date(2025, 4, 2), flag="unknown"))
    db.commit()
    r = execute_actions(db, [{"type": "save_measurements", "items": [
        {"member": "小明", "date": "2025-04-02", "name": "头围", "value": 43, "unit": "cm"},
    ]}], name_map=NAME_MAP, member_names=NAMES)[0]
    assert r["ok"] is True
    rep_obs = db.get(Observation, 1)
    assert rep_obs.superseded_by_id is None
    db.close()
