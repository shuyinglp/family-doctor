from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import ModelConfig
from ..schemas import (
    ModelConfigCreate,
    ModelConfigOut,
    ModelConfigUpdate,
    ModelListRequest,
    ModelListResult,
    ModelTestRequest,
    ModelTestResult,
)
from ..services.model_config import (
    PROVIDER_PRESETS,
    activate_config,
    check_config_ready,
    list_models_for_endpoint,
    mask_key,
    seed_default_config,
    test_connection,
)

router = APIRouter(prefix="/models", tags=["models"])


def _clear_cache() -> None:
    """v5.2：模型配置变更（启用/禁用/换模型/换地址）后清空回答缓存，避免继续命中旧模型的结果。"""
    from ..services.llm import clear_llm_cache

    clear_llm_cache()


def to_out(config: ModelConfig) -> ModelConfigOut:
    ready, reason = check_config_ready(config)
    if ready and not config.enabled:
        ready, reason = False, "配置已禁用"
    return ModelConfigOut(
        id=config.id,
        name=config.name,
        provider=config.provider,
        base_url=config.base_url,
        api_key_set=bool(config.api_key),
        api_key_masked=mask_key(config.api_key),
        model=config.model,
        temperature=config.temperature,
        reasoning_effort=getattr(config, "reasoning_effort", "none") or "",
        enabled=config.enabled,
        is_active=config.is_active,
        ready=ready,
        ready_reason=reason,
        created_at=config.created_at,
        updated_at=config.updated_at,
    )


@router.get("/presets")
def list_presets():
    return PROVIDER_PRESETS


@router.post("/list", response_model=ModelListResult)
def list_provider_models(payload: ModelListRequest, db: Session = Depends(get_db)):
    """按服务商地址（base_url + 可选 api_key）查询可用模型清单，用于「模型名称」自动补全。

    编辑已保存的配置时 API Key 输入框留空：用 config_id 复用库里已保存的密钥。
    """
    api_key = payload.api_key
    if not api_key and payload.config_id:
        config = db.get(ModelConfig, payload.config_id)
        if config is not None:
            api_key = config.api_key
    if not api_key and "api.openai.com" in (payload.base_url or ""):
        return ModelListResult(ok=False, models=[], message="未填写 API Key：OpenAI 需要密钥才能查询模型列表")
    models, message = list_models_for_endpoint(payload.base_url, api_key)
    return ModelListResult(ok=not message, models=models, message=message)


@router.get("", response_model=list[ModelConfigOut])
def list_models(db: Session = Depends(get_db)):
    # 不再在读取时种子化：用户删空模型配置后应保持为空（首次种子化只在启动时做一次）
    return [to_out(c) for c in db.query(ModelConfig).order_by(ModelConfig.id).all()]


@router.post("", response_model=ModelConfigOut, status_code=201)
def create_model(payload: ModelConfigCreate, db: Session = Depends(get_db)):
    config = ModelConfig(**payload.model_dump())
    if config.is_active:
        db.query(ModelConfig).update({ModelConfig.is_active: False})
    db.add(config)
    db.commit()
    db.refresh(config)
    _clear_cache()
    return to_out(config)


@router.patch("/{config_id}", response_model=ModelConfigOut)
def update_model(config_id: int, payload: ModelConfigUpdate, db: Session = Depends(get_db)):
    config = db.get(ModelConfig, config_id)
    if config is None:
        raise HTTPException(status_code=404, detail="配置不存在")
    data = payload.model_dump(exclude_unset=True)
    # 前端传来掩码或空串时表示不改动密钥
    if data.get("api_key") in (None, "", mask_key(config.api_key)):
        data.pop("api_key", None)
    for key, value in data.items():
        setattr(config, key, value)
    if config.is_active:
        db.query(ModelConfig).filter(ModelConfig.id != config_id).update({ModelConfig.is_active: False})
    db.commit()
    db.refresh(config)
    _clear_cache()
    return to_out(config)


@router.post("/{config_id}/activate", response_model=list[ModelConfigOut])
def activate(config_id: int, db: Session = Depends(get_db)):
    config = db.get(ModelConfig, config_id)
    if config is None:
        raise HTTPException(status_code=404, detail="配置不存在")
    if not config.enabled:
        raise HTTPException(status_code=400, detail="已禁用的配置不能设为默认")
    try:
        activate_config(db, config_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    _clear_cache()
    return [to_out(c) for c in db.query(ModelConfig).order_by(ModelConfig.id).all()]


@router.delete("/{config_id}", status_code=204)
def delete_model(config_id: int, db: Session = Depends(get_db)):
    config = db.get(ModelConfig, config_id)
    if config is None:
        raise HTTPException(status_code=404, detail="配置不存在")
    was_active = config.is_active
    db.delete(config)
    db.commit()
    _clear_cache()
    if was_active:
        # 删除当前默认后自动启用剩余第一个可用配置
        remaining = db.query(ModelConfig).filter(ModelConfig.enabled.is_(True)).order_by(ModelConfig.id).first()
        if remaining:
            remaining.is_active = True
            db.commit()


@router.post("/test", response_model=ModelTestResult)
def test_model(payload: ModelTestRequest, db: Session = Depends(get_db)):
    ok, message, latency = test_connection(db, payload)
    return ModelTestResult(ok=ok, message=message, latency_ms=latency)


@router.post("/{config_id}/test", response_model=ModelTestResult)
def test_saved_model(config_id: int, db: Session = Depends(get_db)):
    """使用已保存配置的真实密钥测试连通性，避免前端回传掩码密钥。"""
    config = db.get(ModelConfig, config_id)
    if config is None:
        raise HTTPException(status_code=404, detail="配置不存在")
    payload = ModelTestRequest(
        base_url=config.base_url,
        api_key=config.api_key,
        model=config.model,
        provider=config.provider,
    )
    ok, message, latency = test_connection(db, payload)
    return ModelTestResult(ok=ok, message=message, latency_ms=latency)
