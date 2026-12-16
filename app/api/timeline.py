"""健康时间线 v2 API。

路由顺序：先静态路径（/episode-candidates、/nodes 的 POST），再带路径参数的 /nodes/{id}，
避免静态路径被 {node_id} 吞掉。view 仅为前端展示提示，API 返回数据不随视图改变。
"""

from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Member
from ..schemas import (
    EpisodeCandidateOut,
    TimelineListOut,
    TimelineNodeCreate,
    TimelineNodeOut,
    TimelineNodeUpdate,
)
from ..services.timeline import (
    create_node,
    delete_node,
    episode_candidates,
    query_nodes,
    update_node,
)

router = APIRouter(prefix="/timeline", tags=["timeline"])


def _node_out(db: Session, node_id: int) -> TimelineNodeOut:
    """以与列表接口完全相同的聚合口径返回单个节点。"""
    rows = query_nodes(db, {"node_id": node_id})
    if not rows:
        raise HTTPException(status_code=404, detail="节点不存在")
    return rows[0]


@router.get("", response_model=TimelineListOut)
def list_events(
    member_id: int | None = None,
    event_type: str | None = None,
    episode_type: str | None = None,
    node_kind: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    view: str = "grouped",
    limit: int = 200,
    db: Session = Depends(get_db),
):
    """时间线列表：一次返回两类节点 + 段内聚合 + 报告摘要 + 原件 URL。"""
    if member_id is not None and db.get(Member, member_id) is None:
        raise HTTPException(status_code=404, detail="成员不存在")
    if node_kind is not None and node_kind not in ("point", "episode"):
        raise HTTPException(status_code=422, detail="node_kind: 必须是 point 或 episode")
    if date_from is not None and date_to is not None and date_from > date_to:
        raise HTTPException(status_code=422, detail="date_from 不能晚于 date_to")
    if limit < 1 or limit > 1000:
        raise HTTPException(status_code=422, detail="limit: 取值范围 1~1000")

    nodes = query_nodes(
        db,
        {
            "member_id": member_id,
            "event_type": event_type,
            "episode_type": episode_type,
            "node_kind": node_kind,
            "date_from": date_from,
            "date_to": date_to,
            "limit": limit,
        },
    )
    # view 由前端消费（grouped/flat），仅改变展示，不改变本接口返回的数据。
    return TimelineListOut(total=len(nodes), nodes=nodes)


@router.get("/episode-candidates", response_model=list[EpisodeCandidateOut])
def list_episode_candidates(
    member_id: int,
    report_date: date,
    db: Session = Depends(get_db),
):
    """按报告日期推荐覆盖该日期的时间段（含 ongoing 与 ended_unknown）。"""
    if db.get(Member, member_id) is None:
        raise HTTPException(status_code=404, detail="成员不存在")
    return [
        EpisodeCandidateOut.model_validate(ep)
        for ep in episode_candidates(db, member_id, report_date)
    ]


@router.post("/nodes", response_model=TimelineNodeOut, status_code=201)
def create_timeline_node(payload: TimelineNodeCreate, db: Session = Depends(get_db)):
    """创建手动时间点/时间段节点（source 强制 manual，report_id 不接受客户端传入）。"""
    node = create_node(db, payload)
    db.commit()
    return _node_out(db, node.id)


@router.get("/nodes/{node_id}", response_model=TimelineNodeOut)
def get_timeline_node(node_id: int, db: Session = Depends(get_db)):
    """单节点详情：与列表接口同一份聚合口径。"""
    return _node_out(db, node_id)


@router.patch("/nodes/{node_id}", response_model=TimelineNodeOut)
def patch_timeline_node(node_id: int, payload: TimelineNodeUpdate, db: Session = Depends(get_db)):
    """编辑节点（含归属变更），合并后校验 end_status/精度/形态。"""
    node = update_node(db, node_id, payload)
    db.commit()
    return _node_out(db, node.id)


@router.delete("/nodes/{node_id}", status_code=204)
def remove_timeline_node(node_id: int, db: Session = Depends(get_db)):
    """删除节点：报告节点 409；段删除后其下节点经 FK SET NULL 回零散区。"""
    delete_node(db, node_id)
    db.commit()
