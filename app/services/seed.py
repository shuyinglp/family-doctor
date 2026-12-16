from sqlalchemy.orm import Session

from ..models import ReferenceRange

SEED_RANGES = [
    dict(item_code="GLU", item_name="空腹血糖", category="生化", gender="any", age_min_month=0, age_max_month=1200, low=3.9, high=6.1, text="3.9–6.1", source="通用成人区间"),
    dict(item_code="LDL_C", item_name="低密度脂蛋白胆固醇", category="生化", gender="any", age_min_month=0, age_max_month=1200, low=None, high=3.4, text="<3.4", source="通用成人区间"),
    dict(item_code="HGB_MALE", item_name="血红蛋白", category="血常规", gender="male", age_min_month=144, age_max_month=1200, low=130, high=175, text="130–175", source="通用成人区间"),
    dict(item_code="HGB_FEMALE", item_name="血红蛋白", category="血常规", gender="female", age_min_month=144, age_max_month=1200, low=115, high=150, text="115–150", source="通用成人区间"),
    dict(item_code="HGB_CHILD", item_name="血红蛋白", category="血常规", gender="any", age_min_month=0, age_max_month=143, low=110, high=140, text="110–140", source="儿科区间"),
    dict(item_code="UREA", item_name="尿素", category="生化", gender="any", age_min_month=144, age_max_month=1200, low=2.9, high=8.2, text="2.9–8.2", source="通用成人区间"),
    dict(item_code="UREA_CHILD", item_name="尿素", category="生化", gender="any", age_min_month=0, age_max_month=143, low=1.8, high=6.5, text="1.8–6.5", source="儿科区间"),
]


def seed_reference_ranges(db: Session) -> None:
    if db.query(ReferenceRange).count() > 0:
        return
    for row in SEED_RANGES:
        db.add(
            ReferenceRange(
                item_code=row["item_code"],
                category=row["category"],
                gender=row["gender"],
                age_min_month=row["age_min_month"],
                age_max_month=row["age_max_month"],
                low=row["low"],
                high=row["high"],
                text=row["text"],
                source=row["source"],
            )
        )
    db.commit()
