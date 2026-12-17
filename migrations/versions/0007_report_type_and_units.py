"""v4.1 P0 两项：报告类型自动识别 + 单位归一化

Revision ID: 0007_report_type_and_units
Revises: 0006_timeline_nodes

变更（全部可空 / 带默认，存量数据不受影响）：
  reports      + report_type_source (auto|llm|manual|default) + report_type_confidence
  observations + analysis_value / analysis_unit / unit_convert_note / unit_source

downgrade 对应删列；与 0006 无冲突，不重建表。
"""

import sqlalchemy as sa
from alembic import op

revision = "0007_report_type_and_units"
down_revision = "0006_timeline_nodes"
branch_labels = None
depends_on = None


def _columns(table: str) -> set[str]:
    bind = op.get_bind()
    return {c["name"] for c in sa.inspect(bind).get_columns(table)}


def upgrade() -> None:
    report_cols = _columns("reports")
    if "report_type_source" not in report_cols:
        op.add_column(
            "reports",
            sa.Column("report_type_source", sa.String(16), nullable=False, server_default="default"),
        )
    if "report_type_confidence" not in report_cols:
        op.add_column("reports", sa.Column("report_type_confidence", sa.Float(), nullable=True))

    obs_cols = _columns("observations")
    if "analysis_value" not in obs_cols:
        op.add_column("observations", sa.Column("analysis_value", sa.Float(), nullable=True))
    if "analysis_unit" not in obs_cols:
        op.add_column("observations", sa.Column("analysis_unit", sa.String(16), nullable=True))
    if "unit_convert_note" not in obs_cols:
        op.add_column(
            "observations",
            sa.Column("unit_convert_note", sa.String(128), nullable=False, server_default=""),
        )
    if "unit_source" not in obs_cols:
        op.add_column(
            "observations",
            sa.Column("unit_source", sa.String(16), nullable=False, server_default="none"),
        )


def downgrade() -> None:
    obs_cols = _columns("observations")
    for name in ("unit_source", "unit_convert_note", "analysis_unit", "analysis_value"):
        if name in obs_cols:
            op.drop_column("observations", name)

    report_cols = _columns("reports")
    for name in ("report_type_confidence", "report_type_source"):
        if name in report_cols:
            op.drop_column("reports", name)
