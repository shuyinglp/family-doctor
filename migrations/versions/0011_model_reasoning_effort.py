"""model_configs 增加 reasoning_effort（v5.11 问医生提速）

推理型模型（如 deepseek-v4-pro）默认生成很长的思考链（reasoning tokens），
耗时可达十几到几十秒且不显示在回答里。给模型配置增加 reasoning_effort 字段：
  - 默认 "none"（关闭思考，最快；普通问答足够）
  - 可选 "low" / "medium" / "high" / ""（= 默认不传，由服务商决定）
之后可在「设置 · 模型配置」里切换。

Revision ID: 0011_model_reasoning_effort
Revises: 0010_chat_meta_attach_source
"""

from alembic import op
import sqlalchemy as sa

revision = "0011_model_reasoning_effort"
down_revision = "0010_chat_meta_attach_source"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("model_configs", sa.Column("reasoning_effort", sa.String(length=16), nullable=False, server_default="none"))


def downgrade() -> None:
    op.drop_column("model_configs", "reasoning_effort")
