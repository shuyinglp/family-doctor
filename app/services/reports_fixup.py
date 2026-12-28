"""历史体检记录回填：checkup 健康记录的主节点若没挂 report_id，从 report.record_id 补上。

背景（v0.3.0）：checkup 记录的主节点（record.timeline_node_id）应挂着它的体检报告；
时间线主轴过滤掉独立报告节点后，节点不挂 report_id 会导致「时间线没有体检报告」。
如果另有独立的报告节点占着 report_id（UNIQUE），合并：把 report_id 移到记录主节点、删掉独立报告节点。
"""
from __future__ import annotations

from sqlalchemy.orm import Session


def fixup_checkup_node_report_id(db: Session) -> int:
    """幂等：把 checkup 记录主节点的 report_id 补齐（合并独立报告节点）。返回补齐条数。"""
    from ..models import HealthRecord, Report, TimelineNode

    fixed = 0
    recs = db.query(HealthRecord).filter(HealthRecord.kind == "checkup", HealthRecord.timeline_node_id.is_not(None)).all()
    for rec in recs:
        node = db.get(TimelineNode, rec.timeline_node_id)
        if node is None or node.report_id is not None:
            continue
        report = (
            db.query(Report)
            .filter(Report.record_id == rec.id)
            .order_by(Report.id.desc())
            .first()
        )
        if report is None:
            continue
        # 已有独立报告节点占着这个 report_id → 迁移到记录主节点并删除旧报告节点
        old = (
            db.query(TimelineNode)
            .filter(TimelineNode.report_id == report.id, TimelineNode.id != node.id)
            .first()
        )
        if old is not None:
            if old.node_kind == "point" and old.parent_episode_id is not None:
                # 挂在病程段下的报告节点（生病段内报告）保持原样，不抢主节点
                continue
            db.delete(old)
            db.flush()
        node.report_id = report.id
        fixed += 1
    if fixed:
        db.flush()
    return fixed
