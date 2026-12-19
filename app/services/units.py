"""FR-14 单位归一化（v4.1 P0）。

原则：
- 不动唯一事实源：value_raw / unit / ref_text / ref_low / ref_high / flag 原样保留；
- 归一结果写 analysis_value / analysis_unit / unit_convert_note / unit_source；
- 异常标记不重算，flag 仍按原文 + 原文参考区间；
- 宁可不比，不可错比：单位对不在表内 → unit_source='unknown'，analysis_value=NULL，不参与跨报告对比。

换算表首批（T0 已核）：mg/dL → mmol/L / μmol/L 常用系数。
"""

from __future__ import annotations

import re

# 基准单位（与 v4.1 FR-14-2 对齐 + 真实数据核对）：
#   - 血糖 / 胆固醇 / 甘油三酯 / 尿素：mmol/L
#   - 尿酸 UA：μmol/L（真实报告普遍用 μmol/L，国内范围约 200–420）
#   - 肌酐 CREA：μmol/L（真实报告普遍用 μmol/L）
BASE_UNITS = {
    "GLU": "mmol/L",
    "TC": "mmol/L",
    "LDL_C": "mmol/L",
    "HDL_C": "mmol/L",
    "TG": "mmol/L",
    "UA": "umol/L",
    "UREA": "mmol/L",
    "CREA": "umol/L",
}

# (item_code, 源单位规范化) -> (目标单位, 因子)
# 注：只收表内确定的配对，未列出的单位走 unknown（不参与对比）
CONVERSIONS: dict[tuple[str, str], tuple[str, float]] = {
    # 血糖 mg/dL -> mmol/L  ×0.0555
    ("GLU", "mg/dL"): ("mmol/L", 0.0555),
    # 胆固醇 mg/dL -> mmol/L  ×0.02586
    ("TC", "mg/dL"): ("mmol/L", 0.02586),
    ("LDL_C", "mg/dL"): ("mmol/L", 0.02586),
    ("HDL_C", "mg/dL"): ("mmol/L", 0.02586),
    # 甘油三酯 mg/dL -> mmol/L  ×0.01129
    ("TG", "mg/dL"): ("mmol/L", 0.01129),
    # 尿酸 mg/dL -> μmol/L  ×59.48
    ("UA", "mg/dL"): ("umol/L", 59.48),
    # 尿酸 mmol/L -> μmol/L  ×1000
    ("UA", "mmol/L"): ("umol/L", 1000.0),
    # 肌酐 mg/dL -> μmol/L  ×88.4
    ("CREA", "mg/dL"): ("umol/L", 88.4),
    # 尿素 mg/dL -> mmol/L  ×0.357
    ("UREA", "mg/dL"): ("mmol/L", 0.357),
}

# 单位规范化：小写、去空格，映射到统一写法
_UNIT_MAP = {
    "mg/dl": "mg/dL",
    "mmol/l": "mmol/L",
    "umol/l": "umol/L",
    "g/l": "g/L",
    "u/l": "U/L",
    "i u/l": "U/L",
    "iu/l": "U/L",
    "×10^9/l": "×10^9/L",
    "10^9/l": "×10^9/L",
    "x10^9/l": "×10^9/L",
    "×10^12/l": "×10^12/L",
    "10^12/l": "×10^12/L",
    "x10^12/l": "×10^12/L",
}

# 单独处理：umol / umol 的 OCR 变体 → 标准 umol/L
_UMOL_RE = re.compile(r"^u?m[o0][l1iI]$")

# 单位等价组（同组视为同一单位）
# v4.3 补：甲状腺激素 mIU/L 与 μIU/mL（1:1），以及 ng/mL / mpa.s 大小写变体
_EQUIVALENT_GROUPS = (
    {"umol/L"},
    {"×10^9/L", "10^9/L"},
    {"×10^12/L", "10^12/L"},
    {"mIU/L", "μIU/mL", "uIU/mL"},
    {"ng/mL", "ng/ml"},
    {"mPa.S", "mPA.s"},
)


def normalize_unit(unit: str | None) -> str:
    """规范化单位写法；无法识别返回去空格后的原文本。"""
    text = (unit or "").strip()
    if not text:
        return ""
    key = text.lower().replace(" ", "")
    if key in _UNIT_MAP:
        return _UNIT_MAP[key]
    # 去掉括号注释：如 "mg/dL (空腹)"
    key2 = re.sub(r"\(.*?\)|（.*?）", "", text).strip().lower().replace(" ", "")
    if key2 in _UNIT_MAP:
        return _UNIT_MAP[key2]
    # OCR 误识别修正：μmoI/L（OCR 把 l 识成 I）→ umol/l；把 μ 统一为 u 后按 umol + 常见误写处理
    ocr = key2.replace("μ", "u")
    # umol/l 的 OCR 变体：umoI/l、umol/L、umol/1 等 → 统一为 umol/l（I/i 当作 l，1 当作 l）
    m = re.match(r"^\s*u?m\s*o[l1iI]\s*/\s*[l1iI]\s*$", ocr)
    if m:
        return "umol/L"
    if ocr in _UNIT_MAP:
        return _UNIT_MAP[ocr]
    return text


def _same_unit(a: str, b: str) -> bool:
    if a == b:
        return True
    for group in _EQUIVALENT_GROUPS:
        if a in group and b in group:
            return True
    return False


def _base_for(code: str) -> str | None:
    """基准单位；未定义基准的自定义 code 返回 None。"""
    return BASE_UNITS.get(code)


def _unknown() -> dict:
    return {"analysis_value": None, "analysis_unit": None, "unit_convert_note": "", "unit_source": "unknown"}


def normalize_observation(item_code: str, value_num: float | None, unit: str | None) -> dict:
    """计算一条指标的归一化结果。

    Returns:
        {
          "analysis_value": float | None,
          "analysis_unit": str | None,
          "unit_convert_note": str,
          "unit_source": "same" | "table" | "unknown",
        }
    """
    code = (item_code or "").strip()
    unit_norm = normalize_unit(unit)
    base = _base_for(code)

    if value_num is None or not unit_norm:
        return _unknown()

    if base is not None and _same_unit(unit_norm, base):
        return {
            "analysis_value": value_num,
            "analysis_unit": base,
            "unit_convert_note": "",
            "unit_source": "same",
        }

    # v4.3：无基准单位的指标（如 TSH / CEA / 血常规 / 血压）→ 同量纲等价写法按 1:1 归一，保持可比
    if base is None:
        for group in _EQUIVALENT_GROUPS:
            canonical = next((x for x in ("mmol/L", "umol/L", "×10^9/L", "×10^12/L", "mIU/L", "ng/mL", "mPa.S") if x in group), None)
            if canonical and _same_unit(unit_norm, canonical):
                return {
                    "analysis_value": value_num,
                    "analysis_unit": canonical,
                    "unit_convert_note": "",
                    "unit_source": "equivalent",
                }
        # 写法已统一（如 U/L、%、mmHg、kg/m²、10^9/L）→ 原文即基准
        return {
            "analysis_value": value_num,
            "analysis_unit": unit_norm,
            "unit_convert_note": "",
            "unit_source": "same",
        }

    # 查表换算（单位对在表内；同量纲组内的等价写法也尝试匹配）
    pair = CONVERSIONS.get((code, unit_norm))
    if pair is None:
        # 等价单位（如 μmol/L 写法）再试一次
        for (c, u), conv in CONVERSIONS.items():
            if c == code and _same_unit(unit_norm, u):
                pair = conv
                break
    if pair is not None:
        target, factor = pair
        converted = round(value_num * factor, 4)
        note = f"{unit_norm} × {factor} → {target}"
        return {
            "analysis_value": converted,
            "analysis_unit": target,
            "unit_convert_note": note,
            "unit_source": "table",
        }

    return _unknown()


def apply_to_observation(observation) -> None:
    """把归一结果写到 Observation 对象（不改原文 / flag）。"""
    result = normalize_observation(observation.item_code, observation.value_num, observation.unit)
    observation.analysis_value = result["analysis_value"]
    observation.analysis_unit = result["analysis_unit"]
    observation.unit_convert_note = result["unit_convert_note"]
    observation.unit_source = result["unit_source"]


def comparable(observations: list) -> bool:
    """一组同 item_code 的观测是否可参与跨报告对比（单位一致且非 unknown）。"""
    if len(observations) < 2:
        return False
    units = set()
    for obs in observations:
        if getattr(obs, "unit_source", "unknown") == "unknown" or obs.analysis_unit is None:
            return False
        units.add(obs.analysis_unit)
    return len(units) == 1
