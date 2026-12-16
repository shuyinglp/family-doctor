"""observation unique by item_name

Revision ID: 0005_observation_unique_item_name
Revises: 0004_parse_job_source
"""

from alembic import op

revision = "0005_observation_unique_item_name"
down_revision = "0004_parse_job_source"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # SQLite 需通过 batch 重建表来替换命名唯一约束
    with op.batch_alter_table("observations") as batch_op:
        batch_op.drop_constraint("uq_observation", type_="unique")
        batch_op.create_unique_constraint(
            "uq_observation", ["member_id", "report_id", "item_name", "measured_at"]
        )


def downgrade() -> None:
    with op.batch_alter_table("observations") as batch_op:
        batch_op.drop_constraint("uq_observation", type_="unique")
        batch_op.create_unique_constraint(
            "uq_observation", ["member_id", "report_id", "item_code", "measured_at"]
        )
