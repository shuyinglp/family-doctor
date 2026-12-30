"""删除 observations.region / extracted_fields.region（DB-02a）

region 字段设计为报告溯源「页内位置」，但从未被任何解析链路赋值（全表 NULL），
确认删除。page_no（页码）+ source_quote（原文摘录）已够溯源。

Revision ID: 0019_drop_region_columns
Revises: 0018_drop_member_legacy_cols
"""

from alembic import op
import sqlalchemy as sa

revision = "0019_drop_region_columns"
down_revision = "0018_drop_member_legacy_cols"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    for table in ("observations", "extracted_fields"):
        if table not in insp.get_table_names():
            continue
        cols = {c["name"] for c in insp.get_columns(table)}
        if "region" in cols:
            with op.batch_alter_table(table) as batch:
                batch.drop_column("region")


def downgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    for table in ("observations", "extracted_fields"):
        if table not in insp.get_table_names():
            continue
        cols = {c["name"] for c in insp.get_columns(table)}
        if "region" not in cols:
            with op.batch_alter_table(table) as batch:
                batch.add_column(sa.Column("region", sa.String(64), nullable=True))
