import json
import re
from collections import OrderedDict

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


# v5.2：问医生回答缓存（进程内 LRU，本机单进程足够）。
# 键 = sha256(模型 + 温度 + system + user)；作用：
#   1) 完全相同的问题（如反复点推荐问题、历史会话重放）不再重复计费、秒回；
#   2) 缓存命中时记录在 llm_last_call()，界面显示「命中缓存」。
_LLM_CACHE_MAX = 64
_LLM_CACHE: "OrderedDict[str, str]" = OrderedDict()
_LLM_LAST: dict = {"last_call": {}}


def _llm_cache_get(key: str) -> str | None:
    value = _LLM_CACHE.get(key)
    if value is not None:
        _LLM_CACHE.move_to_end(key)
    return value


def _llm_cache_put(key: str, value: str) -> None:
    _LLM_CACHE[key] = value
    _LLM_CACHE.move_to_end(key)
    while len(_LLM_CACHE) > _LLM_CACHE_MAX:
        _LLM_CACHE.popitem(last=False)


def clear_llm_cache() -> None:
    _LLM_CACHE.clear()


def llm_last_call() -> dict:
    """最近一次 call_llm 的耗时/缓存命中信息（诊断用，不参与业务逻辑）。"""
    return dict(_LLM_LAST.get("last_call") or {})


def call_llm(
    system: str,
    user: str,
    temperature: float | None = None,
) -> tuple[str, str]:
    """按当前激活的模型配置发起 OpenAI 兼容请求。

    返回 (响应文本, 实际使用的模型名)。无可用配置或未填密钥时抛错，
    由调用方回退到本地规则。密钥与地址均来自本机配置，不硬编码。
    v5.2：同一请求（模型+温度+system+user 完全一致）在内存级缓存命中时不重复调用模型。
    """
    import hashlib
    import time as _time

    db = SessionLocal()
    try:
        config = get_active_config(db)
        if config is None:
            raise RuntimeError("尚未配置可用模型，请在设置中启用一个模型配置")
        if not config.api_key and config.provider != "ollama":
            raise RuntimeError("当前模型的 API Key 未配置，请在设置中填写")
        from .model_config import check_config_ready

        ok, reason = check_config_ready(config)
        if not ok:
            raise RuntimeError(f"模型配置不可用：{reason}")

        temp = config.temperature if temperature is None else temperature
        # v5.11：推理强度。推理型模型（deepseek-v4-pro 等）默认产生很长的思考链（1000+ reasoning tokens），
        # 单次回答要 15~45s；传 reasoning_effort=none 可关闭思考，实测同一问题从 17.1s 降到 4.3s。
        # 非推理模型（deepseek-chat / gpt-4o 等）不认识该参数，传了会被忽略（OpenAI 兼容接口），保持安全。
        effort = (getattr(config, "reasoning_effort", "") or "").strip().lower()
        # 不再硬截 24000：截断会让排在后面的健康记录/用药/附件/历史与提问本身被砍掉；
        # 上下文压缩由 ai.py 按需裁剪控制（超过 23000 会先压 observations/knowledge）。
        # 保留 60000 兜底上限，防止极端输入撑爆模型上下文。
        user_full = (user or "")[:60000]
        cache_key = hashlib.sha256(
            f"{config.model}\x00{temp}\x00{effort}\x00{system}\x00{user_full}".encode("utf-8", "ignore")
        ).hexdigest()
        cached = _llm_cache_get(cache_key)
        if cached is not None:
            _LLM_LAST["last_call"] = {"model": config.model, "latency_ms": 0, "cache_hit": True,
                                      "prompt_tokens": 0, "completion_tokens": 0, "reasoning_tokens": 0}
            return cached, config.model

        payload = {
            "model": config.model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user_full},
            ],
            "temperature": temp,
            "response_format": {"type": "json_object"},
        }
        if effort and effort != "":
            payload["reasoning_effort"] = effort
        headers = {"Content-Type": "application/json"}
        if config.api_key:
            headers["Authorization"] = f"Bearer {config.api_key}"
        started = _time.monotonic()
        with httpx.Client(timeout=180, trust_env=True) as client:
            response = client.post(chat_url(config.base_url), headers=headers, json=payload)
            # 某些兼容服务商不认识 reasoning_effort 会 400；此时去掉该字段重试一次（兼容性兜底）
            if response.status_code == 400 and "reasoning_effort" in payload:
                payload.pop("reasoning_effort", None)
                response = client.post(chat_url(config.base_url), headers=headers, json=payload)
            response.raise_for_status()
            body = response.json()
            content = body["choices"][0]["message"]["content"]
            usage = body.get("usage") or {}
        latency_ms = int((_time.monotonic() - started) * 1000)
        _llm_cache_put(cache_key, content)
        _LLM_LAST["last_call"] = {
            "model": config.model, "latency_ms": latency_ms, "cache_hit": False,
            "prompt_tokens": usage.get("prompt_tokens"),
            "completion_tokens": usage.get("completion_tokens"),
            "reasoning_tokens": (usage.get("completion_tokens_details") or {}).get("reasoning_tokens"),
        }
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


SUMMARY_SYSTEM_PROMPT = """你是中文体检报告的结构化助手。请只从报告原文中提取三类叙述性内容：overall（总体结论）、abnormal（异常项解读）、followup（复查/就诊建议）。
不要诊断，不要补充原文没有的建议，不要提取生活方式建议。每条内容必须能在原文中找到依据。
输出严格 JSON：{"summaries":[{"summary_type":"overall|abnormal|followup","text":"提取到的原文或忠实转述","source_page":页码整数或null,"source_quote":"支撑该条目的原文短句"}]}
规则：
1. 只输出 JSON，不要 Markdown 代码块。
2. text 不超过 500 字；找不到对应内容时不要输出该条。
3. source_quote 必须是原文连续片段，不超过 120 字。
4. source_page 取报告中的 [第N页] 标记；无法确定填 null。
5. 不提取姓名、医院、证件号、电话等身份信息。"""


SUMMARY_TYPES = ("overall", "abnormal", "followup")


def _normalize_summaries(data: object) -> list[dict]:
    items = data.get("summaries", []) if isinstance(data, dict) else (data if isinstance(data, list) else [])
    result: list[dict] = []
    seen: set[str] = set()
    for item in items:
        if not isinstance(item, dict):
            continue
        summary_type = str(item.get("summary_type") or "").strip()
        text = str(item.get("text") or "").strip()
        if summary_type not in SUMMARY_TYPES or not text or summary_type in seen:
            continue
        try:
            page = int(item.get("source_page")) if item.get("source_page") not in (None, "") else None
        except (TypeError, ValueError):
            page = None
        quote = str(item.get("source_quote") or "").strip()[:120]
        result.append({
            "summary_type": summary_type,
            "text": text[:500],
            "source_page": page,
            "source_quote": quote,
            "confidence": 0.9,
        })
        seen.add(summary_type)
    return result


def extract_summaries(text: str) -> tuple[list[dict], str]:
    """用当前激活模型提取报告总结；返回 (条目, 模型名)。无模型时抛错。"""
    content, model = call_llm(SUMMARY_SYSTEM_PROMPT, text[:16000], temperature=0)
    return _normalize_summaries(_parse_json(content)), model
