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


# 器官 → 解剖系统（教学/报告常用系统分类）；非单一器官的归「系统/风险」
ORGAN_SYSTEM: dict[str, str] = {
    "眼": "感觉器（眼）", "耳鼻喉": "感觉器（耳鼻喉）", "口腔": "消化系统",
    "甲状腺": "内分泌系统", "胸腔/肺": "呼吸系统", "心脏": "心血管系统",
    "肝": "消化系统", "胆": "消化系统", "胰": "消化系统", "脾": "免疫/淋巴",
    "肾": "泌尿系统", "胃肠": "消化系统", "脊柱/颈椎": "运动系统",
    "泌尿/前列腺": "泌尿生殖系统", "头颈/血管": "心血管系统",
    "内分泌/代谢": "内分泌/代谢", "血液": "血液系统", "肿瘤标志物": "肿瘤标志物",
    "一般检查": "一般检查", "其他": "其他",
}
# 器官 → 关联的关键指标（可回跳到「关键指标变化」查看）
ORGAN_ITEM_CODES: dict[str, list[str]] = {
    "肝": ["ALT", "AST", "GGT", "ALP", "TBA", "LDH"],
    "肾": ["CREA", "UREA", "UA", "CYSC"],
    "甲状腺": ["TSH", "FT3", "FT4"],
    "心脏": ["PULSE", "SBP", "DBP"],
    "头颈/血管": ["SBP", "DBP", "TC", "LDL_C", "TG", "HDL_C", "LPA"],
    "内分泌/代谢": ["BMI", "WEIGHT", "GLU", "HBA1C", "TC", "LDL_C", "TG", "HDL_C", "UA"],
    "血液": ["WBC", "HGB", "RBC", "HCT", "MCV", "PLT", "ESR"],
    "肿瘤标志物": ["CEA", "AFP"],
    "泌尿/前列腺": ["SG", "PH"],
    "眼": ["GLU", "HBA1C"],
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
    # v5.23：手动录入的体检/测量数据（report_id 为空，如儿童儿保体检的身高体重头围）
    # 也要计入「体检次数」与日期——之前只数 Report，导致小明这类只有手动测量的成员
    # 综合报告页头显示「由 0 次体检报告汇总」且被当成「还没有体检报告数据」。
    manual_dates = sorted({
        o.measured_at.isoformat() for o in obs
        if o.report_id is None and o.measured_at is not None
    })
    all_dates = sorted(set(report_dates) | set(manual_dates))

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
        {"organ": organ, "system": ORGAN_SYSTEM.get(organ, "其他"),
         "item_codes": ORGAN_ITEM_CODES.get(organ, []),
         "issues": issues, "count": len(issues)}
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

    # v5.23：手动录入的测量数据（report_id 为空）也进「关键指标变化」——
    # 儿童儿保体检（身高/体重/头围等）没有报告文件，之前 km.rows 只数报告、这里空 → 页面只剩生长曲线。
    key_metrics = build_key_metrics_changes(db, member_id)

    return {
        "member_id": member.id,
        "member_name": member.name,
        "relation": member.relation or "",
        "birth_date": member.birth_date.isoformat() if member.birth_date else None,
        "gender": member.gender or "",
        "age_text": _age_text(member.birth_date),
        # v5.23：report_count = 报告数 + 手动录入测量（按日期合并去重），对儿童儿保体检同样有效
        "report_count": len(all_dates),
        "report_dates": all_dates,
        "report_file_count": len(reports),
        "manual_dates": manual_dates,
        "organs": organs,
        "findings": grouped,
        "diff": diff,
        "numeric_changes": numeric_changes,
        "key_metrics": key_metrics,
    }


def _finding_rank(f: ReportFinding, report_by_id: dict) -> tuple:
    """同一问题的多条发现去重排序：标题完整优先（避免 OCR 截断的残句）；最近的报告优先；主检建议 > 检查结论 > 科室小结。"""
    rep = report_by_id.get(f.report_id)
    d = rep.report_date if (rep and rep.report_date) else date.min
    kind_rank = {"advisory": 0, "exam_result": 1, "department": 2, "questionnaire": 3}.get(f.kind, 9)
    broken = _title_incomplete(f.title)
    return (1 if broken else 0, -d.toordinal(), kind_rank, f.id)


def _title_incomplete(title: str) -> bool:
    """标题是否疑似被截断（括号未闭合 / 以半角括号或连字符结尾）。"""
    t = (title or "").strip()
    if not t:
        return True
    if t.count("（") != t.count("）") or t.count("(") != t.count(")"):
        return True
    return t.endswith(("-", "(", "（", "、", "，"))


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


# ── 关键指标综合对比表（v4.3）────────────────────────────────────────
# 「指标趋势」页默认给一张综合表报：不用手选指标，按维度列出关键指标
# 在各次体检报告里的结果，并用颜色/箭头标出变化与异常。
# 口径：只比「同一 item_code + 同一单位」的实测数值；跨单位（如 TSII/CEA）
#     或一次报告里多次测量的指标（如血流变）标为「差异大/不可比」，宁可不比。
# 说明：这里的 key 是「产品认可的关键项」，不是严格医学分级；基础项一个都
#      不能少（BMI/血压/血糖/血脂/肝功/肾功/甲功/血常规/尿常规/肿瘤标志物），
#      其余为补充项。new = 评估维度。
_KEY_ITEMS: list[dict] = [
    # 一般检查 / 代谢
    {"code": "BMI", "label": "体重指数", "dim": "一般检查"},
    {"code": "SBP", "label": "收缩压", "dim": "一般检查"},
    {"code": "DBP", "label": "舒张压", "dim": "一般检查"},
    {"code": "PULSE", "label": "脉搏", "dim": "一般检查"},
    {"code": "WEIGHT", "label": "体重", "dim": "一般检查"},
    {"code": "HEIGHT", "label": "身高", "dim": "一般检查"},
    # v5.23：头围（儿童儿保体检核心指标；成人没有头围数据时自然不出现）
    {"code": "HEAD_CIRC", "label": "头围", "dim": "一般检查"},
    # 血糖 / 血脂
    {"code": "GLU", "label": "空腹血糖", "dim": "血糖血脂"},
    {"code": "HBA1C", "label": "糖化血红蛋白", "dim": "血糖血脂"},
    {"code": "TC", "label": "总胆固醇", "dim": "血糖血脂"},
    {"code": "TG", "label": "甘油三酯", "dim": "血糖血脂"},
    {"code": "LDL_C", "label": "低密度脂蛋白", "dim": "血糖血脂"},
    {"code": "HDL_C", "label": "高密度脂蛋白", "dim": "血糖血脂"},
    {"code": "LPA", "label": "脂蛋白(a)", "dim": "血糖血脂"},
    # 肝功能
    {"code": "ALT", "label": "谷丙转氨酶", "dim": "肝功能"},
    {"code": "AST", "label": "谷草转氨酶", "dim": "肝功能"},
    {"code": "ALP", "label": "碱性磷酸酶", "dim": "肝功能"},
    {"code": "GGT", "label": "γ-谷氨酰转肽酶", "dim": "肝功能"},
    {"code": "TBA", "label": "总胆汁酸", "dim": "肝功能"},
    {"code": "LDH", "label": "乳酸脱氢酶", "dim": "肝功能"},
    # 肾功能 / 嘌呤
    {"code": "CREA", "label": "血清肌酐", "dim": "肾功能"},
    {"code": "UREA", "label": "血清尿素", "dim": "肾功能"},
    {"code": "UA", "label": "血清尿酸", "dim": "肾功能"},
    {"code": "CYSC", "label": "胱抑素C", "dim": "肾功能"},
    # 甲状腺
    {"code": "TSH", "label": "促甲状腺激素", "dim": "甲状腺"},
    {"code": "FT3", "label": "游离三碘甲状腺原氨酸", "dim": "甲状腺"},
    {"code": "FT4", "label": "游离甲状腺素", "dim": "甲状腺"},
    # 血常规
    {"code": "WBC", "label": "白细胞计数", "dim": "血常规"},
    {"code": "HGB", "label": "血红蛋白", "dim": "血常规"},
    {"code": "RBC", "label": "红细胞计数", "dim": "血常规"},
    {"code": "HCT", "label": "红细胞比容", "dim": "血常规"},
    {"code": "MCV", "label": "红细胞平均体积", "dim": "血常规"},
    {"code": "PLT", "label": "血小板计数", "dim": "血常规"},
    # 炎症 / 肿瘤标志物
    {"code": "ESR", "label": "红细胞沉降率", "dim": "炎症肿瘤标志物"},
    {"code": "CEA", "label": "癌胚抗原", "dim": "炎症肿瘤标志物"},
    {"code": "AFP", "label": "甲胎蛋白", "dim": "炎症肿瘤标志物"},
    # 尿液
    {"code": "SG", "label": "尿比重", "dim": "尿液"},
    {"code": "PH", "label": "尿酸碱度", "dim": "尿液"},
]

_DIM_ORDER = ["一般检查", "血糖血脂", "肝功能", "肾功能", "甲状腺", "血常规", "炎症肿瘤标志物", "尿液"]

# 用于识别「同名异码」混入：同 code 下 item_name 不属于该指标本身（如 HGB 混入 MCH）
_CODE_NAME_HINT = {"HGB": "血红蛋白", "UREA": "尿素"}


def _to_ref(v: float | None, o: Observation, analysis_unit: str | None) -> float | None:
    """把参考区间换算到归一单位（仅当原文单位被换算过时按同系数换算）。"""
    if v is None:
        return None
    # 原值与归一值同单位（same/equivalent）→ 直接返回
    if analysis_unit and o.analysis_unit and o.analysis_unit == analysis_unit:
        nv = o.analysis_value
        if nv is not None and o.value_num not in (None, 0) and analysis_unit == o.analysis_unit:
            return round(v, 4)
    # 原值被换算过：用归一前后的比例推参考区间
    if o.value_num and o.value_num != 0 and o.analysis_value is not None:
        k = o.analysis_value / o.value_num
        if abs(k - 1) > 1e-9:
            return round(v * k, 4)
    return round(v, 4)


def _resolve_flag_from_ref(o: Observation) -> str | None:
    """value + 参考区间 → high/low/normal/unknown（只在原始 flag 为 unknown 时用于回填）。"""
    if o.value_num is None or (o.ref_low is None and o.ref_high is None):
        return None
    if o.ref_high is not None and o.value_num > o.ref_high:
        return "high"
    if o.ref_low is not None and o.value_num < o.ref_low:
        return "low"
    return "normal"


def _approx_equal(a: float | None, b: float | None) -> bool:
    if a is None or b is None:
        return a is b
    return abs(a - b) < 1e-9


def _abnormal_item_row(code: str, items: list[Observation], dates: list[date], report_date: dict[int, date],
                      label: str, dim: str) -> dict[str, Any] | None:
    """单个异常指标（不在 _KEY_ITEMS 白名单里）→ 组装成和 KeyRow 同结构的一行（带完整历史 cell）。"""
    per_date: dict[date, list[Observation]] = {}
    for o in items:
        if o.report_id is None:
            if o.measured_at is not None:
                per_date.setdefault(o.measured_at, []).append(o)
            continue
        d = report_date.get(o.report_id)
        if d is None:
            continue
        per_date.setdefault(d, []).append(o)
    if not per_date:
        return None

    # 同一天多次（例如手动测量 + 报告各一条）→ 取最后一条（最近录入），不判「不可比」：
    # 不能因为同一天多条就漏掉其中一个异常值（总览/成员主页只认「最新一次」）。
    cells: list[dict] = []
    incomparable_reason = ""
    values_by_date: dict[date, tuple[float | None, str, str]] = {}
    for d in dates:
        day_items = per_date.get(d, [])
        if not day_items:
            cells.append({"date": d.isoformat(), "value": None, "unit": "", "flag": "", "multiple": False, "raw_flag": ""})
            continue
        day_items = sorted(day_items, key=lambda x: (x.id or 0))
        it = day_items[-1]
        unit = it.unit or ""
        value = it.analysis_value if it.analysis_value is not None else it.value_num
        u = it.analysis_unit if it.analysis_unit else unit
        raw_flag = it.flag or "unknown"
        if raw_flag in ("", "unknown"):
            backfilled = _resolve_flag_from_ref(it)
            if backfilled:
                raw_flag = backfilled
        cells.append({"date": d.isoformat(), "value": round(value, 4) if value is not None else None,
                      "unit": u, "flag": raw_flag, "multiple": False, "raw_flag": it.flag or "unknown"})
        values_by_date[d] = (value, u, it.flag or "")

    units = {c["unit"] for c in cells if c["value"] is not None}
    if len(units) > 1 and not incomparable_reason:
        incomparable_reason = f"单位不一致（{' / '.join(sorted(units))}）"

    valued = [(d, values_by_date[d][0]) for d in dates if d in values_by_date]
    direction, delta = "", None
    if len(valued) >= 2 and not incomparable_reason:
        a, b = valued[0][1], valued[-1][1]
        if a is not None and b is not None:
            delta = round(b - a, 4)
            direction = "up" if delta > 0 else "down" if delta < 0 else "flat"

    abn = any(c["flag"] in ("high", "low") for c in cells)
    if not abn:
        return None
    latest_items = per_date[max(per_date.keys())]
    latest_item = latest_items[0]
    return {
        "code": code, "label": label, "item_name": latest_item.item_name or label,
        "dim": dim, "category": latest_item.category or "",
        "unit": latest_item.analysis_unit or latest_item.unit or "",
        "cells": cells,
        "direction": direction, "delta": delta,
        "abnormal": True,
        "kind": "incomparable" if incomparable_reason else "comparable",
        "reason": incomparable_reason,
        "reference": latest_item.ref_text or "",
        "ref_low": _to_ref(latest_item.ref_low, latest_item, latest_item.analysis_unit),
        "ref_high": _to_ref(latest_item.ref_high, latest_item, latest_item.analysis_unit),
    }


def _build_abnormal_rows(obs: list[Observation], dates: list[date], report_date: dict[int, date],
                         key_rows: list[dict]) -> list[dict]:
    """综合报告「异常指标提醒」：白名单内（沿用关键指标行）+ 白名单外（全部异常指标）合并。

    口径与总览/成员主页的「需要关注」一致：只认 flag ∈ {high, low}、按 item_code 去重；
    但这里是「该成员所有异常指标」的完整历史列表（每项带全部历史 cell），不受 _KEY_ITEMS 限制。
    """
    out: list[dict] = [r for r in key_rows if r["abnormal"]]
    # 已经被白名单覆盖的 code（沿用关键指标行，不重复）
    covered = {r["code"] for r in key_rows}
    by_code: dict[str, list[Observation]] = {}
    for o in obs:
        by_code.setdefault(o.item_code or "", []).append(o)
    for code, items in by_code.items():
        if not code or code in covered:
            continue
        # 同名异码/杂质规则：UREA 剔除呼气试验（与关键指标表同口径）
        if code == "UREA":
            items = [it for it in items if "呼气" not in (it.item_name or "") and "DOB" not in (it.unit or "").upper()]
        labels = [it.item_name for it in items if it.item_name]
        label = labels[0] if labels else code
        dim = items[0].category or "其他"
        row = _abnormal_item_row(code, items, dates, report_date, label, dim)
        if row is not None:
            out.append(row)
    # 排序：最近的异常在前（按最后一个 cell 的 flag 是否异常，再按 code）
    out.sort(key=lambda r: (0 if (r["cells"] and r["cells"][-1]["flag"] in ("high", "low")) else 1, r["code"]))
    return out


def build_key_metrics_changes(db: Session, member_id: int, *, include_manual: bool = True) -> dict[str, Any]:
    """关键指标在各次体检里的变化（综合对比表数据源）。

    - dates：该成员有体检的日期（升序）。v5.23 起 = 报告日期 ∪ 手动录入测量日期
      （儿童儿保体检只有手动录入的身高/体重/头围，没有报告文件，也要能汇总）
    - rows：按维度分组的指标行；每行含每周期的 value / unit / flag / 变化方向
    - 不可比时 kind='incomparable' 并给出原因（单位不一致 / 多次测量 / 名称混入）
    """
    reports = (
        db.query(Report)
        .filter(Report.member_id == member_id, Report.report_date.isnot(None))
        .all()
    )
    report_by_date: dict[date, list[Report]] = {}
    for r in reports:
        report_by_date.setdefault(r.report_date, []).append(r)

    obs = (
        db.query(Observation)
        .filter(
            Observation.member_id == member_id,
            Observation.superseded_by_id.is_(None),
        )
        .all()
    )
    report_date = {r.id: r.report_date for r in reports if r.report_date}
    # 手动录入的测量（report_id 为空）用 measured_at 作为日期
    manual_dates = sorted({
        o.measured_at for o in obs if o.report_id is None and o.measured_at is not None
    }) if include_manual else []
    dates = sorted(set(report_by_date.keys()) | set(manual_dates))

    if not dates:
        return {
            "dates": [], "rows": [], "grouped": [],
            "summary": {"total": 0, "attention": 0, "changed": 0, "comparable": 0, "incomparable": 0},
        }
    if not include_manual:
        obs = [o for o in obs if o.report_id is not None]
        dates = sorted(report_by_date.keys())
    by_code: dict[str, list[Observation]] = {}
    for o in obs:
        by_code.setdefault(o.item_code, []).append(o)

    rows: list[dict] = []
    attention = 0
    changed = 0
    for spec in _KEY_ITEMS:
        code, label, dim = spec["code"], spec["label"], spec["dim"]
        items = by_code.get(code, [])
        if not items:
            continue
        # 名称口径过滤：如 UREA 下混入「碳13尿素呼气试验」（DOB 不是血尿素）
        if code == "UREA":
            items = [it for it in items if "呼气" not in (it.item_name or "") and "DOB" not in (it.unit or "").upper()]
        # 每个日期聚合（同日多次 → 全部保留，用于判断「多次测量」）
        per_date: dict[date, list[Observation]] = {}
        for o in items:
            if o.report_id is None:
                if not include_manual or o.measured_at is None:
                    continue
                per_date.setdefault(o.measured_at, []).append(o)
                continue
            d = report_date.get(o.report_id)
            if d is None:
                continue
            per_date.setdefault(d, []).append(o)
        if not per_date:
            continue

        cells: list[dict] = []
        incomparable_reason = ""
        values_by_date: dict[date, list[tuple[float | None, str, str]]] = {}
        for d in dates:
            day_items = per_date.get(d, [])
            if not day_items:
                cells.append({"date": d.isoformat(), "value": None, "unit": "", "flag": "", "multiple": False, "raw_flag": ""})
                continue
            if len(day_items) > 1:
                # 同日多次测量（如血流变各切变速率）→ 不可比
                incomparable_reason = incomparable_reason or "同一次报告多次测量，不可比"
                cells.append({
                    "date": d.isoformat(), "value": None,
                    "unit": day_items[0].unit, "flag": "", "multiple": True, "raw_flag": "",
                    "raw": day_items[0].value_raw or "",
                    "extra": len(day_items) - 1,
                })
                continue
            it = day_items[0]
            unit = it.unit or ""
            # 归一优先（FR-14）：analysis_value / analysis_unit；否则原文
            value = it.analysis_value if it.analysis_value is not None else it.value_num
            u = it.analysis_unit if it.analysis_unit else unit
            raw_flag = it.flag or "unknown"
            if raw_flag in ("", "unknown"):
                backfilled = _resolve_flag_from_ref(it)
                if backfilled:
                    raw_flag = backfilled
            cells.append({
                "date": d.isoformat(),
                "value": round(value, 4) if value is not None else None,
                "unit": u, "flag": raw_flag, "multiple": False,
                "raw_flag": it.flag or "unknown",
            })
            values_by_date[d] = [(value, u, it.flag or "")]
            # 名称混入检测：如 HGB 的「平均血红蛋白含量」不是血红蛋白
            hint = _CODE_NAME_HINT.get(code)
            if hint and it.item_name and hint not in it.item_name:
                incomparable_reason = incomparable_reason or f"混入「{it.item_name}」，名称口径不一致"

        # 单位一致性：所有有值的周期必须同单位、同量纲
        units = {c["unit"] for c in cells if c["value"] is not None}
        if len(units) > 1 and not incomparable_reason:
            incomparable_reason = f"单位不一致（{' / '.join(sorted(units))}）"

        # 变化方向：用第一个有值周期 vs 最后一个有值周期
        valued = [(d, values_by_date[d][0]) for d in dates if d in values_by_date]
        direction = ""
        delta = None
        if len(valued) >= 2 and not incomparable_reason:
            a = valued[0][1][0]
            b = valued[-1][1][0]
            if a is not None and b is not None:
                delta = round(b - a, 4)
                direction = "up" if delta > 0 else "down" if delta < 0 else "flat"

        # 异常：任一期 flag 为 high/low（沿用原报告判定，不重算）
        abn = any(c["flag"] in ("high", "low") for c in cells)
        if abn:
            attention += 1
        if direction in ("up", "down"):
            changed += 1

        # 名称：取最近一期有记录的 item_name（可读）
        latest_items = per_date[max(per_date.keys())]
        latest_item = latest_items[0]
        rows.append({
            "code": code, "label": label, "item_name": latest_item.item_name or label,
            "dim": dim, "category": latest_item.category or "",
            "unit": latest_item.analysis_unit or latest_item.unit or "",
            "cells": cells,
            "direction": direction, "delta": delta,
            "abnormal": abn,
            "kind": "incomparable" if incomparable_reason else "comparable",
            "reason": incomparable_reason,
            "reference": latest_item.ref_text or "",
            "ref_low": _to_ref(latest_item.ref_low, latest_item, latest_item.analysis_unit),
            "ref_high": _to_ref(latest_item.ref_high, latest_item, latest_item.analysis_unit),
        })

    # 分组：按 _DIM_ORDER，组内异常优先、有变化优先
    dims = [d for d in _DIM_ORDER if any(r["dim"] == d for r in rows)]
    for d in dims:
        pass
    grouped = {d: [r for r in rows if r["dim"] == d] for d in dims}
    for d in grouped:
        grouped[d].sort(key=lambda r: (
            0 if r["kind"] == "comparable" else 1,
            0 if r["abnormal"] else 1,
            0 if r["direction"] in ("up", "down") else 1,
            r["code"],
        ))

    rows.sort(key=lambda r: r["code"])
    # 异常指标（任一期 flag 为 high/low）——每项都带完整历史 cell，供前端「异常指标历史」提醒。
    # v0.3.7：不再受 _KEY_ITEMS 白名单限制 —— 白名单外的异常指标（如 NEUT_PCT 等）也要能出现在
    #         综合报告的「异常指标提醒」里，口径与总览/成员主页的「需要关注」保持一致。
    abnormal_rows = _build_abnormal_rows(obs, dates, report_date, rows)
    return {
        "dates": [d.isoformat() for d in dates],
        "rows": rows,
        "abnormal_rows": abnormal_rows,
        "grouped": [{"dim": d, "items": grouped[d]} for d in dims],
        "summary": {
            "total": len(rows),
            "attention": attention,
            "changed": changed,
            "comparable": sum(1 for r in rows if r["kind"] == "comparable"),
            "incomparable": sum(1 for r in rows if r["kind"] == "incomparable"),
        },
    }
