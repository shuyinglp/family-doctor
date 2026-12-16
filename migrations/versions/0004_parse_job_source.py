"""parse job source

Revision ID: 0004_parse_job_source
Revises: 0003_model_configs
"""

import sqlalchemy as sa
from alembic import op

revision = "0004_parse_job_source"
down_revision = "0003_model_configs"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    if "source" not in [c["name"] for c in sa.inspect(bind).get_columns("parse_jobs")]:
        op.add_column(
            "parse_jobs",
            sa.Column("source", sa.String(16), nullable=False, server_default="llm"),
        )


def downgrade() -> None:
    bind = op.get_bind()
    if "source" in [c["name"] for c in sa.inspect(bind).get_columns("parse_jobs")]:
        op.drop_column("parse_jobs", "source")
