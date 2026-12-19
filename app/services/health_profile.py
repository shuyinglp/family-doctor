"""v4.2 人体健康画像：把某成员的所有历史报告数据汇总成一份「健康画像」。

输入：
  - report_findings（主检建议 / 影像结论 / 科室小结 / 问卷）
  - observations（数值指标，用于跨期趋势）
输出：
  - 基本信息 + 报告覆盖
  - 器官分布（每个器官有哪些问题，来自哪次报告、第几页）
  - 跨期对比（两次报告：新增 / 持续 / 消失）
  - 非数值发现按 kind 分组
"""

from __future__ import annotations

from datetime import date
from typing import Any

from sqlalchemy.orm import Session

from ..models import Member, Observation, Report, ReportFinding

_ATTENTION = {"attention", "important"}
_KIND_LABEL = {
    "advisory": "主检建议",
    "exam_result": "检查结论",
    "department": "科室小结",
    "questionnaire": "健康问卷",
}


def _age_text(birth: date | None) -> str:
    if not birth:
        return ""
    today = date.today()
    years = today.year - birth.year - ((today.month, today.day) < (birth.month, birth.day))
    return f"{years} 岁"


def _is_issue(f: ReportFinding) -> bool:
    """只把「有问题」的发现算进器官分布（attention/important），正常结论不算。"""
    return (f.severity or "info") in _ATTENTION


def build_health_profile(db: Session, member_id: int) -> dict[str, Any]:
    member = db.get(Member, member_id)
    if member is None:
        return {}

    reports = (
        db.query(Report)
        .filter(Report.member_id == member_id)
        .order_by(Report.report_date.asc().nullsfirst(), Report.id.asc())
        .all()
    )
    report_by_id = {r.id: r for r in reports}
    report_dates = [r.report_date.isoformat() for r in reports if r.report_date]

    all_findings = (
        db.query(ReportFinding)
        .filter(ReportFinding.member_id == member_id)
        .order_by(ReportFinding.id.asc())
        .all()
    )
    # 跨期 diff 需要每份报告各自的发现；器官分布/展示用去重后的（同一问题取最近一条）
    findings = _dedupe(all_findings, report_by_id)
    obs = (
        db.query(Observation)
        .filter(Observation.member_id == member_id, Observation.superseded_by_id.is_(None))
        .all()
    )

    # ── 器官分布：只统计「异常/需注意」类发现 ────────────────────
    organ_map: dict[str, list[dict]] = {}
    for f in findings:
        if not _is_issue(f):
            continue
        rep = report_by_id.get(f.report_id)
        organ_map.setdefault(f.organ or "其他", []).append({
            "title": f.title,
            "detail": f.detail,
            "severity": f.severity,
            "kind": f.kind,
            "date": rep.report_date.isoformat() if (rep and rep.report_date) else "",
            "report_id": f.report_id,
            "source_page": f.source_page,
            "report_name": rep.original_name if rep else "",
        })

    organs = [
        {"organ": organ, "issues": issues, "count": len(issues)}
        for organ, issues in sorted(organ_map.items(), key=lambda kv: (-len(kv[1]), kv[0]))
    ]

    # ── 跨期对比：同一问题（title 归一）在两次报告里出现情况 ─────────
    # 取最早与最新的两份报告日期
    dated = [r for r in reports if r.report_date]
    diff = {"new": [], "persisted": [], "resolved": []}
    if len(dated) >= 2:
        first_rid = dated[0].id
        last_rid = dated[-1].id
        first_titles = {_norm(f.title): f for f in all_findings if f.report_id == first_rid and _is_issue(f)}
        last_titles = {_norm(f.title): f for f in all_findings if f.report_id == last_rid and _is_issue(f)}
        for key, f in last_titles.items():
            rep = report_by_id.get(f.report_id)
            item = {"title": f.title, "organ": f.organ, "severity": f.severity,
                    "date": rep.report_date.isoformat() if rep and rep.report_date else "",
                    "report_id": f.report_id, "source_page": f.source_page}
            if key in first_titles:
                diff["persisted"].append(item)
            else:
                diff["new"].append(item)
        for key, f in first_titles.items():
            if key not in last_titles:
                rep = report_by_id.get(f.report_id)
                diff["resolved"].append({"title": f.title, "organ": f.organ, "date": rep.report_date.isoformat() if rep and rep.report_date else ""})

    # ── 全部发现按 kind 分组（含正常，供明细查看）────────────────────
    grouped: list[dict] = []
    for kind in ("advisory", "exam_result", "department", "questionnaire"):
        items = [f for f in findings if f.kind == kind]
        if not items:
            continue
        grouped.append({
            "kind": kind,
            "label": _KIND_LABEL.get(kind, kind),
            "items": [{
                "title": f.title, "detail": f.detail, "value": f.value,
                "severity": f.severity, "organ": f.organ,
                "report_id": f.report_id,
                "source_page": f.source_page,
                "report_date": report_by_id[f.report_id].report_date.isoformat()
                if (f.report_id in report_by_id and report_by_id[f.report_id].report_date) else "",
            } for f in items],
        })

    # ── 数值指标跨期（单位归一后可比的）────────────────────────────
    by_code: dict[str, list[Observation]] = {}
    for o in obs:
        by_code.setdefault(o.item_code, []).append(o)
    numeric_changes: list[dict] = []
    for code, rows in by_code.items():
        rows = sorted(rows, key=lambda r: (r.measured_at, r.id))
        dates = sorted({r.measured_at for r in rows})
        if len(dates) < 2:
            continue
        a, b = rows[0], rows[-1]
        if a.analysis_value is None or b.analysis_value is None or a.analysis_unit != b.analysis_unit:
            continue
        delta = round(b.analysis_value - a.analysis_value, 4)
        numeric_changes.append({
            "item_code": code, "item_name": b.item_name, "unit": b.analysis_unit,
            "first_date": a.measured_at.isoformat(), "first": a.analysis_value,
            "last_date": b.measured_at.isoformat(), "last": b.analysis_value,
            "delta": delta, "direction": "up" if delta > 0 else "down" if delta < 0 else "flat",
        })
    numeric_changes.sort(key=lambda c: (-abs(c["delta"]), c["item_code"]))

    return {
        "member_id": member.id,
        "member_name": member.name,
        "relation": member.relation or "",
        "birth_date": member.birth_date.isoformat() if member.birth_date else None,
        "gender": member.gender or "",
        "age_text": _age_text(member.birth_date),
        "report_count": len(reports),
        "report_dates": report_dates,
        "organs": organs,
        "findings": grouped,
        "diff": diff,
        "numeric_changes": numeric_changes,
    }


def _finding_rank(f: ReportFinding, report_by_id: dict) -> tuple:
    """同一问题的多条发现去重排序：最近的报告优先；主检建议 > 检查结论 > 科室小结。"""
    rep = report_by_id.get(f.report_id)
    d = rep.report_date if (rep and rep.report_date) else date.min
    kind_rank = {"advisory": 0, "exam_result": 1, "department": 2, "questionnaire": 3}.get(f.kind, 9)
    return (-d.toordinal(), kind_rank, f.id)


def _dedupe(findings: list, report_by_id: dict) -> list:
    best: dict[str, object] = {}
    for f in findings:
        key = _norm(f.title)
        if key not in best or _finding_rank(f, report_by_id) < _finding_rank(best[key], report_by_id):
            best[key] = f
    return sorted(best.values(), key=lambda f: (f.organ or "", f.id))


def _norm(title: str) -> str:
    """归一问题名用于跨期匹配（去空格、去括号、去标点、去修饰词）。"""
    import re
    t = title or ""
    # 先去掉未闭合的括号尾巴（OCR 截断如「右眼屈光不正(矫正视力-」）
    t = re.sub(r"[（(].*$", "", t)
    t = re.sub(r"[（(].*?[）)]", "", t)
    t = re.sub(r"[\s<>:：,，。；;]", "", t)
    # 同义归一：声像图/建议复查 等修饰词去掉，让「脂肪肝声像图」与「脂肪肝」匹配
    for suffix in ("声像图", "建议复查", "建议定期检查", "，建议复查"):
        t = t.replace(suffix, "")
    return t
