"""时间线：历史「生长测量」(growth) 节点迁移为「体检」(checkup)

v5.20：用户反馈手动录入的测量「就是体检，不是生长测量」，类型不能由系统自行编造。
此前 v5.17 生成的手动测量节点 event_type='growth'、title='生长测量'，
统一改为 event_type='checkup'、title='体检记录'（数据指标与 location 保持不变）。

Revision ID: 0013_timeline_growth_to_checkup
Revises: 0012_timeline_location
"""

from alembic import op
import sqlalchemy as sa

revision = "0013_timeline_growth_to_checkup"
down_revision = "0012_timeline_location"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        sa.text(
            "UPDATE timeline_nodes SET event_type = 'checkup', title = '体检记录' "
            "WHERE node_kind = 'point' AND event_type = 'growth' AND report_id IS NULL"
        )
    )
    op.execute(
        sa.text(
            "UPDATE timeline_nodes SET title = '生长测量' "
            "WHERE node_kind = 'point' AND event_type = 'growth'"
        )
    )


def downgrade() -> None:
    op.execute(
        sa.text(
            "UPDATE timeline_nodes SET event_type = 'growth', title = '生长测量' "
            "WHERE node_kind = 'point' AND event_type = 'checkup' AND report_id IS NULL"
        )
    )
