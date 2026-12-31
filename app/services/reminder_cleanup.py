"""复查提醒存量数据清理（v0.3.7）。

历史数据里「按异常生成」是旧口径（不去重、limit 10、不写来源、把正常结论也当 attention），导致：
- 同一指标被重复建成多条提醒（如 体重指数 ×3、脉搏 ×3）；
- 旧提醒没有来源字段（source_kind 默认 manual / source_observation_id 为空 / baseline_value 空）；
- 内容里带「结果…建议复查」但没关联到对应指标；
- 发现类提醒里混入了「矫正视力正常(1.0)」这种正常结论。

本脚本做四件事（幂等，可重复执行）：
1. **去掉正常结论的提醒**：按 severity_for 重新判定，`info` 的发现类提醒（如屈光不正矫正视力正常）→ 删除；
2. **去重（精确 + 语义）**：同一成员 + 同一指标只保留一条 open 提醒——
   - 精确：内容相同（去掉「结果…」「复查」后同名）；
   - 语义：数值指标（血清尿酸结果473…）与其发现（血清尿酸偏高）视为同一问题，只留数值那条（有来源、有基线）；
   - 保留优先级：有 source_observation_id > 有 baseline_value > id 小（旧）的；
3. **回填来源**：`type=auto` 但 `source_observation_id` 为空的数值类提醒（内容含「结果」），按指标名反查该成员最新指标，
   补 source_observation_id / source_report_id / baseline_value；
4. 只处理 `status=open` 的；`done` 的历史记录一律不动。

用法：
    python -m app.services.reminder_cleanup --dry-run   # 只打印计划，不落库
    python -m app.services.reminder_cleanup              # 执行
"""

from __future__ import annotations

import argparse
import re
from collections import defaultdict

from sqlalchemy.orm import Session

from ..db import SessionLocal
from ..models import Observation, Reminder
from .profile_extract import severity_for

# 自动生成内容：「空腹血糖结果6.8mmol/L，建议复查」→ 指标名 = 空腹血糖
_CONTENT_RE = re.compile(r"^(.*?)结果.*?[，,]?建议复查$")
_SUFFIXES = ("复查", "复诊", "进一步检查")


def _strip_suffix(text: str) -> str:
    t = (text or "").strip()
    for suf in _SUFFIXES:
        if t.endswith(suf) and len(t) > len(suf):
            t = t[: -len(suf)]
            break
    return t.strip()


def _item_of(rem: Reminder) -> str:
    """提醒对应的「问题名」：数值类取指标名；发现类去掉「复查」。"""
    content = (rem.content or "").strip()
    m = _CONTENT_RE.match(content)
    if m:
        return m.group(1).strip()
    return _strip_suffix(content)


def _is_value_reminder(rem: Reminder) -> bool:
    return "结果" in (rem.content or "")


def _norm_key(rem: Reminder) -> str:
    """去重键：指标名小写。"""
    return "item:" + _item_of(rem).lower()


def _value_of_content(rem: Reminder) -> str:
    """从「血清甘油三酯结果4.16mmol/L，建议复查」里取数值 4.16。"""
    m = re.match(r"^.*?结果\s*([0-9]+(?:\.[0-9]+)?)", (rem.content or "").strip())
    return m.group(1) if m else ""


def _match_observation(db: Session, rem: Reminder) -> Observation | None:
    """按提醒内容里的指标名找该成员的 Observation。

    优先「同名 + 值相同」（旧提醒里的 4.16 应对应旧的 4.16 那条），再退化为该指标最新一条。
    """
    item_name = _item_of(rem)
    if not item_name:
        return None
    val = _value_of_content(rem)
    if val:
        obs = (
            db.query(Observation)
            .filter(Observation.member_id == rem.member_id, Observation.item_name == item_name,
                    Observation.value_raw == val)
            .order_by(Observation.measured_at.desc(), Observation.id.desc())
            .first()
        )
        if obs is not None:
            return obs
    obs = (
        db.query(Observation)
        .filter(Observation.member_id == rem.member_id, Observation.item_name == item_name)
        .order_by(Observation.measured_at.desc(), Observation.id.desc())
        .first()
    )
    if obs is not None:
        return obs
    try:
        from .values import item_code_for
        code = item_code_for(item_name)
        if code and code != "OTHER":
            obs = (
                db.query(Observation)
                .filter(Observation.member_id == rem.member_id, Observation.item_code == code)
                .order_by(Observation.measured_at.desc(), Observation.id.desc())
                .first()
            )
    except Exception:
        pass
    return obs


def _keep_rank_key(rem: Reminder):
    """sort(reverse=True) 用：越大越优先保留。

    数值类 > 有来源 > 有基线 > 较新的（id 大）。
    """
    return (
        1 if _is_value_reminder(rem) else 0,
        1 if rem.source_observation_id else 0,
        1 if (rem.baseline_value or "").strip() else 0,
        rem.id,
    )


def cleanup(dry_run: bool = False) -> dict:
    db = SessionLocal()
    stats = {"normal_removed": 0, "dup_removed": 0, "source_filled": 0,
             "total_before": 0, "total_after": 0}
    try:
        rows = db.query(Reminder).order_by(Reminder.id).all()
        stats["total_before"] = len(rows)
        open_rows = [r for r in rows if r.status == "open"]

        # ── ① 去掉「正常结论」的发现类提醒（severity 重新判定为 info）──
        normal_drop: list[Reminder] = []
        for r in open_rows:
            if _is_value_reminder(r):
                continue  # 数值类由「指标是否异常」决定，不在这里判
            sev = severity_for(r.baseline_value or _item_of(r))
            if sev == "info":
                normal_drop.append(r)
        if dry_run:
            for r in normal_drop:
                print(f"[normal] drop #{r.id} {r.content[:34]}")
        else:
            for r in normal_drop:
                db.delete(r)
            db.flush()
            stats["normal_removed"] = len(normal_drop)
        drop_ids = {r.id for r in normal_drop}

        # ── ② 回填来源（先回填再去重，保证留下来的那条带来源）──
        for r in open_rows:
            if r.id in drop_ids:
                continue
            if r.source_observation_id or not _is_value_reminder(r):
                continue
            obs = _match_observation(db, r)
            if obs is None:
                continue
            if dry_run:
                print(f"[fill] #{r.id} {r.content[:26]} -> obs #{obs.id} {obs.item_name} {obs.value_raw}")
            else:
                r.source_observation_id = obs.id
                if not r.source_kind or r.source_kind == "manual":
                    r.source_kind = "auto"
                if not (r.baseline_value or "").strip():
                    r.baseline_value = str(obs.value_raw or "")
                if r.source_report_id is None and obs.report_id:
                    r.source_report_id = obs.report_id
                stats["source_filled"] += 1
        if not dry_run:
            db.flush()

        # ── ③ 去重（精确 + 语义）：同一成员 + 同一问题只留一条 ──
        groups: dict[tuple, list[Reminder]] = defaultdict(list)
        for r in open_rows:
            if r.id in drop_ids:
                continue
            groups[(r.member_id, _norm_key(r))].append(r)

        to_delete: list[Reminder] = []
        for key, group in groups.items():
            if len(group) <= 1:
                continue
            group.sort(key=_keep_rank_key, reverse=True)
            keep = group[0]
            drop = group[1:]
            if dry_run:
                print(f"[dup] keep #{keep.id} ({keep.content[:30]})  drop: {[d.id for d in drop]}")
            to_delete.extend(drop)
        if not dry_run and to_delete:
            for d in to_delete:
                db.delete(d)
            db.flush()
            stats["dup_removed"] = len(to_delete)

        if not dry_run:
            db.commit()
        stats["total_after"] = db.query(Reminder).count() if not dry_run else stats["total_before"] - len(normal_drop) - len(to_delete)
        if dry_run:
            print(f"dry-run 计划：去掉正常 {len(normal_drop)} 条，去重 {len(to_delete)} 条")
        else:
            print(f"done: normal_removed={stats['normal_removed']} dup_removed={stats['dup_removed']} source_filled={stats['source_filled']} total {stats['total_before']} -> {stats['total_after']}")
    finally:
        db.close()
    return stats


def main() -> None:
    ap = argparse.ArgumentParser(description="复查提醒存量数据清理")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    cleanup(dry_run=args.dry_run)


if __name__ == "__main__":
    main()
