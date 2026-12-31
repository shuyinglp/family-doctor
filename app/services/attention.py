"""「需要关注」聚合查询（家庭总览 / 成员主页卡片共用）。

口径（与综合报告「异常指标提醒」一致）：
- 只认 flag ∈ {high, low} 的未作废 observation（superseded_by_id IS NULL）；
- 同一成员 + 同一 item_code 只保留最新一次（measured_at 最新，同日取 id 最大）；
- 严重度：超出参考区间 >10% 记为 high（明显异常），其余为 mild（轻微偏离）；
- 排序：明显异常在前，同级别按 measured_at 倒序、id 倒序；
- 前端要显示几条，SQL 就 LIMIT 几条；total 用 COUNT 单独统计，前端不计数、不截断。

成员主页传 member_id（只看该成员），家庭总览不传（全家）→ 同一个接口。
"""

from __future__ import annotations

import re
from typing import Any

from sqlalchemy import case, func
from sqlalchemy.orm import Session

from ..models import Member, Observation

_FLAG_TEXT = {"high": "偏高", "low": "偏低"}
_ARROW = {"high": "↑", "low": "↓"}

_MULTI_DASH_RE = re.compile(r"-{2,}")
_RANGE_SEP_RE = re.compile(r"(?<=[0-9])\s*[-~～]\s*(?=[0-9])")


def pretty_ref(ref_text: str | None) -> str:
    """参考区间展示规整：'9--50' → '9–50'；'60~100' → '60–100'；'≤1.7' 保持不变。

    只做展示层的连接符统一（保留原有区间数值），不改 Observation 里的原值。
    """
    t = (ref_text or "").strip()
    if not t:
        return ""
    t = _MULTI_DASH_RE.sub("–", t)
    t = _RANGE_SEP_RE.sub("–", t)
    return t


# 严重度阈值（attention_severity 与 _severity_rank_expr 共用；改这里就同时改两处口径）
SEVERE_FACTOR = 1.1
MILD_FACTOR = 0.9


def attention_severity(flag: str, value_num: float | None, ref_low: float | None, ref_high: float | None) -> str:
    """与前端原 attentionSeverity 同口径：超出参考区间 >10% → 'high'（明显），否则 'mild'。"""
    if value_num is None:
        return "mild"
    if flag == "high" and ref_high is not None and ref_high != 0:
        return "high" if value_num > ref_high * SEVERE_FACTOR else "mild"
    if flag == "low" and ref_low is not None and ref_low != 0:
        return "high" if value_num < ref_low * MILD_FACTOR else "mild"
    return "mild"


def _latest_abnormal_per_item(query: Any) -> Any:
    """把 (成员, 指标) 的异常记录按 measured_at / id 取最新一条（窗口函数 ROW_NUMBER）→ 子查询。"""
    return query.add_columns(
        func.row_number()
        .over(
            partition_by=(Observation.member_id, Observation.item_code),
            order_by=(Observation.measured_at.desc(), Observation.id.desc()),
        )
        .label("rn")
    ).subquery()


def _severity_rank_expr(ranked: Any) -> Any:
    """严重度排序表达式（SQL CASE）：明显异常 = 0，轻微偏离 = 1。

    阈值常量与 attention_severity 共用（高值 > ref_high*SEVERE_FACTOR；低值 < ref_low*MILD_FACTOR）；
    tests/test_attention_summary.py 里有断言两者逐条一致，防止以后改一处忘另一处。
    """
    return case(
        (
            (ranked.c.flag == "high")
            & (ranked.c.ref_high.isnot(None))
            & (ranked.c.ref_high != 0)
            & (ranked.c.value_num.isnot(None))
            & (ranked.c.value_num > ranked.c.ref_high * SEVERE_FACTOR),
            0,
        ),
        (
            (ranked.c.flag == "low")
            & (ranked.c.ref_low.isnot(None))
            & (ranked.c.ref_low != 0)
            & (ranked.c.value_num.isnot(None))
            & (ranked.c.value_num < ranked.c.ref_low * MILD_FACTOR),
            0,
        ),
        else_=1,
    )


def list_attention(db: Session, member_id: int | None = None, limit: int = 5) -> dict[str, Any]:
    """需要关注摘要。member_id 为空 = 全家；否则只看该成员。"""
    limit = max(1, min(50, limit or 5))

    base = db.query(Observation).filter(
        Observation.superseded_by_id.is_(None),
        Observation.flag.in_(("high", "low")),
    )
    if member_id is not None:
        base = base.filter(Observation.member_id == member_id)

    ranked = _latest_abnormal_per_item(base)
    # 每个 (member_id, item_code) 一条，再按「是否明显异常」计数
    total = db.query(func.count()).select_from(ranked).filter(ranked.c.rn == 1).scalar() or 0

    severe = _severity_rank_expr(ranked).label("severe_rank")
    rows = (
        db.query(ranked)
        .add_columns(severe)
        .filter(ranked.c.rn == 1)
        .order_by(severe.asc(), ranked.c.measured_at.desc(), ranked.c.id.desc())
        .limit(limit)
        .all()
    )

    member_ids = {r.member_id for r in rows}
    names = (
        {m.id: m.name for m in db.query(Member).filter(Member.id.in_(member_ids)).all()}
        if member_ids
        else {}
    )

    items: list[dict[str, Any]] = []
    for r in rows:
        is_severe = r.severe_rank == 0
        items.append({
            "member_id": r.member_id,
            "member_name": names.get(r.member_id, ""),
            "item_code": r.item_code or "",
            "item_name": r.item_name or "",
            "value_raw": r.value_raw or "",
            "unit": r.unit or "",
            "flag": r.flag or "",
            "flag_text": _FLAG_TEXT.get(r.flag or "", ""),
            "arrow": _ARROW.get(r.flag or "", ""),
            "ref_text": pretty_ref(r.ref_text),
            "measured_at": r.measured_at.isoformat() if r.measured_at else "",
            "severity": "high" if is_severe else "mild",
            "severity_text": "明显异常" if is_severe else "轻微偏离",
        })

    return {"total": int(total), "items": items}
