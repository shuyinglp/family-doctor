"""报告检查日期与地点识别（FR-03-1）。

日期优先级：① 明细区「检查日期 / 采样时间」等显式标签附近的日期
          → ② 正文首个有效日期（排除网址 / 版本 / 页码）
          → ③ 文件名日期 → ④ 都无则 None（由上层提示，禁止回退导入当天）。

地点优先级：① 检查机构 / 体检机构 / 检查地点等显式标签
          → ② 头部常见医疗机构名称后缀。返回空串表示未识别到，不臆造。

返回 date/str。纯函数，便于回归测试。
"""

import re
from datetime import date

# 显式标签：标签行本身或与日期分行时，在附近若干行内取日期
_LABEL_RE = re.compile(
    r"(检查日期|检验日期|采样时间|采样日期|体检日期|报告日期|检测日期|送检日期|检查时间)"
)

_LOCATION_LABEL_RE = re.compile(
    r"(?:检查机构|体检机构|检测机构|医疗机构|机构名称|医院名称|报告单位|送检单位|检查地点|就诊地点|报告地点|地\s*点)\s*[:：]?\s*(.+)$"
)
_NAME_SUFFIX = r"(?:人民医院|中心医院|妇幼保健院|体检中心|卫生院|门诊部|卫生服务中心|医学检验实验室|检验中心|医院)"
_GENERIC_NAME_RE = re.compile(rf"([\u4e00-\u9fa5A-Za-z0-9（）()·]{{2,40}}?{_NAME_SUFFIX})")
_LOCATION_NOISE_RE = re.compile(r"^(?:名称|机构|单位|机构名称|医院名称)\s*[:：]?")
# 四种常见中文报告日期格式
_DATE_PATTERNS = (
    re.compile(r"(20\d{2})[-/.](\d{1,2})[-/.](\d{1,2})"),
    re.compile(r"(20\d{2})年(\d{1,2})月(\d{1,2})日"),
    re.compile(r"(20\d{2})(\d{2})(\d{2})"),
)


def _to_date(y: int, m: int, d: int) -> date | None:
    try:
        result = date(y, m, d)
    except ValueError:
        return None
    # 排除明显异常的年份（版本号 2010 之前的合法日期也不作为检查日）
    return result if 2010 <= y <= 2100 else None


def _first_date_in(text: str) -> date | None:
    for pattern in _DATE_PATTERNS:
        for match in pattern.finditer(text):
            found = _to_date(int(match.group(1)), int(match.group(2)), int(match.group(3)))
            if found:
                return found
    return None


def extract_report_date(text: str, filename: str = "") -> date | None:
    """按 FR-03-1 优先级从报告正文与文件名识别检查日期。"""
    lines = [line.strip() for line in (text or "").splitlines() if line.strip()]

    # ① 显式标签附近（含同行的前后 2 行窗口）
    for idx, line in enumerate(lines):
        if _LABEL_RE.search(line):
            window = "\n".join(lines[max(0, idx - 2) : idx + 3])
            found = _first_date_in(window)
            if found:
                return found

    # ② 正文首个有效日期
    found = _first_date_in(text or "")
    if found:
        return found

    # ③ 文件名日期
    if filename:
        found = _first_date_in(filename)
        if found:
            return found

    # ④ 无日期：交给上层提示，不回退当天
    return None


def _clean_location(value: str) -> str:
    text = re.sub(r"\s+", " ", value or "").strip(" :：-—|、")
    text = re.split(r"[，,;；|]", text)[0]
    text = _LOCATION_NOISE_RE.sub("", text)
    text = text.strip(" :：-—|、")
    if text in {"", "—", "-", "医院", "[医院]"}:
        return ""
    # 条码/编号常被 PDF 版式拼到“地点”标签后，不当作机构名称。
    if not re.search(r"[\u4e00-\u9fa5]", text):
        return ""
    return text[:64]


def extract_report_location(text: str) -> str:
    """从报告正文识别检查地点/医院名称；识别不到返回空串。

    只用于本地结构化（时间线显示、去重提示），不进入模型调用。
    """
    lines = [line.strip() for line in (text or "").splitlines() if line.strip()]
    head = lines[:120]

    for idx, line in enumerate(head):
        match = _LOCATION_LABEL_RE.search(line)
        if not match:
            continue
        value = _clean_location(match.group(1))
        if value:
            return value
        # 标签与取值分行的版式
        if idx + 1 < len(head):
            value = _clean_location(head[idx + 1])
            if value and not _LABEL_RE.search(value):
                return value

    joined = " ".join(head)
    for match in _GENERIC_NAME_RE.finditer(joined):
        value = _clean_location(match.group(1))
        if value and not value.startswith(("检查", "体检", "报告", "检测")):
            return value
    return ""
