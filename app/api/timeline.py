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
    TimelineListOut,
    TimelineNodeOut,
)
from ..services.timeline import (
    episode_candidates,
    query_nodes,
    query_total,
)

router = APIRouter(prefix="/timeline", tags=["timeline"])


@router.get("/recent", response_model=TimelineListOut)
def recent_timeline(
    member_id: int | None = None,
    limit: int = 5,
    db: Session = Depends(get_db),
):
    """成员主页「健康历程」卡片：后端 SQL 取最近 limit 条 + 总数（前端不截取）。

    与 /timeline 同口径（HealthRecord 为唯一数据源、按日期倒序），只是把 limit 下推到 SQL 并单独返回 total。
    """
    if member_id is None:
        raise HTTPException(status_code=422, detail="member_id 必填")
    if db.get(Member, member_id) is None:
        raise HTTPException(status_code=404, detail="成员不存在")
    if limit < 1 or limit > 50:
        raise HTTPException(status_code=422, detail="limit: 取值范围 1~50")
    total = query_total(db, {"member_id": member_id})
    nodes = query_nodes(db, {"member_id": member_id, "limit": limit})
    return TimelineListOut(total=total, nodes=nodes)


@router.get("", response_model=TimelineListOut)
def list_events(
    member_id: int | None = None,
    record_kind: str | None = None,
    tags: str | None = None,
    event_type: str | None = None,
    episode_type: str | None = None,
    node_kind: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    q: str | None = None,
    view: str = "grouped",
    limit: int = 200,
    db: Session = Depends(get_db),
):
    """时间线列表：一次返回两类节点 + 段内聚合 + 报告摘要 + 原件 URL。

    record_kind: 统一记录类型 sick（日常生病）/ checkup（常规体检）/ chronic（长期性疾病），不传=全部健康记录；
    tags: 子类标签过滤，逗号分隔（hospitalized/medication/procedure/report），任一命中即保留。
    """
    if member_id is not None and db.get(Member, member_id) is None:
        raise HTTPException(status_code=404, detail="成员不存在")
    if node_kind is not None and node_kind not in ("point", "episode"):
        raise HTTPException(status_code=422, detail="node_kind: 必须是 point 或 episode")
    if record_kind is not None and record_kind not in ("sick", "checkup", "chronic"):
        raise HTTPException(status_code=422, detail="record_kind: 必须是 sick / checkup / chronic")
    tag_list = [t.strip() for t in (tags or "").split(",") if t.strip()]
    invalid = [t for t in tag_list if t not in ("hospitalized", "medication", "procedure", "report")]
    if invalid:
        raise HTTPException(status_code=422, detail=f"tags: 不支持的标签 {invalid}")
    if date_from is not None and date_to is not None and date_from > date_to:
        raise HTTPException(status_code=422, detail="date_from 不能晚于 date_to")
    if limit < 1 or limit > 1000:
        raise HTTPException(status_code=422, detail="limit: 取值范围 1~1000")

    nodes = query_nodes(
        db,
        {
            "member_id": member_id,
            "record_kind": record_kind,
            "tags": tag_list,
            "event_type": event_type,
            "episode_type": episode_type,
            "node_kind": node_kind,
            "date_from": date_from,
            "date_to": date_to,
            "q": q,
            "limit": limit,
        },
    )
    # view 由前端消费（grouped/flat），仅改变展示，不改变本接口返回的数据。
    # total = 符合过滤条件的节点总数（不受 limit 截断），前端「共 N 条」直接用
    total = query_total(
        db,
        {
            "member_id": member_id,
            "record_kind": record_kind,
            "node_id": None,
            "date_from": date_from,
            "date_to": date_to,
        },
    )
    return TimelineListOut(total=total, nodes=nodes)


@router.get("/episode-candidates")
def list_episode_candidates(
    member_id: int,
    report_date: date,
    db: Session = Depends(get_db),
):
    """按报告日期推荐覆盖该日期的健康记录（生病/长期疾病，含 ongoing 与 ended_unknown）。"""
    if db.get(Member, member_id) is None:
        raise HTTPException(status_code=404, detail="成员不存在")
    return [
        {
            "id": rec.id,
            "title": rec.title,
            "episode_type": (rec.kind if rec.kind == "chronic" else ("hospitalization" if rec.is_hospitalized else "illness")),
            "start_date": rec.start_date,
            "end_date": rec.end_date,
            "end_status": rec.end_status,
        }
        for rec in episode_candidates(db, member_id, report_date)
    ]


