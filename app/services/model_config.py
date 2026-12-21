"""大模型连接配置：预设、密钥脱敏、默认配置、连接测试。

所有配置只保存在本机 SQLite。发送到浏览器的密钥一律脱敏，
只有"是否已设置"与掩码后四位的展示值。
"""

import time

import httpx
from sqlalchemy.orm import Session

from ..config import DATA_DIR, settings
from ..models import ModelConfig

# 首次种子化标记：写入后用户即使把模型配置全部删除，也不会被再次自动加回默认 DeepSeek
_SEED_MARKER = DATA_DIR / ".models_seeded"

# OpenAI 兼容端点：在 base_url 后直接拼 /chat/completions
# 因此 base_url 需包含 /v1（若服务商要求）。DeepSeek 可不带 /v1。
PROVIDER_PRESETS: list[dict] = [
    {"id": "deepseek", "name": "DeepSeek", "base_url": "https://api.deepseek.com", "model": "deepseek-chat", "needs_key": True},
    {"id": "openai", "name": "OpenAI", "base_url": "https://api.openai.com/v1", "model": "gpt-4o-mini", "needs_key": True},
    {"id": "dashscope", "name": "通义千问", "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1", "model": "qwen-plus", "needs_key": True},
    {"id": "moonshot", "name": "Kimi / Moonshot", "base_url": "https://api.moonshot.cn/v1", "model": "moonshot-v1-8k", "needs_key": True},
    {"id": "zhipu", "name": "智谱 GLM", "base_url": "https://open.bigmodel.cn/api/paas/v4", "model": "glm-4-flash", "needs_key": True},
    {"id": "ollama", "name": "本地 Ollama", "base_url": "http://localhost:11434/v1", "model": "qwen2.5:7b", "needs_key": False},
    {"id": "custom", "name": "自定义（OpenAI 兼容）", "base_url": "", "model": "", "needs_key": True},
]


def mask_key(key: str) -> str:
    if not key:
        return ""
    if len(key) <= 4:
        return "****"
    return f"{'*' * 8}{key[-4:]}"


def get_active_config(db: Session) -> ModelConfig | None:
    return (
        db.query(ModelConfig)
        .filter(ModelConfig.enabled.is_(True), ModelConfig.is_active.is_(True))
        .first()
    )


def seed_default_config(db: Session) -> None:
    """首次启动时兼容旧的 .env 配置；已有配置则不改动用户选择。

    只种子化一次：写过标记文件后，即使用户把模型配置全部删除，
    也不会再被自动加回默认 DeepSeek（否则用户会觉得"删不掉"）。
    """
    if db.query(ModelConfig).count() > 0:
        _SEED_MARKER.touch(exist_ok=True)
        return
    if _SEED_MARKER.exists():
        return
    preset = PROVIDER_PRESETS[0]
    db.add(
        ModelConfig(
            name=preset["name"],
            provider=preset["id"],
            base_url=preset["base_url"],
            api_key=settings.deepseek_api_key or "",
            model=preset["model"],
            temperature=0.2,
            enabled=True,
            is_active=True,
        )
    )
    db.commit()
    try:
        _SEED_MARKER.touch()
    except OSError:
        pass


def activate_config(db: Session, config_id: int) -> None:
    db.query(ModelConfig).update({ModelConfig.is_active: False})
    config = db.get(ModelConfig, config_id)
    if config is None:
        raise ValueError("配置不存在")
    config.is_active = True
    db.commit()


def chat_url(base_url: str) -> str:
    return base_url.rstrip("/") + "/chat/completions"


def check_config_ready(config) -> tuple[bool, str]:
    """F9：判断当前激活配置能否用于调用（未填写项给出可读原因，不再笼统回退本地）。"""
    if config is None:
        return False, "尚未配置可用模型，请在设置中启用一个模型配置"
    if not getattr(config, "base_url", ""):
        return False, "模型地址（base_url）未填写"
    if not getattr(config, "model", ""):
        return False, "模型名（model）未填写"
    if not getattr(config, "api_key", "") and getattr(config, "provider", "") != "ollama":
        return False, "API Key 未配置，请在设置中填写"
    return True, ""


def test_connection(db: Session, payload) -> tuple[bool, str, int | None]:
    """用给定参数发一个最小请求验证连通性，不写入数据库。"""
    base_url = (payload.base_url or "").strip()
    model = (payload.model or "").strip()
    api_key = (payload.api_key or "").strip()
    if not base_url or not model:
        return False, "请填写服务地址与模型名称", None
    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    body = {
        "model": model,
        "messages": [{"role": "user", "content": "请只回复两个字：正常"}],
        "temperature": 0,
        "max_tokens": 16,
    }
    started = time.perf_counter()
    try:
        with httpx.Client(timeout=30, trust_env=True) as client:
            response = client.post(chat_url(base_url), headers=headers, json=body)
        latency = int((time.perf_counter() - started) * 1000)
        if response.status_code >= 400:
            detail = response.text[:200]
            return False, f"HTTP {response.status_code}：{detail}", latency
        data = response.json()
        content = data.get("choices", [{}])[0].get("message", {}).get("content", "")
        return True, f"连接成功：{str(content)[:40] or '模型已响应'}", latency
    except Exception as exc:
        latency = int((time.perf_counter() - started) * 1000)
        return False, f"连接失败：{type(exc).__name__}: {str(exc)[:160]}", latency


def _models_url(base_url: str) -> str:
    """OpenAI 兼容的模型清单端点：base_url + /models。"""
    return base_url.rstrip("/") + "/models"


def list_models_for_endpoint(base_url: str, api_key: str = "") -> tuple[list[str], str]:
    """查询服务商有哪些模型（OpenAI 兼容 /models 端点）。

    返回 (模型名列表, 错误信息)。成功时错误信息为空串。
    """
    base_url = (base_url or "").strip()
    if not base_url:
        return [], "请先填写服务地址（base_url）"
    headers = {"Authorization": f"Bearer {api_key.strip()}"} if (api_key or "").strip() else {}
    try:
        with httpx.Client(timeout=20, trust_env=True) as client:
            response = client.get(_models_url(base_url), headers=headers)
        if response.status_code >= 400:
            return [], f"HTTP {response.status_code}：{response.text[:200]}"
        data = response.json()
        items = data.get("data") if isinstance(data, dict) else data
        if not isinstance(items, list):
            return [], "服务商返回的模型列表格式无法识别"
        names = []
        for it in items:
            if isinstance(it, dict):
                name = it.get("id") or it.get("name") or it.get("model")
            else:
                name = it
            if name and str(name) not in names:
                names.append(str(name))
        names.sort()
        if not names:
            return [], "服务商没有返回任何可选模型"
        return names, ""
    except Exception as exc:
        return [], f"获取失败：{type(exc).__name__}: {str(exc)[:160]}"
