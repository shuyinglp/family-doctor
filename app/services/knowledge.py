"""v4.9 家庭智能医生的「知识库」：把综合报告里的全部结构化数据聚合成可检索的文本。

来源（全部来自本机数据库，不引入向量库）：
  - members           家庭成员基础信息（关系、生日、血型、过敏史、慢性病、手术史、备注）
  - report_findings   主检建议 / 影像结论 / 科室小结 / 健康问卷（器官、标题、原文、日期、页码）
  - report_summaries  每份报告的总结（总体结论 / 异常项解读 / 复查建议）
  - reports           报告清单（类型、日期、机构）
  - observations      数值指标（在 build_context 的 observations 中提供，这里不重复）

为什么不用向量库：
  - 单家庭数据量极小（几十份报告、几百条指标），全量塞进 prompt 完全放得下；
  - 确定性、可解释：医生看到的每条都是真实记录，可溯源到报告页码；
  - 少一个依赖、少一份存储、不引入隐私外泄面（数据不出本机）。
  如果将来家庭数据量上千条，再加一层按关键词/成员过滤的检索即可。
"""

from __future__ import annotations

from datetime import date
from typing import Any

from sqlalchemy.orm import Session

from ..models import HealthRecord, Member, Report, ReportFinding, ReportSummary


def _age(birth: date | None) -> str:
    if not birth:
        return ""
    today = date.today()
    years = today.year - birth.year - ((today.month, today.day) < (birth.month, birth.day))
    return f"{years}岁"


def build_knowledge_context(db: Session, member_ids: list[int]) -> dict[str, Any]:
    """按成员聚合「非数值」的健康档案信息，供聊天时作为知识库。"""
    members = db.query(Member).filter(Member.id.in_(member_ids)).order_by(Member.id).all() if member_ids else []
    report_ids = [r.id for r in db.query(Report).filter(Report.member_id.in_(member_ids)).all()] if member_ids else []
    # v0.3.0 方案 C：慢性病以「长期性疾病」健康记录为准
    chronic_by_member: dict[int, list[HealthRecord]] = {}
    if member_ids:
        for hr in (
            db.query(HealthRecord)
            .filter(HealthRecord.member_id.in_(member_ids), HealthRecord.kind == "chronic")
            .order_by(HealthRecord.id)
            .all()
        ):
            chronic_by_member.setdefault(hr.member_id, []).append(hr)
    # DB-01：手术史统一查健康记录的手术子记录（Procedure）
    from ..models import Procedure
    procedures_by_member: dict[int, list] = {}
    if member_ids:
        for pr in (
            db.query(Procedure)
            .filter(Procedure.member_id.in_(member_ids))
            .order_by(Procedure.id)
            .all()
        ):
            procedures_by_member.setdefault(pr.member_id, []).append(pr)

    findings: dict[int, list[dict]] = {}
    if report_ids:
        for f in (
            db.query(ReportFinding)
            .filter(ReportFinding.report_id.in_(report_ids))
            .order_by(ReportFinding.id.asc())
            .all()
        ):
            findings.setdefault(f.member_id, []).append({
                "organ": f.organ, "title": f.title, "detail": f.detail,
                "kind": f.kind, "severity": f.severity,
                "report_id": f.report_id, "page": f.source_page, "date": None,
            })
    summaries: dict[int, list[dict]] = {}
    if report_ids:
        for s in (
            db.query(ReportSummary)
            .filter(ReportSummary.report_id.in_(report_ids))
            .order_by(ReportSummary.id.asc())
            .all()
        ):
            r = db.get(Report, s.report_id)
            if r:
                summaries.setdefault(r.member_id, []).append({
                    "type": s.summary_type, "text": (s.text or "")[:600],
                    "date": r.report_date.isoformat() if r.report_date else "",
                })
    dates: dict[int, list[str]] = {}
    reports_by_member: dict[int, list[dict]] = {}
    for r in (db.query(Report).filter(Report.member_id.in_(member_ids)).all() if member_ids else []):
        if r.report_date:
            dates.setdefault(r.member_id, []).append(r.report_date.isoformat())
        # v5.19：把每份报告的日期/类型/机构带给智能医生，用户问「11-14 体检是哪家医院/把机构改成 XX」时才能对上
        reports_by_member.setdefault(r.member_id, []).append({
            "date": r.report_date.isoformat() if r.report_date else "",
            "type": r.report_type or "",
            "hospital": r.hospital or "",
        })

    # 报告日期回填到 findings
    for mid, items in findings.items():
        pass
    rdates = {r.id: (r.report_date.isoformat() if r.report_date else "") for r in db.query(Report).all()}
    for mid, items in findings.items():
        for it in items:
            it["date"] = rdates.get(it["report_id"], "")

    out = []
    for m in members:
        out.append({
            "member_id": m.id,
            "relation": m.relation or "",
            "age": _age(m.birth_date),
            "gender": m.gender or "",
            "blood_type": m.blood_type or "",
            "allergies": m.allergies or "",
            # v0.3.0 方案 C：慢性病以「长期性疾病」健康记录为准（HealthRecord kind=chronic）
            "chronic_conditions": "、".join(
                (hr.title or "") for hr in chronic_by_member.get(m.id, []) if hr.title
            ),
            # DB-01：手术史统一查健康记录（procedures 子记录），不再读 members.past_surgeries
            "past_surgeries": "、".join(
                (p.name or "") for p in procedures_by_member.get(m.id, []) if p.name
            ),
            "note": m.note or "",
            "report_dates": sorted(dates.get(m.id, [])),
            "reports": sorted(reports_by_member.get(m.id, []), key=lambda x: x["date"]),
            "findings": findings.get(m.id, []),
            "summaries": summaries.get(m.id, []),
        })
    return {"members": out}


def knowledge_summary(db: Session, member_ids: list[int]) -> dict[str, Any]:
    """知识库统计（给前端 / 设置页展示：几条发现、几份报告等）。"""
    k = build_knowledge_context(db, member_ids)
    total_findings = sum(len(m["findings"]) for m in k["members"])
    total_summaries = sum(len(m["summaries"]) for m in k["members"])
    return {"members": len(k["members"]), "findings": total_findings, "summaries": total_summaries}
