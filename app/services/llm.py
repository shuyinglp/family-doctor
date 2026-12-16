import json
import re

import httpx

from ..db import SessionLocal
from .model_config import chat_url, get_active_config

SYSTEM_PROMPT = """你是中文医院检验报告的结构化助手。只提取报告中的检验/检查指标，不要解释，不要给出诊断或建议。
输出严格 JSON：{"fields":[{"item_name":"项目名称","value_raw":"原始结果文本","unit":"单位","ref_text":"参考区间原文","flag":"normal|high|low|unknown","confidence":0.0到1.0,"page_no":页码整数或null}]}
规则：
1. value_raw 保留原文，包括 <、>、阴性等，不要改写。
2. ref_text 保留报告上印的参考区间原文。
3. flag 只按报告上的箭头或高低标记判断，没有标记填 unknown。
4. confidence 表示识别把握，0 到 1 之间。
5. 不提取姓名、医院、地址等身份信息。
6. 只输出 JSON，不要 Markdown 代码块。"""


def _parse_json(content: str) -> object:
    text = content.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        start = min([i for i in (text.find("{"), text.find("[")) if i >= 0] or [0])
        end = max(text.rfind("}"), text.rfind("]"))
        if end > start:
            return json.loads(text[start : end + 1])
        raise


def _normalize(data: object) -> list[dict]:
    if isinstance(data, dict):
        items = data.get("fields", [])
    elif isinstance(data, list):
        items = data
    else:
        items = []
    result = []
    for item in items:
        if not isinstance(item, dict):
            continue
        name = str(item.get("item_name") or "").strip()
        value = str(item.get("value_raw") or "").strip()
        if not name or not value:
            continue
        raw_flag = str(item.get("flag") or "unknown").lower()
        flag_map = {"偏高": "high", "偏高↑": "high", "偏低": "low", "偏低↓": "low", "正常": "normal"}
        flag = flag_map.get(raw_flag, raw_flag if raw_flag in {"normal", "high", "low", "unknown"} else "unknown")
        try:
            confidence = max(0.0, min(1.0, float(item.get("confidence", 0.8))))
        except (TypeError, ValueError):
            confidence = 0.8
        page = item.get("page_no")
        try:
            page_no = int(page) if page not in (None, "") else None
        except (TypeError, ValueError):
            page_no = None
        result.append(
            {
                "item_name": name,
                "value_raw": value,
                "unit": str(item.get("unit") or "").strip(),
                "ref_text": str(item.get("ref_text") or "").strip(),
                "flag": flag,
                "confidence": confidence,
                "page_no": page_no,
            }
        )
    return result


def call_llm(
    system: str,
    user: str,
    temperature: float | None = None,
) -> tuple[str, str]:
    """按当前激活的模型配置发起 OpenAI 兼容请求。

    返回 (响应文本, 实际使用的模型名)。无可用配置或未填密钥时抛错，
    由调用方回退到本地规则。密钥与地址均来自本机配置，不硬编码。
    """
    db = SessionLocal()
    try:
        config = get_active_config(db)
        if config is None:
            raise RuntimeError("尚未配置可用模型，请在设置中启用一个模型配置")
        if not config.api_key and config.provider != "ollama":
            raise RuntimeError("当前模型的 API Key 未配置，请在设置中填写")
        payload = {
            "model": config.model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user[:24000]},
            ],
            "temperature": config.temperature if temperature is None else temperature,
            "response_format": {"type": "json_object"},
        }
        headers = {"Content-Type": "application/json"}
        if config.api_key:
            headers["Authorization"] = f"Bearer {config.api_key}"
        with httpx.Client(timeout=180, trust_env=True) as client:
            response = client.post(chat_url(config.base_url), headers=headers, json=payload)
            response.raise_for_status()
            content = response.json()["choices"][0]["message"]["content"]
        return content, config.model
    finally:
        db.close()


def call_deepseek(system: str, user: str, temperature: float = 0.2) -> str:
    """兼容旧调用点；新代码应使用 call_llm 以获取模型名。"""
    content, _ = call_llm(system, user, temperature=temperature)
    return content


def extract_fields(text: str) -> list[dict]:
    content, _ = call_llm(SYSTEM_PROMPT, text[:16000], temperature=0)
    return _normalize(_parse_json(content))
