import re

ALIASES = {
    "空腹血糖": "GLU",
    "血糖": "GLU",
    "葡萄糖": "GLU",
    "低密度脂蛋白胆固醇": "LDL_C",
    "低密度脂蛋白": "LDL_C",
    "总胆固醇": "TC",
    "甘油三酯": "TG",
    "血红蛋白": "HGB",
    "尿素": "UREA",
    "肌酐": "CREA",
    "白细胞计数": "WBC",
    "血小板计数": "PLT",
}


def item_code_for(name: str) -> str:
    normalized = name.replace(" ", "")
    for keyword, code in ALIASES.items():
        if keyword in normalized:
            return code
    return "OTHER"


def category_for(name: str) -> str:
    if any(k in name for k in ("血糖", "胆固醇", "甘油三酯", "尿素", "肌酐", "肝功能", "肾功能")):
        return "生化"
    if any(k in name for k in ("血红蛋白", "白细胞", "血小板", "红细胞")):
        return "血常规"
    return "其他"


def to_number(raw: str) -> float | None:
    text = raw.strip().replace("，", ",")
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
