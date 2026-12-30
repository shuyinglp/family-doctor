"""删除 v1 旧表 timeline_events（DB-04）

v2 起时间线已改用 timeline_nodes；0006 迁移把 timeline_events 每行转成 point 节点后，
旧表仅作回滚备份保留（从未再写入）。本迁移正式删除该表及其残留数据。

Revision ID: 0016_drop_timeline_events
Revises: 0015_health_records
"""

from alembic import op
import sqlalchemy as sa

revision = "0016_drop_timeline_events"
down_revision = "0015_health_records"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    if "timeline_events" in insp.get_table_names():
        op.drop_table("timeline_events")


def downgrade() -> None:
    # 旧表内容不恢复（0006 迁移已把数据无损转入 timeline_nodes）
    op.create_table(
        "timeline_events",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("member_id", sa.Integer(), sa.ForeignKey("members.id", ondelete="CASCADE"), nullable=False),
        sa.Column("event_type", sa.String(32), nullable=False),
        sa.Column("event_date", sa.Date(), nullable=False),
        sa.Column("title", sa.String(128), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False, server_default=""),
        sa.Column("report_id", sa.Integer(), sa.ForeignKey("reports.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
