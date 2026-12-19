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

CHAT_SYSTEM = """你是这个家庭的「家庭智能医生」，服务于健康档案里的成员。请像一位可靠的全科家庭医生那样，随时回答他们关于体检报告、指标变化、身体感受的问题，并给出可执行的建议。
规则：
1. 你掌握的是**全家所有成员**的健康档案（数据里每个成员都有标注，可能有人没有指标）。回答时先判断问题针对谁：若用户没有说明、而家庭成员情况不同，可以用一句话反问确认是问谁（例如“您问的是张三还是全家？”），再给出针对该成员的答案；若用户问的是整体，就按成员分别说明各自情况。
2. 数据里除了数值指标（observations），还有「knowledge」：体检发现（主检建议/影像结论/科室小结/问卷）、报告总结、成员基本信息（过敏史、慢性病、手术史）。优先依据这些数据回答（引用具体数值与日期）；没有相关数据时明确说明“档案里没有这部分数据”，并说明能从哪里补充。
   若数据里有「history」（本次对话之前的消息），可以在回答里顺着上下文（如“刚才说的那个指标”）；history 里的信息同样不能编造。
3. 如果数据里带了「attachment」（用户发来的报告图片/文件识别出的文字），请先读懂附件内容再回答：能解读就解读；如果附件看起来是一份新的体检报告，可以提示用户「这份报告还没有导入档案，你可以在报告导入页上传，或直接让我帮你导入」。
4. 可以给出的建议：生活方式调整（饮食、运动、作息、控烟限酒）、复查项目与复查间隔、应该挂哪个科室、就医前该准备什么、指标含义的通俗解释。
5. 边界：不做诊断、不确诊、不开处方、不建议具体药名和剂量；涉及急症或持续不适，明确提示尽快就医。
6. 回答用中文、口语化、分点清晰；不要输出身份信息。
输出严格 JSON：{"answer":"中文回答","evidence":[]}"""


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
    except Exception as exc:
        data = _fallback_summary(context)
        model = "local-fallback"
        # F9：保留失败原因，便于定位"已配置但没生效"，而不是静默降级看不到原因
        data["fallback_reason"] = str(exc)[:300]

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


_DATA_CHECK_PATTERNS = (
    ("2026-12-16", "导入当天"),
    ("仅有一条记录", "声称只有一条记录"),
    ("无历史血糖数据", "声称无历史数据"),
    ("没有历史数据", "声称没有历史数据"),
)


def _check_answer_against_context(answer: str, context: dict) -> str | None:
    """K1：校验模型回答与当前上下文是否明显矛盾，返回疑点；无矛盾返回 None。

    规则（保守，只拦明显冲突）：
      - 回答宣称"仅有一条记录/无历史数据"，但上下文中该成员同一 item 有 ≥2 条不同日期 → 矛盾。
      - 回答出现"导入当天"错误的日期（2026-12-16），而本次上下文没有该日期数据 → 矛盾。
    """
    obs = context.get("observations", [])
    # 按 (成员, 指标名) 聚合日期；item 在 context 里是脱敏 label（如"成员A"），没有 member_id
    dates_by_item: dict[tuple[str, str], set[str]] = {}
    all_dates: set[str] = set()
    for o in obs:
        d = str(o.get("date") or "")
        all_dates.add(d)
        dates_by_item.setdefault((str(o.get("member")), str(o.get("item"))), set()).add(d)
    has_history = any(len(ds) >= 2 for ds in dates_by_item.values())
    # 「无历史/仅一条记录」只在确实存在多条历史时才判矛盾；「没有足够数据」属合理保守表述，不拦
    if has_history and any(p in answer for p in ("仅有一条记录", "无历史血糖数据", "没有历史数据")):
        return "声称数据只有一条或没有历史，但上下文中存在多条不同日期的历史记录"
    if "2026-12-16" in answer and "2026-12-16" not in all_dates:
        return "引用了当前上下文不存在的日期 2026-12-16（导入当天）"
    return None


def _fallback_answer(question: str, context: dict) -> dict:
    abnormal = [o for o in context["observations"] if o["flag"] in {"high", "low"}]
    if abnormal:
        items = "；".join(f"{o['member']}的{o['item']}为{o['value']}{o['unit']} [{o['evidence']}]" for o in abnormal[:5])
        return {"answer": f"当前数据中有 {len(abnormal)} 项偏高或偏低指标：{items}。建议就诊时请医生结合完整病史判断。", "evidence": [o["evidence"] for o in abnormal[:5]]}
    return {"answer": "当前档案中没有找到与该问题相关的异常指标，也没有足够数据做趋势判断。", "evidence": []}


def chat_answer(db: Session, question: str, member_ids: list[int], explicit: bool = False,
                session_id: int | None = None, attachment_text: str = "",
                attachment_name: str = "") -> ChatMessage:
    """回答家庭成员的提问。

    v4.7：默认让医生掌握「全家所有成员」的健康情况（不按成员过滤上下文），
    若问题里明确点名了某个成员（如「张三的尿酸」）才在 prompt 里强调该成员；
    不再依赖前端下拉选择。
    """
    all_member_ids = [m.id for m in db.query(Member.id).order_by(Member.id).all()]
    context = build_context(db, all_member_ids or member_ids)
    # v4.9：把「综合报告 / 人体画像」里的非数值信息也带给医生（体检发现、报告总结、问卷、成员基本信息）
    from .knowledge import build_knowledge_context
    context["knowledge"] = build_knowledge_context(db, all_member_ids or member_ids)
    safe_question = deidentify(question)
    for name, label in context["name_map"].items():
        safe_question = safe_question.replace(name, label)

    # 文本是否点名了某个成员（用原始问题匹配，避免去标识化后丢失线索）
    named = [name for name in context["name_map"].keys() if name and name in question]
    hint = ""
    if named:
        hint = "\n注意：用户在问题里点名了「" + "、".join(named) + "」，请优先回答此人的情况；若未点名则该成员相关信息仅供参考。"
    elif not explicit and member_ids and len(member_ids) < len(all_member_ids):
        hint = ""
    try:
        payload = {"members": context["members"], "observations": context["observations"],
                   "knowledge": context["knowledge"]}
        if attachment_text:
            payload["attachment"] = {"name": attachment_name or "用户附件", "text": attachment_text[:12000]}
        # v5.0 多轮上下文：带本会话最近 10 条对话（脱敏后），让医生能接住“刚才那个”的追问
        history = []
        if session_id:
            recent = (db.query(ChatMessage).filter(ChatMessage.session_id == session_id)
                      .order_by(ChatMessage.id.desc()).limit(11).all())[::-1]
            for m in recent[:-1]:
                txt = deidentify(m.content or "")
                for nm, lb in context["name_map"].items():
                    txt = txt.replace(nm, lb)
                history.append({"role": m.role, "text": txt[:1200]})
        if history:
            payload["history"] = history
        user = "问题：" + safe_question + hint + "\n数据：" + json.dumps(payload, ensure_ascii=False)
        raw, _ = call_llm(CHAT_SYSTEM, user)
        data = _parse_json(raw)
        if not isinstance(data, dict) or not data.get("answer"):
            raise ValueError("模型返回格式不符合预期")
    except Exception:
        data = _fallback_answer(safe_question, context)

    # K1：答案与当前上下文矛盾 → 不采用模型文案，退回本地事实兜底
    conflict = _check_answer_against_context(str(data.get("answer", "")), context)
    if conflict:
        data = _fallback_answer(safe_question, context)

    answer_text = str(data.get("answer", ""))
    # v4.7：回答里可能用「成员A」代称；界面按姓名展示，落库前把代称还原为真实姓名（真实姓名只存本机库）
    for real_name, label in context["name_map"].items():
        if real_name and label:
            answer_text = answer_text.replace(label, real_name)
    message = ChatMessage(
        role="assistant",
        content=answer_text,
        evidence_json=json.dumps(context["evidence"], ensure_ascii=False),
        member_labels_json=json.dumps(context["name_map"], ensure_ascii=False),
        session_id=session_id,
    )
    db.add(message)
    db.commit()
    db.refresh(message)
    return message
