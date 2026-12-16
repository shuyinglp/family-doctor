import re

PATTERNS = [
    (re.compile(r"\b\d{17}[\dXx]\b"), "[证件号]"),
    (re.compile(r"\b1[3-9]\d{9}\b"), "[电话]"),
    (re.compile(r"(患者姓名|姓名)\s*[:：]\s*[\u4e00-\u9fa5·]{2,8}"), r"\1：[姓名]"),
    (re.compile(r"(地址|住址|家庭住址)\s*[:：]\s*[^\n]+"), r"\1：[地址]"),
    (re.compile(r"[\u4e00-\u9fa5A-Za-z0-9（）()]{2,20}(人民医院|中心医院|妇幼保健院|体检中心|卫生院|门诊部|卫生服务中心)"), "[医院]"),
]


def deidentify(text: str) -> str:
    result = text
    for pattern, replacement in PATTERNS:
        result = pattern.sub(replacement, result)
    return result
