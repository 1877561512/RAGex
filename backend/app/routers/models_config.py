import time

import httpx
from fastapi import APIRouter, Depends, HTTPException
from openai import OpenAI
from sqlalchemy.orm import Session

from app.auth import get_current_user
from app.database import get_sys_db
from app.models import ModelConfig, OperationLog, User
from app.schemas import ModelConfigIn, ModelConfigOut, ModelFetchIn, ModelTestIn

router = APIRouter(prefix="/api/models", tags=["模型配置"])


def _owned(db: Session, config_id: int, user: User) -> ModelConfig:
    item = db.query(ModelConfig).filter(
        ModelConfig.id == config_id, ModelConfig.owner_id == user.id
    ).first()
    if not item:
        raise HTTPException(status_code=404, detail="配置不存在")
    return item


@router.get("/configs", response_model=list[ModelConfigOut])
def list_configs(db: Session = Depends(get_sys_db), user: User = Depends(get_current_user)):
    return db.query(ModelConfig).filter(ModelConfig.owner_id == user.id).all()


@router.post("/configs", response_model=ModelConfigOut)
def create_config(payload: ModelConfigIn, db: Session = Depends(get_sys_db), user: User = Depends(get_current_user)):
    is_first = db.query(ModelConfig).filter(ModelConfig.owner_id == user.id).count() == 0
    item = ModelConfig(
        owner_id=user.id,
        name=payload.name.strip(),
        api_base=payload.api_base.strip().rstrip("/"),
        api_key=payload.api_key.strip(),
        model_name=payload.model_name.strip(),
        is_active=is_first,
    )
    if not item.name or not item.api_base or not item.model_name:
        raise HTTPException(status_code=400, detail="名称、API 地址和模型名不能为空")
    db.add(item)
    db.add(OperationLog(user_id=user.id, user_name=user.username, action="create_model", target=item.name))
    db.commit()
    db.refresh(item)
    return item


@router.put("/configs/{config_id}", response_model=ModelConfigOut)
def update_config(config_id: int, payload: ModelConfigIn, db: Session = Depends(get_sys_db), user: User = Depends(get_current_user)):
    item = _owned(db, config_id, user)
    item.name = payload.name.strip()
    item.api_base = payload.api_base.strip().rstrip("/")
    item.api_key = payload.api_key.strip()
    item.model_name = payload.model_name.strip()
    db.add(OperationLog(user_id=user.id, user_name=user.username, action="update_model", target=item.name))
    db.commit()
    db.refresh(item)
    return item


@router.delete("/configs/{config_id}")
def delete_config(config_id: int, db: Session = Depends(get_sys_db), user: User = Depends(get_current_user)):
    item = _owned(db, config_id, user)
    was_active = item.is_active
    db.delete(item)
    db.flush()
    if was_active:
        next_item = db.query(ModelConfig).filter(ModelConfig.owner_id == user.id).first()
        if next_item:
            next_item.is_active = True
    db.add(OperationLog(user_id=user.id, user_name=user.username, action="delete_model", target=item.name))
    db.commit()
    return {"ok": True}


@router.post("/configs/{config_id}/activate")
def activate_config(config_id: int, db: Session = Depends(get_sys_db), user: User = Depends(get_current_user)):
    item = _owned(db, config_id, user)
    db.query(ModelConfig).filter(ModelConfig.owner_id == user.id).update({ModelConfig.is_active: False})
    item.is_active = True
    db.add(OperationLog(user_id=user.id, user_name=user.username, action="activate_model", target=item.name))
    db.commit()
    return {"ok": True}


@router.post("/fetch")
def fetch_models(payload: ModelFetchIn, user: User = Depends(get_current_user)):
    """从 API 地址拉取可用模型列表（OpenAI 兼容 /models 接口）。"""
    base = payload.api_base.strip().rstrip("/")
    if not base:
        raise HTTPException(status_code=400, detail="API 地址不能为空")
    try:
        resp = httpx.get(
            f"{base}/models",
            headers={"Authorization": f"Bearer {payload.api_key.strip()}"},
            timeout=30,
        )
        resp.raise_for_status()
        data = resp.json().get("data", [])
        models = sorted([m.get("id") for m in data if m.get("id")])
        return {"models": models}
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"获取模型列表失败: {exc}")


@router.post("/test")
def test_model(payload: ModelTestIn, user: User = Depends(get_current_user)):
    """用一句话测试模型连通性与生成能力。"""
    try:
        client = OpenAI(
            base_url=payload.api_base.strip().rstrip("/"),
            api_key=payload.api_key.strip(),
            timeout=30,
        )
        start = time.time()
        resp = client.chat.completions.create(
            model=payload.model_name.strip(),
            messages=[{"role": "user", "content": "请只回复：连接成功"}],
            max_tokens=32,
        )
        elapsed = round(time.time() - start, 2)
        return {"ok": True, "reply": resp.choices[0].message.content.strip(), "seconds": elapsed}
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"测试失败: {exc}")
