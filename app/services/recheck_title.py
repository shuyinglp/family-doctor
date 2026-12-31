"""复查报告的标题归类（v0.3.7）。

一次复查含多个项目时，按报告里的主要内容（指标大类 / 器官归类）提炼一个标题，
如「血常规复查」「肝功能复查」「泌尿系统复查」；两类都很多时写「血常规 · 肝功能 复查」。
复用人体画像的 ORGAN_RULES（app/services/profile_extract.py），不另起一套规则。
"""

from __future__ import annotations

from collections import Counter

from sqlalchemy.orm import Session

from ..models import Observation, Report, ReportFinding
from .profile_extract import ORGAN_RULES

# 器官 → 展示用标题关键词（与人体画像的器官名对齐）
ORGAN_DISPLAY: dict[str, str] = {
    "眼": "眼科",
    "耳鼻喉": "耳鼻喉",
    "口腔": "口腔",
    "甲状腺": "甲状腺",
    "胸腔/肺": "胸部",
    "心脏": "心脏",
    "肝": "肝功能",
    "胆": "胆",
    "胰": "胰",
    "脾": "脾",
    "肾": "泌尿系统",
    "胃肠": "胃肠",
    "脊柱/颈椎": "脊柱",
    "泌尿/前列腺": "泌尿系统",
    "头颈/血管": "血管",
    "内分泌/代谢": "代谢",
    "血液": "血常规",
    "肿瘤标志物": "肿瘤标志物",
    "一般检查": "一般检查",
}

# 指标大类（category_for）→ 展示名
CATEGORY_DISPLAY: dict[str, str] = {
    "血常规": "血常规",
    "生化": "生化",
    "甲功": "甲状腺",
    "肿瘤标志物": "肿瘤标志物",
    "血流变": "血流变",
    "尿液": "尿液",
    "一般检查": "一般检查",
    "其他": "其他",
}

# 命中两类（双关键词）时的阈值：两类都 >= 该数量才写「A · B 复查」
DUAL_MIN = 3


def _organ_of_text(text: str) -> str:
    """按 ORGAN_RULES 的关键词把一段文本归到器官（长词优先）。"""
    t = (text or "").strip()
    if not t:
        return ""
    best, best_len = "", 0
    for organ, keywords in ORGAN_RULES:
        for kw in keywords:
            if kw in t and len(kw) > best_len:
                best, best_len = organ, len(kw)
    return best


def recheck_title_for(db: Session, report: Report) -> str:
    """给复查报告提炼标题。

    优先级：报告的指标（Observation.item_name）→ 报告发现（ReportFinding.title）→ 文件名兜底。
    命中最多的一类 → `{类}复查`；两类都 >= DUAL_MIN → `{类A} · {类B} 复查`。
    都没命中 → 用文件名去掉扩展名。
    """
    texts: list[str] = []
    obs_names = [
        r[0]
        for r in db.query(Observation.item_name).filter(Observation.report_id == report.id).all()
    ]
    texts.extend([n for n in obs_names if n])
    if not texts:
        texts.extend(
            f.title or ""
            for f in db.query(ReportFinding).filter(ReportFinding.report_id == report.id).all()
        )
    if not texts:
        base = (report.original_name or "").rsplit(".", 1)[0].strip()
        return f"{base}复查" if base else "复查"

    # 统计每类命中次数
    counter: Counter[str] = Counter()
    for t in texts:
        cat = ""
        try:
            from .values import category_for
            cat = category_for(t)
        except Exception:
            cat = ""
        if cat and cat not in ("其他",):
            counter[CATEGORY_DISPLAY.get(cat, cat)] += 1
            continue
        organ = _organ_of_text(t)
        if organ:
            counter[ORGAN_DISPLAY.get(organ, organ)] += 1

    # 去掉「其他/一般检查」这类兜底类（除非没有别的）
    real = {k: v for k, v in counter.items() if k not in ("其他",)}
    if not real:
        return f"{texts[0][:12]}复查"

    ranked = sorted(real.items(), key=lambda kv: (-kv[1], kv[0]))
    top_name, top_cnt = ranked[0]
    # 两类都很多 → 「A · B 复查」
    if len(ranked) >= 2 and ranked[1][1] >= DUAL_MIN and top_cnt >= DUAL_MIN:
        second_name, _ = ranked[1]
        # 避免两类同名（如都归到「泌尿系统」）
        if second_name != top_name:
            return f"{top_name} · {second_name} 复查"
    return f"{top_name}复查"
