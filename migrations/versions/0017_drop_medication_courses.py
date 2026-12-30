"""删除 medication_courses 表 + medications.course_id + health_records.legacy_course_id（DB-03）

v0.3.0 起「用药记录的归属」已统一为健康记录（medications.record_id → health_records.id）；
medication_courses（用药课程）作为 v0.3.0 早期的归属容器已被取代、不再使用。
本迁移删除该表及遗留列。

Revision ID: 0017_drop_medication_courses
Revises: 0016_drop_timeline_events
"""

from alembic import op
import sqlalchemy as sa

revision = "0017_drop_medication_courses"
down_revision = "0016_drop_timeline_events"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    tables = set(insp.get_table_names())

    # medications：先去掉 course_id 外键列（SQLite 需 batch 重建）
    if "medications" in tables:
        cols = {c["name"] for c in insp.get_columns("medications")}
        if "course_id" in cols:
            # 先删依赖 course_id 的索引，否则 batch 重建保留旧索引会报 no such column
            idx = {i["name"] for i in insp.get_indexes("medications")}
            if "ix_med_course" in idx:
                op.drop_index("ix_med_course", table_name="medications")
            with op.batch_alter_table("medications") as batch:
                batch.drop_column("course_id")

    # health_records.legacy_course_id（旧 course 迁移用，不再需要）
    if "health_records" in tables:
        cols = {c["name"] for c in insp.get_columns("health_records")}
        if "legacy_course_id" in cols:
            with op.batch_alter_table("health_records") as batch:
                batch.drop_column("legacy_course_id")

    # 删表（若有索引一并删除）
    if "medication_courses" in tables:
        op.drop_table("medication_courses")


def downgrade() -> None:
    # 不恢复旧结构（course 已被健康记录取代；数据不可逆）
    pass
