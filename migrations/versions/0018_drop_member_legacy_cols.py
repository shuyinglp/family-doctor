"""删除 members 三个遗留字段：chronic_conditions / past_surgeries / medication_scope（DB-01）

- chronic_conditions、medication_scope：孤儿列（无代码引用）
- past_surgeries：已被健康记录的手术子记录（procedures）取代
慢性病/手术史统一查该成员的健康记录（HealthRecord / Procedure）。

Revision ID: 0018_drop_member_legacy_cols
Revises: 0017_drop_medication_courses
"""

from alembic import op
import sqlalchemy as sa

revision = "0018_drop_member_legacy_cols"
down_revision = "0017_drop_medication_courses"
branch_labels = None
depends_on = None

_COLS = ("chronic_conditions", "past_surgeries", "medication_scope")


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    if "members" not in insp.get_table_names():
        return
    cols = {c["name"] for c in insp.get_columns("members")}
    drop = [c for c in _COLS if c in cols]
    if drop:
        with op.batch_alter_table("members") as batch:
            for c in drop:
                batch.drop_column(c)


def downgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    if "members" not in insp.get_table_names():
        return
    cols = {c["name"] for c in insp.get_columns("members")}
    with op.batch_alter_table("members") as batch:
        for c in _COLS:
            if c not in cols:
                batch.add_column(sa.Column(c, sa.Text(), nullable=True))
