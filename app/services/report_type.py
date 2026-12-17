"""FR-13 报告类型自动识别（v4.1 P0）。

7 大类：体检报告 / 检验单 / 检查影像 / 病理报告 / 出院小结 / 门诊病历 / 其他。
算法：确定性打分优先（版式特征权重 3、标题关键词权重 2、正文关键词组 1 分/个累计上限 5、文件名 1 分），
最高分 < 2 时走模型兜底（复用 llm 通道，置信度门槛 0.6），模型不可用 / 低置信 → 其他。
识别结果写 Report.report_type / report_type_source / report_type_confidence；
人工修改后 source='manual'，重新解析不覆盖。
"""

from __future__ import annotations

import re

REPORT_TYPES = ("体检报告", "检验单", "检查影像", "病理报告", "出院小结", "门诊病历", "其他")

# 类型 -> 抽取策略：False = 不抽数值指标，只写 report_summaries 摘要
EXTRACT_STRATEGY = {
    "体检报告": True,
    "检验单": True,
    "检查影像": False,
    "病理报告": False,
    "出院小结": False,
    "门诊病历": False,
    "其他": True,
}

# 别名归一（前端旧文案 / 人工输入简写）
TYPE_ALIASES = {
    "影像报告": "检查影像",
    "影像": "检查影像",
    "检查影像": "检查影像",
    "检验报告": "检验单",
    "化验单": "检验单",
    "化验报告": "检验单",
    "检验": "检验单",
    "体检": "体检报告",
    "体检报告": "体检报告",
    "病理": "病理报告",
    "病理报告": "病理报告",
    "出院记录": "出院小结",
    "出院小结": "出院小结",
    "门诊": "门诊病历",
    "门诊病历": "门诊病历",
}

# 版式特征（权重 3）：文首固定表头
_LAYOUT_PATTERNS = (
    ("出院小结", re.compile(r"(出院记录|出院小结|住院病案首页|入出院记录)")),
    ("病理报告", re.compile(r"(病理检查报告单|病理诊断报告|组织病理)")),
    ("检查影像", re.compile(r"(检查报告单|影像学检查报告|超声检查报告|CT检查报告|X线检查报告)")),
    ("检验单", re.compile(r"(检验报告单|化验单|检验结果报告)")),
    ("门诊病历", re.compile(r"(门诊病历|门诊就诊记录)")),
    ("体检报告", re.compile(r"(健康体检报告|体检报告单|入职体检)")),
)

# 标题关键词（权重 2）
_TITLE_PATTERNS = (
    ("出院小结", re.compile(r"(出院小结|出院记录|出院诊断|住院病案)")),
    ("病理报告", re.compile(r"(病理诊断报告|病理检查报告|活检病理|组织病理)")),
    ("检查影像", re.compile(r"(CT检查报告|MRI检查报告|磁共振检查报告|超声检查报告|X线检查报告|影像报告|PET-CT)")),
    ("检验单", re.compile(r"(检验报告|化验报告|检验单|化验单)")),
    ("门诊病历", re.compile(r"(门诊病历|门急诊病历|就诊记录|门诊记录)")),
    ("体检报告", re.compile(r"(体检报告|健康体检)")),
)

# 正文关键词组（每命中 1 分，累计上限 5）
_BODY_KEYWORDS = {
    "出院小结": ("出院诊断", "住院经过", "出院医嘱", "入院日期", "入院情况", "出院情况"),
    "检查影像": ("检查所见", "影像诊断", "影像学表现", "扫描层面", "影像所见", "检查部位"),
    "病理报告": ("病理诊断", "镜下所见", "免疫组化", "组织学", "病理分级"),
    "门诊病历": ("主诉", "现病史", "既往史", "查体", "处理意见", "门诊诊断"),
    "检验单": ("检验项目", "项目名称", "参考区间", "参考范围", "检验结果", "结果提示"),
    "体检报告": ("总检", "体检结论", "内科", "外科", "眼科", "耳鼻喉科"),
}

# 文件名关键词（权重 1）
_FILENAME_PATTERNS = (
    ("出院小结", re.compile(r"(出院|出院小结|出院记录)")),
    ("病理报告", re.compile(r"(病理|活检)")),
    ("检查影像", re.compile(r"(CT|MRI|磁共振|超声|彩超|B超|B超|X线|DR|内镜)")),
    ("检验单", re.compile(r"(检验|化验|血常规|生化|甲功|化验单)")),
    ("门诊病历", re.compile(r"(门诊|门诊病历|处方)")),
    ("体检报告", re.compile(r"(体检)")),
)

_BODY_CAP = 5
_MODEL_MIN_SCORE = 2
_MODEL_MIN_CONFIDENCE = 0.6


def normalize_report_type(value: str | None) -> str:
    """把别名 / 自由文本归一到 7 类之一；无法归一返回 '其他'。"""
    text = (value or "").strip()
    if not text:
        return "其他"
    if text in REPORT_TYPES:
        return text
    if text in TYPE_ALIASES:
        return TYPE_ALIASES[text]
    for alias, canonical in TYPE_ALIASES.items():
        if alias in text:
            return canonical
    return "其他"


def _score(text: str, filename: str) -> tuple[str, int]:
    """确定性打分，返回 (类型, 最高分)。"""
    head = "\n".join((text or "").splitlines()[:3])[:400]
    scores: dict[str, int] = {t: 0 for t in REPORT_TYPES if t != "其他"}

    for report_type, pattern in _LAYOUT_PATTERNS:
        if pattern.search(head):
            scores[report_type] += 3
    for report_type, pattern in _TITLE_PATTERNS:
        if pattern.search(head):
            scores[report_type] += 2
    for report_type, keywords in _BODY_KEYWORDS.items():
        hits = min(_BODY_CAP, sum(1 for k in keywords if k in (text or "")))
        scores[report_type] += hits
    for report_type, pattern in _FILENAME_PATTERNS:
        if pattern.search(filename or ""):
            scores[report_type] += 1

    best_type = max(scores, key=lambda t: (scores[t], t == "体检报告"))
    return best_type, scores[best_type]


def _model_classify(text: str) -> tuple[str, float] | None:
    """模型兜底：7 选 1 + 置信度。无模型 / 解析失败返回 None（不抛错）。"""
    try:
        from .llm import call_llm
        import json
    except Exception:
        return None

    prompt = (
        "你是中文医疗文档分类器。请从以下 7 类中选择最匹配的报告类型，只回复 JSON："
        '{"report_type": "...", "confidence": 0.0-1.0}。7 类：'
        "体检报告、检验单、检查影像、病理报告、出院小结、门诊病历、其他。"
        "不要诊断，不要补全原文没有的内容。"
    )
    try:
        content, _ = call_llm(prompt, (text or "")[:4000], temperature=0)
        data = json.loads(content)
        report_type = normalize_report_type(str(data.get("report_type") or ""))
        confidence = float(data.get("confidence", 0.0))
        confidence = max(0.0, min(1.0, confidence))
        if report_type == "其他" or confidence < _MODEL_MIN_CONFIDENCE:
            return None
        return report_type, confidence
    except Exception:
        return None


def detect_report_type(text: str, filename: str = "") -> tuple[str, str, float | None]:
    """识别报告类型。

    Returns:
        (report_type, source, confidence)
        source: auto（确定性打分命中）/ llm（模型兜底）/ default（兜底其他）
    """
    best_type, score = _score(text, filename)
    if score >= _MODEL_MIN_SCORE:
        # 归一化分数：满分按版式 3 + 标题 2 + 正文 5 + 文件名 1 = 11 估算
        confidence = min(1.0, round(0.55 + 0.04 * score, 2))
        return best_type, "auto", confidence

    model_result = _model_classify(text)
    if model_result is not None:
        return model_result[0], "llm", model_result[1]

    return "其他", "default", None


def should_extract_indicators(report_type: str | None) -> bool:
    """该报告类型是否抽取数值指标（影像/病理/出院小结/门诊 = 只写摘要）。"""
    return EXTRACT_STRATEGY.get(normalize_report_type(report_type), True)
