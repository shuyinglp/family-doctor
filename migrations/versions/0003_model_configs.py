"""model configs

Revision ID: 0003_model_configs
Revises: 0002_chat_messages
"""

import sqlalchemy as sa
from alembic import op

revision = "0003_model_configs"
down_revision = "0002_chat_messages"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    if not bind.dialect.has_table(bind, "model_configs"):
        op.create_table(
            "model_configs",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("name", sa.String(64), nullable=False),
            sa.Column("provider", sa.String(32), nullable=False, server_default="custom"),
            sa.Column("base_url", sa.String(255), nullable=False),
            sa.Column("api_key", sa.Text(), nullable=False, server_default=""),
            sa.Column("model", sa.String(128), nullable=False),
            sa.Column("temperature", sa.Float(), nullable=False, server_default="0.2"),
            sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
        )


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.has_table(bind, "model_configs"):
        op.drop_table("model_configs")
