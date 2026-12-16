import json
from collections import defaultdict
from datetime import date

from sqlalchemy.orm import Session

from ..models import ChatMessage, Insight, Member, Observation
from .deident import deidentify
from .llm import _parse_json, call_llm

SUMMARY_SYSTEM = """你是家庭健康档案的分析助手。只基于提供的数据做信息整理，不诊断、不开处方、不给治疗方案。
输出严格 JSON：{"summary":"总体概述","trends":[{"text":"趋势描述","evidence":[证据编号]}],"attention":[{"text":"需关注项","evidence":[证据编号]}],"questions":["建议问医生的问题"]}
每条结论必须引用至少一个证据编号；没有证据就不要写结论。语气平和、具体，不夸大。"""

CHAT_SYSTEM = """你是家庭健康档案的问答助手。只根据给定数据回答，不诊断、不给治疗方案。
输出严格 JSON：{"answer":"中文回答","evidence":[证据编号]}
回答中用 [编号] 标注依据；没有相关数据时明确说明数据不足。不要输出身份信息。"""


def build_context(db: Session, member_ids: list[int], start: date | None = None, end: date | None = None) -> dict:
    members = db.query(Member).filter(Member.id.in_(member_ids)).all()
    label_map = {member.id: f"成员{chr(65 + i)}" for i, member in enumerate(members)}
    name_map = {member.name: label_map[member.id] for member in members}

    query = db.query(Observation).filter(
        Observation.member_id.in_(member_ids),
        Observation.superseded_by_id.is_(None),
    )
    if start:
        query = query.filter(Observation.measured_at >= start)
    if end:
        query = query.filter(Observation.measured_at <= end)
    rows = query.order_by(Observation.member_id, Observation.measured_at).all()

    evidence = []
    observations = []
    for row in rows:
        index = len(evidence) + 1
        evidence.append(
            {
                "index": index,
                "observation_id": row.id,
                "report_id": row.report_id,
                "member_id": row.member_id,
                "label": label_map[row.member_id],
                "item_name": row.item_name,
                "date": row.measured_at.isoformat(),
                "value": row.value_raw,
                "unit": row.unit,
                "flag": row.flag,
                "ref_text": row.ref_text,
            }
        )
        observations.append(
            {
                "evidence": index,
                "member": label_map[row.member_id],
                "item": row.item_name,
                "date": row.measured_at.isoformat(),
                "value": row.value_raw,
                "unit": row.unit,
                "reference": row.ref_text,
                "flag": row.flag,
            }
        )

    return {
        "members": [{"label": label_map[m.id], "relation": m.relation, "birth_date": m.birth_date.isoformat() if m.birth_date else None} for m in members],
        "label_map": label_map,
        "name_map": name_map,
        "evidence": evidence,
        "observations": observations,
    }


def _fallback_summary(context: dict) -> dict:
    abnormal = [o for o in context["observations"] if o["flag"] in {"high", "low"}]
    by_member: dict[str, list[dict]] = defaultdict(list)
    for item in abnormal:
        by_member[item["member"]].append(item)
    lines = []
    for label, items in sorted(by_member.items()):
        names = "、".join(f"{i['item']}（{i['value']}，[{i['evidence']}]）" for i in items[:4])
        lines.append(f"{label}有 {len(items)} 项异常或边界指标：{names}")
    summary = "；".join(lines) if lines else "当前档案中没有标记为偏高或偏低的指标。"
    attention = [
        {"text": f"{o['member']}的{o['item']}结果为{o['value']}{o['unit']}，标记为{('偏高' if o['flag'] == 'high' else '偏低')}", "evidence": [o["evidence"]]}
        for o in abnormal[:8]
    ]
    return {
        "summary": summary,
        "trends": [],
        "attention": attention,
        "questions": ["请医生确认异常指标是否需要复查", "询问下次复查的建议间隔"],
    }


def generate_summary(db: Session, member_ids: list[int], start: date | None = None, end: date | None = None) -> Insight:
    context = build_context(db, member_ids, start, end)
    model = "local-fallback"
    try:
        user = "成员与数据：\n" + json.dumps(
            {"members": context["members"], "observations": context["observations"]},
            ensure_ascii=False,
        )
        raw, model = call_llm(SUMMARY_SYSTEM, user)
        data = _parse_json(raw)
        if not isinstance(data, dict) or not data.get("summary"):
            raise ValueError("模型返回格式不符合预期")
    except Exception:
        data = _fallback_summary(context)
        model = "local-fallback"

    evidence = context["evidence"]
    primary = member_ids[0]
    insight = Insight(
        member_id=primary,
        scope_start=start,
        scope_end=end,
        content=json.dumps(data, ensure_ascii=False),
        evidence_json=json.dumps(evidence, ensure_ascii=False),
        model=model,
    )
    db.add(insight)
    db.commit()
    db.refresh(insight)
    return insight


def _fallback_answer(question: str, context: dict) -> dict:
    abnormal = [o for o in context["observations"] if o["flag"] in {"high", "low"}]
    if abnormal:
        items = "；".join(f"{o['member']}的{o['item']}为{o['value']}{o['unit']} [{o['evidence']}]" for o in abnormal[:5])
        return {"answer": f"当前数据中有 {len(abnormal)} 项偏高或偏低指标：{items}。建议就诊时请医生结合完整病史判断。", "evidence": [o["evidence"] for o in abnormal[:5]]}
    return {"answer": "当前档案中没有找到与该问题相关的异常指标，也没有足够数据做趋势判断。", "evidence": []}


def chat_answer(db: Session, question: str, member_ids: list[int]) -> ChatMessage:
    context = build_context(db, member_ids)
    safe_question = deidentify(question)
    for name, label in context["name_map"].items():
        safe_question = safe_question.replace(name, label)

    try:
        user = "问题：" + safe_question + "\n数据：" + json.dumps(
            {"members": context["members"], "observations": context["observations"]},
            ensure_ascii=False,
        )
        raw, _ = call_llm(CHAT_SYSTEM, user)
        data = _parse_json(raw)
        if not isinstance(data, dict) or not data.get("answer"):
            raise ValueError("模型返回格式不符合预期")
    except Exception:
        data = _fallback_answer(safe_question, context)

    message = ChatMessage(
        role="assistant",
        content=str(data.get("answer", "")),
        evidence_json=json.dumps(context["evidence"], ensure_ascii=False),
        member_labels_json=json.dumps(context["name_map"], ensure_ascii=False),
    )
    db.add(message)
    db.commit()
    db.refresh(message)
    return message
