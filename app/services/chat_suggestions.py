"""v5.24 智能医生「推荐问题」动态生成。

用户反馈：问医生页空态的推荐问题（最近一次体检有什么异常？我的尿酸变化怎么样？…）
是写死的，家庭成员信息变更后不会更新。这里改为根据当前档案实时生成——
相当于智能医生的「知识库」随成员/体检/异常/提醒变化而更新。

规则（全部来自本机真实数据，保证可答、可溯源）：
  1. 有异常指标 → 先问该成员最近异常的指标：「{成员}的{item}最近怎么样？」；
  2. 有多个成员的数値指标 → 问趋势变化：「{指标}最近有什么变化？」；
  3. 儿童成员（<12 岁）→ 问生长曲线：「{孩子}最近的身高体重长得怎么样？」；
  4. 有慢性病/过敏史 → 针对慢病/过敏问：「{成员}有{慢病}，平时要注意什么？」；
  5. 有需要复查的提醒 → 「{事项}该什么时候复查？」；
  6. 兜底通用问题（与旧版文案保持一致）。

返回最多 4 条，去重；成员姓名只在「成员级」问题里使用，通用问题不点名。
"""

from __future__ import annotations

from datetime import date

from sqlalchemy.orm import Session

from ..models import HealthRecord, Member, Observation, Reminder

# 兜底：没有可依据的数据时，保留原来的通用建议
_FALLBACK = [
    "最近一次体检有什么异常？",
    "我的尿酸变化怎么样？",
    "体重超了该怎么减？",
    "复查该挂什么科？",
]


def _age_months(birth: date | None, today: date) -> int | None:
    if birth is None:
        return None
    return (today.year - birth.year) * 12 + (today.month - birth.month)


def build_suggested_questions(db: Session, limit: int = 4) -> dict:
    """按当前档案生成推荐问题，返回 {questions: [...], version: ...}。

    version 取「成员数 + 指标数 + 异常数 + 提醒数 + 最新记录时间」的哈希，前端据此判断是否重取。
    """
    today = date.today()
    members = db.query(Member).filter(Member.archived.is_(False)).order_by(Member.id).all()
    if not members:
        return {"questions": _FALLBACK, "version": "empty"}
    name_of = {m.id: m.name for m in members}

    obs = (
        db.query(Observation)
        .filter(Observation.superseded_by_id.is_(None))
        .order_by(Observation.measured_at.desc())
        .all()
    )
    reminders = (
        db.query(Reminder)
        .filter(Reminder.status == "open")
        .order_by(Reminder.due_date.asc().nullsfirst(), Reminder.id.asc())
        .all()
    )

    questions: list[str] = []

    def add(q: str) -> None:
        q = q.strip()
        if q and q not in questions and len(questions) < limit:
            questions.append(q)

    # ① 最近一次异常（每成员取最近一条 high/low）
    latest_abn: dict[int, Observation] = {}
    for o in obs:
        if o.flag in ("high", "low") and o.member_id not in latest_abn:
            latest_abn[o.member_id] = o
    for mid, o in list(latest_abn.items())[:2]:
        nm = name_of.get(mid, "")
        if nm:
            state = "偏高" if o.flag == "high" else "偏低"
            add(f"{nm}的{o.item_name}{state}，最近怎么样？")

    # ② 指标变化（优先常见趋势指标，取有 ≥2 个日期的）
    by_code: dict[str, set] = {}
    for o in obs:
        by_code.setdefault(o.item_code, set()).add(o.measured_at)
    trend_items = [c for c, ds in sorted(by_code.items()) if len(ds) >= 2]
    prefer = ["UA", "GLU", "LDL_C", "WEIGHT", "HEIGHT", "HEAD_CIRC", "BP_SYS", "ALT"]
    picked = next((c for c in prefer if c in trend_items), None)
    if picked:
        label = next((o.item_name for o in obs if o.item_code == picked), picked)
        add(f"{label}最近有什么变化？")

    # ③ 儿童生长曲线
    child = next((m for m in members if (am := _age_months(m.birth_date, today)) is not None and am < 144), None)
    if child is not None and any(c in by_code for c in ("HEIGHT", "WEIGHT", "HEAD_CIRC")):
        add(f"{child.name}最近的身高体重长得怎么样？")

    # ④ 慢性病 / 过敏史（v0.3.0 方案 C：慢性病 = 健康记录 kind=chronic，不再读 members.chronic_conditions）
    chronic_rows = (
        db.query(HealthRecord)
        .filter(HealthRecord.kind == "chronic", HealthRecord.member_id.in_([m.id for m in members]))
        .order_by(HealthRecord.id)
        .all()
    )
    for rec in chronic_rows:
        owner = next((m for m in members if m.id == rec.member_id), None)
        name = (rec.title or "").strip()
        if owner is not None and name:
            add(f"{owner.name}有{name.split('、')[0].split(',')[0].strip()}，平时要注意什么？")
            break
    for m in members:
        if m.allergies:
            add(f"{m.name}对{m.allergies.split('、')[0].split(',')[0].strip()}过敏，饮食和用药要注意什么？")
            break

    # ⑤ 待办复查提醒
    for r in reminders:
        text = (r.content or "").strip()
        if not text:
            continue
        # 提醒内容可能是一整句很长的话（如「血清高密度脂蛋白胆固醇结果0.97mmol/L，建议复查」）
        # → 取第一段并去掉检查结果/建议等尾巴，拼成自然的「X 什么时候复查？」
        short = text.split("，")[0].split(",")[0].strip()
        for tail in ("结果", "数值", "偏高", "偏低"):
            if tail in short:
                short = short.split(tail)[0].strip()
                break
        short = short[:20].strip() or text[:20]
        if "复查" in short or "检查" in short or "随访" in short:
            add(f"{short}，什么时候查？")
        else:
            add(f"{short}，什么时候复查？")
        break

    # ⑥ 兜底补足
    for q in _FALLBACK:
        add(q)

    latest = max((o.measured_at for o in obs if o.measured_at), default=None)
    sig = "|".join(
        f"{m.name}:{'、'.join(r.title for r in chronic_rows if r.member_id == m.id)}:{m.allergies}"
        for m in members
    )
    version = f"m{len(members)}-o{len(obs)}-a{len(latest_abn)}-r{len(reminders)}-{latest.isoformat() if latest else 'x'}-{hash(sig) & 0xffff:04x}"
    return {"questions": questions, "version": version}
