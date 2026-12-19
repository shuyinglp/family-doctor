"""timeline_nodes 增加 location（体检机构/地点）

v5.18：用户口述「体检地点是示例社区医院」后，生长测量节点应显示该机构。
时间线节点单独存 location（手动录入的测量没有 Report，无从 hospital 取）。

Revision ID: 0012_timeline_location
Revises: 0011_model_reasoning_effort
"""

from alembic import op
import sqlalchemy as sa

revision = "0012_timeline_location"
down_revision = "0011_model_reasoning_effort"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("timeline_nodes", sa.Column("location", sa.String(length=128), nullable=False, server_default=""))


def downgrade() -> None:
    op.drop_column("timeline_nodes", "location")
