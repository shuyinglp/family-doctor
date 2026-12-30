"""用药记录服务（v0.3.0，FR-MED）。

核心约束（不可违背）：
  - **用药不单独存在**：每条 Medication 必须归属于一条健康记录（HealthRecord，record_id）——
    一次生病（sick）/ 一个慢病（chronic）的健康记录。没有归属 → 拒绝保存。
  - 时间线落位：用药不单独占主轴，统一由所属健康记录的卡片承载（子记录）。
  - 记录口径：儿童（<14 岁）默认全记；成人默认选择性记（成员级可改）。
  - 拍照解析：本机 OCR（text_extract）→ 抽取药名/剂量/频次/疗程 → **只返回草稿，不落库**，
    确认后才 POST 保存。
"""

from __future__ import annotations

import json
import re
from datetime import date, datetime, timedelta

from fastapi import HTTPException
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from ..models import (
    HealthRecord,
    Medication,
    Member,
)

MED_STATUSES = ("ongoing", "finished", "stopped")
MED_SOURCES = ("prescription", "pharmacy", "manual")


# ─────────────────────────── v0.3.1：状态按日期推导（不再手动选） ───────────────────────────
def effective_status(med: Medication, today: date | None = None) -> str:
    """用药状态由日期推导（与住院同一套逻辑：填了结束日期 = 已结束，留空 = 仍在进行中）：

    - 填了结束日期（end_date 有值）→ 已用完（finished）；且 end_date ≤ 今天 才算（未来日期不会出现，写入时已校验）
    - 结束日期留空 → 在吃（ongoing）
    - 没填结束日期也没填开始日期 → 在吃
    - 历史手工标过「已停用」的保留 stopped（仅兼容旧数据；新流程不再产生）

    start_date / end_date 是**用药自己的日期**，不是生病的日期（两者可以不同）。
    中途停药：把结束日期改成停的那天即可。
    """
    if getattr(med, "status", None) == "stopped":
        return "stopped"
    end = getattr(med, "end_date", None)
    if end is None:
        return "ongoing"
    today = today or date.today()
    return "finished" if end <= today else "ongoing"

# 药名常见后缀（用于从 OCR 文本中截取药名片段）
_NAME_HINTS = (
    "片", "胶囊", "颗粒", "口服液", "糖浆", "混悬液", "混悬剂", "干混悬剂", "滴剂", "滴眼液",
    "喷雾剂", "吸入剂", "软膏", "乳膏", "凝胶", "注射液", "注射剂", "缓释片", "控释片",
    "肠溶片", "肠溶胶囊", "泡腾片", "含片", "贴剂", "栓", "散", "丸",
)


def _to_date(raw) -> date | None:
    if raw is None or raw == "":
        return None
    if isinstance(raw, date) and not isinstance(raw, datetime):
        return raw
    try:
        return datetime.strptime(str(raw)[:10], "%Y-%m-%d").date()
    except Exception:
        return None


def member_age_years(member: Member, today: date | None = None) -> int | None:
    if member.birth_date is None:
        return None
    today = today or date.today()
    years = today.year - member.birth_date.year
    if (today.month, today.day) < (member.birth_date.month, member.birth_date.day):
        years -= 1
    return max(years, 0)


# v0.3.0 定稿（2026-12-28）：取消「用药记录口径」——只要录入系统的用药，
# 智能医生上下文一律全带（不再按儿童/成人或成员设置做选择性过滤）。


# ─────────────────────────── 归属与查询 ───────────────────────────

def list_medications(
    db: Session,
    member_id: int | None = None,
    record_id: int | None = None,
    status: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    q: str | None = None,
    limit: int = 200,
) -> list[Medication]:
    stmt = db.query(Medication)
    if member_id is not None:
        stmt = stmt.filter(Medication.member_id == member_id)
    if record_id is not None:
        stmt = stmt.filter(Medication.record_id == record_id)
    # v0.3.1：status 过滤改为按推导状态（effective_status），见 API 层；这里不再直接过滤
    if date_from is not None:
        stmt = stmt.filter(or_(Medication.start_date >= date_from, Medication.start_date.is_(None)))
    if date_to is not None:
        stmt = stmt.filter(Medication.start_date <= date_to)
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.filter(or_(
            Medication.name.ilike(like),
            Medication.note.ilike(like),
            Medication.record_id.in_(db.query(HealthRecord.id).filter(HealthRecord.title.ilike(like))),
        ))
    return stmt.order_by(Medication.start_date.desc().nullslast(), Medication.id.desc()).limit(min(max(limit, 1), 1000)).all()


def current_medications(db: Session, member_id: int) -> list[Medication]:
    """当前在用：按 effective_status 推导后仍为 ongoing 的药（日期内 + 无天数 + 未被手工停用）。"""
    rows = (
        db.query(Medication)
        .filter(Medication.member_id == member_id)
        .order_by(Medication.start_date.desc().nullslast(), Medication.id.desc())
        .all()
    )
    return [m for m in rows if effective_status(m) == "ongoing"]


# ─────────────────────────── 时间线落位 ───────────────────────────

def sync_medication_node(db: Session, med: Medication) -> None:
    """DB-06：时间线按健康记录的 record_id 聚合用药，无需单独节点（保留空操作兼容旧调用）。"""
    return None


def delete_medication_node(db: Session, med: Medication) -> None:
    """DB-06：用药节点已并入健康记录，无需额外清理。"""
    return None


# ─────────────────────────── 拍照解析（草稿） ───────────────────────────

# 本机规则：从 OCR 文本里粗提药名与剂量/频次/天数（没有模型时的兜底）
_DOSE_RE = re.compile(r"(\d+(?:\.\d+)?)\s*(ml|mL|毫升|mg|毫克|g|克|片|粒|袋|支|瓶|丸|滴)")
_FREQ_RE = re.compile(r"(每日|每天|一日)\s*(\d|[一二三四])\s*次|(\d)\s*次\s*/\s*日")
_DAYS_RE = re.compile(r"(?:疗程|连用|共|吃|服用)?\s*(\d{1,3})\s*天")
_NUMBER_CN = {"一": 1, "二": 2, "三": 3, "四": 4, "五": 5}


def _cn_to_int(ch: str) -> int | None:
    if ch.isdigit():
        return int(ch)
    return _NUMBER_CN.get(ch)


def parse_medication_text(text: str) -> list[dict]:
    """本机规则从 OCR/文本中抽药（兜底，无模型时也能用）。

    返回 [{name, spec, dose, freq, days, form, confidence, raw}]。
    """
    lines = [ln.strip() for ln in (text or "").splitlines() if ln.strip()]
    found: list[dict] = []
    seen: set[str] = set()
    for ln in lines:
        # 药名候选：命中剂型后缀的片段
        name = ""
        for h in _NAME_HINTS:
            m = re.search(r"([\u4e00-\u9fa5A-Za-z0-9·\-]{2,20}?" + h + r")", ln)
            if m:
                name = m.group(1)
                break
        if not name or name in seen:
            continue
        seen.add(name)
        rest = ln.replace(name, " ")
        dose = ""
        m = _DOSE_RE.search(ln)
        if m:
            dose = f"{m.group(1)}{m.group(2)}"
        freq = ""
        mf = _FREQ_RE.search(ln)
        if mf:
            if mf.group(2):
                n = _cn_to_int(mf.group(2))
                if n:
                    freq = f"每日 {n} 次"
            elif mf.group(3):
                freq = f"每日 {mf.group(3)} 次"
        days = None
        md = _DAYS_RE.search(ln)
        if md:
            try:
                days = int(md.group(1))
            except Exception:
                days = None
        form = next((h for h in ("干混悬剂", "混悬液", "口服液", "糖浆", "胶囊", "缓释片", "控释片", "肠溶片", "肠溶胶囊", "片", "颗粒", "滴剂", "软膏", "乳膏", "注射液", "喷雾剂", "泡腾片", "含片") if name.endswith(h)), "")
        conf = 0.6
        if dose and freq:
            conf = 0.8
        found.append({
            "name": name,
            "spec": "",
            "form": form,
            "dose": dose,
            "freq": freq,
            "days": days,
            "confidence": conf,
            "raw": ln[:200],
        })
    return found


_EXTRACT_SYSTEM = """你是药品处方/药盒照片的结构化助手。只从 OCR 文本中提取药物信息，不补充、不猜测、不诊断。
输出严格 JSON：{"medications":[{"name":"药名(通用名+规格，如 头孢克洛干混悬剂 0.125g)","spec":"","form":"剂型","dose":"单次剂量(如 1 袋/5ml)","freq":"频次(如 每日3次)","days":疗程天数整数或null,"confidence":0-1}],"warnings":["没读清的字段"]}
规则：
1. 只输出 JSON，不要 Markdown 代码块。
2. 药名以原文为准；OCR 不清时 confidence < 0.7 并写入 warnings。
3. 不提取姓名、证件号、电话等身份信息。
4. 没有药物时返回 {"medications":[],"warnings":["未识别到药物"]}。"""


def parse_medication_text_llm(text: str) -> list[dict]:
    """用已配置模型抽药（不可用/失败返回 []，由调用方回退本机规则）。"""
    try:
        from .llm import _parse_json, call_llm

        raw, _ = call_llm(_EXTRACT_SYSTEM, text[:12000], temperature=0)
        data = _parse_json(raw)
        items = data.get("medications", []) if isinstance(data, dict) else (data if isinstance(data, list) else [])
        out: list[dict] = []
        for it in items:
            if not isinstance(it, dict):
                continue
            name = str(it.get("name") or "").strip()
            if not name:
                continue
            days = it.get("days")
            try:
                days = int(days) if days not in (None, "") else None
            except Exception:
                days = None
            try:
                conf = float(it.get("confidence", 0.8))
            except Exception:
                conf = 0.8
            out.append({
                "name": name[:128],
                "spec": str(it.get("spec") or "")[:128],
                "form": str(it.get("form") or "")[:32],
                "dose": str(it.get("dose") or "")[:64],
                "freq": str(it.get("freq") or "")[:64],
                "days": days,
                "confidence": max(0.0, min(1.0, conf)),
                "raw": "",
            })
        return out
    except Exception:
        return []


def parse_uploaded_photo(relative_path: str) -> dict:
    """拍照解析：本机 OCR → 优先模型抽取 → 本机规则兜底。只返回草稿，不落库。"""
    from .text_extract import extract_text

    text, _pages = extract_text(relative_path)
    meds = parse_medication_text_llm(text) if text.strip() else []
    source = "llm" if meds else "rule"
    if not meds:
        meds = parse_medication_text(text)
    warnings = [m["name"] for m in meds if m.get("confidence", 0) < 0.7 or not m.get("dose") or not m.get("freq")]
    return {
        "text_preview": (text or "")[:600],
        "medications": meds,
        "warnings": warnings,
        "source": source,
    }


def build_medications_context(db: Session, member_ids: list[int], name_map: dict[str, str]) -> list[dict]:
    """给问医生用的用药上下文（脱敏：用成员代称，不带姓名）。

    每个成员：当前用药（进行中）+ 最近 8 条用药（含已停），带归属（生病/慢病）。
    """
    if not member_ids:
        return []
    out: list[dict] = []
    for mid in member_ids:
        member = db.get(Member, mid)
        if member is None:
            continue
        # name_map: 真实姓名 → 代称（成员A/B/C）；天然脱敏
        label = name_map.get(member.name, "")
        rows = (
            db.query(Medication)
            .filter(Medication.member_id == mid)
            .order_by(Medication.start_date.desc().nullslast(), Medication.id.desc())
            .limit(24)
            .all()
        )
        # v0.3.1：状态按日期推导（effective_status），在吃的排前面
        rows = sorted(rows, key=lambda m: (effective_status(m) != "ongoing",))
        items = []
        for m in rows:
            rec = db.get(HealthRecord, m.record_id) if m.record_id else None
            items.append({
                "name": m.name,
                "dose": m.dose,
                "freq": m.freq,
                "days": m.days,
                "start": m.start_date.isoformat() if m.start_date else None,
                "end": m.end_date.isoformat() if m.end_date else None,
                "status": effective_status(m),
                "kind": rec.kind if rec else "",
                "course": (rec.title or rec.symptoms) if rec else "",
                # FR-MED-11：出处——处方/药店自购/手动，以及是否有拍照原图可追溯
                "source": m.source,
                "has_photo": bool(m.photo_hash),
            })
        if items:
            out.append({"member": label or member.name, "medications": items})
    return out
