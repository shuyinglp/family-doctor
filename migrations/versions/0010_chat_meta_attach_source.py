"""chat_messages 增加结构化元数据/附件留档；reminders 增加来源消息

v5.1：
- chat_messages.meta_json：复查提醒建议、新报告识别、来源引用（JSON 文本）
- chat_messages.attachment_*：会话内附件留档（原文件名 / 文件哈希 / 本机存储相对路径）
- reminders.source_message_id：医生建议一键转提醒的来源消息（幂等去重）

Revision ID: 0010_chat_meta_attach_source
Revises: 0009_chat_session
"""

from alembic import op
import sqlalchemy as sa

revision = "0010_chat_meta_attach_source"
down_revision = "0009_chat_session"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("chat_messages", sa.Column("meta_json", sa.Text(), nullable=False, server_default="{}"))
    op.add_column("chat_messages", sa.Column("attachment_name", sa.String(length=255), nullable=True))
    op.add_column("chat_messages", sa.Column("attachment_file", sa.String(length=255), nullable=True))
    op.add_column("chat_messages", sa.Column("attachment_path", sa.String(length=255), nullable=True))
    op.add_column("reminders", sa.Column("source_message_id", sa.Integer(), nullable=True))


def downgrade() -> None:
    op.drop_column("reminders", "source_message_id")
    op.drop_column("chat_messages", "attachment_path")
    op.drop_column("chat_messages", "attachment_file")
    op.drop_column("chat_messages", "attachment_name")
    op.drop_column("chat_messages", "meta_json")
