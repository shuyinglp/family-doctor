"""健康时间线 v2：timeline_nodes 单表 + 存量无损迁移

Revision ID: 0006_timeline_nodes
Revises: 0005_observation_unique_item_name

对应 design-v2.md §4：
  upgrade   —— 幂等守卫 → 建表 → 索引 → 回填(含去重) → 部分唯一索引 → 修序列 → 保留旧表 → 校验
  downgrade —— 删索引 → 删新表；旧表 timeline_events 从未删除，数据完整。

注意：SQLite 无法后加 CHECK/FK，建表时必须一次性带齐全部约束（与 ORM 定义一致）。
"""

from alembic import op
import sqlalchemy as sa

revision = "0006_timeline_nodes"
down_revision = "0005_observation_unique_item_name"
branch_labels = None
depends_on = None

# 6 个索引的定义：(名称, 列, 是否唯一, 是否部分索引)
_INDEX_SPECS = (
    ("ix_tn_member", "member_id", False, False),
    ("ix_tn_kind", "node_kind", False, False),
    ("ix_tn_event_date", "event_date", False, False),
    ("ix_tn_start_date", "start_date", False, False),
    ("ix_tn_parent", "parent_episode_id", False, False),
    ("uq_tn_report", "report_id", True, True),  # WHERE report_id IS NOT NULL
)


def _create_timeline_nodes() -> None:
    """一次性建表：全部字段 + 3 外键 + §3.4 的 7 条 CHECK。"""
    op.create_table(
        "timeline_nodes",
        # ---- 通用字段 ----
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("member_id", sa.Integer(), nullable=False),
        sa.Column("node_kind", sa.String(16), nullable=False),
        sa.Column("title", sa.String(128), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("source", sa.String(16), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        # ---- point 专有 ----
        sa.Column("event_date", sa.Date(), nullable=True),
        sa.Column("date_precision", sa.String(8), nullable=True),
        sa.Column("event_type", sa.String(32), nullable=True),
        sa.Column("report_id", sa.Integer(), nullable=True),
        sa.Column("parent_episode_id", sa.Integer(), nullable=True),
        # ---- episode 专有 ----
        sa.Column("start_date", sa.Date(), nullable=True),
        sa.Column("end_date", sa.Date(), nullable=True),
        sa.Column("start_precision", sa.String(8), nullable=True),
        sa.Column("end_precision", sa.String(8), nullable=True),
        sa.Column("end_status", sa.String(24), nullable=True),
        sa.Column("episode_type", sa.String(32), nullable=True),
        # ---- 外键：member CASCADE / report CASCADE / parent SET NULL ----
        sa.ForeignKeyConstraint(["member_id"], ["members.id"], name="fk_tn_member", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["report_id"], ["reports.id"], name="fk_tn_report", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["parent_episode_id"], ["timeline_nodes.id"], name="fk_tn_parent", ondelete="SET NULL"
        ),
        # ---- §3.4-1 形态互斥：point 专有字段就位、episode 专有字段为空 ----
        sa.CheckConstraint(
            "node_kind <> 'point' OR ("
            "event_date IS NOT NULL AND "
            "start_date IS NULL AND end_date IS NULL AND end_status IS NULL AND "
            "episode_type IS NULL AND start_precision IS NULL AND end_precision IS NULL"
            ")",
            name="ck_tn_point_shape",
        ),
        # ---- §3.4-1 形态互斥：episode 专有字段就位、point 专有字段为空 ----
        sa.CheckConstraint(
            "node_kind <> 'episode' OR ("
            "start_date IS NOT NULL AND end_status IS NOT NULL AND "
            "event_date IS NULL AND date_precision IS NULL AND event_type IS NULL AND "
            "report_id IS NULL AND parent_episode_id IS NULL"
            ")",
            name="ck_tn_episode_shape",
        ),
        # ---- §3.4-2 end_status 与 end_date 合法组合 ----
        sa.CheckConstraint(
            "node_kind <> 'episode' OR ("
            "(end_status = 'ended_dated' AND end_date IS NOT NULL) OR "
            "(end_status IN ('ongoing', 'ended_unknown') AND end_date IS NULL)"
            ")",
            name="ck_tn_end_status_date",
        ),
        # ---- §3.4-3 精度与判别列值域 ----
        sa.CheckConstraint(
            "date_precision IS NULL OR date_precision IN ('day','month','year')",
            name="ck_tn_date_precision",
        ),
        sa.CheckConstraint(
            "start_precision IS NULL OR start_precision IN ('day','month','year')",
            name="ck_tn_start_precision",
        ),
        sa.CheckConstraint(
            "end_precision IS NULL OR end_precision IN ('day','month','year')",
            name="ck_tn_end_precision",
        ),
        sa.CheckConstraint("node_kind IN ('point','episode')", name="ck_tn_node_kind"),
        sqlite_autoincrement=True,
    )


def _create_indexes(missing_names: set[str]) -> None:
    """只创建缺失的索引（新库 0001 的 create_all 可能已建齐）。"""
    for name, column, unique, partial in _INDEX_SPECS:
        if name not in missing_names:
            continue
        kwargs = {}
        if partial:
            # SQLite 部分唯一索引：手动节点 report_id 多 NULL 不冲突
            kwargs["sqlite_where"] = sa.text("report_id IS NOT NULL")
        op.create_index(name, "timeline_nodes", [column], unique=unique, **kwargs)


def _backfill() -> None:
    """存量 timeline_events 一行 = 一个 point 节点，显式列清单 + ROW_NUMBER 去重。

    去重键：report_id 非空时按 report_id；为空时按 (member_id, event_date)。
    保留每组 id 最小的一行，防止存量异常重复触发 uq_tn_report 唯一索引失败。
    """
    bind = op.get_bind()
    sql = """
        INSERT INTO timeline_nodes (
            id, member_id, node_kind, title, summary, source,
            created_at, updated_at,
            event_date, date_precision, event_type, report_id, parent_episode_id
        )
        SELECT
            src.id,
            src.member_id,
            'point',
            src.title,
            COALESCE(src.summary, ''),
            'auto',
            src.created_at,
            src.created_at,
            src.event_date,
            'day',
            src.event_type,
            src.report_id,
            NULL
        FROM (
            SELECT
                te.*,
                ROW_NUMBER() OVER (
                    PARTITION BY CASE
                        WHEN te.report_id IS NOT NULL
                            THEN 'R' || CAST(te.report_id AS TEXT)
                        ELSE 'M' || CAST(te.member_id AS TEXT)
                             || '_' || CAST(te.event_date AS TEXT)
                    END
                    ORDER BY te.id ASC
                ) AS _rn
            FROM timeline_events AS te
        ) AS src
        WHERE src._rn = 1
    """
    bind.execute(sa.text(sql))


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    tables_before = set(inspector.get_table_names())

    # 步 1：幂等守卫（全新安装时 0001 的 create_all 已建新表）
    table_created = "timeline_nodes" not in tables_before
    if table_created:
        # 步 2：建表（一次性带齐全部 CHECK/FK，SQLite 无法后加）
        _create_timeline_nodes()

    # 步 3：5 个普通索引。部分唯一索引放到回填去重之后（步 6）再建更稳妥。
    inspector = sa.inspect(bind)
    existing_indexes = {idx["name"] for idx in inspector.get_indexes("timeline_nodes")}
    normal_missing = {
        name for name, _col, unique, partial in _INDEX_SPECS if not unique and not partial
    } - existing_indexes
    _create_indexes(normal_missing)

    # 步 4 + 步 5：回填 + 去重防御（显式列清单，不依赖列顺序）
    if "timeline_events" in tables_before:
        _backfill()

    # 步 6：回填并去重后再建 report_id 部分唯一索引
    inspector = sa.inspect(bind)
    existing_indexes = {idx["name"] for idx in inspector.get_indexes("timeline_nodes")}
    if "uq_tn_report" not in existing_indexes:
        _create_indexes({"uq_tn_report"})

    # 步 7：修正自增序列（回填保留原 id 后，避免后续主键回退）
    bind.execute(
        sa.text(
            "UPDATE sqlite_sequence SET seq = (SELECT COALESCE(MAX(id), 0) FROM timeline_nodes) "
            "WHERE name = 'timeline_nodes'"
        )
    )

    # 步 8：保留旧表 timeline_events 作为备份（不 drop）；轻量校验
    # 去重场景下新表节点数可能少于旧表事件数，属预期；只需确保没有凭空多出节点。
    if "timeline_events" in tables_before:
        src_count = bind.execute(sa.text("SELECT COUNT(*) FROM timeline_events")).scalar_one()
        dst_count = bind.execute(
            sa.text("SELECT COUNT(*) FROM timeline_nodes WHERE node_kind = 'point'")
        ).scalar_one()
        if dst_count > src_count:
            raise RuntimeError(
                f"迁移校验失败：point 节点数({dst_count}) > 旧事件数({src_count})"
            )


def downgrade() -> None:
    """无损回滚：仅删除新表与索引；旧表 timeline_events 数据完整不动。"""
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if "timeline_nodes" not in inspector.get_table_names():
        return

    existing_indexes = {idx["name"] for idx in inspector.get_indexes("timeline_nodes")}
    for name, _col, _unique, _partial in reversed(_INDEX_SPECS):
        if name in existing_indexes:
            op.drop_index(name, table_name="timeline_nodes")

    op.drop_table("timeline_nodes")
