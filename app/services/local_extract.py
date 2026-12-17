"""本地规则抽取：不调用任何大模型，从报告文本中解析检验指标。

国内体检报告的检验表格通常是规整的多列表格，PDF 文字层或 OCR 后
会按顺序输出每一格的内容。本模块识别表头（项目/结果/参考区间等），
按列数逐条读取，并用 values.py 的解析工具计算数值与异常标记。

抽取结果结构与 llm.extract_fields 一致，供校对页统一渲染。
"""

import re

from .values import parse_reference, resolve_flag, to_number

# 表头词汇：出现“项目”后连续读取这些词，直到遇到非表头行
HEADER_TOKENS = {"项目", "简称", "结果", "提示", "单位", "参考区间", "参考范围", "检测方法", "序号"}
END_HEADERS = {"参考区间", "参考范围"}

# 表格结束/非数据行的前缀
BOUNDARY_PREFIXES = (
    "注：", "注:", "审核", "检查者", "检验者", "医师", "小结", "检测机构", "样本", "报告时间",
    "检测时间", "【", "[", "医师:", "审核医师", "审核者", "检查者:", "咨询电话", "联系方式",
    "描述", "未见明显异常", "建议", "结论", "总检", "健康指导",
)

QUALITATIVE = {
    "阴性", "阳性", "弱阳性", "未见", "未见明显异常", "正常", "异常", "未见异常",
    "淡黄色", "透明", "清澈", "阴性或弱阳性", "阴性/阴性", "未检出", "检出",
}

FLAG_MAP = {"↑": "high", "↓": "low", "H": "high", "L": "low", "高": "high", "低": "low", "+": "high"}

PAGE_RE = re.compile(r"^\[第(\d+)页\]$")
LOCAL_CONFIDENCE = 0.82


def _is_boundary(line: str) -> bool:
    return any(line.startswith(prefix) for prefix in BOUNDARY_PREFIXES)


def _looks_like_result(text: str) -> bool:
    if not text:
        return False
    if to_number(text) is not None:
        return True
    return text in QUALITATIVE


def _flag_from(hint: str, ref_text: str, value_raw: str) -> str:
    hint = (hint or "").strip()
    if hint in FLAG_MAP:
        return FLAG_MAP[hint]
    low, high = parse_reference(ref_text)
    return resolve_flag(to_number(value_raw), low, high)


def extract_fields_local(text: str) -> list[dict]:
    """从去标识化后的报告文本抽取字段，返回与 LLM 相同的字典结构。"""
    raw_lines = [line.strip() for line in text.splitlines()]
    lines: list[tuple[str, int | None]] = []
    page: int | None = None
    for line in raw_lines:
        if not line:
            continue
        match = PAGE_RE.match(line)
        if match:
            page = int(match.group(1))
            continue
        lines.append((line, page))

    results: list[dict] = []
    seen: set[tuple[str, str, str]] = set()
    index = 0
    total = len(lines)

    while index < total:
        line, _ = lines[index]
        if line != "项目":
            index += 1
            continue

        # 读取连续表头，直到出现“参考区间/参考范围”或非表头词
        header: list[str] = []
        cursor = index + 1
        while cursor < total:
            token = lines[cursor][0]
            if token not in HEADER_TOKENS:
                break
            header.append(token)
            cursor += 1
            if token in END_HEADERS:
                break

        if "结果" not in header or not any(h in header for h in END_HEADERS):
            index += 1
            continue

        # 把起始的“项目”列补回表头，使列索引与数据行对齐
        header = ["项目"] + header
        width = len(header)
        result_col = header.index("结果")
        ref_col = next(i for i, h in enumerate(header) if h in END_HEADERS)
        unit_col = header.index("单位") if "单位" in header else None
        hint_col = header.index("提示") if "提示" in header else None
        index = cursor

        while index + width <= total:
            group = lines[index : index + width]
            first = group[0][0]
            if _is_boundary(first) or PAGE_RE.match(first):
                break

            value_raw = group[result_col][0]
            ref_text = group[ref_col][0]
            unit = group[unit_col][0] if unit_col is not None else ""
            hint = group[hint_col][0] if hint_col is not None else ""

            # 3/4 列的一般检查表：跳过纯描述性条目，只保留可量化或带单位的检查
            if unit_col is None or (unit == "-" and not _looks_like_result(value_raw)):
                if not _looks_like_result(value_raw):
                    break
                index += width
                continue

            if not _looks_like_result(value_raw):
                break

            name = first
            # 含冒号的多为“项目:结论”小结行，不是表格单元格
            if ":" in name or "：" in name:
                break
            if unit == "-":
                unit = ""
            if ref_text == "-":
                ref_text = ""
            flag = _flag_from(hint, ref_text, value_raw)

            key = (name, value_raw, ref_text)
            if key not in seen:
                seen.add(key)
                results.append(
                    {
                        "item_name": name,
                        "value_raw": value_raw,
                        "unit": unit,
                        "ref_text": ref_text,
                        "flag": flag,
                        "confidence": LOCAL_CONFIDENCE,
                        "page_no": group[0][1],
                    }
                )
            index += width

    return results


_SUMMARY_LABELS = (
    ("overall", re.compile(r"(总检结论|体检结论|报告总结|综合结论|总体评价|总结意见|报告结论)")),
    ("abnormal", re.compile(r"(异常项解读|主要异常|异常发现|阳性结果|异常指标|异常小结)")),
    ("followup", re.compile(r"(复查建议|随访建议|就诊建议|进一步检查建议|检查建议|建议)")),
)
_SUMMARY_STOP_RE = re.compile(r"^(?:\[第\d+页\]|项目|检查项目|序号|注[:：]|审核|医师|检验者|检查者)")
_LIFESTYLE_RE = re.compile(r"饮食|运动|作息|生活方式|锻炼|营养")


def extract_summaries_local(text: str) -> list[dict]:
    """无模型时的保守兜底：只取显式小节标题后的几行，不生成、不推断。"""
    raw_lines = [line.strip() for line in (text or "").splitlines()]
    lines: list[tuple[str, int | None]] = []
    page: int | None = None
    for line in raw_lines:
        if not line:
            continue
        match = PAGE_RE.match(line)
        if match:
            page = int(match.group(1))
            continue
        lines.append((line, page))

    results: list[dict] = []
    seen: set[str] = set()
    for idx, (line, line_page) in enumerate(lines):
        matched_type = None
        for summary_type, pattern in _SUMMARY_LABELS:
            if pattern.search(line):
                matched_type = summary_type
                break
        if matched_type is None or matched_type in seen:
            continue

        tail = re.split(r"[:：]", line, maxsplit=1)
        collected: list[str] = []
        if len(tail) == 2 and tail[1].strip():
            collected.append(tail[1].strip())
        cursor = idx + 1
        while cursor < len(lines) and len(collected) < 6:
            next_line, next_page = lines[cursor]
            if _SUMMARY_STOP_RE.match(next_line) or PAGE_RE.match(next_line):
                break
            if any(pattern.search(next_line) for _, pattern in _SUMMARY_LABELS):
                break
            if not _LIFESTYLE_RE.search(next_line):
                collected.append(next_line)
            cursor += 1

        if not collected:
            continue
        quote = collected[0][:120]
        value = "；".join(collected)[:500]
        results.append({
            "summary_type": matched_type,
            "text": value,
            "source_page": line_page,
            "source_quote": quote,
            "confidence": 0.55,
        })
        seen.add(matched_type)
    return results
