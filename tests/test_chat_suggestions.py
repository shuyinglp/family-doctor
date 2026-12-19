"""v5.24：智能医生推荐问题随家庭档案动态生成（不再写死）。"""
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402

from app.db import Base  # noqa: E402
from app.models import Member, Observation  # noqa: E402
from app.services.chat_suggestions import build_suggested_questions  # noqa: E402

_engine = create_engine("sqlite:///:memory:")
_Session = sessionmaker(bind=_engine)


def _fresh():
    Base.metadata.create_all(_engine)
    db = _Session()
    for model in (Observation, Member):
        for row in db.query(model).all():
            db.delete(row)
    db.commit()
    return db


def test_suggestions_follow_member_changes():
    db = _fresh()
    db.add(Member(name="张三", relation="本人", gender="male", birth_date=date(1988, 2, 28)))
    db.commit()
    v1 = build_suggested_questions(db)
    assert v1["questions"], "无数据时也要给兜底问题"
    assert len(v1["questions"]) <= 4
    assert not any("小明" in q for q in v1["questions"])

    # 新增成员 + 异常指标 + 慢性病 → 推荐问题跟着变
    child = Member(name="小明", relation="子女", gender="male", birth_date=date(2024, 8, 1))
    db.add(child)
    db.flush()
    db.add(Observation(member_id=child.id, report_id=None, item_code="HEAD_CIRC", item_name="头围",
                       category="其他", value_raw="34", value_num=34, unit="cm",
                       measured_at=date(2024, 8, 31), flag="unknown"))
    db.add(Observation(member_id=child.id, report_id=None, item_code="HEAD_CIRC", item_name="头围",
                       category="其他", value_raw="41", value_num=41, unit="cm",
                       measured_at=date(2024, 12, 19), flag="unknown"))
    db.commit()
    v2 = build_suggested_questions(db)
    assert v2["version"] != v1["version"]
    assert any("小明" in q and ("身高" in q or "生长" in q) for q in v2["questions"]), v2["questions"]

    # 改成员慢性病 → 出现对应问题
    m = db.query(Member).filter(Member.name == "张三").one()
    m.chronic_conditions = "高血压"
    db.commit()
    v3 = build_suggested_questions(db)
    assert any("高血压" in q for q in v3["questions"]), v3["questions"]
    db.close()


def test_suggestions_abnormal_question():
    db = _fresh()
    m = Member(name="张三", relation="本人", gender="male", birth_date=date(1988, 2, 28))
    db.add(m)
    db.flush()
    db.add(Observation(member_id=m.id, report_id=None, item_code="UA", item_name="血清尿酸",
                       category="生化", value_raw="520", value_num=520, unit="umol/L",
                       measured_at=date(2026, 11, 14), flag="high"))
    db.commit()
    qs = build_suggested_questions(db)["questions"]
    assert any("张三" in q and "尿酸" in q for q in qs), qs
    db.close()
