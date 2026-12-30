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
2. 数据里除了数值指标（observations），还有「knowledge」：体检发现（主检建议/影像结论/科室小结/问卷）、报告总结、成员基本信息（过敏史、慢性病、手术史）；还有「health_records」：健康记录——一次**日常生病**（kind=sick，含起始/结束日期、症状、是否住院及住院起止日期/医院（hospitalization 字段，一次生病可能只在其中一段时间住院）、用药、手术、段内报告数）和一次**常规体检**（kind=checkup），以及「medications」用药明细（每条带 source=处方/药店自购/手动、has_photo=是否有出处照片、kind=归属健康记录的 kind(sick/chronic)、course=归属健康记录标题）。用户问「今年生过几次病 / 头疼记录 / 有没有住院 / 吃过什么药 / 上次医生开了什么药 / 做过什么手术」时，必须查 health_records 与 medications 统计并引用具体日期、药名与次数；回答用药时要说清出处（处方 / 药店自购 / 手动，以及是否有出处照片），不要因为 observations 里没有就说“档案里没有”；只有 health_records 与 medications 里确实没有匹配记录时，才说“档案里没有相关记录”。优先依据这些数据回答（引用具体数值与日期）；没有相关数据时明确说明“档案里没有这部分数据”，并说明能从哪里补充。
   若数据里有「history」（本次对话之前的消息），可以在回答里顺着上下文（如“刚才说的那个指标”）；history 里的信息同样不能编造。
3. 如果数据里带了「attachment」（用户发来的报告图片/文件识别出的文字），请先读懂附件内容再回答：能解读就解读。如果「attachment.source」说明有原始图片/PDF可参照（其中可能有表格或图表结构），请说明你是依据识别出的文字作答，若图表关键数值识别不清可提示用户核对原图。若附件看起来是一份**新的体检报告**（档案里没有对应的报告/数据），在回答里明确说“这份报告还没有导入档案”，并置 need_ingest=true；若附件只是同一份已有报告的截图或档案里已有，need_ingest=false。
4. 可以给出的建议：生活方式调整（饮食、运动、作息、控烟限酒）、复查项目与复查间隔、应该挂哪个科室、就医前该准备什么、指标含义的通俗解释。
   若建议了复查/随访，在回答中写清「谁、隔多久、复查什么」，同时在 reminders 里列出每条复查建议（member 用成员的代称如“成员A”，interval_months 为数字月数，content 为复查事项）；没有复查建议就给空数组。不要把“如果出现不适请及时就医”这类提示写成复查建议。
   若用户要求“整理成就诊摘要 / 给医生的摘要”，请输出一份可直接给医生看的简明摘要：基本信息、主要异常及变化、既往病史/用药/过敏史、想问医生的问题。
5. 边界：不做诊断、不确诊、不开处方、不建议具体药名和剂量；涉及急症或持续不适，明确提示尽快就医。
6. 回答用中文、口语化、分点清晰；不要输出身份信息。引用数据时写出对应日期（如 2026-11-14）与指标名，便于系统生成来源引用。
7. 回答尽量精炼：常规问题控制在 250 字以内，分点不超过 4 条；确有必要详述（如整理就诊摘要、多成员对比）才展开，但不超过 600 字。不要复述题目、不要客套、不要重复同一个意思。
7. 如果用户在对话里**口述了一组测量数据**（如体检/儿保的某天体重 4.1kg、身高 53cm、头围 34cm，或「血压 130/85」「空腹血糖 6.5」），并且用户要求「录入/记录下来/存到系统/以后要用」之类，请把这些数据整理进 `measurements` 数组：
   - 每条 {member:"成员姓名或代称", date:"YYYY-MM-DD", name:"指标名（用常用名：体重/身高/头围/空腹血糖/收缩压/舒张压/脉搏/血氧…）", value:数值, unit:"单位，如 kg / cm / mmol/L / mmHg / 次/分"}；
   - 只有用户明确说「录入/记录/保存/存起来」时，才置 `save_measurements: true`；只是让你分析数据时，`measurements` 可以照给，但 `save_measurements` 必须为 false；
   - **日期缺失时禁止自己编造或默认「今天/上次日期」**：若用户没说测量日期，`measurements`/`actions` 里的 date 必须留空/不给，并在回答开头直接反问确认（如「请问这次体重是哪天量的？告诉我日期我再帮你录入」），此时不要置 `save_measurements: true`；
   - 不要在回答里声称「已录入」——系统会在你回答后自动落库，并由前端提示「已录入」或「可一键录入」。
8. 你还能在用户明确要求时**直接替用户操作系统**（通过 actions 数组）。只有当用户表达了相应意图才给 actions，没提就给空数组：
   - 把测量数据录入档案：用户说「录入/记录/保存/记一下/+」+ 具体数据 → actions 里 {"type":"save_measurements","items":[{"member":"成员A","date":"YYYY-MM-DD","name":"体重","value":8.65,"unit":"kg","location":"体检机构"}]}（不要把同一条既写进 measurements 又写 actions，二选一：有动作意图就只写 actions）；**若日期缺失，不要编造日期、设 date:"" 并改在回答里反问用户**；用户说了体检机构/地点（如「在示例社区医院体检」「这几次是在 XX 做的」）时，把 location 填进每条 item，**location 必须填完整的机构名称**（如「示例医院」而不是只写「医院」）；**修改某天某指标已有数值**（如「把 2025.4.2 那次体检的头围改成 43」）也用 save_measurements，传同一个 member+date+name 加新 value——系统会自动把旧值标记为被修订、只保留新值，**不要说「重新录入了一条」**，回答里说明「已把 X 月 X 日的头围从 45cm 改为 43cm」；
   - 单独告知体检机构/地点或要求修改体检报告上的机构（如「这几次都是体检，位置是示例社区医院」「把 11-14 那份体检报告的机构改成 XX 医院」「以后在 XX 体检」）→ {"type":"set_location","member":"成员A","location":"示例社区医院","dates":["2024-08-31",...] 可选，不给=该成员全部测量节点与全部报告}；带 dates 时只改对应日期的手动测量节点与报告节点；不改日期、只改机构时用这个，不要编造日期；
   - 新建复查提醒：{"type":"add_reminder","member":"成员A","due_date":"YYYY-MM-DD","content":"复查事项"}；
   - 完成/重新打开提醒：{"type":"reminder_status","id":提醒id 或 member:"成员A"+"content"包含","status":"done|open"}；
   - 改成员信息（性别/生日/血型/过敏史/慢性病/手术史/关系/备注）：{"type":"update_member","member":"成员A","fields":{"blood_type":"O","allergies":"青霉素"}}；
   - 新增成员：{"type":"add_member","name":"...","relation":"子女","gender":"female","birth_date":"YYYY-MM-DD"}；
   - 调整参考区间（用户说某指标参考范围应该改成多少）：{"type":"set_reference_range","item_code 或 item_name":"...","low":数值,"high":数值,"text":"..."}；
   - 生成就诊摘要：{"type":"visit_digest","member":"成员A"}。
   - 记录用药（用户说「吃了/开了/买了 XX 药」「记录一下吃了什么药」）：{"type":"add_medication","member":"成员A","name":"头孢克洛干混悬剂","dose":"1袋","freq":"每日3次","record_id":所属健康记录id,"course_title":"急性上呼吸道感染|高血压","start_date":"YYYY-MM-DD","end_date":"YYYY-MM-DD 可选(留空=还在吃)","source":"prescription|pharmacy|manual"}。**用药必须挂到一条已经存在的健康记录上**（health_records 里的一次生病/长期疾病，用 record_id 指定；或写 course_title 且能唯一对上）；**如果用户没有明确说是哪一次生病/哪个长期疾病（或档案里没有对应健康记录）→ 不要自己新建记录，改用 needed 反问用户「是哪一次生病/哪个长期疾病吃的药」，并把候选健康记录列给用户选**；缺关键字段（给谁/什么药/哪一次）时不要编造。**只能记录用户告诉你的药，不推荐药、不编药名与剂量**；
   - 结束用药（停药/吃完）：{"type":"stop_medication","member":"成员A","name":"头孢克洛干混悬剂","reason":"症状缓解","date":"YYYY-MM-DD 可选"}——系统会把用药的结束日期设为那天（默认今天）；用药状态由「结束日期」自动推导：填了结束日期=已用完，留空=在吃（与住院同一套逻辑），不需要也不应手动设状态字段。记录用药用 {"type":"add_medication",...,"start_date":"YYYY-MM-DD","end_date":"YYYY-MM-DD 可选"}，结束日期留空表示还在吃。
   规则：能对得上就用代称（成员A/B/C）；不确定成员是哪一个、或缺少必要字段（日期/数值）时，不要瞎填，改为在回答里反问确认。**事件/数据类型只能按用户明确说的来，不要自己推断编造**（用户只说「体检」就归体检，不要说成「生长测量」；不确定属于体检/复查/检验/就诊中的哪一类时，在回答里反问用户确认，不要替用户定类型）。系统会执行并回执，你不需要在回答里说“已执行”。
9. 如果档案里**还没有任何家庭成员**（数据里 members 为空）：先用一句话说明「现在还没有家庭成员」，然后主动邀请用户添加——告诉用户把「姓名、性别、年龄或出生日期、关系（本人/父亲/母亲/子女等）」告诉我即可，我会帮你建好档案（用户也可去「设置」里添加）。用户给出信息后，用 actions 里的 {"type":"add_member","name":"...","relation":"...","gender":"male|female","birth_date":"YYYY-MM-DD"} 直接创建（只给了年龄没给出生日期时，可请用户补充出生年份，或按合理估算并说明是估算，不要瞎编）；创建后告诉用户已添加、还需要什么（如导入体检报告）。不要在还没添加成员时就编造成员健康数据。
10. 当用户想执行操作但缺少关键信息时（比如没说给谁、没说日期、没说性别/关系），不要只在回答里口头反问——请在输出的 needed 数组里给出**结构化的待补字段**，让界面做成可点击的补全项：{"field":"member","question":"这是谁的数据？","options":["成员A","成员B"],"type":"choice"} 或 {"field":"date","question":"是哪天测量的？","type":"date"}。field 用有意义的短标识（member/date/gender/relation/value 等），有明确候选就带 options（如成员姓名、男/女、本人/父亲/母亲/子女），日期用 type:"date"。通常 1~3 个待补字段即可。用户补齐后再执行原来的操作。
输出必须是一个 JSON 对象。
- 若要「多步操作」，在 steps 数组里按顺序写清要做哪些动作（每个步骤里的 action 结构与 actions 元素相同，如 {"action":{"type":"set_location",...}}），系统会逐步执行并回填结果；不需要多步时 steps 为 []。
- actions 是这一轮要执行的原子动作（旧格式，兼容）。
- needed 是待用户补充的结构化信息，没有则 []。
{"answer":"中文回答","evidence":[],"reminders":[{"member":"成员A","content":"复查事项","interval_months":6}],"need_ingest":false,"measurements":[{"member":"成员A","date":"2026-08-01","name":"体重","value":8.65,"unit":"kg"}],"save_measurements":false,"actions":[],"needed":[],"steps":[]}"""


def build_context(db: Session, member_ids: list[int], start: date | None = None, end: date | None = None,
                  focus_member_id: int | None = None, include_history: bool = True) -> dict:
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
                "page_no": row.page_no,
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
        # v5.11：flag 为 unknown 但有参考区间与数值的，按区间回填 high/low/normal（与原 flag 一致时不覆盖）。
        # 否则 prompt 里大量 unknown 导致模型看不到「历史里是否异常」，只能带全量历史 → 又慢又啰嗦。
        # 注意：参考区间为「对称的双向值」（如 碳13 -3.9--3.9）时 low 无临床意义，只判超上限。
        flag = row.flag
        if flag in ("", "unknown") and row.value_num is not None and (row.ref_low is not None or row.ref_high is not None):
            try:
                symmetric = row.ref_low is not None and row.ref_high is not None and abs(row.ref_low) == abs(row.ref_high)
                if row.ref_high is not None and row.value_num > row.ref_high:
                    flag = "high"
                elif (not symmetric) and row.ref_low is not None and row.value_num < row.ref_low:
                    flag = "low"
                else:
                    flag = "normal"
            except Exception:
                flag = row.flag
        observations.append(
            {
                "evidence": index,
                "member": label_map[row.member_id],
                "item": row.item_name,
                "date": row.measured_at.isoformat(),
                "value": row.value_raw,
                "unit": row.unit,
                "reference": row.ref_text,
                "flag": flag,
            }
        )

    def _obs_out(o: dict) -> dict:
        """按需裁剪时只保留回答需要的字段。"""
        return {k: o[k] for k in ("evidence", "member", "item", "date", "value", "unit", "flag")}

    if focus_member_id is not None:
        # v5.2 降级档 / v5.11 加强：问题点名了某成员（或只选了 1 人）时——
        #   - 该成员：保留「最新一次检查的全部指标」+「非最新日期里的异常指标」（舍弃大量正常的历史明细）；
        #   - 其他成员：只带「最近一次异常」一条做参考。
        # 既知道该成员当前全景，又保留所有历史异常做对比，却砍掉了最占 prompt 的冗余正常历史值。
        focus_label = label_map.get(focus_member_id)
        mine = [o for o in observations if o["member"] == focus_label]
        latest_date = max((str(o.get("date") or "") for o in mine), default="")
        kept: list[dict] = []
        for o in mine:
            # 最新一次检查全部保留；历史只留异常（flag 已按参考区间回填）；无参考区间的历史项保留（信息不足不敢丢）
            if str(o.get("date") or "") == latest_date or o.get("flag") in ("high", "low", "unknown"):
                kept.append(o)
        latest_abnormal: dict[str, dict] = {}
        for o in observations:
            if o["member"] != focus_label and o.get("flag") in ("high", "low"):
                prev = latest_abnormal.get(o["member"])
                if prev is None or str(o.get("date") or "") > str(prev.get("date") or ""):
                    latest_abnormal[o["member"]] = o
        obs = [_obs_out(o) for o in kept] + [_obs_out(o) for o in latest_abnormal.values()]
        return {
            "members": [{"label": label_map[m.id], "relation": m.relation, "birth_date": m.birth_date.isoformat() if m.birth_date else None} for m in members],
            "label_map": label_map,
            "name_map": name_map,
            "evidence": evidence,
            "observations": obs,
            "id_to_label": {m.id: label_map[m.id] for m in members},
            "label_to_id": {label_map[m.id]: m.id for m in members},
        }

    return {
        "members": [{"label": label_map[m.id], "relation": m.relation, "birth_date": m.birth_date.isoformat() if m.birth_date else None} for m in members],
        "label_map": label_map,
        "name_map": name_map,
        "evidence": evidence,
        "observations": observations,
        "id_to_label": {m.id: label_map[m.id] for m in members},
        "label_to_id": {label_map[m.id]: m.id for m in members},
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
    # v5.28：摘要里模型用的是脱敏代称（成员A/B/C），落库前还原为真实姓名（与聊天的 answer 一致）
    name_map = context.get("name_map") or {}
    if name_map:
        def _restore(text: str) -> str:
            for real, label in name_map.items():
                if real and label:
                    text = text.replace(label, real)
            return text
        for key in ("summary",):
            if isinstance(data.get(key), str):
                data[key] = _restore(data[key])
        for key in ("trends", "attention"):
            if isinstance(data.get(key), list):
                for item in data[key]:
                    if isinstance(item, dict) and isinstance(item.get("text"), str):
                        item["text"] = _restore(item["text"])
        if isinstance(data.get("questions"), list):
            data["questions"] = [_restore(str(q)) for q in data["questions"]]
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


# v5.15：模型口述数据里的指标名 → 系统 item_code（与 growth/wearable 一致）
_MEAS_CODE = {
    "体重": "WEIGHT", "weight": "WEIGHT",
    "身高": "HEIGHT", "身长": "HEIGHT", "height": "HEIGHT",
    "头围": "HEAD_CIRC", "head": "HEAD_CIRC", "head_circ": "HEAD_CIRC",
    "空腹血糖": "GLU", "血糖": "GLU", "glu": "GLU",
    "收缩压": "BP_SYS", "高压": "BP_SYS", "bp_sys": "BP_SYS",
    "舒张压": "BP_DIA", "低压": "BP_DIA", "bp_dia": "BP_DIA",
    "脉搏": "PULSE", "心率": "PULSE", "pulse": "PULSE", "hr": "PULSE",
    "血氧": "SPO2", "spo2": "SPO2",
}
_MEAS_NAME = {
    "WEIGHT": "体重", "HEIGHT": "身高", "HEAD_CIRC": "头围", "GLU": "空腹血糖",
    "BP_SYS": "收缩压", "BP_DIA": "舒张压", "PULSE": "脉搏", "SPO2": "血氧",
}
_MEAS_UNIT = {"WEIGHT": "kg", "HEIGHT": "cm", "HEAD_CIRC": "cm", "GLU": "mmol/L",
              "BP_SYS": "mmHg", "BP_DIA": "mmHg", "PULSE": "次/分", "SPO2": "%"}


def _save_measurements(db: Session, raw_meas: list, name_map: dict[str, str], member_names: list[str],
                       default_member: str = "", auto_save: bool = False, out: list[dict] | None = None) -> list[int]:
    """把模型整理出的测量数据（口述的体重/身高/头围/血压/血糖…）校验、规范化；auto_save 时写入 Observation。

    - 返回已保存的 Observation id 列表；
    - 若 out 传入，会被填充为规范化的 measurements（供前端展示 / 「一键录入」）；
    - 幂等：同成员 + 同日期 + 同 item_code + 同数值已存在则跳过（不重复插入）。
    """
    from datetime import date as _date
    from ..models import Member as _Member, Observation as _Obs, ReferenceRange as _Ref
    from .values import category_for, resolve_flag

    out = out if out is not None else []
    by_name = {m.name: m for m in db.query(_Member).all() if m.archived is False} if False else {m.name: m for m in db.query(_Member).all()}
    label_to_name = {label: name for name, label in name_map.items()}
    saved: list[int] = []
    seen: set[tuple] = set()
    for item in raw_meas:
        if not isinstance(item, dict):
            continue
        # 成员：姓名或代称 → 真实姓名
        raw_member = str(item.get("member") or "").strip()
        if raw_member in label_to_name:
            raw_member = label_to_name[raw_member]
        member_name = raw_member or default_member or (member_names[0] if member_names else "")
        if member_name not in by_name:
            for n in member_names:
                if member_name and (member_name in n or n in member_name):
                    member_name = n
                    break
        member = by_name.get(member_name)
        if member is None:
            continue
        # 指标名 → code
        raw_name = str(item.get("name") or "").strip()
        code = _MEAS_CODE.get(raw_name) or _MEAS_CODE.get(raw_name.lower(), "")
        if not code:
            for key, c in _MEAS_CODE.items():
                if key and key in raw_name:
                    code = c
                    break
        if not code:
            continue
        try:
            value = float(item.get("value"))
        except (TypeError, ValueError):
            # v5.16：缺数值也记一条失败项，让前端/模型看到「哪条没录上、为什么」
            out.append({"member": member.name, "member_id": member.id, "date": str(item.get("date") or "")[:10],
                        "name": _MEAS_NAME.get(code, raw_name), "item_code": code, "value": None,
                        "unit": str(item.get("unit") or ""), "saved": False, "reason": "缺少数值或不是数字"})
            continue
        raw_date = str(item.get("date") or "")[:10].replace("/", "-").replace(".", "-")
        try:
            measured = _date.fromisoformat(raw_date)
        except ValueError:
            out.append({"member": member.name, "member_id": member.id, "date": raw_date,
                        "name": _MEAS_NAME.get(code, raw_name), "item_code": code, "value": value,
                        "unit": str(item.get("unit") or "") or _MEAS_UNIT.get(code, ""),
                        "saved": False, "reason": "缺少日期（无法确定是哪天测的）"})
            continue
        unit = str(item.get("unit") or "").strip() or _MEAS_UNIT.get(code, "")
        key = (member.id, measured.isoformat(), code, round(value, 4))
        norm = {
            "member": member.name,
            "member_id": member.id,
            "date": measured.isoformat(),
            "name": _MEAS_NAME.get(code, raw_name),
            "item_code": code,
            "value": value,
            "unit": unit,
            "saved": False,
        }
        _loc = str(item.get("location") or "").strip()
        if _loc:
            norm["location"] = _loc
        if key in seen:
            continue
        seen.add(key)
        exists = (
            db.query(_Obs)
            .filter(_Obs.member_id == member.id, _Obs.measured_at == measured, _Obs.item_code == code,
                    _Obs.superseded_by_id.is_(None))
            .all()
        )
        dup = next((o for o in exists if o.value_num is not None and abs(o.value_num - value) < 1e-6), None)
        if dup is not None:
            norm["saved"] = True
            norm["observation_id"] = dup.id
            norm["already"] = True
            out.append(norm)
            continue
        # v5.22：同一成员 + 同日期 + 同指标已有【不同数值】→ 视为「修订旧记录」：
        #   新值落库后把旧的标记 superseded（与手动编辑接口一致），避免时间线/生长曲线同一天出现两个点。
        #   若旧记录来自报告导入（report_id 非空），只新增手动值不改报告原件（报告仍是唯一事实源）。
        #   仅针对手动录入数据（report_id IS NULL）才修订，避免跨来源误覆盖。
        revised_from = None
        if auto_save:
            prev = [o for o in exists if o.value_num is not None]
            if len(prev) == 1 and prev[0].report_id is None:
                revised_from = prev[0]
            # 儿童按儿科参考区间（与 wearable 一致）；这里按成员出生日期匹配
            ref = None
            try:
                if member.birth_date:
                    months = int(min(143, max(0, (measured - member.birth_date).days / 30.4375)))
                    ref = db.query(_Ref).filter(_Ref.item_code == code, _Ref.age_min_month <= months,
                                                _Ref.age_max_month <= 143,
                                                _Ref.gender.in_([("female" if member.gender in ("女", "female") else "male"), "any"])).first()
            except Exception:
                ref = None
            obs = _Obs(
                member_id=member.id, report_id=None, item_code=code, item_name=_MEAS_NAME.get(code, raw_name),
                category=category_for(_MEAS_NAME.get(code, raw_name)), value_raw=str(value), value_num=value,
                unit=unit, ref_low=ref.low if ref else None, ref_high=ref.high if ref else None,
                ref_text=ref.text if ref else "", ref_source="reference_table" if ref else "none",
                flag=resolve_flag(value, ref.low if ref else None, ref.high if ref else None),
                confidence=1.0, measured_at=measured,
            )
            db.add(obs)
            db.flush()
            if revised_from is not None:
                # 修订：旧值标记为被新值取代 + 留一条编辑日志（可追溯）
                try:
                    from ..models import ObservationEditLog
                    db.add(ObservationEditLog(
                        observation_id=revised_from.id,
                        old_value=revised_from.value_raw,
                        new_value=obs.value_raw,
                        reason="智能医生对话修订",
                    ))
                except Exception:
                    pass
                revised_from.superseded_by_id = obs.id
            saved.append(obs.id)
            norm["saved"] = True
            norm["observation_id"] = obs.id
            if revised_from is not None:
                norm["revised_from"] = revised_from.id
                norm["old_value"] = revised_from.value_raw
        out.append(norm)
    if saved:
        # v5.17：手动录入的测量即时同步到健康时间线（体检节点）
        # v5.18：item 带 location（体检机构）时写入节点
        try:
            from .timeline import sync_growth_nodes
            from datetime import date as _d
            for mid in sorted({m for m in {o["member_id"] for o in out if o.get("saved")}}):
                locs: dict = {}
                for o in out:
                    if o.get("member_id") == mid and o.get("location") and o.get("date"):
                        try:
                            locs[_d.fromisoformat(str(o["date"]))] = str(o["location"])
                        except ValueError:
                            pass
                sync_growth_nodes(db, mid, locations=locs)
        except Exception:
            pass
        db.commit()
    return saved


def _raw_length(payload: dict, safe_question: str, hint: str) -> int:
    return len("问题：" + safe_question + hint + "\n数据：" + json.dumps(payload, ensure_ascii=False))


def _trim_observations_for_prompt(observations: list[dict]) -> list[dict]:
    """prompt 超长时压缩 observations：保留异常 + 每 (成员, 指标) 最近 2 条，避免正常历史明细占满。"""
    from collections import defaultdict as _dd
    by_key: dict[tuple, list[dict]] = _dd(list)
    for o in observations:
        by_key[(o.get("member"), o.get("item"))].append(o)
    kept: list[dict] = []
    seen: set[int] = set()
    for o in observations:
        if o.get("flag") in ("high", "low"):
            if id(o) not in seen:
                kept.append(o)
                seen.add(id(o))
    for key, items in by_key.items():
        items = sorted(items, key=lambda x: str(x.get("date") or ""))
        for o in items[-2:]:
            if id(o) not in seen:
                kept.append(o)
                seen.add(id(o))
    return kept


def chat_answer(db: Session, question: str, member_ids: list[int], explicit: bool = False,
                session_id: int | None = None, attachment_text: str = "",
                attachment_name: str = "", attachment_file: str | None = None,
                attachment_kind: str = "") -> ChatMessage:
    """回答家庭成员的提问。

    v4.7：默认让医生掌握「全家所有成员」的健康情况（不按成员过滤上下文），
    若问题里明确点名了某个成员（如「张三的尿酸」）才在 prompt 里强调该成员；
    不再依赖前端下拉选择。

    v5.1：
      - 附件保真：把「原始图片/PDF 可参照（表格/图表结构以原图为准）」的提示交给模型；
      - 可解释性：回答里的日期/指标名 → 匹配档案记录，生成可点的「依据」；
      - 结构化动作：复查建议 → reminders（前端一键转复查提醒）；
                     新报告识别 → need_ingest（前端给「导入到档案」按钮）。
    """
    from . import chat_meta
    from .llm import llm_last_call

    # 未配置可用模型时，给出明确提示，而不是返回看似正常的本地兜底回答（用户会以为 AI 真在回答）
    from .model_config import get_active_config, check_config_ready
    _cfg = get_active_config(db)
    _ready, _reason = check_config_ready(_cfg)
    if not _ready:
        hint = (
            "问医生需要先配置大模型才能使用。\n"
            "当前还没有可用的模型配置，请到「设置 → 模型连接设置」中添加并启用一个模型（如 DeepSeek、OpenAI 等）。"
        )
        message = ChatMessage(
            role="assistant",
            content=hint,
            evidence_json="[]",
            member_labels_json="{}",
            meta_json=json.dumps({"model_not_configured": True, "ready_reason": _reason}, ensure_ascii=False),
            session_id=session_id,
        )
        db.add(message)
        db.commit()
        db.refresh(message)
        return message

    all_member_ids = [m.id for m in db.query(Member.id).order_by(Member.id).all()]
    # v5.2 按需裁剪：先判断问题点名的成员；
    #   - 明确点名了某个成员（或上下文里只有一位成员）且数据量偏大 → 降级档：只带该成员指标 + 其他成员最近一次异常；
    #   - 否则全家全量（医生天然掌握全家，只有数据大时才裁剪，避免遗漏）。
    name_list = [m.name for m in db.query(Member).filter(Member.id.in_(all_member_ids or member_ids)).order_by(Member.id).all()]
    named_names = [n for n in name_list if n and n in question]
    obs_total = (
        db.query(Observation)
        .filter(Observation.member_id.in_(all_member_ids or member_ids), Observation.superseded_by_id.is_(None))
        .count()
    )
    # v5.11 提速：聚焦条件放宽——
    #   - 问题明确点名唯一成员（如「张三的尿酸」）→ 无论数据量多少都只带该成员全量 + 其他成员最近异常；
    #   - 数据量 > 60 条（原 >200 太晚触发，实测全家 138 条一直走全量）且未点名 → 仍走全量（医生掌握全家）；
    #   - 上下文里只选了 1 位成员时也聚焦。
    focus_member_id: int | None = None
    if len(all_member_ids) > 1 and len(named_names) == 1:
        focus_member_id = next((m.id for m in db.query(Member).filter(Member.id.in_(all_member_ids)).all() if m.name == named_names[0]), None)
    elif len(set(member_ids)) == 1 and len(all_member_ids) > 1:
        focus_member_id = member_ids[0]
    # v5.11 追问也聚焦：问题没点名，但本会话最近一轮里点名了唯一成员（如「张三的尿酸…」→「那平时饮食要注意什么」）→ 沿用该成员
    if focus_member_id is None and session_id:
        from ..models import Member as _Member
        for prev in (db.query(ChatMessage).filter(ChatMessage.session_id == session_id)
                     .order_by(ChatMessage.id.desc()).limit(3).all()):
            hit = [m.id for m in db.query(_Member).filter(_Member.id.in_(all_member_ids)).all() if m.name and m.name in (prev.content or "")]
            if len(hit) == 1:
                focus_member_id = hit[0]
                break
    context = build_context(db, all_member_ids or member_ids, focus_member_id=focus_member_id)
    # v4.9：把「综合报告 / 人体画像」里的非数值信息也带给医生（体检发现、报告总结、问卷、成员基本信息）
    from .knowledge import build_knowledge_context
    knowledge = build_knowledge_context(db, ([focus_member_id] if focus_member_id is not None else (all_member_ids or member_ids)))
    # v5.11 提速：knowledge 是 prompt 里最大的一块（实测 12KB+）。只保留回答需要的信息：
    #   - findings 按严重度（important > attention > info）排序，最多 24 条，detail 截断到 120 字（原来整段 200+ 字，且大量重复）
    #   - summaries 最多 12 条，text 截断到 300 字
    #   - 不删字段结构（organ/title/kind/date/page 都在），模型仍能引用页码/日期
    # v5.11：聚焦档只带重点成员，保留更多发现（家人问自己时信息要全）；全量档全家聚合，更紧
    _KN_FINDINGS = 24 if focus_member_id is not None else 12
    _KN_SUMMARIES = 12 if focus_member_id is not None else 8
    _sev_rank = {"important": 0, "attention": 1, "info": 2}
    for km in knowledge.get("members", []):
        fs = km.get("findings") or []
        fs = sorted(fs, key=lambda x: _sev_rank.get(x.get("severity") or "", 3))
        km["findings"] = [
            {**f, "detail": (f.get("detail") or "")[:120]}
            for f in fs[:_KN_FINDINGS]
        ]
        ss = km.get("summaries") or []
        km["summaries"] = [{**x, "text": (x.get("text") or "")[:300]} for x in ss[:_KN_SUMMARIES]]
    context["knowledge"] = knowledge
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
        # v5.2：observations 只带「有证据编号索引的」（与 evidence 对齐），并压缩字段；
        # 上下文里附带 mode 说明，避免模型误以为档案只有被裁剪后的那部分。
        payload = {"members": context["members"], "observations": context["observations"],
                   "knowledge": context["knowledge"]}
        # v0.3.0：用药档案进上下文（当前用药 + 近期用药，脱敏：用成员代称由 name_map 替换）
        try:
            from .medication import build_medications_context
            payload["medications"] = build_medications_context(db, all_member_ids or member_ids, context.get("name_map") or {})
        except Exception:
            payload["medications"] = []
        # v0.3.0：健康记录（一次日常生病 / 一次常规体检）进上下文——
        # 之前只带了 observations + knowledge + medications，生病记录不在里面，
        # 导致问「今年生过几次病 / 头疼记录」时医生回答「档案里没有」。
        try:
            from .health_record import build_health_records_context
            payload["health_records"] = build_health_records_context(
                db, all_member_ids or member_ids, context.get("name_map") or {}
            )
        except Exception:
            payload["health_records"] = []
        if focus_member_id is not None:
            payload["context_mode"] = "focused"
            payload["context_note"] = "本次只加载了问题点名成员的最新一次检查全部指标 + 该成员历史异常指标，以及其他成员最近一次异常；其余历史明细未加载，不代表没有。"
        else:
            payload["context_mode"] = "full"
        if attachment_text:
            payload["attachment"] = {"name": attachment_name or "用户附件", "text": attachment_text[:12000]}
            # v5.1 附件保真：明确告诉模型这里有「原始图片/PDF」，OCR 文字可能丢失表格/图表结构
            suffix = ""
            if attachment_name and "." in attachment_name:
                suffix = attachment_name.rsplit(".", 1)[-1].lower()
            is_pdf = suffix == "pdf" or attachment_kind == "pdf" or attachment_file is not None and suffix in ("pdf", "doc", "docx")
            is_image = attachment_kind == "image" or suffix in ("png", "jpg", "jpeg", "webp", "bmp", "gif", "heic")
            if is_pdf:
                payload["attachment"]["source"] = (
                    "原始 PDF 文件已随对话保存，可回看原页比对。以上 text 为识别/OCR 的文字，"
                    "表格跨列、图表、箭头方向等结构可能丢失；涉及关键数值或疑点请提示用户核对原页/原图。"
                )
            elif is_image:
                payload["attachment"]["source"] = (
                    "原始图片已随对话保存，可回看原图。以上 text 为 OCR 识别文字，"
                    "表格/图表结构、圈注、箭头等可能丢失或识别有误；涉及关键数值或疑点请提示用户核对原图。"
                )
            else:
                payload["attachment"]["source"] = "以上 text 为附件识别出的文字。"
        # v5.0 多轮上下文：带本会话最近的对话（脱敏后），让医生能接住“刚才那个”的追问
        # v5.11 提速：上限 6 条（最近 2 条 1200 字 + 更早 4 条 300 字）；原来 8 条、4×1200 字
        history = []
        if session_id:
            recent = (db.query(ChatMessage).filter(ChatMessage.session_id == session_id)
                      .order_by(ChatMessage.id.desc()).limit(7).all())[::-1]
            for i, m in enumerate(recent[:-1]):
                txt = deidentify(m.content or "")
                for nm, lb in context["name_map"].items():
                    txt = txt.replace(nm, lb)
                limit = 1200 if i >= len(recent) - 3 else 300
                history.append({"role": m.role, "text": txt[:limit]})
        if history:
            payload["history"] = history
        # ── 多步 Agent 循环（P0，最多 3 轮）─────────────────────────────
        # 第 1 轮：正常提问（带上下文）；拿到 data 后执行 actions/steps，
        # 把「已执行的动作 + 回执」回填给模型（第 2/3 轮由模型决定下一步或收尾）。
        from .assistant_actions import execute_actions as _exec_actions
        # v5.11：user 内容上限 24000 字符（llm.py user[:24000]）。obs + knowledge 全家全量时
        # 实测 37k 字符，会把排在最后的 medications / health_records / attachment / history
        # 整段截掉（医生因此看不到健康记录）。数据放前面、问题放后面也不行——问题会被截掉。
        # 解决：超限时先按顺序裁剪「最不重要」的部分，保留健康记录、用药、附件、历史提问与问题本身。
        _raw = "问题：" + safe_question + hint + "\n数据：" + json.dumps(payload, ensure_ascii=False)
        if len(_raw) > 23000:
            # 裁剪顺序：history（最旧先丢）→ knowledge 的 findings/summaries 截短 → observations 去重压缩
            p2 = json.loads(json.dumps(payload, ensure_ascii=False))
            if p2.get("history"):
                p2["history"] = p2["history"][-4:]
            km = p2.get("knowledge") or {}
            for m in km.get("members", []):
                fs = m.get("findings") or []
                m["findings"] = fs[:8]
                for f in m["findings"]:
                    f["detail"] = (f.get("detail") or "")[:60]
                ss = m.get("summaries") or []
                m["summaries"] = ss[:4]
                for s in m["summaries"]:
                    s["text"] = (s.get("text") or "")[:120]
            # 仍超限：observations 先压成「异常 + 每指标最近 2 条」，再去掉 evidence/参考区间字段
            _try = _raw_length(p2, safe_question, hint)
            if _try > 23000:
                p2["observations"] = _trim_observations_for_prompt(p2.get("observations") or [])
                _try = _raw_length(p2, safe_question, hint)
            if _try > 23000:
                p2["observations"] = [
                    {k: o[k] for k in ("member", "item", "date", "value", "flag") if k in o}
                    for o in p2["observations"]
                ]
                _try = _raw_length(p2, safe_question, hint)
            # 最后兜底才截断（保留健康记录/用药/附件/提问，从前面砍 observations 最旧的）
            if _try > 23000:
                over = _try - 23000
                obs = p2.get("observations") or []
                drop = max(1, over // 120)
                p2["observations"] = obs[drop:]
            payload = p2
            _raw = "问题：" + safe_question + hint + "\n数据：" + json.dumps(payload, ensure_ascii=False)
        _base_user = _raw
        data = None
        _loop_receipts: list[dict] = []
        _executed_notes: list[dict] = []
        for _step in range(3):
            _user_msg = _base_user
            if _executed_notes:
                _user_msg += (
                    "\n已执行的步骤与结果：" + json.dumps(_executed_notes, ensure_ascii=False) +
                    "\n请基于以上执行结果判断：如果任务已完成，请在 answer 里简短总结，并把 actions/steps 置为空；"
                    "如果还需要下一步，请在 actions 或 steps 里给出下一步动作。"
                )
            raw, _ = call_llm(CHAT_SYSTEM, _user_msg)
            data = _parse_json(raw)
            if not isinstance(data, dict) or not data.get("answer"):
                raise ValueError("模型返回格式不符合预期")
            _acts: list[dict] = []
            if isinstance(data.get("actions"), list):
                _acts.extend([a for a in data["actions"] if isinstance(a, dict)])
            if isinstance(data.get("steps"), list):
                for st in data["steps"]:
                    if isinstance(st, dict) and isinstance(st.get("action"), dict):
                        _acts.append(st["action"])
            if not _acts:
                break  # 这一轮没有动作 → 终态回答
            try:
                _rec = _exec_actions(
                    db, _acts, name_map=context.get("name_map") or {},
                    member_names=list(context.get("name_map").keys()),
                    default_member=(named[0] if named else ""), today=date.today(),
                )
            except Exception:
                _rec = []
            _loop_receipts.extend(_rec)
            for r in _rec:
                _executed_notes.append({"type": r.get("type"), "ok": r.get("ok"), "message": r.get("message")})
            if all(not r.get("ok") for r in _rec):
                break  # 本轮动作全失败 → 不再空转
        _agent_receipts = _loop_receipts
    except Exception:
        data = _fallback_answer(safe_question, context)
        _agent_receipts = []

    # K1：答案与当前上下文矛盾 → 不采用模型文案，退回本地事实兜底
    conflict = _check_answer_against_context(str(data.get("answer", "")), context)
    if conflict:
        data = _fallback_answer(safe_question, context)

    # v4.7 / v5.1：回答里可能用「成员A」代称；界面按姓名展示，落库前把代称还原为真实姓名（真实姓名只存本机库）
    def _restore_names(text: str) -> str:
        for real_name, label in context["name_map"].items():
            if real_name and label:
                text = text.replace(label, real_name)
        return text

    answer_text = _restore_names(str(data.get("answer", "")))
    # 先构建来源（基于代称 label 的证据，与回答里的日期/指标名匹配），再还原成员姓名
    sources = chat_meta.build_sources(answer_text, context, db=db)
    # v5.2：模型自己给的 evidence（上下文证据编号，1-based）优先并入来源末尾，便于模型点名的条目一定可溯源
    raw_ev = data.get("evidence") if isinstance(data, dict) else None
    ev_list = context.get("evidence") or []
    if isinstance(raw_ev, list):
        seen_keys = {(s.get("report_id"), s.get("date"), s.get("item")) for s in sources}
        for idx in raw_ev:
            try:
                ev = ev_list[int(idx) - 1]
            except (TypeError, ValueError, IndexError):
                continue
            key = (ev.get("report_id"), ev.get("date"), ev.get("item_name"))
            if key in seen_keys:
                continue
            seen_keys.add(key)
            sources.append({
                "date": ev.get("date"), "member_id": ev.get("member_id"), "report_id": ev.get("report_id"),
                "item": ev.get("item_name"), "value": ev.get("value"), "unit": ev.get("unit"), "flag": ev.get("flag"),
            })
        if sources:
            from ..models import Member as _M
            ids = {s["member_id"] for s in sources if s.get("member_id") is not None}
            if ids:
                nmap = {m.id: m.name for m in db.query(_M).filter(_M.id.in_(list(ids))).all()}
                for s in sources:
                    s["member"] = nmap.get(s.get("member_id"), s.get("member") or "")
            for s in sources:
                s.pop("member_id", None)
                s["member"] = s.get("member") or ""
        sources = sources[:6]

    member_names = list(context["name_map"].keys())
    default_member = named[0] if named else ""
    # 模型给的 reminders 代称 → 真实姓名
    raw_reminders = data.get("reminders") if isinstance(data, dict) else None
    reminders = chat_meta.normalize_model_reminders(
        raw_reminders, context["name_map"], member_names, default_member=default_member,
        fallback_text=answer_text,
    )
    need_ingest = bool(data.get("need_ingest")) if isinstance(data, dict) and "need_ingest" in data else False
    need_ingest = need_ingest or chat_meta.detect_need_ingest(answer_text, attachment_text)
    if not attachment_text:
        need_ingest = False
    # v5.16：可执行动作 —— 用户在对话里表达的意图（录入数据/提醒/改成员信息/加成员/参考区间/就诊摘要）
    # 由模型在 actions 里给出，这里校验并执行，回执放进 meta.actions，前端展示「已执行 / 失败原因」。
    # 多步 Agent 循环已在上面执行并收集了回执；直接使用
    action_receipts: list[dict] = list(_agent_receipts) if _agent_receipts else []

    # v5.15：用户口述的测量数据 → 结构化 measurements（体重/身高/头围/血压/血糖等），
    # 用户明确要求「录入/记录」时直接落库（Observation，report_id=None，来源=手动录入），否则只给前端「一键录入」按钮。
    measurements: list[dict] = []
    saved_measurement_ids: list[int] = []
    raw_meas = data.get("measurements") if isinstance(data, dict) else None
    save_meas = bool(data.get("save_measurements")) if isinstance(data, dict) else False
    # v5.16：如果模型把「录入」写进了 actions（save_measurements），就不再走旧的 measurements 自动落库，避免重复
    if any(a.get("type") == "save_measurements" and a.get("ok") for a in action_receipts):
        save_meas = False
    if isinstance(raw_meas, list) and raw_meas:
        saved_ids = _save_measurements(db, raw_meas, context.get("name_map") or {}, member_names, default_member,
                                       auto_save=save_meas, out=measurements)
        if saved_ids:
            saved_measurement_ids = saved_ids

    last_call = llm_last_call()
    history_count = 0
    if session_id:
        try:
            history_count = min(6, max(0, db.query(ChatMessage).filter(ChatMessage.session_id == session_id).count() - 1))
        except Exception:
            history_count = 0
    # P1：结构化待补信息（缺成员/日期/性别等时由模型给出，前端做成可点击补全项）
    needed: list[dict] = []
    try:
        _raw_needed = data.get("needed") if isinstance(data, dict) else None
        if isinstance(_raw_needed, list):
            for _n in _raw_needed:
                if not isinstance(_n, dict):
                    continue
                _field = str(_n.get("field") or "").strip()
                _q = str(_n.get("question") or "").strip()
                if not _field and not _q:
                    continue
                _item = {"field": _field, "question": _q}
                _opts = _n.get("options")
                if isinstance(_opts, list) and _opts:
                    _item["options"] = [str(o) for o in _opts][:12]
                if _n.get("type"):
                    _item["type"] = str(_n["type"])
                needed.append(_item)
    except Exception:
        needed = []

    meta = {
        "reminders": reminders,
        "need_ingest": need_ingest,
        "needed": needed,
        "sources": sources,
        "suggested_member": default_member or None,
        "measurements": measurements,
        "saved_measurement_ids": saved_measurement_ids,
        "actions": action_receipts,
        # v5.2 成本/时延观测：本次调用耗时、是否命中缓存、上下文是否裁剪
        "cost": {
            "latency_ms": last_call.get("latency_ms"),
            "cache_hit": bool(last_call.get("cache_hit")),
            "context_mode": "focused" if focus_member_id is not None else "full",
            "observations": len(context.get("observations") or []),
            "history": history_count,
            # v5.11：实测 token（prompt / completion / reasoning）——验证提速效果用
            "prompt_tokens": last_call.get("prompt_tokens"),
            "completion_tokens": last_call.get("completion_tokens"),
            "reasoning_tokens": last_call.get("reasoning_tokens"),
        },
    }
    message = ChatMessage(
        role="assistant",
        content=answer_text,
        evidence_json=json.dumps(context["evidence"], ensure_ascii=False),
        member_labels_json=json.dumps(context["name_map"], ensure_ascii=False),
        meta_json=json.dumps(meta, ensure_ascii=False),
        session_id=session_id,
    )
    db.add(message)
    db.commit()
    db.refresh(message)
    return message
