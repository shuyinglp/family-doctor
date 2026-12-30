"""DB-06：取消 timeline_nodes，健康记录（health_records）成为时间线唯一数据源。

- 删除 medications / health_records / procedures 的 timeline_node_id 列及相关索引；
- 删除 timeline_nodes 表（Phase A 已把「手动测量 → 体检节点」全部迁成 checkup 健康记录，
  查询逻辑已改为以 HealthRecord 为主，对比校验无漏项后才执行本迁移）。

Revision ID: 0020_drop_timeline_nodes
Revises: 0019_drop_region_columns
"""

from alembic import op
import sqlalchemy as sa

revision = "0020_drop_timeline_nodes"
down_revision = "0019_drop_region_columns"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    tables = set(insp.get_table_names())

    for table in ("medications", "health_records", "procedures"):
        if table not in tables:
            continue
        cols = {c["name"] for c in insp.get_columns(table)}
        if "timeline_node_id" in cols:
            with op.batch_alter_table(table) as batch:
                batch.drop_column("timeline_node_id")

    if "timeline_nodes" in tables:
        op.drop_table("timeline_nodes")


def downgrade() -> None:
    # 回滚只恢复列与空表结构（数据无法恢复；DB-06 前的数据已由 0017/0018 之前的版本承载）
    bind = op.get_bind()
    insp = sa.inspect(bind)
    tables = set(insp.get_table_names())
    if "timeline_nodes" not in tables:
        op.create_table(
            "timeline_nodes",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("member_id", sa.Integer(), sa.ForeignKey("members.id", ondelete="CASCADE"), nullable=False),
            sa.Column("node_kind", sa.String(16), nullable=False),
            sa.Column("title", sa.String(128), nullable=False, server_default=""),
            sa.Column("summary", sa.Text(), nullable=False, server_default=""),
            sa.Column("location", sa.String(128), nullable=False, server_default=""),
            sa.Column("record_id", sa.Integer(), nullable=True),
            sa.Column("source", sa.String(16), nullable=False, server_default="auto"),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
            sa.Column("event_date", sa.Date(), nullable=True),
            sa.Column("date_precision", sa.String(8), nullable=True),
            sa.Column("event_type", sa.String(32), nullable=True),
            sa.Column("report_id", sa.Integer(), nullable=True),
            sa.Column("parent_episode_id", sa.Integer(), nullable=True),
            sa.Column("start_date", sa.Date(), nullable=True),
            sa.Column("end_date", sa.Date(), nullable=True),
            sa.Column("start_precision", sa.String(8), nullable=True),
            sa.Column("end_precision", sa.String(8), nullable=True),
            sa.Column("end_status", sa.String(24), nullable=True),
            sa.Column("episode_type", sa.String(32), nullable=True),
        )
    for table in ("medications", "health_records", "procedures"):
        if table not in tables:
            continue
        cols = {c["name"] for c in insp.get_columns(table)}
        if "timeline_node_id" not in cols:
            with op.batch_alter_table(table) as batch:
                batch.add_column(sa.Column("timeline_node_id", sa.Integer(), nullable=True))
