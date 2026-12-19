"""chat_messages 增加 session_id（一次会话 = 一段连续对话）

Revision ID: 0009_chat_session
Revises: 0008_report_findings
"""

from alembic import op
import sqlalchemy as sa

revision = "0009_chat_session"
down_revision = "0008_report_findings"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("chat_messages", sa.Column("session_id", sa.Integer(), nullable=True))
    op.create_index("ix_chat_session", "chat_messages", ["session_id"])


def downgrade() -> None:
    op.drop_index("ix_chat_session", table_name="chat_messages")
    op.drop_column("chat_messages", "session_id")
