"""复查管理闭环：上传复查报告后，按指标自动匹配待复查项并回填复查结果。

规则（v0.3.7）：
- 只看同成员、状态 open 的提醒；
- 数值指标：报告里有同 `item_code` 的 observation（且 measured_at >= 来源报告日期）→ 命中；
- 非数值发现：报告文本/发现（ReportFinding 的 title/detail）里出现该发现的关键词 → 命中；
- 命中 → 回填 recheck_observation_id / recheck_report_id / recheck_value，status=done，closed_at=now；
- 一次报告可命中多条提醒；一份复查可上传多份报告（每份都跑一遍匹配）。
"""

from __future__ import annotations

import re
from datetime import date, datetime

from sqlalchemy.orm import Session

from ..models import Observation, Reminder, Report, ReportFinding
from .values import item_code_for

# 提醒 content 里「结果 xxx」前缀（自动生成时拼的），匹配时去掉，只留指标名
_AUTO_CONTENT_RE = re.compile(r"结果.*$")


def _reminder_item_text(rem: Reminder) -> str:
    """从提醒里取「指标/发现名」文本：优先 content，其次 type。"""
    text = (rem.content or "").strip()
    if not text:
        return (rem.type or "").strip()
    # 「空腹血糖结果6.8mmol/L，建议复查」→ 空腹血糖
    text = _AUTO_CONTENT_RE.sub("", text).strip()
    text = text.replace("建议复查", "").strip()
    return text


def _keywords_of(text: str) -> list[str]:
    """把提醒文本拆成匹配关键词：整串 + 去掉常见后缀的短串。"""
    t = (text or "").strip()
    if not t:
        return []
    out = [t]
    # 去掉「复查 / 复诊 / 进一步检查」等尾巴
    for suffix in ("复查", "复诊", "进一步检查", "检查", "随访"):
        if t.endswith(suffix) and len(t) > len(suffix) + 1:
            out.append(t[: -len(suffix)].strip())
    # 去重保序
    seen: set[str] = set()
    res: list[str] = []
    for k in out:
        if k and k not in seen:
            seen.add(k)
            res.append(k)
    return res


def _report_text(db: Session, report: Report) -> str:
    parts: list[str] = []
    if report.original_name:
        parts.append(report.original_name)
    for f in db.query(ReportFinding).filter(ReportFinding.report_id == report.id).all():
        if f.title:
            parts.append(f.title)
        if f.detail:
            parts.append(f.detail)
    return " ".join(parts)


def match_reminder_by_report(db: Session, report_id: int) -> dict:
    """报告入库（indexed）后调用：对同成员的 open 提醒做匹配并回填。

    返回 {"matched": [...], "unmatched": [...]}，每个元素含 reminder_id / content / value 等。
    """
    report = db.get(Report, report_id)
    if report is None or report.parse_status == "failed":
        return {"matched": [], "unmatched": []}

    reminders = (
        db.query(Reminder)
        .filter(Reminder.member_id == report.member_id, Reminder.status == "open")
        .order_by(Reminder.due_date.asc(), Reminder.id.asc())
        .all()
    )
    if not reminders:
        return {"matched": [], "unmatched": []}

    # 本报告入库的指标（按 item_code 建索引）
    obs_rows = (
        db.query(Observation)
        .filter(Observation.report_id == report.id, Observation.member_id == report.member_id)
        .all()
    )
    obs_by_code: dict[str, Observation] = {}
    for o in obs_rows:
        if not o.item_code:
            continue
        cur = obs_by_code.get(o.item_code)
        if cur is None or (o.measured_at or date.min) > (cur.measured_at or date.min):
            obs_by_code[o.item_code] = o
    report_text = _report_text(db, report)

    matched: list[dict] = []
    unmatched: list[dict] = []
    for rem in reminders:
        # 1) 来源指标：优先用 source_observation 的 item_code
        target_code = ""
        if rem.source_observation_id:
            src_obs = db.get(Observation, rem.source_observation_id)
            if src_obs is not None:
                target_code = src_obs.item_code or ""
        item_text = _reminder_item_text(rem)
        if not target_code and item_text:
            target_code = item_code_for(item_text)

        hit_obs: Observation | None = None
        if target_code and target_code != "OTHER" and target_code in obs_by_code:
            hit_obs = obs_by_code[target_code]

        # 2) 非数值发现：报告文本里出现发现关键词
        hit_text = ""
        if hit_obs is None:
            kws = _keywords_of(item_text)
            for kw in kws:
                if kw and kw in report_text:
                    hit_text = kw
                    break

        if hit_obs is None and not hit_text:
            unmatched.append({"reminder_id": rem.id, "content": rem.content or rem.type})
            continue

        now = datetime.now()
        if hit_obs is not None:
            rem.recheck_observation_id = hit_obs.id
            rem.recheck_value = str(hit_obs.value_raw or "")
        else:
            rem.recheck_value = hit_text
        rem.recheck_report_id = report.id
        rem.status = "done"
        rem.closed_at = now
        matched.append({
            "reminder_id": rem.id,
            "content": rem.content or rem.type,
            "value": rem.recheck_value,
            "item_code": target_code,
        })

    if matched:
        db.commit()
    return {"matched": matched, "unmatched": unmatched}
