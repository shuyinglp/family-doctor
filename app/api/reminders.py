from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import ChatMessage, Member, Observation, Reminder, Report, ReportFinding
from ..schemas import (
    ReminderAutoOut,
    ReminderBatchCreate,
    ReminderCreate,
    ReminderOut,
    ReminderPageOut,
    ReminderUpdate,
)

router = APIRouter(prefix="/reminders", tags=["reminders"])


def _pretty_ref(ref_text: str | None) -> str:
    """参考区间展示规整：'9--50' → '9–50'；'60~100' → '60–100'；'18.5~23.9' → '18.5–23.9'。

    只做展示层的连接符统一（保留原有区间数值），不改 Observation 里的原值。
    """
    from ..services.attention import pretty_ref

    return pretty_ref(ref_text)


def _due_state_of(rem: Reminder, today: date | None = None) -> tuple[str, int | None, int]:
    """提醒的到期状态：overdue / soon(7 天内) / normal / done。

    返回 (due_state, days_left, overdue_days)。已完成的 days_left=None。
    """
    today = today or date.today()
    if rem.status != "open":
        if rem.status == "done":
            return "done", None, 0
        return "cancelled", None, 0
    days = (rem.due_date - today).days
    if days < 0:
        return "overdue", days, -days
    if days <= 7:
        return "soon", days, 0
    return "normal", days, 0


def _due_presentation(due_state: str, days_left: int | None, overdue_days: int) -> tuple[str, str, str]:
    """到期展示三件套（全部由后端按同一「今天」算好，前端不再用 new Date() 重算）：

    - due_class：圆点/文字颜色类名（overdue=neg / soon 或 7 天内=warn / 其他=accent / done=done / cancelled=muted）
    - due_text：文案（已逾期 N 天 / 今天到期 / 还有 N 天）
    - due_class_text：文字类名（due-neg / due-warn / due-normal / due-done / due-muted）
    """
    if due_state == "done":
        return "done", "已完成", "due-done"
    if due_state == "cancelled":
        return "muted", "已取消", "due-muted"
    if due_state == "overdue":
        return "neg", f"已逾期 {overdue_days} 天", "due-neg"
    days = days_left or 0
    if days == 0:
        return "warn", "今天到期", "due-warn"
    if days <= 7:
        return "warn", f"还有 {days} 天", "due-warn"
    if days <= 14:
        return "warn", f"还有 {days} 天", "due-warn"
    return "accent", f"还有 {days} 天", "due-normal"


def _reminder_row(db: Session, rem: Reminder, member_names: dict[int, str], obs_cache: dict[int, Observation],
                  report_dates: dict[int, date | None], today: date,
                  report_cache: dict[int, Report | None] | None = None) -> dict:
    """把一条 Reminder 组装成表格行（含来源 / 复查结果 / 到期状态，全部后端算好）。"""
    due_state, days_left, overdue_days = _due_state_of(rem, today)
    due_class, due_text, due_class_text = _due_presentation(due_state, days_left, overdue_days)
    report_cache = report_cache if report_cache is not None else {}
    # 来源：指标信息（来源指标） + 报告信息（日期 / 类型），供前端拼「2026-10-08 体检 / 空腹血糖 6.8 ↑ 参考 3.9–6.1」
    src_obs = obs_cache.get(rem.source_observation_id) if rem.source_observation_id else None
    src_report: Report | None = None
    rid = rem.source_report_id
    if rid:
        if rid in report_cache:
            src_report = report_cache[rid]
        else:
            src_report = db.get(Report, rid)
            report_cache[rid] = src_report
    item_code = src_obs.item_code if src_obs is not None else ""
    source = {
        "kind": rem.source_kind or "manual",
        "report_id": rid,
        "observation_id": rem.source_observation_id,
        "message_id": rem.source_message_id,
        "item_code": item_code,
        "baseline_value": rem.baseline_value or "",
        # 来源报告（日期 / 类型，如「2026-10-08 体检」）
        "report_date": src_report.report_date.isoformat() if src_report is not None and src_report.report_date else "",
        "report_type": (src_report.report_type if src_report is not None else "") or "",
        # 来源指标（项目名 / 数值 / 单位 / 参考区间 / 箭头）
        "item_name": (src_obs.item_name if src_obs is not None else "") or "",
        "value_raw": (src_obs.value_raw if src_obs is not None else "") or "",
        "unit": (src_obs.unit if src_obs is not None else "") or "",
        "ref_text": _pretty_ref(src_obs.ref_text if src_obs is not None else ""),
        "flag": (src_obs.flag if src_obs is not None else "") or "",
    }
    # 复查结果
    recheck = None
    if rem.status == "done" and (rem.recheck_observation_id or rem.recheck_report_id or rem.recheck_value):
        recheck = {
            "report_id": rem.recheck_report_id,
            "observation_id": rem.recheck_observation_id,
            "value": rem.recheck_value or "",
            "baseline": rem.baseline_value or "",
        }
    return {
        "id": rem.id,
        "member_id": rem.member_id,
        "member_name": member_names.get(rem.member_id, ""),
        "type": rem.type,
        "due_date": rem.due_date,
        "content": rem.content,
        "status": rem.status,
        "source_message_id": rem.source_message_id,
        "source_kind": rem.source_kind or "manual",
        "source_observation_id": rem.source_observation_id,
        "source_report_id": rem.source_report_id,
        "baseline_value": rem.baseline_value or "",
        "recheck_observation_id": rem.recheck_observation_id,
        "recheck_report_id": rem.recheck_report_id,
        "recheck_value": rem.recheck_value or "",
        "closed_at": rem.closed_at,
        "due_state": due_state,
        "days_left": days_left,
        "overdue_days": overdue_days,
        "due_class": due_class,
        "due_text": due_text,
        "due_class_text": due_class_text,
        "source": source,
        "recheck": recheck,
    }


@router.get("/summary")
def reminders_summary(
    member_id: int | None = None,
    limit: int = 5,
    db: Session = Depends(get_db),
):
    """复查提醒摘要（家庭总览 / 成员主页卡片用）—— 全部由 SQL 完成，前端不截断、不计数。

    返回：
      total      未完成条数（status=open 且 未逾期？见下：open + overdue 合并）—— 未完成 = status=open（不含 done / cancelled）
      overdue    已逾期条数（status=open 且 due_date < 今天）
      soon       即将到期条数（status=open 且 今天 <= due_date <= 今天+7 天）
      pending    按 due_date 升序的前 limit 条未完成提醒
    口径与复查管理页一致（overdue: due<today；soon: 0<=days<=7）。
    """
    from datetime import date as _date, timedelta as _timedelta

    today = _date.today()
    limit = max(1, min(50, limit or 5))

    # 未完成 = status='open'（done / cancelled 都不算）
    base = db.query(Reminder).filter(Reminder.status == "open")
    if member_id is not None:
        base = base.filter(Reminder.member_id == member_id)

    total = base.count()
    overdue = base.filter(Reminder.due_date < today).count()
    soon = base.filter(Reminder.due_date >= today, Reminder.due_date <= today + _timedelta(days=7)).count()

    # 按到期日升序取前 limit 条（SQL ORDER BY + LIMIT，不在前端截取）
    page_rows = base.order_by(Reminder.due_date.asc(), Reminder.id.asc()).limit(limit).all()

    members = db.query(Member).all()
    member_names = {m.id: m.name for m in members}
    obs_ids = [r.source_observation_id for r in page_rows if r.source_observation_id]
    obs_cache: dict[int, Observation] = {}
    if obs_ids:
        for o in db.query(Observation).filter(Observation.id.in_(obs_ids)).all():
            obs_cache[o.id] = o
    report_dates: dict[int, _date | None] = {}
    report_cache: dict[int, Report | None] = {}
    items = [_reminder_row(db, r, member_names, obs_cache, report_dates, today, report_cache) for r in page_rows]

    return {
        "total": total,
        "overdue": overdue,
        "soon": soon,
        "items": items,
    }


@router.get("", response_model=ReminderPageOut)
def list_reminders(
    member_id: int | None = None,
    tab: str = "all",
    q: str = "",
    page: int = 1,
    page_size: int = 8,
    db: Session = Depends(get_db),
):
    """复查管理列表（v0.3.7）：服务端筛选 + 排序 + 分页 + 各 Tab 计数。

    tab: all / overdue / soon / open / done / cancelled（已取消是独立状态，不并入已完成）
    """
    today = date.today()
    if tab not in ("all", "overdue", "soon", "open", "done", "cancelled"):
        tab = "all"
    page = max(1, page or 1)
    page_size = page_size if page_size in (8, 20, 50) else 8

    members = db.query(Member).all()
    member_names = {m.id: m.name for m in members}

    # 候选集（member 过滤 + 关键词过滤），计数与分页都在这批上算
    ql = (q or "").strip().lower()
    rows = db.query(Reminder)
    if member_id is not None:
        rows = rows.filter(Reminder.member_id == member_id)
    all_reminders = rows.all()

    def match_tab(rem: Reminder, t: str) -> bool:
        st, _dl, _od = _due_state_of(rem, today)
        if t == "all":
            return True
        if t == "overdue":
            return st == "overdue"
        if t == "soon":
            return st == "soon"
        if t == "open":
            return st == "normal"
        if t == "done":
            # 已完成只含 status=done；已取消是独立状态（tab=cancelled），不再并入
            return st == "done"
        if t == "cancelled":
            return st == "cancelled"
        return True

    if ql:
        def match_q(rem: Reminder) -> bool:
            hay = [member_names.get(rem.member_id, ""), rem.content or "", rem.content, rem.type or ""]
            return any(ql in str(x).lower() for x in hay)
        filtered = [r for r in all_reminders if match_q(r)]
    else:
        filtered = all_reminders

    counts = {
        "all": len(filtered),
        "overdue": sum(1 for r in filtered if match_tab(r, "overdue")),
        "soon": sum(1 for r in filtered if match_tab(r, "soon")),
        "open": sum(1 for r in filtered if match_tab(r, "open")),
        "done": sum(1 for r in filtered if match_tab(r, "done")),
        "cancelled": sum(1 for r in filtered if match_tab(r, "cancelled")),
    }

    tab_rows = [r for r in filtered if match_tab(r, tab)]

    # 排序：未完成按到期日升序；已完成/已取消按到期日倒序（服务端排序）
    def sort_key(rem: Reminder):
        st, _dl, _od = _due_state_of(rem, today)
        done = 1 if st in ("done", "cancelled") else 0
        return (done, rem.due_date.toordinal() * (-1 if done else 1), rem.id)

    tab_rows.sort(key=sort_key)

    total = len(tab_rows)
    pages = max(1, (total + page_size - 1) // page_size)
    page = min(page, pages)
    start = (page - 1) * page_size
    page_rows = tab_rows[start:start + page_size]

    # 批量取来源指标（避免 N+1）
    obs_ids = [r.source_observation_id for r in page_rows if r.source_observation_id]
    obs_cache: dict[int, Observation] = {}
    if obs_ids:
        for o in db.query(Observation).filter(Observation.id.in_(obs_ids)).all():
            obs_cache[o.id] = o
    report_dates: dict[int, date | None] = {}

    report_cache: dict[int, Report | None] = {}
    items = [_reminder_row(db, r, member_names, obs_cache, report_dates, today, report_cache) for r in page_rows]
    return {
        "items": items,
        "total": total,
        "page": page,
        "page_size": page_size,
        "pages": pages,
        "counts": counts,
    }


@router.get("/member-counts")
def reminder_member_counts(db: Session = Depends(get_db)):
    """按成员统计提醒条数（成员管理页「条复查」用；不受分页截断影响）。"""
    from sqlalchemy import func as _func
    rows = (
        db.query(Reminder.member_id, _func.count(Reminder.id))
        .group_by(Reminder.member_id)
        .all()
    )
    return {str(mid): int(cnt) for mid, cnt in rows}


@router.post("", response_model=ReminderOut, status_code=201)
def create_reminder(payload: ReminderCreate, db: Session = Depends(get_db)):
    if db.get(Member, payload.member_id) is None:
        raise HTTPException(status_code=404, detail="成员不存在")
    data = payload.model_dump()
    data["source_kind"] = "manual" if not data.get("source_message_id") else "chat"
    reminder = Reminder(**data)
    db.add(reminder)
    db.commit()
    db.refresh(reminder)
    return reminder


@router.post("/from-message", response_model=list[ReminderOut], status_code=201)
def reminders_from_message(payload: ReminderBatchCreate, db: Session = Depends(get_db)):
    """v5.1：把医生回答里的复查建议一键转成「复查提醒」。

    - 幂等：同一 source_message_id + 同成员 + 同内容 + 同到期日只建一次，重复点击直接返回已有记录；
    - 成员：按姓名匹配（先完全匹配，再「包含」匹配，再 member_id）；都没命中则 422 提示。
    """
    msg = db.get(ChatMessage, payload.message_id)
    if msg is None or msg.role != "assistant":
        raise HTTPException(status_code=404, detail="消息不存在或不是医生回答")
    members = db.query(Member).filter(Member.archived.is_(False)).order_by(Member.id).all()
    if not members:
        raise HTTPException(status_code=422, detail="还没有家庭成员，请先添加成员")
    by_name = {m.name: m for m in members}
    by_id = {m.id: m for m in members}

    def _pick_member(item) -> Member | None:
        name = (item.member_name or "").strip()
        if name in by_name:
            return by_name[name]
        for m in members:
            if name and (name in m.name or m.name in name):
                return m
        if item.member_id and item.member_id in by_id:
            return by_id[item.member_id]
        return None

    result: list[Reminder] = []
    unknown: list[str] = []
    for item in payload.items:
        member = _pick_member(item)
        if member is None:
            unknown.append(item.member_name or str(item.member_id))
            continue
        exists = (
            db.query(Reminder)
            .filter(
                Reminder.source_message_id == payload.message_id,
                Reminder.member_id == member.id,
                Reminder.due_date == item.due_date,
                Reminder.content == item.content,
            )
            .first()
        )
        if exists:
            result.append(exists)
            continue
        reminder = Reminder(
            member_id=member.id, type=item.type or "复查", due_date=item.due_date,
            content=item.content, status="open", source_message_id=payload.message_id,
            source_kind="chat",
        )
        db.add(reminder)
        result.append(reminder)
    db.commit()
    for r in result:
        db.refresh(r)
    if not result:
        raise HTTPException(status_code=422, detail=f"成员不存在：{'、'.join(unknown)}")
    return result


@router.post("/auto", response_model=ReminderAutoOut)
def auto_reminders(member_id: int, db: Session = Depends(get_db)):
    """按异常生成复查提醒（v0.3.7 重定口径）。

    - 每个指标只取该成员最新一条（superseded_by_id 为空、measured_at 最大），不再 limit 10 截断；
    - 已有同 item_code 的 open 提醒 → 跳过（不再重复建）；
    - 到期日 = 测量日 + 90 天；若已过期（< 今天）→ 到期日 = 今天（立即复查）；
    - 含非数值发现：report_findings 里 severity in (attention, important) 的也生成一条，到期日 = 报告日 + 90 天；
    - 写来源：source_kind=auto + source_observation_id / source_report_id + baseline_value。
    """
    member = db.get(Member, member_id)
    if member is None:
        raise HTTPException(status_code=404, detail="成员不存在")
    today = date.today()
    created: list[Reminder] = []
    skipped: list[dict] = []

    # 已有 open 提醒的 item_code（用于去重）
    open_reminders = (
        db.query(Reminder)
        .filter(Reminder.member_id == member_id, Reminder.status == "open")
        .all()
    )
    open_codes: set[str] = set()
    for r in open_reminders:
        if r.source_observation_id:
            obs0 = db.get(Observation, r.source_observation_id)
            if obs0 is not None and obs0.item_code:
                open_codes.add(obs0.item_code)

    # ① 数值指标：每个 item_code 取最新一条
    obs_rows = (
        db.query(Observation)
        .filter(Observation.member_id == member_id, Observation.superseded_by_id.is_(None))
        .order_by(Observation.measured_at.desc(), Observation.id.desc())
        .all()
    )
    latest_by_code: dict[str, Observation] = {}
    for o in obs_rows:
        if o.item_code and o.item_code not in latest_by_code:
            latest_by_code[o.item_code] = o

    for code, obs in latest_by_code.items():
        if obs.flag not in ("high", "low", "borderline"):
            continue
        if code in open_codes:
            skipped.append({"item_name": obs.item_name, "reason": "已有未完成提醒"})
            continue
        due = obs.measured_at + timedelta(days=90)
        if due < today:
            due = today
        content = f"{obs.item_name}结果{obs.value_raw}{obs.unit}，建议复查"
        exists = (
            db.query(Reminder)
            .filter(
                Reminder.member_id == member_id,
                Reminder.due_date == due,
                Reminder.content == content,
            )
            .first()
        )
        if exists:
            skipped.append({"item_name": obs.item_name, "reason": "已有未完成提醒"})
            continue
        reminder = Reminder(
            member_id=member_id,
            type="复查",
            due_date=due,
            content=content,
            status="open",
            source_kind="auto",
            source_observation_id=obs.id,
            source_report_id=obs.report_id,
            baseline_value=str(obs.value_raw or ""),
        )
        db.add(reminder)
        created.append(reminder)
        open_codes.add(code)

    # ② 非数值发现（report_findings 的 attention / important）也生成复查
    findings = (
        db.query(ReportFinding)
        .filter(
            ReportFinding.member_id == member_id,
            ReportFinding.severity.in_(["attention", "important"]),
            ReportFinding.kind != "questionnaire",
        )
        .order_by(ReportFinding.id.desc())
        .all()
    )
    seen_finding: set[str] = set()
    for f in findings:
        title = (f.title or "").strip()
        if not title or title in seen_finding:
            continue
        if f.severity not in ("attention", "important"):
            continue
        seen_finding.add(title)
        # 已有同内容的 open 提醒 → 跳过
        if any(title in (r.content or "") for r in open_reminders):
            skipped.append({"item_name": title, "reason": "已有未完成提醒"})
            continue
        rep = db.get(Report, f.report_id) if f.report_id else None
        base_date = (rep.report_date if rep is not None and rep.report_date else None) or today
        due = base_date + timedelta(days=90)
        if due < today:
            due = today
        content = f"{title}复查"
        reminder = Reminder(
            member_id=member_id,
            type="复查",
            due_date=due,
            content=content,
            status="open",
            source_kind="auto",
            source_report_id=f.report_id,
            baseline_value=title,
        )
        db.add(reminder)
        created.append(reminder)
        open_reminders.append(reminder)

    db.commit()
    for reminder in created:
        db.refresh(reminder)
    return {"created": created, "skipped": skipped}


@router.patch("/{reminder_id}", response_model=ReminderOut)
def update_reminder(reminder_id: int, payload: ReminderUpdate, db: Session = Depends(get_db)):
    reminder = db.get(Reminder, reminder_id)
    if reminder is None:
        raise HTTPException(status_code=404, detail="提醒不存在")
    from datetime import datetime as _dt
    for key, value in payload.model_dump(exclude_unset=True).items():
        if value is None:
            continue
        if key == "status":
            if value not in ("open", "done", "cancelled"):
                raise HTTPException(status_code=422, detail="status 只能是 open / done / cancelled")
            reminder.closed_at = _dt.now() if value in ("done", "cancelled") else None
        setattr(reminder, key, value)
    db.commit()
    db.refresh(reminder)
    return reminder


@router.delete("/{reminder_id}", status_code=204)
def delete_reminder(reminder_id: int, db: Session = Depends(get_db)):
    reminder = db.get(Reminder, reminder_id)
    if reminder is None:
        raise HTTPException(status_code=404, detail="提醒不存在")
    db.delete(reminder)
    db.commit()
