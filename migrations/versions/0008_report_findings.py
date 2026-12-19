"""v4.2 健康数据库：report_findings（体检报告非数值信息）

Revision ID: 0008_report_findings
Revises: 0007_report_type_and_units

体检报告除数值指标（observations）外，还有：
  - 主检报告「医师建议」
  - 影像/彩超/DR 检查结论
  - 各科室小结
  - 健康体检问卷答案
统一落到 report_findings，供「人体健康画像 · 器官分布」使用。
"""

import sqlalchemy as sa
from alembic import op

revision = "0008_report_findings"
down_revision = "0007_report_type_and_units"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    existing = {t for t in sa.inspect(bind).get_table_names()}
    if "report_findings" in existing:
        return
    op.create_table(
        "report_findings",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("report_id", sa.Integer(), sa.ForeignKey("reports.id", ondelete="CASCADE"), nullable=False),
        sa.Column("member_id", sa.Integer(), sa.ForeignKey("members.id", ondelete="CASCADE"), nullable=False),
        sa.Column("kind", sa.String(16), nullable=False, server_default="advisory"),
        sa.Column("organ", sa.String(24), nullable=False, server_default="其他"),
        sa.Column("title", sa.String(128), nullable=False),
        sa.Column("detail", sa.Text(), nullable=False, server_default=""),
        sa.Column("value", sa.String(128), nullable=False, server_default=""),
        sa.Column("severity", sa.String(16), nullable=False, server_default="info"),
        sa.Column("source_page", sa.Integer(), nullable=True),
        sa.Column("source_quote", sa.Text(), nullable=False, server_default=""),
        sa.Column("source", sa.String(16), nullable=False, server_default="rule"),
        sa.Column("confidence", sa.Float(), nullable=False, server_default="0.8"),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("report_id", "kind", "organ", "title", name="uq_report_finding"),
    )
    op.create_index("ix_finding_member", "report_findings", ["member_id"])
    op.create_index("ix_finding_report", "report_findings", ["report_id"])


def downgrade() -> None:
    bind = op.get_bind()
    existing = {t for t in sa.inspect(bind).get_table_names()}
    if "report_findings" in existing:
        op.drop_table("report_findings")
