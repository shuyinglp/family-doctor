"""v4.2 健康数据库：体检报告非数值信息抽取（report_findings）。

体检报告除了数值指标（observations），还有大量“人话”数据：
  1. 主检报告「医师建议」—— 1、肺结节影 ... 12、前列腺钙化灶 ...
  2. 影像/彩超/DR 结论 —— 【胸部低剂量螺旋CT】 ... 胸部CT平扫:肺结节影，建议复查
  3. 各科室小结 —— 【内科】【外科】【眼科】...
  4. 健康体检问卷 —— 吸烟 / 饮酒 / 睡眠 / 运动 / 饮食 / 家族史 ...

本模块用确定性规则优先抽取（可溯源页码），再映射到器官（人体画像用）。
不诊断、不改写原文：detail 保留原文句子，title 用问题名。
"""

from __future__ import annotations

import re

from sqlalchemy.orm import Session

from ..models import Report, ReportFinding

# ── 器官归类：按关键词（长词优先）───────────────────────────────
ORGAN_RULES: list[tuple[str, tuple[str, ...]]] = [
    ("眼", ("屈光不正", "视力", "眼底", "黄斑", "视网膜", "视乳头", "结膜", "巩膜", "外眼", "青光眼", "白内障", "眼")),
    ("耳鼻喉", ("耳", "鼻", "咽", "喉", "扁桃体", "听力", "鼓膜", "声带")),
    ("口腔", ("口腔", "牙", "龋齿", "牙周", "舌", "颞下颌")),
    ("甲状腺", ("甲状腺", "甲功", "促甲状腺", "TSH")),
    ("胸腔/肺", ("肺", "结节", "胸部", "胸膜", "纵隔", "肺内", "气胸", "支气管", "呼吸")),
    ("心脏", ("心脏", "心率", "心电", "心音", "心界", "心律", "杂音", "脉率", "脉搏", "血压", "冠心", "心肌")),
    ("肝", ("肝", "转氨酶", "ALT", "AST", "GGT", "胆红素", "脂肪肝", "肝功")),
    ("胆", ("胆囊", "胆", "胆管", "胆红素", "胆结石", "息肉")),
    ("胰", ("胰", "淀粉酶", "脂肪酶")),
    ("脾", ("脾", "副脾")),
    ("肾", ("肾", "尿酸", "肌酐", "尿蛋白", "尿微量", "胱抑素", "结晶", "肾结石", "肾功能")),
    ("胃肠", ("胃", "肠", "食管", "幽门", "便潜血", "胃镜", "肠镜", "胃功能")),
    ("脊柱/颈椎", ("颈椎", "腰椎", "脊柱", "椎体", "骨质增生", "椎间盘", "骨密度", "骨量", "骨盆")),
    ("泌尿/前列腺", ("前列腺", "膀胱", "输尿管", "泌尿", "PSA", "尿")),
    ("头颈/血管", ("颈动脉", "脑", "头部", "颅", "头痛", "头晕", "血管", "斑块", "内中膜")),
    ("内分泌/代谢", ("血糖", "葡萄糖", "糖化", "血脂", "胆固醇", "甘油三酯", "脂蛋白", "甲功", "尿酸", "糖尿病", "体重", "超重", "肥胖", "BMI", "甲状腺")),
    ("血液", ("血常规", "白细胞", "红细胞", "血小板", "血红蛋白", "中性粒", "淋巴", "单核", "嗜酸", "嗜碱", "贫血", "血沉", "血流变", "粘度")),
    ("肿瘤标志物", ("癌胚", "甲胎", "糖类抗原", "特异性抗原", "肿瘤标志物", "CA125", "CA199", "CA153", "AFP", "CEA", "PSA")),
    ("一般检查", ("身高", "体重", "体重指数", "血压", "脉搏", "腰围", "收缩压", "舒张压")),
]
_ORGAN_FALLBACK = "其他"


def organ_for(text: str) -> str:
    """按关键词把问题归到器官（长词优先，避免「肝」抢「肝内胆管」等）。"""
    t = (text or "").strip()
    if not t:
        return _ORGAN_FALLBACK
    best, best_len = None, 0
    for organ, keywords in ORGAN_RULES:
        for kw in keywords:
            if kw in t and len(kw) > best_len:
                best, best_len = organ, len(kw)
    return best or _ORGAN_FALLBACK


# ── 严重度：报告措辞 → info / attention / important ──────────────
_IMPORTANT_HINTS = ("恶性", "癌", "肿瘤", "明显增大", "重度", "危急", "确诊")
# 纤维灶 / 纤维化 / 条索影：肺部炎症愈合后的纤维化疤痕（如「肺内纤维灶」），属于需要随访的发现
_ATTENTION_HINTS = ("结节", "脂肪肝", "钙化", "增生", "结晶", "息肉", "异常", "偏高", "偏低", "增高", "减低", "超重", "骨量减少", "屈光不正", "钙化灶", "纤维灶", "纤维化", "条索影")
# 「未见明显异常 / 未见异常 / 正常 / 未见异常血流信号」等属于正常结论，不能算 attention
_NORMAL_HINTS = ("未见明显异常", "未见异常", "未见明显", "未见", "正常范围", "正常心电图", "未见斑块", "未见明显增厚", "未见狭窄",
                 "矫正视力正常", "视力正常", "骨量正常", "心音正常", "心界正常", "呼吸音正常", "样本正常", "未见异常回声")


def severity_for(text: str) -> str:
    t = text or ""
    # 先判正常结论（含「未见明显异常」等），避免被「异常」二字误判成 attention
    if any(k in t for k in _NORMAL_HINTS):
        return "info"
    if any(k in t for k in _IMPORTANT_HINTS):
        return "important"
    if any(k in t for k in _ATTENTION_HINTS):
        return "attention"
    return "info"


# ── 主检报告「医师建议」：1、肺结节影 ... ─────────────────────────
_ADVISORY_RE = re.compile(r"^\s*(\d+)\s*[、.．]\s*(.+)$")


def parse_advisories(text: str, page_hint: int | None = None) -> list[dict]:
    """解析主检报告里的「医师建议」编号条目。

    输入为带 [第N页] 标记的全文（text_extract 的格式）。
    """
    findings: list[dict] = []
    lines: list[tuple[str, int | None]] = []
    current_page: int | None = page_hint
    for raw in (text or "").splitlines():
        m = re.match(r"^\[第(\d+)页\]$", raw.strip())
        if m:
            current_page = int(m.group(1))
            continue
        lines.append((raw, current_page))

    # 只在「主检报告」段内找（标题行是独立一行，不是“第三部分 主检报告：...”）
    start = None
    for i, (line, _) in enumerate(lines):
        if line.strip() == "主检报告":
            start = i
            break
    if start is None:
        return []
    end = len(lines)
    _block_ends = ("医学科普", "分项报告", "历次体检数据对比", "历史指标对比", "免责声明")
    for i in range(start + 1, len(lines)):
        h = lines[i][0].strip()
        if h in _block_ends or any(h.startswith(x) for x in _block_ends):
            end = i
            break

    items: list[tuple[str, str, int | None]] = []  # (title, detail, page)
    for line, page in lines[start:end]:
        m = _ADVISORY_RE.match(line.strip())
        if m:
            num, title = m.group(1), m.group(2).strip()
            items.append((title, "", page))
        elif items:
            t, d, p = items[-1]
            if line.strip() and not line.strip().startswith("主检报告"):
                items[-1] = (t, (d + " " + line.strip()).strip(), p)

    for title, detail, page in items:
        title_clean = re.sub(r"\s+", " ", title).strip()
        # 标题常带来源前缀「胸部CT平扫:肺结节影」「肝脏彩超:脂肪肝声像图」——剥掉前缀只留问题名
        if ":" in title_clean or "：" in title_clean:
            head, rest = re.split(r"[:：]", title_clean, maxsplit=1)
            if any(k in head for k in ("CT", "彩超", "超声", "DR", "核磁", "MRI", "心电图", "骨密度", "视野", "视力", "矫正视力")):
                title_clean = rest.strip() or title_clean
        # 标题可能带括号说明，去掉括号内容作干净问题名
        clean = re.sub(r"[（(].*?[）)]", "", title_clean).strip()
        # 「血清尿酸测定增高:473μmol/L」这类化验条改写为可读问题名
        clean = re.sub(r"测定?增高[:：].*$", "偏高", clean)
        clean = re.sub(r"测定?减低[:：].*$", "偏低", clean)
        if not clean:
            continue
        findings.append({
            "kind": "advisory",
            # 器官按问题名（clean）归类最准确；detail 里常提其他器官（如「肝内钙化灶」的说明提到胆管）会带偏
            "organ": organ_for(clean),
            "title": clean[:128],
            "detail": detail[:600],
            "value": "",
            "severity": severity_for(clean + " " + detail),
            "source_page": page,
            "source_quote": title_clean[:200],
            "source": "rule",
            "confidence": 0.85,
        })
    return findings


# ── 影像 / 彩超 / DR 检查结论：`项目:结论` 行 ─────────────────────
_EXAM_RE = re.compile(r"^([^\s:：]{2,20})[:：]\s*(.+)$")
_EXAM_SECTION_RE = re.compile(r"^【(.+?)】$")


def parse_exam_results(text: str) -> list[dict]:
    """抽「影像/超声/DR 结论」：如 `胸部CT平扫:肺结节影，建议复查`。

    只在「分项报告/小结」区域的 【影像名】 块内抽，避免把普通文字当结论。
    """
    findings: list[dict] = []
    lines: list[tuple[str, int | None]] = []
    current_page: int | None = None
    for raw in (text or "").splitlines():
        m = re.match(r"^\[第(\d+)页\]$", raw.strip())
        if m:
            current_page = int(m.group(1))
            continue
        lines.append((raw.strip(), current_page))

    # 影像类小节：标题含 彩超/CT/DR/超声/DR/核磁/MRI/心电图/骨密度/颈动脉 等
    exam_kw = ("彩超", "CT", "DR", "超声", "核磁", "MRI", "心电图", "骨密度", "颈动脉", "胸部", "颈椎", "腹部", "前列腺", "乳腺", "甲状腺")
    i = 0
    while i < len(lines):
        line, page = lines[i]
        m = _EXAM_SECTION_RE.match(line)
        if m and any(k in m.group(1) for k in exam_kw):
            section = m.group(1)
            # 收集本节后续行，直到下一个 【...】 或 医师
            j = i + 1
            block: list[tuple[str, int | None]] = []
            while j < len(lines):
                l2, p2 = lines[j]
                if _EXAM_SECTION_RE.match(l2) or "医师" in l2 or l2.startswith("【"):
                    break
                block.append((l2, p2))
                j += 1
            # 在块内找 `项目:结论`（结论部分含 异常/结节/正常/建议/未见）
            for l2, p2 in block:
                mm = _EXAM_RE.match(l2)
                if mm:
                    proj, concl = mm.group(1), mm.group(2).strip()
                    if any(k in concl for k in ("异常", "结节", "模糊", "增厚", "息肉", "钙化", "减少", "增生", "结石", "囊肿", "建议", "未见明显异常", "正常")):
                        findings.append({
                            "kind": "exam_result",
                            "organ": organ_for(proj + " " + concl),
                            "title": concl[:128] or proj[:128],
                            "detail": f"{proj}：{concl}"[:600],
                            "value": "",
                            "severity": severity_for(concl),
                            "source_page": p2,
                            "source_quote": l2[:200],
                            "source": "rule",
                            "confidence": 0.8,
                        })
            i = j
            continue
        i += 1
    return findings


# ── 科室小结：`项目:结果` 行（内科/外科/眼科等）─────────────────────
def parse_department_summaries(text: str) -> list[dict]:
    """抽科室小结里的异常项（小结行里出现「异常/增生/…」）。"""
    findings: list[dict] = []
    lines: list[tuple[str, int | None]] = []
    current_page: int | None = None
    for raw in (text or "").splitlines():
        m = re.match(r"^\[第(\d+)页\]$", raw.strip())
        if m:
            current_page = int(m.group(1))
            continue
        lines.append((raw.strip(), current_page))

    for line, page in lines:
        if not line:
            continue
        mm = _EXAM_RE.match(line)
        if not mm:
            continue
        proj, res = mm.group(1).strip(), mm.group(2).strip()
        # 只收科室小结里的「异常」描述，排除普通指标
        if not any(k in res for k in ("异常", "增生", "结节", "屈光不正", "减少", "息肉", "钙化", "未见明显异常", "正常")):
            continue
        if any(k in proj for k in ("身高", "体重", "脉搏", "血压", "收缩压", "舒张压")):
            continue
        findings.append({
            "kind": "department",
            "organ": organ_for(proj + " " + res),
            "title": res[:128] or proj[:128],
            "detail": f"{proj}：{res}"[:600],
            "value": "",
            "severity": severity_for(res),
            "source_page": page,
            "source_quote": line[:200],
            "source": "rule",
            "confidence": 0.75,
        })
    return findings


# ── 健康体检问卷（非精确答案：记录“问卷已填写/有记录”，答案字段留空）──
def parse_questionnaire(text: str) -> list[dict]:
    """问卷页在 PDF 里勾选是图像，标题文本仍可识别；先抽“问卷已填写”标记。"""
    if "健康体检问卷" not in (text or ""):
        return []
    page = None
    for raw in (text or "").splitlines():
        m = re.match(r"^\[第(\d+)页\]$", raw.strip())
        if m:
            page = int(m.group(1))
        if "健康体检问卷" in raw:
            break
    return [{
        "kind": "questionnaire",
        "organ": "其他",
        "title": "健康体检问卷",
        "detail": "本次体检已填写健康问卷（生活方式、既往史、家族史等），问卷答案以原件为准。",
        "value": "已填写",
        "severity": "info",
        "source_page": page,
        "source_quote": "健康体检问卷",
        "source": "rule",
        "confidence": 0.6,
    }]


def extract_profile_findings(text: str) -> list[dict]:
    """从报告全文中抽取全部非数值类体检数据。"""
    out: list[dict] = []
    out.extend(parse_advisories(text))
    out.extend(parse_exam_results(text))
    out.extend(parse_department_summaries(text))
    out.extend(parse_questionnaire(text))
    # 去重（同 title + organ 取第一条）
    seen: set[tuple[str, str]] = set()
    unique: list[dict] = []
    for f in out:
        key = (f["organ"], f["title"])
        if key in seen:
            continue
        seen.add(key)
        unique.append(f)
    return unique


def save_findings(db: Session, report: Report, findings: list[dict]) -> int:
    """写入 report_findings；先删该报告旧 findings（幂等重跑）。"""
    db.query(ReportFinding).filter(ReportFinding.report_id == report.id).delete()
    n = 0
    for f in findings:
        db.add(ReportFinding(
            report_id=report.id,
            member_id=report.member_id,
            kind=f.get("kind", "advisory"),
            organ=f.get("organ", "其他"),
            title=f.get("title", "")[:128],
            detail=f.get("detail", "")[:2000],
            value=f.get("value", "")[:128],
            severity=f.get("severity", "info"),
            source_page=f.get("source_page"),
            source_quote=f.get("source_quote", "")[:300],
            source=f.get("source", "rule"),
            confidence=float(f.get("confidence", 0.8)),
        ))
        n += 1
    db.flush()
    return n
