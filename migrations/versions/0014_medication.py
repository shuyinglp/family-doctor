"""v0.3.0：新增用药记录表 medication_courses / medications

用药不单独存在：每条 Medication 的 course_id 非空，归属一次生病或慢病。

Revision ID: 0014_medication
Revises: 0013_timeline_growth_to_checkup
"""

from alembic import op
import sqlalchemy as sa

revision = "0014_medication"
down_revision = "0013_timeline_growth_to_checkup"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "medication_courses",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("member_id", sa.Integer(), sa.ForeignKey("members.id", ondelete="CASCADE"), nullable=False),
        sa.Column("kind", sa.String(16), nullable=False, server_default="sick"),
        sa.Column("title", sa.String(128), nullable=False, server_default=""),
        sa.Column("symptoms", sa.String(128), nullable=False, server_default=""),
        sa.Column("chronic_key", sa.String(64), nullable=False, server_default=""),
        sa.Column("start_date", sa.Date(), nullable=True),
        sa.Column("end_date", sa.Date(), nullable=True),
        sa.Column("end_status", sa.String(16), nullable=False, server_default="ongoing"),
        sa.Column("episode_id", sa.Integer(), sa.ForeignKey("timeline_nodes.id", ondelete="SET NULL"), nullable=True),
        sa.Column("report_id", sa.Integer(), sa.ForeignKey("reports.id", ondelete="SET NULL"), nullable=True),
        sa.Column("source", sa.String(16), nullable=False, server_default="manual"),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_mc_member", "medication_courses", ["member_id"])
    op.create_index("ix_mc_episode", "medication_courses", ["episode_id"])

    op.create_table(
        "medications",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("member_id", sa.Integer(), sa.ForeignKey("members.id", ondelete="CASCADE"), nullable=False),
        sa.Column("course_id", sa.Integer(), sa.ForeignKey("medication_courses.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(128), nullable=False),
        sa.Column("spec", sa.String(128), nullable=False, server_default=""),
        sa.Column("form", sa.String(32), nullable=False, server_default=""),
        sa.Column("dose", sa.String(64), nullable=False, server_default=""),
        sa.Column("freq", sa.String(64), nullable=False, server_default=""),
        sa.Column("route", sa.String(32), nullable=False, server_default=""),
        sa.Column("days", sa.Integer(), nullable=True),
        sa.Column("start_date", sa.Date(), nullable=True),
        sa.Column("end_date", sa.Date(), nullable=True),
        sa.Column("status", sa.String(16), nullable=False, server_default="ongoing"),
        sa.Column("stop_reason", sa.String(128), nullable=False, server_default=""),
        sa.Column("source", sa.String(16), nullable=False, server_default="manual"),
        sa.Column("photo_hash", sa.String(128), nullable=False, server_default=""),
        sa.Column("note", sa.Text(), nullable=False, server_default=""),
        sa.Column("timeline_node_id", sa.Integer(), sa.ForeignKey("timeline_nodes.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_med_member", "medications", ["member_id"])
    op.create_index("ix_med_course", "medications", ["course_id"])
    op.create_index("ix_med_name", "medications", ["name"])


def downgrade() -> None:
    op.drop_index("ix_med_name", table_name="medications")
    op.drop_index("ix_med_course", table_name="medications")
    op.drop_index("ix_med_member", table_name="medications")
    op.drop_table("medications")
    op.drop_index("ix_mc_episode", table_name="medication_courses")
    op.drop_index("ix_mc_member", table_name="medication_courses")
    op.drop_table("medication_courses")
