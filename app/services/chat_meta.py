"""v5.1 对话回答的结构化增强：复查提醒建议、新报告识别、来源引用。

设计：
- 医生回答的结构化字段（reminders / need_ingest / sources）落库在 chat_messages.meta_json，
  前端据此渲染「加入复查提醒」「导入到档案」「依据」等动作按钮。
- 模型没给全（或降级到本地兜底回答）时，用保守的文本解析兜底：
  - 复查建议：从回答里找含「复查/随访/复诊」的分句，提取「X 个月复查 Y」，按成员拆分；
  - 新报告：附件文字里含报告特征关键词，或回答明确说「还没有导入档案/未导入」。
- 引用来源：把回答里的明文日期（YYYY-MM-DD / YYYY年M月D日）与日期 + 指标名，
  匹配回本次上下文里的 evidence（报告/成员/指标/日期）；匹配不到的丢弃，不编造。
"""

from __future__ import annotations

import re
from datetime import date, timedelta

# ── 复查间隔 ────────────────────────────────────────────────────────────

_RANGE_INT = re.compile(r"(\d+)\s*(?:[~～\-—到至]|(?<=[~～\-—到至]))\s*(\d+)\s*(个月|月|年|周|星期|天)")
_LIST_NO_RE = re.compile(r"^\s*(?:\d+\s*[.、)）]|[（(]\s*\d+\s*[)）]|[①-⑳])\s*")


def _parse_interval(text: str) -> tuple[int, int] | None:
    """在文本里找复查间隔，返回 (最小月数, 最大月数)；「周/天」按 4.3 周≈1 月、30 天≈1 月折算。"""
    if not text:
        return None
    m = _RANGE_INT.search(text)
    if m:
        lo, hi = int(m.group(1)), int(m.group(2))
        unit = m.group(3)
        if unit in ("个月", "月"):
            return lo, hi
        if unit == "年":
            return lo * 12, hi * 12
        if unit in ("周", "星期"):
            return max(1, round(lo / 4.3)), max(1, round(hi / 4.3))
        if unit == "天":
            return 0, 1
    for pat, months in (
        (re.compile(r"(\d+)\s*个\s*月"), None),
        (re.compile(r"(\d+)\s*年"), 12),
        (re.compile(r"(\d+)\s*(?:周|星期)"), 0.23),
        (re.compile(r"(\d+)\s*天"), 0.1),
        (re.compile(r"每\s*年|每年|一年一次|年度"), 12),
        (re.compile(r"每\s*半年|半年一次"), 6),
        (re.compile(r"半\s*年"), 6),
        (re.compile(r"每\s*(?:三个月|季度)|每季度"), 3),
        (re.compile(r"每\s*个?\s*月"), 1),
    ):
        m = pat.search(text)
        if not m:
            continue
        if months is not None:
            n = m.group(1) if m.groups() else 1
            try:
                v = int(n) * months
            except (TypeError, ValueError):
                v = months
            v = max(1, round(v))
            return v, v
        v = int(m.group(1))
        return v, v
    return None


def _pick_interval(lo: int, hi: int) -> tuple[int, str]:
    """从区间选一个到期天数：优先取上限（保守，避免过早复查），返回 (天数, 区间说明)。"""
    top = max(hi, lo, 1)
    days = max(1, int(round(top * 30.44)))
    if lo <= 0:
        text = "1 个月内"
    elif lo == hi:
        text = f"{lo} 个月"
    else:
        text = f"{lo}~{hi} 个月"
    return days, text


_REVIEW_WORDS = ("复查", "随访", "复诊", "随诊", "复检", "再查", "再复查")
_CONDITION_WORDS = ("若", "如果", "如有异常", "必要时", "异常时", "出现", "伴有", "一旦", "如症状", "如果出现")
_ITEM_TRIM_RE = re.compile(r"^(?:建议|可以|可在|可|需要|应该|别忘了|记得|以及|并且|同时|另外|最好|请|定期|按时|择期|再|最好先|可考虑)\s*")
_SPLIT_RE = re.compile(r"[，,；;。！!？?\n]+")


def _strip_member_prefix(line: str, member_names: list[str]) -> tuple[str, str | None]:
    """行首点名（「张三建议…」「张三的…」「张三：…」）→ 返回 (去掉点名后的文本, 成员名)。"""
    for name in sorted([n for n in member_names if n], key=len, reverse=True):
        if not line.startswith(name):
            continue
        rest = line[len(name):]
        if rest[:1] in ("的", "：", ":", "，", ",", " ", "（", "(", "、"):
            return rest.lstrip("的：:，, （(、 "), name
        if rest.startswith(("建议", "可以", "需要", "应", "要", "最好", "别忘")):
            return rest, name
    return line, None


def _clean_item(piece: str) -> str:
    s = _ITEM_TRIM_RE.sub("", piece).strip("：:，, ")
    s = re.sub(r"[*_`]", "", s).strip()
    s = s.rstrip("。；;，, ")
    if len(s) > 120:
        s = s[:118] + "…"
    return s


def parse_review_suggestions(answer: str, member_names: list[str], default_member: str = "",
                             today: date | None = None) -> list[dict]:
    """从回答里提取「复查建议」→ [{member, type, due_date, interval, content}]（保守解析）。"""
    if not answer:
        return []
    base = today or date.today()
    text = re.sub(r"[*_`#]", "", answer)
    out: list[dict] = []
    seen: set[tuple[str, str]] = set()
    for raw in text.splitlines():
        line = _LIST_NO_RE.sub("", raw.strip()).strip().lstrip("•*-—· ").strip()
        if len(line) < 6 or not any(w in line for w in _REVIEW_WORDS):
            continue
        line, named = _strip_member_prefix(line, member_names)
        pieces = [p.strip() for p in _SPLIT_RE.split(line) if p.strip()]
        # 合并「6 个月后复查，胸部 CT」这类：前一分句带间隔与复查词、后一分句是检查项目且自身没有复查词
        merged: list[str] = []
        skip_next = False
        for i, p in enumerate(pieces):
            if skip_next:
                skip_next = False
                continue
            if (i + 1 < len(pieces) and any(w in p for w in _REVIEW_WORDS) and _parse_interval(p) is not None
                    and not any(w in pieces[i + 1] for w in _REVIEW_WORDS) and len(pieces[i + 1]) <= 24):
                merged.append(p + "，" + pieces[i + 1])
                skip_next = True
            else:
                merged.append(p)
        pieces = merged
        for idx, piece in enumerate(pieces):
            if not any(w in piece for w in _REVIEW_WORDS) or len(piece) < 5:
                continue
            if any(w in piece for w in ("复查结果", "复查报告", "复查过", "复查了", "复查时告诉")):
                # 「复查结果/复查报告」等是在陈述已发生的事，不是复查建议，跳过（除非带明确间隔）
                if _parse_interval(piece) is None:
                    continue
            if _parse_interval(piece) is None and any(w in piece for w in _CONDITION_WORDS):
                # 「如果出现胸痛…不要等复查」是就医提示，不是复查计划，跳过
                continue
            # 间隔可能在前一个分句（「建议 6 个月后复查，胸部 CT」）或本/后分句
            ctx = piece
            interval = _parse_interval(ctx)
            if interval is None and idx > 0 and _parse_interval(pieces[idx - 1]) is not None and len(pieces[idx - 1]) <= 24:
                # 「6 个月后复查，胸部 CT」：间隔在前一个分句、内容在本分句，合并成一条
                if any(w in piece for w in _REVIEW_WORDS):
                    pass
                else:
                    ctx = pieces[idx - 1] + "，" + piece
                    interval = _parse_interval(ctx)
            if interval is None and idx + 1 < len(pieces):
                interval = _parse_interval(pieces[idx + 1]) if len(pieces[idx + 1]) <= 24 else None
            if interval is None:
                continue
            lo, hi = interval
            days, interval_text = _pick_interval(lo, hi)
            content = _clean_item(piece)
            if len(content) < 4:
                continue
            member = named or default_member
            key = (member, content)
            if key in seen:
                continue
            seen.add(key)
            out.append({
                "member": member,
                "type": "复查",
                "due_date": (base + timedelta(days=days)).isoformat(),
                "interval": interval_text,
                "content": content,
            })
    return out[:6]


# ── 新报告识别 ──────────────────────────────────────────────────────────

_REPORT_KEYWORDS = (
    "体检报告", "检验报告", "检查报告", "化验单", "化验报告", "检验单", "检查单",
    "报告单", "影像学", "诊断意见", "检查所见", "主检", "总检", "参考区间",
    "项目名称", "检验项目", "CT平扫", "超声提示", "心电图", "出院小结", "门诊病历",
)
_ALREADY_WORDS = ("已导入", "导入过", "已经导入", "档案中已有", "已经收录", "已在档案", "入库过")
_NOT_YET_WORDS = ("还没有导入", "未导入", "尚未导入", "没有导入", "不在档案", "没有入库", "可能还没有", "可以导入", "要不要导入", "要导入", "帮你导入", "直接导入")


def detect_need_ingest(answer: str, attachment_text: str) -> bool:
    """附件是否像一份「还没导入档案的新报告」。"""
    if not attachment_text:
        return False
    ans = answer or ""
    if any(w in ans for w in _ALREADY_WORDS):
        return False
    if any(w in ans for w in _NOT_YET_WORDS):
        return True
    return sum(1 for k in _REPORT_KEYWORDS if k in attachment_text) >= 2


# ── 来源引用 ────────────────────────────────────────────────────────────

_DATE_RE = re.compile(r"(20\d{2})\s*(?:年|[-/.])\s*(\d{1,2})\s*(?:月|[-/.])\s*(\d{1,2})\s*日?")


def _norm_dates(text: str) -> list[tuple[str, int]]:
    out = []
    for m in _DATE_RE.finditer(text or ""):
        try:
            out.append((date(int(m.group(1)), int(m.group(2)), int(m.group(3))).isoformat(), m.start()))
        except ValueError:
            continue
    return out


def build_sources(answer: str, context: dict, db=None) -> list[dict]:
    """从回答的明文日期/指标名里找出对应的档案记录，返回可溯源小字列表。"""
    answer = answer or ""
    evidence = context.get("evidence") or []
    if not evidence:
        return []
    by_date: dict[str, list[dict]] = {}
    for ev in evidence:
        by_date.setdefault(str(ev.get("date") or ""), []).append(ev)

    picked: dict[tuple, dict] = {}

    def add(ev: dict) -> None:
        item = ev.get("item_name") or ""
        key = (ev.get("report_id"), ev.get("date"), item)
        if key in picked:
            return
        picked[key] = {
            "date": ev.get("date"),
            "member_id": ev.get("member_id"),
            "report_id": ev.get("report_id"),
            "item": item,
            "value": ev.get("value"),
            "unit": ev.get("unit"),
            "flag": ev.get("flag"),
        }

    # 1) 回答里出现的日期：匹配该日期下被提到的指标；没提指标则取该日期最值得关注的 ≤3 条
    for d, _pos in _norm_dates(answer):
        evs = by_date.get(d) or []
        if not evs:
            continue
        mentioned = [e for e in evs if e.get("item_name") and str(e["item_name"]) in answer]
        if mentioned:
            for e in mentioned[:4]:
                add(e)
        else:
            abn = [e for e in evs if e.get("flag") in ("high", "low")]
            for e in (abn or evs)[:3]:
                add(e)
    # 2) 回答没写日期但点名了指标：匹配最近一条（evidence 按 measured_at 升序→取最后出现的）
    if not picked:
        latest: dict[tuple, dict] = {}
        for ev in evidence:
            name = str(ev.get("item_name") or "")
            if name and name in answer:
                latest[(ev.get("report_id"), ev.get("date"), name)] = ev
        for ev in list(latest.values())[-4:]:
            add(ev)

    out = list(picked.values())[:6]
    if db is not None and out:
        ids = {s["member_id"] for s in out if s.get("member_id") is not None}
        if ids:
            from ..models import Member

            name_map = {m.id: m.name for m in db.query(Member).filter(Member.id.in_(list(ids))).all()}
            for s in out:
                s["member"] = name_map.get(s.get("member_id"), "")
        for s in out:
            s.pop("member_id", None)
            s["member"] = s.get("member") or ""
    return out


def normalize_model_reminders(raw, name_map: dict[str, str], member_names: list[str], default_member: str = "",
                              today: date | None = None, fallback_text: str = "") -> list[dict]:
    """模型返回的 reminders: [{"member","content","interval_months"}] → 统一结构。

    模型返回格式不规范时（如把内容塞成字符串），回退到文本解析 fallback_text。
    """
    base = today or date.today()
    out: list[dict] = []
    if isinstance(raw, list):
        for item in raw[:6]:
            if not isinstance(item, dict):
                continue
            content = str(item.get("content") or "").strip()
            if len(content) < 3:
                continue
            raw_member = str(item.get("member") or "").strip()
            if any(raw_member.startswith(k) for k in ("成员", "所有人", "全家", "全家成员", "未知")):
                raw_member = ""
            member = name_map.get(raw_member, raw_member)
            if not member:
                member = default_member
            interval = item.get("interval_months")
            days = 0
            interval_text = ""
            if isinstance(interval, (int, float)) and interval > 0:
                days = max(1, int(round(float(interval) * 30.44)))
                interval_text = f"{int(interval)} 个月" if float(interval) == int(interval) else f"{interval} 个月"
            else:
                parsed = _parse_interval(content)
                if parsed:
                    days, interval_text = _pick_interval(*parsed)
            if days <= 0:
                continue
            out.append({
                "member": member,
                "type": "复查",
                "due_date": (base + timedelta(days=days)).isoformat(),
                "interval": interval_text,
                "content": content[:120],
            })
    if not out and fallback_text:
        return parse_review_suggestions(fallback_text, member_names, default_member, today=base)
    # 模型没给 member 的，尝试从 content 里点名成员
    for item in out:
        if item["member"] == default_member:
            for name in sorted(member_names, key=len, reverse=True):
                if name and name in item["content"]:
                    item["member"] = name
                    break
    # 仍然对不上真实成员的（空/代称/未知/全家）→ 归到 default_member（问题点名的人或当前选中成员），兜底第一个成员
    fallback_member = default_member or (member_names[0] if member_names else "")
    for item in out:
        if item["member"] not in member_names:
            item["member"] = fallback_member
    # content 里带着成员名前缀（「张三：复查…」）→ 去掉，避免提醒清单里重复
    for item in out:
        c = item["content"]
        for name in sorted(member_names, key=len, reverse=True):
            if name and c.startswith(name) and c[len(name):len(name)+1] in ("：", ":", "的", " ", "，", ","):
                item["content"] = c[len(name):].lstrip("：:的 ，,")
                break
    return out
