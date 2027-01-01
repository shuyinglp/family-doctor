"""就诊资料单（Visit Pack）确定性档案聚合。

设计约束（与产品第一性原理一致）：
- 报告 = 唯一事实源：数值指标只取 report_id 非空（报告解析）的记录，
  手动录入 / 可穿戴数据不进入就诊资料单主路径；
- 零 LLM 调用：所有内容由现有表确定性聚合，模型不可用时页面照常可用；
- 只做事实整理与提问建议，不做诊断、不开处方、不写库。
"""
from __future__ import annotations

from datetime import date, timedelta
import re
from typing import Any

from sqlalchemy.orm import Session

from ..models import (
    HealthRecord,
    Medication,
    Member,
    Observation,
    Procedure,
    Report,
    ReportFinding,
    Reminder,
)
from .medication import effective_status


def _age(birth_date: date | None, today: date) -> int | None:
    if birth_date is None:
        return None
    return today.year - birth_date.year - ((today.month, today.day) < (birth_date.month, birth_date.day))


def _ref_bounds(o: Observation) -> tuple[float | None, float | None]:
    """参考区间上下限：优先结构化字段，缺失时从 ref_text（如「≤1.7」「>1.04」「208--428」）解析。"""
    if o.ref_low is not None or o.ref_high is not None:
        return o.ref_low, o.ref_high
    text = (o.ref_text or "").strip().replace("～", "~").replace("－", "-").replace("—", "-")
    nums = re.findall(r"\d+(?:\.\d+)?", text)
    if not nums:
        return None, None
    if "≤" in text or "<=" in text or "<" in text:
        return None, float(nums[0])
    if "≥" in text or ">=" in text or ">" in text:
        return float(nums[0]), None
    if len(nums) >= 2:
        return float(nums[0]), float(nums[1])
    return None, None


def _ref_text(o: Observation) -> str:
    if o.ref_text:
        return o.ref_text
    if o.ref_low is not None and o.ref_high is not None:
        return f"{o.ref_low:g}~{o.ref_high:g}"
    if o.ref_high is not None:
        return f"≤{o.ref_high:g}"
    if o.ref_low is not None:
        return f">{o.ref_low:g}"
    return "—"


def _fmt_num(v: float) -> str:
    """差值统一展示：整数不带小数点，小数最多两位（与报告原始精度一致）。"""
    if abs(v - round(v)) < 1e-9:
        return str(int(round(v)))
    return f"{v:.2f}".rstrip("0").rstrip(".")


def _ref_pos(o: Observation, value: float | None, flag: str) -> int:
    """参考区间标尺位置（0~100），用于前端异常指标可视化。"""
    if value is None:
        return 50
    if o.ref_low is not None and o.ref_high is not None:
        span = o.ref_high - o.ref_low
        if span <= 0:
            return 50
        return max(0, min(100, round((value - o.ref_low) / span * 100)))
    if o.ref_high is not None and o.ref_high > 0:
        return max(0, min(100, round(value / o.ref_high * 85)))
    if o.ref_low is not None and o.ref_low > 0:
        return max(0, min(100, round(85 - value / o.ref_low * 35)))
    return 88 if flag == "high" else 32


def _reminder_src(db: Session, r: Reminder) -> str:
    if r.source_kind == "chat":
        return "问医生对话"
    if r.source_kind == "auto" and r.source_observation_id:
        o = db.get(Observation, r.source_observation_id)
        if o is not None:
            return f"指标 {o.value_raw}{o.unit}（{o.measured_at.isoformat()}）"
    if r.source_kind == "auto" and r.source_report_id:
        return "报告异常自动生成"
    return "手动提醒"


def _findings_attention(db: Session, member_id: int) -> list[dict[str, Any]]:
    rows = (
        db.query(ReportFinding, Report)
        .join(Report, ReportFinding.report_id == Report.id)
        .filter(ReportFinding.member_id == member_id, ReportFinding.severity == "attention")
        .order_by(Report.report_date.desc(), ReportFinding.id.desc())
        .all()
    )
    # 短名、主检建议优先：避免「左眼屈光不正（矫正视力正常）(1.0)…」这种长串占掉最醒目位置
    rows.sort(key=lambda pair: (len((pair[0].title or "").strip()) > 18, pair[0].kind != "advisory"))
    seen: set[str] = set()
    out: list[dict[str, Any]] = []
    for f, rep in rows:
        title = (f.title or "").strip()
        # 排除解析截断的残缺标题（如「右眼屈光不正(矫正视力-」）
        if not title or title.endswith(("-", "（", "(")):
            continue
        # 去逗号后的建议性后缀只作去重键，展示仍保留原文
        dedup_key = re.sub(r"[，,].*$", "", title).strip()
        if dedup_key in seen:
            continue
        seen.add(dedup_key)
        d = rep.report_date.isoformat() if rep.report_date else ""
        src = f"{d} 体检" if d else "体检报告"
        if f.source_page:
            src += f" · 第{f.source_page}页"
        out.append({
            "id": f.id,
            "name": title,
            "kind": f.kind,
            "organ": f.organ or "其他",
            "src": src,
            "date": d,
            "report_id": rep.id,
            "page_no": f.source_page,
        })
    return out


def _norm_name(s: str) -> str:
    """名称归一：去空白与括号等标点、去掉「复查」后缀，用于提醒与发现的模糊对照。"""
    s = (s or "").strip().replace("（", "(").replace("）", ")")
    s = re.sub(r"\s+", "", s)
    s = s.replace("、", "").replace("/", "").replace("，", "").replace(",", "")
    return s.replace("复查", "").strip()


def _due_match_key(text: str, metrics: list[dict[str, Any]],
                   findings: list[dict[str, Any]]) -> tuple[str, str]:
    """提醒与哪条异常指标 / 非数值发现对应；返回 (metric_name, finding_norm_name)，都没有则为空串。"""
    by_metric = {m["name"] for m in metrics if m["name"]}
    by_finding = {_norm_name(f["name"]) for f in findings if _norm_name(f["name"])}
    for name in by_metric:
        if name in text or (name == "血清尿酸" and "尿酸" in text):
            return name, ""
    norm = _norm_name(text)
    for fk in by_finding:
        if len(fk) >= 2 and fk in norm:
            return "", fk
    return "", ""


def _dup_group(text: str, metrics: list[dict[str, Any]], findings: list[dict[str, Any]]) -> str:
    """同指标去重的分组键：对应指标 → 对应发现 → 原文。"""
    metric, finding = _due_match_key(text, metrics, findings)
    return metric or finding or text


def _finding_reason(name: str, metrics: list[dict[str, Any]], due: list[dict[str, Any]]) -> str:
    """非数值发现行的依据标签（对应原型 finding.reason 的语义，空则前端不显示该标签）。

    规则（与原型 mock 逐条对齐，全部由档案事实确定性推导）：
    1) 影像/需要随访的发现（结节/息肉/纤维灶/钙化/结晶）→ 「需随访影像」；
    2) 与某条异常指标同义 → 「与XX异常相关」（如 血脂异常 ↔ 甘油三酯 / HDL-C）；
    3) 尿酸相关 → 「与尿酸相关」；
    4) 有同名复查提醒 → 「复查到期 X 月」；
    都不命中 → 空串（前端不显示标签，不编造）。
    """
    n = _norm_name(name)
    # 1) 影像随访
    if any(k in n for k in ("结节", "纤维灶", "息肉", "钙化", "结晶")):
        return "需随访影像"
    # 2) 与异常指标同义
    synonyms = {
        "血脂异常": ["甘油三酯", "高密度脂蛋白", "总胆固醇", "低密度脂蛋白"],
        "血清尿酸偏高": ["血清尿酸", "尿酸"],
    }
    for alias, keys in synonyms.items():
        if alias in n:
            for k in keys:
                m = next((x for x in metrics if k in x["name"]), None)
                if m is not None:
                    return f"与{m['name']}异常相关"
    # 3) 尿酸相关
    if "尿酸" in n:
        return "与尿酸相关"
    # 4) 有同名复查提醒
    for d in due:
        if n and n in _norm_name(d["text"]):
            month = int(d["due"][5:7]) if len(d["due"]) >= 7 else 0
            return f"复查到期 {month} 月" if month else "有复查提醒"
    return ""


def _assign_due_meta(db: Session, reminders: list[Reminder], metrics: list[dict[str, Any]],
                     findings: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """给每条 open 复查提醒算「依据」标签与同指标去重标记，供前端直接展示。

    口径对齐原型 mock 的 5 条样例（prototype/visit-redesign.html §392-396）：
      血脂异常复查               → 对应 TG 2.00 / HDL-C 0.97   （同义指标组一起列出）
      血清尿酸偏高复查           → 对应 UA 473 ↑
      血清尿酸结果473…建议复查   → 与「血清尿酸偏高复查」同指标重复（dup）
      复查肝胆B超，对比…息肉大小 → 到期 7 月，非本次紧急        （问医生对话 + 到期月份）
      胸部低剂量CT复查（肺结节） → 对应肺结节影，需随访影像      （手动提醒 + 对应发现）
    规则全部由档案事实确定性推导，不调模型，也不编造。
    """
    by_metric = {m["name"]: m for m in metrics}
    by_metric_norm = {_norm_name(m["name"]): m for m in metrics}
    seen: dict[str, str] = {}
    out: list[dict[str, Any]] = []

    def metric_part(m: dict[str, Any]) -> str:
        return f"{m['val']} {m['unit']} {'↑' if m['flag'] == 'high' else '↓'}".replace("  ", " ")

    def _short_hit(text: str) -> dict[str, Any] | None:
        """提醒文字里点名的发现，用于「对应XXX，需随访影像」。

        发现名常比口语写法多一个尾字（肺结节影 ↔ 提醒里的「肺结节」），
        所以先按全名匹配，再按去尾字（影/灶/症）匹配；取最长的命中，避免「结节」类短词误伤。
        """
        n = _norm_name(text)
        best: dict[str, Any] | None = None
        best_len = 0
        for f in findings:
            fn = _norm_name(f["name"])
            cands = [fn]
            if len(fn) > 2 and fn[-1] in "影灶症":
                cands.append(fn[:-1])
            for c in cands:
                if 2 <= len(c) < len(n) and c in n and len(c) > best_len:
                    best, best_len = f, len(c)
        return best

    # 同义指标组：一个发现名对应多个异常指标（原型「血脂异常 → TG / HDL-C」）
    synonyms = {
        "血脂异常": ["甘油三酯", "高密度脂蛋白", "总胆固醇", "低密度脂蛋白"],
        "血清尿酸偏高": ["血清尿酸", "尿酸"],
    }

    for r in reminders:
        text = r.content or "复查提醒"
        metric_name, finding_key = _due_match_key(text, metrics, findings)
        if not metric_name and not finding_key:
            m2 = by_metric_norm.get(_norm_name(text))
            if m2 is not None:
                metric_name = m2["name"]
        key = metric_name or finding_key or text
        first_text = seen.get(key)
        dup = first_text is not None
        seen.setdefault(key, text)

        month = r.due_date.month
        if dup:
            reason = f"与「{first_text}」同指标重复" if first_text else "同指标重复"
        elif metric_name:
            reason = f"对应 {metric_part(by_metric[metric_name])}"
        elif r.source_kind == "chat":
            # 问医生对话来的提醒（如「复查肝胆B超，对比胆囊内异常回声/息肉大小变化」）：
            # 照原型 id=46 的写法，直接标到期月份 + 非本次紧急
            reason = f"到期 {month} 月，非本次紧急"
        elif finding_key:
            fm = by_metric_norm.get(finding_key)
            if fm is not None:
                reason = f"对应 {metric_part(fm)}"
            else:
                # 发现名本身是一组指标的同义词（血脂异常）→ 把相关异常指标一起列出
                alias_keys = next((keys for alias, keys in synonyms.items() if alias in finding_key), None)
                if alias_keys:
                    hit = [m for m in metrics if any(k in m["name"] for k in alias_keys)]
                    if hit:
                        abbr = {"甘油三酯": "TG", "高密度脂蛋白": "HDL-C", "总胆固醇": "TC", "低密度脂蛋白": "LDL-C"}
                        order = ["甘油三酯", "高密度脂蛋白", "总胆固醇", "低密度脂蛋白"]
                        hit.sort(key=lambda m: next((i for i, k in enumerate(order) if k in m["name"]), 99))
                        parts = " / ".join(
                            f"{abbr.get(next((k for k in order if k in m['name']), ''), m['name'])} {m['val']}"
                            for m in hit
                        )
                        reason = f"对应 {parts}"
                    else:
                        reason = f"对应非数值发现 · {by_finding_name_top(finding_key, findings)}"
                else:
                    reason = f"对应非数值发现 · {by_finding_name_top(finding_key, findings)}"
        elif _short_hit(text) is not None:
            # 提醒文字里直接点名了某个发现（如「胸部低剂量CT复查（肺结节）」）
            f = _short_hit(text)
            suffix = "，需随访影像" if re.search(r"CT|B超|超声|影像|DR|核磁|MRI", text, re.I) else ""
            reason = f"对应{f['name']}{suffix}"
        elif r.source_kind == "chat":
            reason = f"到期 {month} 月，非本次紧急"
        elif r.source_kind == "auto" and r.source_report_id and "矫正视力" not in text:
            reason = "来自体检报告异常"
        elif r.source_kind == "manual":
            reason = f"手动提醒 · 到期 {month} 月"
        else:
            reason = f"到期 {month} 月"
        out.append({
            "id": r.id,
            "text": text,
            "due": r.due_date.isoformat(),
            "src": _reminder_src(db, r),
            "baseline": r.baseline_value or "",
            "reason": reason,
            "dup": dup,
            "firstText": first_text or "",
        })
    return out


def by_finding_name_top(key: str, findings: list[dict[str, Any]]) -> str:
    """归一键 → 原始发现名（找不到返回键本身）。"""
    for f in findings:
        if _norm_name(f["name"]) == key:
            return f["name"]
    return key


def _abnormal_metrics(db: Session, member_id: int) -> list[dict[str, Any]]:
    """异常指标按 item_name 去重取最新（模型注释明确 item_code 多归一到 OTHER，不能用它判重）。"""
    rows = (
        db.query(Observation)
        .filter(
            Observation.member_id == member_id,
            Observation.report_id.is_not(None),
            Observation.superseded_by_id.is_(None),
            Observation.flag.in_(["high", "low"]),
        )
        .order_by(Observation.measured_at.desc(), Observation.id.desc())
        .all()
    )
    by_name: dict[str, list[Observation]] = {}
    for o in rows:
        by_name.setdefault(o.item_name, []).append(o)

    out: list[dict[str, Any]] = []
    for name, history in by_name.items():
        history.sort(key=lambda x: (x.measured_at, x.id))
        latest = history[-1]
        first = history[0]
        try:
            first_val = float(first.value_num if first.value_num is not None else first.value_raw)
            last_val = float(latest.value_num if latest.value_num is not None else latest.value_raw)
        except (TypeError, ValueError):
            first_val = last_val = None
        trend = short_trend = ""
        if first_val is not None and last_val is not None and first.id != latest.id and first_val != last_val:
            arrow = "↑" if last_val > first_val else "↓"
            trend = f"较 {first.measured_at.isoformat()} 的 {first.value_raw} {'上升' if arrow == '↑' else '下降'}"
            short_trend = f"{first.value_raw}→{latest.value_raw} {arrow}"
        # 偏差幅度：超上限 / 低于下限多少（用于指标行右侧标签，对应原型「超上限 45 / 低于下限 0.07」）
        size = ""
        low, high = _ref_bounds(latest)
        if last_val is not None:
            if latest.flag == "high" and high is not None and last_val > high:
                size = f"超上限 {_fmt_num(last_val - high)}"
            elif latest.flag == "low" and low is not None and last_val < low:
                size = f"低于下限 {_fmt_num(low - last_val)}"
        out.append({
            "id": name,
            "name": name,
            "val": latest.value_raw,
            "unit": latest.unit or "",
            "flag": latest.flag,
            "ref": _ref_text(latest),
            "pos": _ref_pos(latest, last_val, latest.flag),
            "trend": trend,
            "shortTrend": short_trend or latest.measured_at.isoformat(),
            "size": size,
            "date": latest.measured_at.isoformat(),
            "report_id": latest.report_id,
            "page_no": latest.page_no,
        })
    out.sort(key=lambda x: (x["date"], x["name"]), reverse=True)
    return out


def _ongoing_meds(db: Session, member_id: int) -> list[dict[str, Any]]:
    meds = (
        db.query(Medication)
        .filter(Medication.member_id == member_id)
        .order_by(Medication.start_date.desc().nullslast(), Medication.id.desc())
        .all()
    )
    out: list[dict[str, Any]] = []
    for m in meds:
        if effective_status(m) != "ongoing":
            continue
        rec = db.get(HealthRecord, m.record_id) if m.record_id else None
        out.append({
            "id": m.id,
            "name": m.name,
            "dose": m.dose or "—",
            "freq": m.freq or "—",
            "start": m.start_date.isoformat() if m.start_date else "—",
            "kind": rec.kind if rec else "sick",
            "course": (rec.title or rec.symptoms) if rec else "生病期间",
        })
    return out


def _build_questions(metrics: list[dict[str, Any]], findings: list[dict[str, Any]],
                     due: list[dict[str, Any]], meds: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """确定性生成提问建议：只依据档案事实，不调用模型。"""
    raw: list[str] = []
    for m in metrics[:3]:
        change = f"（{m['shortTrend']}）" if m["shortTrend"] else ""
        raw.append(f"{m['name']} {m['val']} {m['unit']}{change} 是否需要用药或饮食干预？建议多久复查一次？")
    if findings:
        names = "、".join(f["name"] for f in findings[:3])
        raw.append(f"{names} 本次是否需要复查相关影像或超声，间隔多久？")
    if due:
        raw.append(f"本次是否需要一并完成复查待办：{due[0]['text']}？")
    if meds:
        names = "、".join(m["name"] for m in meds[:2])
        raw.append(f"目前用药（含{names}）是否需要调整，是否有相互作用需要注意？")
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    for i, q in enumerate(raw, 1):
        if q not in seen:
            seen.add(q)
            out.append({"id": f"q-{i}", "text": q, "on": True, "from": "档案"})
    return out[:6]


def _build_purpose(metrics: list[dict[str, Any]], findings: list[dict[str, Any]],
                   due: list[dict[str, Any]], latest_report_date: str) -> list[str]:
    """按最近体检异常 + 复查提醒自动拟句，返回候选供用户切换/修改。"""
    clean_findings = [f for f in findings if len(f["name"]) <= 18 and "(1.0)" not in f["name"]][:3]
    fnames = "、".join(f["name"] for f in clean_findings)
    if metrics:
        parts = "、".join(f"{m['name']} {m['val']} {m['unit']}" for m in metrics[:3])
        suffix = "等" if len(metrics) > 3 else ""
        c1 = f"复查 {latest_report_date} 体检异常指标（{parts}{suffix}）"
        c1 += f"，并随访{fnames}等既往发现。" if fnames else "。"
        short = "、".join(
            m["name"].replace("血清", "").replace("高密度脂蛋白胆固醇", "血脂")
            for m in metrics[:3]
        )
        c2 = f"针对最近一次体检提示的{short}异常"
        c2 += f"及{fnames}等发现就诊咨询" if fnames else "就诊咨询"
        c2 += "，核对当前用药并确认复查间隔。"
        return [c1, c2]
    if due:
        return [f"按复查提醒跟进：{'、'.join(d['text'] for d in due[:3])}。"]
    return ["就诊咨询与既往健康档案核对。"]


def build_visit_pack(db: Session, member_id: int) -> dict[str, Any]:
    """一次就诊的随身就诊资料单所需全部档案事实（只读，确定性）。"""
    member = db.get(Member, member_id)
    if member is None:
        raise ValueError("成员不存在")

    today = date.today()
    reports = (
        db.query(Report)
        .filter(Report.member_id == member_id)
        .order_by(Report.report_date.desc(), Report.id.desc())
        .all()
    )
    chronic = (
        db.query(HealthRecord.title)
        .filter(HealthRecord.member_id == member_id, HealthRecord.kind == "chronic")
        .order_by(HealthRecord.id)
        .all()
    )
    surgeries = (
        db.query(Procedure)
        .filter(Procedure.member_id == member_id)
        .order_by(Procedure.procedure_date.desc(), Procedure.id)
        .all()
    )
    reminder_rows = (
        db.query(Reminder)
        .filter(Reminder.member_id == member_id, Reminder.status == "open")
        .order_by(Reminder.due_date, Reminder.id)
        .all()
    )
    metrics = _abnormal_metrics(db, member_id)
    findings = _findings_attention(db, member_id)
    meds = _ongoing_meds(db, member_id)
    due = _assign_due_meta(db, reminder_rows, metrics, findings)
    # 非数值发现的依据标签：依赖 due（是否已有同名复查提醒），所以在 due 之后补
    for f in findings:
        f["reason"] = _finding_reason(f["name"], metrics, due)

    latest_report_date = reports[0].report_date.isoformat() if reports and reports[0].report_date else ""
    return {
        "member": {
            "id": member.id,
            "name": member.name,
            "relation": member.relation or "家庭成员",
            "gender": {"male": "男", "female": "女"}.get(member.gender or "", member.gender or "—"),
            "age": _age(member.birth_date, today),
            "birth_date": member.birth_date.isoformat() if member.birth_date else None,
            "allergies": member.allergies or "档案中无记录",
            "chronic": [t[0] for t in chronic if t[0]],
            "surgery": [s.name for s in surgeries if s.name],
        },
        "default_date": (today + timedelta(days=7)).isoformat(),
        "purpose_candidates": _build_purpose(metrics, findings, due, latest_report_date),
        "purpose_basis": {
            "latest_report_date": latest_report_date,
            "latest_report_id": reports[0].id if reports else None,
            "abnormal": [{"name": m["name"], "val": m["val"], "unit": m["unit"], "date": m["date"], "report_id": m["report_id"]} for m in metrics[:5]],
            "reminders": [{"text": d["text"], "due": d["due"]} for d in due[:5]],
            "findings": [f["name"] for f in findings if len(f["name"]) <= 18 and "(1.0)" not in f["name"]][:5],
        },
        "due": due,
        "metrics": metrics,
        "findings": findings,
        "reports": [{
            "id": r.id,
            "name": r.original_name,
            "date": r.report_date.isoformat() if r.report_date else "",
            "hospital": r.hospital or "—",
            "pages": r.page_count or 0,
        } for r in reports],
        "meds": meds,
        "questions": _build_questions(metrics, findings, due, meds),
    }
