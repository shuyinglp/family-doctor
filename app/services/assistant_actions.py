"""v5.16 智能医生的「可执行动作」：把用户在对话里表达的意图变成真实写操作。

定位：整个系统就是智能家庭医生 Agent —— 所有操作都应可通过对话完成。
模型在 `actions` 数组里输出结构化意图，这里负责**校验 + 执行 + 回执**，
`chat_answer` 把每条回执放进 `meta.actions`，前端在回答下展示（已执行/失败原因）。

支持的动作：
  - save_measurements   口述测量数据 → Observation（复用 _save_measurements）
  - add_reminder        新建复查提醒
  - reminder_status     完成 / 重新打开提醒（按 id，或 member + content 模糊匹配）
  - update_member       修改成员信息（性别/生日/血型/过敏史/慢性病/手术史/关系/备注）
  - add_member          新增家庭成员
  - set_reference_range 调整某指标的参考区间（按 item_code 或中文名 item_name）
  - visit_digest        生成就诊摘要（返回文本给前端展示/去就诊准备页）

安全：未知 type / 缺字段 / 找不到对象 → 记成 ok=False 的 action（附原因），不抛异常；
全部操作都只落在本机 SQLite；模型给的姓名/代称统一解析为真实成员。
"""

from __future__ import annotations

from datetime import date

from sqlalchemy.orm import Session

from ..models import Member, ReferenceRange, Reminder

# 中文指标名 → item_code（参考区间/测量数据共用）
ITEM_NAME_TO_CODE = {
    "体重": "WEIGHT", "身高": "HEIGHT", "头围": "HEAD_CIRC", "空腹血糖": "GLU", "血糖": "GLU",
    "收缩压": "BP_SYS", "舒张压": "BP_DIA", "脉搏": "PULSE", "心率": "PULSE", "血氧": "SPO2",
    "血清尿酸": "UA", "尿酸": "UA", "甘油三酯": "TG", "总胆固醇": "TC", "低密度脂蛋白": "LDL_C",
    "高密度脂蛋白": "HDL_C", "血红蛋白": "HGB", "肌酐": "CREA", "谷丙转氨酶": "ALT",
    "谷草转氨酶": "AST", "促甲状腺激素": "TSH", "糖化血红蛋白": "HBA1C", "体重指数": "BMI",
    "白细胞计数": "WBC", "红细胞计数": "RBC", "血小板计数": "PLT",
}

_GENDER_MAP = {"男": "male", "male": "male", "m": "male", "女": "female", "female": "female", "f": "female"}


def _member_for(db: Session, raw: str, name_map: dict[str, str], member_names: list[str], default: str = "") -> Member | None:
    """把模型给的姓名/代称解析为真实成员（先代称→姓名，再精确，再包含）。"""
    label_to_name = {label: name for name, label in (name_map or {}).items()}
    name = (raw or "").strip()
    name = label_to_name.get(name, name)
    if not name:
        name = default
    members = db.query(Member).all()
    by_name = {m.name: m for m in members}
    if name in by_name:
        return by_name[name]
    for m in members:
        if name and (name in m.name or m.name in name):
            return m
    if len(members) == 1:
        return members[0]
    return None


def _parse_date(raw: str) -> date | None:
    text = str(raw or "").strip()[:10].replace("/", "-").replace(".", "-")
    try:
        return date.fromisoformat(text)
    except ValueError:
        return None


def _date_plus_months(months: int, today: date | None = None) -> str:
    from datetime import timedelta

    base = today or date.today()
    y = base.year + (base.month - 1 + months) // 12
    m = (base.month - 1 + months) % 12 + 1
    d = min(base.day, 28)
    return date(y, m, d).isoformat()


def execute_actions(db: Session, actions: list, *, name_map: dict[str, str], member_names: list[str],
                    default_member: str = "", today: date | None = None) -> list[dict]:
    """执行模型给的 actions，返回回执列表（每次带 ok / type / message，方便前端展示）。"""
    from .ai import _save_measurements

    receipts: list[dict] = []
    if not isinstance(actions, list):
        return receipts
    for raw in actions:
        if not isinstance(raw, dict):
            continue
        typ = str(raw.get("type") or "").strip()
        if not typ:
            continue
        try:
            r = _run_one(db, typ, raw, name_map, member_names, default_member, today or date.today())
        except Exception as exc:  # 单个动作失败不影响其它
            r = {"type": typ, "ok": False, "message": f"执行失败：{str(exc)[:120]}"}
        receipts.append(r)
    return receipts


def _run_one(db: Session, typ: str, raw: dict, name_map: dict[str, str], member_names: list[str],
             default_member: str, today: date) -> dict:
    from .ai import _save_measurements

    if typ == "save_measurements":
        items = raw.get("items")
        if not isinstance(items, list) or not items:
            return {"type": typ, "ok": False, "message": "缺少要录入的数据"}
        out: list[dict] = []
        saved = _save_measurements(db, items, name_map, member_names, default_member, auto_save=True, out=out)
        ok = bool(saved) or any(o.get("already") for o in out)
        names = sorted({o.get("member") for o in out if o.get("member")})
        missing = [o for o in out if not o.get("saved") and o.get("reason")]
        if saved:
            msg = f"已录入 {len(saved)} 条测量数据（{'、'.join(names)}）"
        elif ok:
            msg = "这些数据之前已经录入过了"
        elif missing:
            # 关键：缺日期/缺数值时不瞎填，用「失败原因」提示医生向用户确认
            msg = "缺少必要信息，未录入：" + "；".join(f"{o.get('name')}（{o.get('reason')}）" for o in missing[:3])
        else:
            msg = "没有可录入的有效数据（检查成员/日期/指标名/数值）"
        if saved and missing:
            msg += f"；另有 {len(missing)} 条未录入（" + "；".join(f"{o.get('name')}：{o.get('reason')}" for o in missing[:2]) + "）"
        return {"type": typ, "ok": ok, "message": msg, "items": out, "missing": missing}

    if typ == "set_location":
        # v5.18：「这几次体检是在 XX 医院做的」→ 把该成员手动测量对应日期的生长节点写上 location
        # v5.19：同时兼容「体检报告记录 · 机构」（报告节点的 report.hospital）——用户改了报告机构/体检地点时，
        #   有日期/报告ID → 只改对应报告；没给日期/ID → 该成员全部报告节点都改。
        member = _member_for(db, str(raw.get("member") or ""), name_map, member_names, default_member)
        location = str(raw.get("location") or "").strip()
        if member is None or not location:
            return {"type": typ, "ok": False, "message": "缺少成员或体检机构名称"}
        dates_raw = raw.get("dates")
        dates: list[date] = []
        if isinstance(dates_raw, list):
            for d in dates_raw:
                parsed = _parse_date(str(d))
                if parsed:
                    dates.append(parsed)
        from ..models import HealthRecord, Report
        from .timeline import sync_growth_nodes
        from sqlalchemy import or_

        # ① 手动录入的测量（report_id 为空）→ 对应的 checkup 健康记录写 hospital
        locs = {d: location for d in dates} if dates else {}
        if dates:
            sync_growth_nodes(db, member.id, locations=locs)
        growth_changed = 0
        rec_q = db.query(HealthRecord).filter(HealthRecord.member_id == member.id, HealthRecord.kind == "checkup")
        if not dates:
            rec_q = rec_q.filter(HealthRecord.title == "体检记录")  # 手动测量生成的记录（无报告）
        for hrec in rec_q.all():
            if not dates and db.query(Report.id).filter(Report.record_id == hrec.id).first() is not None:
                continue
            if hrec.hospital != location:
                hrec.hospital = location
                growth_changed += 1

        # ② 报告节点（体检报告记录 · 机构）：改 Report.hospital，时间线列表直接读 report.hospital
        rq = db.query(Report).filter(Report.member_id == member.id)
        if dates:
            rq = rq.filter(or_(*[Report.report_date == d for d in dates]))
        reports = rq.all()
        report_changed = 0
        for r in reports:
            if r.hospital != location:
                r.hospital = location
                report_changed += 1
        db.commit()
        if not reports and not dates:
            return {"type": typ, "ok": True, "message": f"已把 {member.name} 的体检机构记为「{location}」"}
        return {"type": typ, "ok": True,
                "message": f"已把 {member.name} 的体检机构记为「{location}」（报告 {report_changed} 份、测量节点 {max(growth_changed, 0)} 个）"}

    if typ == "add_medication":
        # v0.3.0：对话录入用药（用药不单独存在，必须挂到一条已有的健康记录下）
        # 规则：用户明确是哪一次健康记录（record_id/标题+日期可唯一确定）→ 挂上；
        #      否则不自动新建记录，返回 ok=False 让智能医生反问用户（"是哪一次生病/体检？"）。
        member = _member_for(db, str(raw.get("member") or ""), name_map, member_names, default_member)
        name = str(raw.get("name") or "").strip()
        if member is None:
            return {"type": typ, "ok": False, "message": "找不到对应的家庭成员"}
        if not name:
            return {"type": typ, "ok": False, "message": "缺少药名（name）"}
        start = _parse_date(str(raw.get("start_date") or "")) or today
        end = _parse_date(str(raw.get("end_date") or "")) if raw.get("end_date") else None
        days = raw.get("days")
        try:
            days = int(days) if days not in (None, "") else None
        except Exception:
            days = None
        try:
            from ..models import HealthRecord, Medication

            # 1) 定位所属健康记录：record_id 优先；否则按标题匹配该成员的健康记录（唯一命中才算明确）
            rec = None
            rid = raw.get("record_id")
            if rid not in (None, ""):
                try:
                    rec = db.get(HealthRecord, int(rid))
                except Exception:
                    rec = None
                if rec is not None and rec.member_id != member.id:
                    rec = None
            if rec is None:
                title = str(raw.get("course_title") or raw.get("disease") or raw.get("title") or "").strip()
                if title:
                    hits = db.query(HealthRecord).filter(
                        HealthRecord.member_id == member.id,
                        HealthRecord.title == title,
                    ).all()
                    if len(hits) == 1:
                        rec = hits[0]
            if rec is None:
                # 没明确是哪一次健康记录 → 不编造，交给对话反问用户
                candidates = db.query(HealthRecord).filter(
                    HealthRecord.member_id == member.id,
                    HealthRecord.kind.in_(["sick", "chronic"]),
                ).order_by(HealthRecord.start_date.desc().nullslast(), HealthRecord.id.desc()).limit(5).all()
                hint = "、".join(
                    f"《{c.title or c.symptoms or c.kind}》（{c.start_date.isoformat() if c.start_date else '日期未填'}）" for c in candidates
                )
                return {
                    "type": typ, "ok": False,
                    "message": f"用药必须归属于一条已经存在的健康记录（生病/长期疾病）；请先问用户「{name} 是哪一次生病 / 哪个长期疾病吃的」"
                               + (f"，并给出候选：{hint}" if hint else "（该成员目前还没有可归属的健康记录，请先问用户记录哪一次生病）"),
                }
            med = Medication(
                member_id=member.id,
                record_id=rec.id,
                name=name,
                spec=str(raw.get("spec") or ""), form=str(raw.get("form") or ""),
                dose=str(raw.get("dose") or ""), freq=str(raw.get("freq") or ""),
                route=str(raw.get("route") or ""), days=days,
                start_date=start, end_date=end,
                status="ongoing", source=str(raw.get("source") or "manual"),
                note=str(raw.get("note") or ""),
            )
            db.add(med)
            db.flush()
            db.commit()
            db.refresh(med)
            return {"type": typ, "ok": True,
                    "message": f"已为 {member.name} 记录用药：{name}（归入健康记录「{rec.title or rec.kind}」）"
                               + (f"，停止日期 {end.isoformat()}" if end else "（未填结束日期 → 还在吃）"),
                    "medication_id": med.id}
        except Exception as exc:
            db.rollback()
            return {"type": typ, "ok": False, "message": f"记录用药失败：{str(exc)[:100]}"}

    if typ == "stop_medication":
        member = _member_for(db, str(raw.get("member") or ""), name_map, member_names, default_member)
        name = str(raw.get("name") or "").strip()
        if not name:
            return {"type": typ, "ok": False, "message": "缺少要停用的药名"}
        try:
            from ..models import Medication
            q = db.query(Medication).filter(Medication.name.ilike(f"%{name}%"))
            if member is not None:
                q = q.filter(Medication.member_id == member.id)
            med = q.order_by(Medication.id.desc()).first()
            if med is None:
                return {"type": typ, "ok": False, "message": f"档案里没有找到「{name}」这条用药记录"}
            end = _parse_date(str(raw.get("date") or "")) or today
            med.end_date = med.end_date or end
            med.status = "stopped"
            med.stop_reason = str(raw.get("reason") or "")
            db.commit()
            who = member.name if member else ""
            return {"type": typ, "ok": True,
                    "message": f"已把 {who} 的「{med.name}」结束用药（结束日期 {med.end_date.isoformat()}）",
                    "medication_id": med.id}
        except Exception as exc:
            db.rollback()
            return {"type": typ, "ok": False, "message": f"停用用药失败：{str(exc)[:100]}"}

    if typ == "add_reminder":
        member = _member_for(db, str(raw.get("member") or ""), name_map, member_names, default_member)
        content = str(raw.get("content") or "").strip()
        if member is None:
            return {"type": typ, "ok": False, "message": "找不到对应的家庭成员"}
        if not content:
            return {"type": typ, "ok": False, "message": "缺少提醒事项（content）"}
        due = _parse_date(str(raw.get("due_date") or ""))
        if due is None:
            interval = raw.get("interval_months")
            due = _parse_date(_date_plus_months(int(interval))) if interval else None
        if due is None:
            return {"type": typ, "ok": False, "message": "缺少到期日期（due_date 或 interval_months）"}
        exists = (
            db.query(Reminder)
            .filter(Reminder.member_id == member.id, Reminder.content == content, Reminder.due_date == due)
            .first()
        )
        if exists:
            return {"type": typ, "ok": True, "message": f"{member.name} 的「{content}」提醒已存在（到期 {due.isoformat()}）",
                    "reminder_id": exists.id}
        r = Reminder(member_id=member.id, type=str(raw.get("reminder_type") or "复查"), due_date=due, content=content)
        db.add(r)
        db.commit()
        db.refresh(r)
        return {"type": typ, "ok": True, "message": f"已为 {member.name} 新增复查提醒：{content}（到期 {due.isoformat()}）",
                "reminder_id": r.id}

    if typ == "reminder_status":
        status = "done" if str(raw.get("status") or "").lower() in ("done", "done_", "complete", "completed", "完成") else "open"
        rid = raw.get("id")
        r = db.get(Reminder, int(rid)) if rid else None
        if r is None:
            member = _member_for(db, str(raw.get("member") or ""), name_map, member_names, default_member)
            content = str(raw.get("content") or "").strip().strip("「」『』\"'“”")
            q = db.query(Reminder)
            if member is not None:
                q = q.filter(Reminder.member_id == member.id)
            if content:
                q = q.filter(Reminder.content.like(f"%{content}%"))
                r = q.order_by(Reminder.id.desc()).first()
                if r is None and len(content) >= 4:
                    # 去掉「复查/提醒/提醒事项」等修饰，再按关键词找
                    core = content.replace("复查", "").replace("提醒", "").strip()
                    if core:
                        r = q.filter(Reminder.content.like(f"%{core}%")).order_by(Reminder.id.desc()).first()
            elif member is not None:
                # 没给内容：取该成员最近一条未完成提醒
                r = q.filter(Reminder.status != "done").order_by(Reminder.id.desc()).first()
        if r is None:
            return {"type": typ, "ok": False, "message": "找不到对应的复查提醒"}
        r.status = status
        db.commit()
        return {"type": typ, "ok": True, "message": f"已把提醒「{r.content}」标记为{'已完成' if status == 'done' else '未完成'}",
                "reminder_id": r.id}

    if typ == "update_member":
        member = _member_for(db, str(raw.get("member") or ""), name_map, member_names, default_member)
        fields = raw.get("fields") if isinstance(raw.get("fields"), dict) else {}
        if member is None:
            return {"type": typ, "ok": False, "message": "找不到对应的家庭成员"}
        allowed = {"relation", "gender", "birth_date", "blood_type", "allergies", "note"}
        changed: list[str] = []
        for k, v in fields.items():
            if k not in allowed:
                continue
            if k == "gender":
                v = _GENDER_MAP.get(str(v).strip().lower(), _GENDER_MAP.get(str(v).strip(), v))
            if k == "birth_date":
                d = _parse_date(str(v))
                if d is None:
                    continue
                v = d
            setattr(member, k, v)
            changed.append(k)
        if not changed:
            return {"type": typ, "ok": False, "message": "没有可更新的成员信息字段"}
        db.commit()
        return {"type": typ, "ok": True, "message": f"已更新 {member.name} 的信息：{'、'.join(changed)}", "fields": changed}

    if typ == "add_member":
        name = str(raw.get("name") or "").strip()
        if not name:
            return {"type": typ, "ok": False, "message": "缺少成员姓名"}
        if db.query(Member).filter(Member.name == name, Member.archived.is_(False)).first():
            return {"type": typ, "ok": True, "message": f"成员 {name} 已存在"}
        gender = _GENDER_MAP.get(str(raw.get("gender") or "").strip(), "")
        birth = _parse_date(str(raw.get("birth_date") or ""))
        m = Member(
            name=name,
            relation=str(raw.get("relation") or ""),
            gender=gender,
            birth_date=birth,
            blood_type=str(raw.get("blood_type") or "") or None,
            allergies=str(raw.get("allergies") or "") or None,
        )
        db.add(m)
        db.commit()
        db.refresh(m)
        return {"type": typ, "ok": True, "message": f"已新增家庭成员：{name}", "member_id": m.id}

    if typ == "set_reference_range":
        item_code = str(raw.get("item_code") or "").strip().upper()
        item_name = str(raw.get("item_name") or raw.get("name") or "").strip()
        if not item_code and item_name:
            item_code = ITEM_NAME_TO_CODE.get(item_name, "")
        if not item_code:
            return {"type": typ, "ok": False, "message": "无法识别要调整参考区间的指标"}
        low = raw.get("low")
        high = raw.get("high")
        text = str(raw.get("text") or "").strip()
        if low is None and high is None and not text:
            return {"type": typ, "ok": False, "message": "缺少参考区间的上下限（low / high 或 text）"}
        try:
            low_v = float(low) if low is not None else None
            high_v = float(high) if high is not None else None
        except (TypeError, ValueError):
            return {"type": typ, "ok": False, "message": "参考区间上下限不是数字"}
        gender = str(raw.get("gender") or "any")
        age_min = int(raw.get("age_min_month") or 0)
        age_max = int(raw.get("age_max_month") or 1200)
        existing = (
            db.query(ReferenceRange)
            .filter(ReferenceRange.item_code == item_code, ReferenceRange.gender == gender,
                    ReferenceRange.age_min_month == age_min, ReferenceRange.age_max_month == age_max)
            .first()
        )
        if existing is not None:
            existing.low, existing.high = low_v, high_v
            existing.text = text or existing.text
            existing.source = "对话调整"
            db.commit()
            return {"type": typ, "ok": True, "message": f"已更新 {item_code} 的参考区间（{low_v}–{high_v}）", "range_id": existing.id}
        rng = ReferenceRange(item_code=item_code, gender=gender, age_min_month=age_min, age_max_month=age_max,
                             low=low_v, high=high_v, text=text or f"{low_v}–{high_v}", source="对话调整")
        db.add(rng)
        db.commit()
        db.refresh(rng)
        return {"type": typ, "ok": True, "message": f"已为 {item_code} 新增参考区间（{low_v}–{high_v}）", "range_id": rng.id}

    if typ == "visit_digest":
        # 就诊摘要在「就诊准备」页有专门入口（对话里点「整理成就诊摘要」），这里只做导航提示，
        # 避免在回答阶段再嵌套一次模型调用导致等待翻倍。
        member = _member_for(db, str(raw.get("member") or ""), name_map, member_names, default_member)
        if member is None:
            return {"type": typ, "ok": False, "message": "找不到对应的家庭成员"}
        return {"type": typ, "ok": True, "navigate": "visit", "member_id": member.id,
                "message": f"已定位到 {member.name} 的就诊准备页；回答下方点「整理成就诊摘要」可生成并打印"}

    return {"type": typ, "ok": False, "message": f"暂不支持的动作：{typ}"}
