from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.auth import get_current_user
from app.config import get_settings
from app.database import get_sys_db
from app.models import ModelConfig, OperationLog, SystemConfig, User
from app.schemas import ChatRequest, ChatResponse, SourceItem
from app.services.llm import generate_answer
from app.services.retriever import retrieve

settings = get_settings()
router = APIRouter(prefix="/api", tags=["检索问答"])


def _config_int(db: Session, key: str, default: int) -> int:
    config = db.query(SystemConfig).filter(SystemConfig.key == key).first()
    return int((config.value or {}).get("value", default)) if config else default


@router.post("/chat", response_model=ChatResponse)
def chat(payload: ChatRequest, db: Session = Depends(get_sys_db), user: User = Depends(get_current_user)):
    question = payload.question.strip()
    if not question:
        raise HTTPException(status_code=400, detail="问题不能为空")

    top_k = _config_int(db, "top_k", settings.TOP_K)
    sources = retrieve(question, top_k)

    db.add(OperationLog(user_id=user.id, action="chat", target=question[:200]))
    if not sources:
        db.commit()
        return ChatResponse(answer="知识库中未找到相关内容。", sources=[])

    active_model = (
        db.query(ModelConfig)
        .filter(ModelConfig.owner_id == user.id, ModelConfig.is_active.is_(True))
        .first()
    )

    try:
        answer = generate_answer(question, sources, model_config=active_model)
    except Exception as exc:
        db.commit()
        raise HTTPException(status_code=502, detail=f"大模型调用失败: {exc}")

    db.commit()
    return ChatResponse(answer=answer, sources=[SourceItem(**item) for item in sources])


@router.get("/chat/current-model")
def current_model(db: Session = Depends(get_sys_db), user: User = Depends(get_current_user)):
    item = (
        db.query(ModelConfig)
        .filter(ModelConfig.owner_id == user.id, ModelConfig.is_active.is_(True))
        .first()
    )
    if item:
        return {"name": item.name, "model_name": item.model_name}
    return {"name": "环境默认", "model_name": settings.LLM_MODEL}
