import re

# 指标别名标准化表：把报告里的中文项目名归一到标准 item_code。
# 匹配按“长键优先”，避免“血红蛋白”抢先命中“血红蛋白测定”类长名，
# 也避免“血清”等前缀误伤——item_code_for 会对 key 按长度降序匹配。
ALIASES = {
    # ===== 血糖 / 糖代谢 =====
    "空腹血糖": "GLU", "血糖": "GLU", "葡萄糖": "GLU",
    "糖化血红蛋白": "HBA1C", "糖化血清蛋白": "GA",
    # ===== 血脂 =====
    "低密度脂蛋白胆固醇": "LDL_C", "低密度脂蛋白": "LDL_C",
    "高密度脂蛋白胆固醇": "HDL_C", "高密度脂蛋白": "HDL_C",
    "总胆固醇": "TC", "甘油三酯": "TG", "脂蛋白a": "LPA", "脂蛋白(a)": "LPA",
    # ===== 血常规 =====
    "血红蛋白": "HGB", "红细胞计数": "RBC", "红细胞比容": "HCT",
    "红细胞平均体积": "MCV", "平均红细胞体积": "MCV",
    # 报告里常见的别名「平均血红蛋白含量」= MCH（不是血红蛋白本身）
    "红细胞平均血红蛋白量": "MCH", "平均血红蛋白量": "MCH", "平均血红蛋白含量": "MCH",
    "红细胞平均血红蛋白浓度": "MCHC", "平均血红蛋白浓度": "MCHC",
    "红细胞分布宽度-变异系数": "RDW_CV", "红细胞分布宽度变异系数": "RDW_CV",
    "红细胞分布宽度-标准差": "RDW_SD", "红细胞分布宽度标准差": "RDW_SD",
    "白细胞计数": "WBC", "血小板计数": "PLT",
    "中性粒细胞百分数": "NEUT_PCT", "中性粒细胞绝对值": "NEUT_ABS",
    "淋巴细胞百分数": "LYMPH_PCT", "淋巴细胞绝对值": "LYMPH_ABS",
    "单核细胞百分数": "MONO_PCT", "单核细胞绝对值": "MONO_ABS",
    "嗜酸性粒细胞百分数": "EOS_PCT", "嗜酸性粒细胞绝对值": "EOS_ABS",
    "嗜碱性粒细胞百分数": "BASO_PCT", "嗜碱性粒细胞绝对值": "BASO_ABS",
    "平均血小板体积": "MPV", "血小板分布宽度": "PDW", "血小板压积": "PCT",
    "红细胞沉降率": "ESR", "血沉": "ESR",
    # ===== 肝功能 =====
    "血清丙氨酸氨基转移酶": "ALT", "丙氨酸氨基转移酶": "ALT", "谷丙转氨酶": "ALT",
    "血清天门冬氨酸氨基转移酶": "AST", "天门冬氨酸氨基转移酶": "AST", "谷草转氨酶": "AST",
    "血清碱性磷酸酶": "ALP", "碱性磷酸酶": "ALP",
    "血清γ-谷氨酰基转移酶": "GGT", "γ-谷氨酰基转移酶": "GGT", "谷氨酰转肽酶": "GGT",
    "血清总胆汁酸": "TBA", "总胆汁酸": "TBA",
    "血清乳酸脱氢酶": "LDH", "乳酸脱氢酶": "LDH",
    "血清α羟基丁酸脱氢酶": "HBDH", "α羟基丁酸脱氢酶": "HBDH",
    "血清肌酸激酶": "CK", "肌酸激酶": "CK",
    # ===== 肾功能 / 嘌呤 =====
    "尿素": "UREA", "肌酐": "CREA", "血清尿酸": "UA", "尿酸": "UA",
    "胱抑素C": "CYSC",
    # 尿肌酐与血肌酐量纲/参考区间完全不同，单独编码，避免混入血肌酐趋势
    "尿肌酐": "CREA_URINE", "尿中肌酐": "CREA_URINE", "尿肌酐测定": "CREA_URINE",
    # ===== 甲功 =====
    "血清促甲状腺激素": "TSH", "促甲状腺激素": "TSH",
    "血清游离三碘甲状原氨酸": "FT3", "游离三碘甲状原氨酸": "FT3",
    "血清游离甲状腺素": "FT4", "游离甲状腺素": "FT4",
    "血清三碘甲状原氨酸": "T3", "三碘甲状原氨酸": "T3",
    "血清甲状腺素": "T4", "甲状腺素": "T4",
    # ===== 肿瘤标志物 =====
    "总前列腺特异性抗原": "TPSA", "前列腺特异性抗原": "PSA",
    "游离前列腺特异性抗原": "FPSA",
    "癌胚抗原": "CEA", "甲胎蛋白": "AFP", "糖类抗原125": "CA125",
    "糖类抗原199": "CA199", "糖类抗原153": "CA153",
    # ===== 血流变 =====
    "全血还原粘度": "WBV_R", "全血粘度": "WBV", "血浆粘度": "PV",
    "红细胞刚性指数": "RIGIDITY", "红细胞变形指数": "DEFORM", "红细胞聚集指数": "AGGREG",
    # ===== 一般检查 =====
    "身高": "HEIGHT", "体重": "WEIGHT", "体重指数": "BMI", "理想体重": "IBW",
    "收缩压": "SBP", "舒张压": "DBP", "脉搏": "PULSE",
    # ===== 尿液（数值项；描述性项由 is_descriptive 拦截） =====
    "尿微量白蛋白": "MALB", "尿比重": "SG", "尿酸碱度": "PH",
    "尿白细胞酯酶": "LEU", "尿亚硝酸盐": "NIT", "尿隐血": "BLD",
    "尿蛋白质": "PRO", "尿胆原": "URO", "尿胆红素": "BIL",
    "尿酮体": "KET", "尿维生素C": "VC", "尿葡萄糖": "GLU_U",
}

# 长键优先：避免“血红蛋白”命中“平均血红蛋白量”这类前缀冲突
_ALIAS_ITEMS = sorted(ALIASES.items(), key=lambda kv: len(kv[0]), reverse=True)

# 描述性/非数值结果：这类字段只保留在描述性折叠区，不生成指标。
# 命中任一规则即视为描述性。
_DESCRIPTIVE_VALUES = {
    "阴性", "阳性", "弱阳性", "阴性或弱阳性", "未检出", "检出",
    "未见", "未见异常", "未见明显异常", "正常", "异常",
    "淡黄色", "透明", "清澈", "黄色", "阴性/阴性",
}
_DESCRIPTIVE_HINTS = ("未见", "阴性", "阳性", "淡黄", "透明", "清澈", "未检出")


def item_code_for(name: str) -> str:
    normalized = name.replace(" ", "").replace("　", "")
    for keyword, code in _ALIAS_ITEMS:
        if keyword in normalized:
            return code
    return "OTHER"


def is_descriptive(item_name: str, value_raw: str, unit: str = "") -> bool:
    """判断字段是否为描述性/非数值项（不生成指标）。

    规则：结果为定性词（阴性/未见/淡黄色等），或结果无法解析为数值且单位为空。
    数值型项目即使结果形如 '<0.01' 也能被 to_number 解析，不会被误判。
    """
    value = (value_raw or "").strip()
    name = (item_name or "").strip()
    if value in _DESCRIPTIVE_VALUES:
        return True
    if any(hint in value for hint in _DESCRIPTIVE_HINTS):
        return True
    # 无法解析为数值、且无单位 → 描述性条目（如“晶状体 未见明显异常”）
    if to_number(value) is None and not (unit or "").strip():
        return True
    # 纯描述性检查部位名（眼科/尿镜检等）即便带单位也拦截
    if name in {"前房", "晶状体", "玻璃体", "瞳孔", "虹膜", "视乳头", "视网膜", "角膜", "黄斑"}:
        return True
    if "镜检" in name and to_number(value) is None:
        return True
    return False


def confidence_label(confidence: float, needs_confirm: bool = False) -> str:
    """把裸置信度数字转为语义标签。"""
    if needs_confirm or confidence < 0.6:
        return "低·需确认"
    if confidence < 0.85:
        return "中"
    return "高"


def classify_field(item_name: str, value_raw: str, unit: str, ref_text: str,
                   flag: str, confidence: float) -> dict:
    """FR-03-2：给识别字段打分级标签，供校对页分三组展示。

    - descriptive：非数值/描述性 → 折叠、不生成指标
    - needs_confirm：异常 / 低置信 / 无参考区间 → 默认不勾选
    - recognized：数值 + 有区间 + 正常 + 高置信 → 默认勾选
    """
    descriptive = is_descriptive(item_name, value_raw, unit)
    low, high = parse_reference(ref_text)
    # 需确认：异常项、极低置信（<0.6）、或区间文本存在但解析失败。
    # 注意：本地规则抽取的固定置信 0.82 不代表“不确定”，不作为需确认判据，
    # 否则存量数据会被整体判为需确认（与 v4“需确认≈5”的口径不符）。
    ref_parse_failed = bool((ref_text or "").strip()) and low is None and high is None
    needs_confirm = (
        flag in {"high", "low"}
        or confidence < 0.6
        or ref_parse_failed
    )
    if descriptive:
        group = "descriptive"
    elif needs_confirm:
        group = "needs_confirm"
    else:
        group = "recognized"
    return {
        "descriptive": descriptive,
        "needs_confirm": needs_confirm,
        "confidence_label": confidence_label(confidence, needs_confirm),
        "group": group,
    }


def category_for(name: str) -> str:
    # 尿肌酐属尿液检查，先于「肌酐=生化」判断
    if "尿肌酐" in name or "尿中肌酐" in name:
        return "尿液"
    if any(k in name for k in ("血糖", "胆固醇", "甘油三酯", "尿素", "尿酸", "肌酐", "肝功能", "肾功能",
                                "转氨酶", "蛋白", "胆汁酸", "乳酸脱氢酶", "激酶", "脱氢酶", "脂蛋白")):
        return "生化"
    if any(k in name for k in ("血红蛋白", "白细胞", "血小板", "红细胞", "粒细胞", "血沉", "中性粒细胞")):
        return "血常规"
    if any(k in name for k in ("甲状腺", "甲状原氨酸", "促甲状腺", "三碘", "甲状腺素")):
        return "甲功"
    if any(k in name for k in ("前列腺特异性抗原", "癌胚抗原", "甲胎蛋白", "糖类抗原")):
        return "肿瘤标志物"
    if any(k in name for k in ("粘度", "红细胞刚性", "红细胞变形", "红细胞聚集", "全血", "血浆粘度")):
        return "血流变"
    if any(k in name for k in ("尿", "比重", "酸碱度")):
        return "尿液"
    if any(k in name for k in ("身高", "体重", "血压", "收缩压", "舒张压", "脉搏")):
        return "一般检查"
    return "其他"


def to_number(raw: str) -> float | None:
    text = (raw or "").strip().replace("，", ",")
    for prefix in ("<", ">", "≤", "≥"):
        if text.startswith(prefix):
            text = text[1:].strip()
            break
    match = re.search(r"-?\d+(?:\.\d+)?", text)
    return float(match.group()) if match else None


def parse_reference(text: str) -> tuple[float | None, float | None]:
    if not text:
        return None, None
    value = text.replace("～", "-").replace("–", "-").replace("—", "-").replace("~", "-")
    # OCR 常把区间连字符识别成多个（-、--、---），归一为单个
    value = re.sub(r"-{2,}", "-", value)
    match = re.search(r"(\d+(?:\.\d+)?)\s*-\s*(\d+(?:\.\d+)?)", value)
    if match:
        return float(match.group(1)), float(match.group(2))
    match = re.search(r"<\s*(\d+(?:\.\d+)?)", value)
    if match:
        return None, float(match.group(1))
    match = re.search(r">\s*(\d+(?:\.\d+)?)", value)
    if match:
        return float(match.group(1)), None
    return None, None


def resolve_flag(value_num: float | None, low: float | None, high: float | None) -> str:
    if value_num is None or (low is None and high is None):
        return "unknown"
    if high is not None and value_num > high:
        return "high"
    if low is not None and value_num < low:
        return "low"
    return "normal"
