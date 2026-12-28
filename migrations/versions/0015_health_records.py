"""v0.3.0：健康记录 HealthRecord + 手术 Procedure + 子记录关联（record_id）

- health_records：健康记录（一次生病 / 一次日常体检）= 时间线唯一一等实体
- procedures：手术记录（健康记录的子记录）
- reports.record_id / medications.record_id / timeline_nodes.record_id：子记录/主轴节点归属

Revision ID: 0015_health_records
Revises: 0014_medication
"""

from alembic import op
import sqlalchemy as sa

revision = "0015_health_records"
down_revision = "0014_medication"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "health_records",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("member_id", sa.Integer(), sa.ForeignKey("members.id", ondelete="CASCADE"), nullable=False),
        sa.Column("kind", sa.String(16), nullable=False, server_default="sick"),
        sa.Column("title", sa.String(128), nullable=False, server_default=""),
        sa.Column("symptoms", sa.String(128), nullable=False, server_default=""),
        sa.Column("hospital", sa.String(128), nullable=False, server_default=""),
        sa.Column("start_date", sa.Date(), nullable=True),
        sa.Column("end_date", sa.Date(), nullable=True),
        sa.Column("end_status", sa.String(16), nullable=False, server_default="ongoing"),
        sa.Column("is_hospitalized", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("timeline_node_id", sa.Integer(), sa.ForeignKey("timeline_nodes.id", ondelete="SET NULL"), nullable=True),
        sa.Column("legacy_course_id", sa.Integer(), nullable=True),
        sa.Column("source", sa.String(16), nullable=False, server_default="manual"),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_hr_member", "health_records", ["member_id"])
    op.create_index("ix_hr_node", "health_records", ["timeline_node_id"])

    op.create_table(
        "procedures",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("member_id", sa.Integer(), sa.ForeignKey("members.id", ondelete="CASCADE"), nullable=False),
        sa.Column("record_id", sa.Integer(), sa.ForeignKey("health_records.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(128), nullable=False),
        sa.Column("procedure_date", sa.Date(), nullable=True),
        sa.Column("hospital", sa.String(128), nullable=False, server_default=""),
        sa.Column("approach", sa.String(64), nullable=False, server_default=""),
        sa.Column("doctor", sa.String(64), nullable=False, server_default=""),
        sa.Column("note", sa.Text(), nullable=False, server_default=""),
        sa.Column("timeline_node_id", sa.Integer(), sa.ForeignKey("timeline_nodes.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_proc_member", "procedures", ["member_id"])
    op.create_index("ix_proc_record", "procedures", ["record_id"])

    with op.batch_alter_table("reports") as batch:
        batch.add_column(sa.Column("record_id", sa.Integer(), nullable=True))
    op.create_index("ix_reports_record_id", "reports", ["record_id"])

    with op.batch_alter_table("medications") as batch:
        batch.add_column(sa.Column("record_id", sa.Integer(), nullable=True))
    op.create_index("ix_medications_record_id", "medications", ["record_id"])

    with op.batch_alter_table("timeline_nodes") as batch:
        batch.add_column(sa.Column("record_id", sa.Integer(), nullable=True))
    op.create_index("ix_timeline_nodes_record_id", "timeline_nodes", ["record_id"])


def downgrade() -> None:
    op.drop_index("ix_timeline_nodes_record_id", table_name="timeline_nodes")
    with op.batch_alter_table("timeline_nodes") as batch:
        batch.drop_column("record_id")
    op.drop_index("ix_medications_record_id", table_name="medications")
    with op.batch_alter_table("medications") as batch:
        batch.drop_column("record_id")
    op.drop_index("ix_reports_record_id", table_name="reports")
    with op.batch_alter_table("reports") as batch:
        batch.drop_column("record_id")
    op.drop_index("ix_proc_record", table_name="procedures")
    op.drop_index("ix_proc_member", table_name="procedures")
    op.drop_table("procedures")
    op.drop_index("ix_hr_node", table_name="health_records")
    op.drop_index("ix_hr_member", table_name="health_records")
    op.drop_table("health_records")
