import math

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.auth import get_current_admin
from app.config import get_settings
from app.database import get_kb_db, get_sys_db
from app.migrate_chroma import get_vector_status, repair_vector_store
from app.models import Chunk, Document, OperationLog, SystemConfig, User
from app.schemas import ConfigUpdate, LogOut
from app.services.ingest import process_document
from app.services.vector_store import get_vector_store

settings = get_settings()

router = APIRouter(prefix="/api/admin", tags=["系统管理"])


@router.get("/logs")
def logs(
    page: int = 1,
    page_size: int = 10,
    db: Session = Depends(get_sys_db),
    admin: User = Depends(get_current_admin),
):
    """分页返回操作日志，每页默认 10 条。"""
    page = max(1, page)
    page_size = max(1, min(page_size, 100))
    total = db.query(func.count(OperationLog.id)).scalar()
    items = (
        db.query(OperationLog)
        .order_by(OperationLog.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    missing_ids = {item.user_id for item in items if not item.user_name and item.user_id is not None}
    names = {}
    if missing_ids:
        names = {
            row.id: row.username
            for row in db.query(User).filter(User.id.in_(missing_ids)).all()
        }

    log_items = []
    for item in items:
        payload = LogOut.model_validate(item).model_dump(mode="json")
        payload["user_name"] = item.user_name or names.get(item.user_id) or "未知用户"
        log_items.append(payload)

    return {
        "items": log_items,
        "total": total,
        "page": page,
        "page_size": page_size,
        "pages": max(1, math.ceil(total / page_size)),
    }


@router.delete("/logs/{log_id}")
def delete_log(log_id: int, db: Session = Depends(get_sys_db), admin: User = Depends(get_current_admin)):
    item = db.query(OperationLog).filter(OperationLog.id == log_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="日志不存在")
    db.delete(item)
    db.commit()
    return {"ok": True}


@router.delete("/logs")
def clear_logs(db: Session = Depends(get_sys_db), admin: User = Depends(get_current_admin)):
    count = db.query(OperationLog).delete()
    db.commit()
    return {"deleted": count}


@router.get("/configs")
def get_configs(db: Session = Depends(get_sys_db), admin: User = Depends(get_current_admin)):
    return {
        item.key: {**item.value, "description": item.description}
        for item in db.query(SystemConfig).all()
    }


@router.put("/configs")
def update_config(payload: ConfigUpdate, db: Session = Depends(get_sys_db), admin: User = Depends(get_current_admin)):
    item = db.query(SystemConfig).filter(SystemConfig.key == payload.key).first()
    if item:
        item.value = {"value": payload.value}
    else:
        item = SystemConfig(key=payload.key, value={"value": payload.value})
        db.add(item)
    db.add(OperationLog(user_id=admin.id, user_name=admin.username, action="update_config", target=payload.key))
    db.commit()
    return {"ok": True}


@router.get("/stats")
def stats(db: Session = Depends(get_sys_db), kb_db: Session = Depends(get_kb_db), admin: User = Depends(get_current_admin)):
    vector_count = get_vector_store().count() if settings.VECTOR_BACKEND == "chroma" else None
    return {
        "documents": kb_db.query(func.count(Document.id)).scalar(),
        "ready_documents": kb_db.query(func.count(Document.id)).filter(Document.status == "ready").scalar(),
        "chunks": kb_db.query(func.count(Chunk.id)).scalar(),
        "vectors": vector_count,
        "vector_backend": settings.VECTOR_BACKEND,
        "users": db.query(func.count(User.id)).scalar(),
    }


@router.post("/reindex")
def reindex(background_tasks: BackgroundTasks, db: Session = Depends(get_sys_db), kb_db: Session = Depends(get_kb_db), admin: User = Depends(get_current_admin)):
    docs = kb_db.query(Document).filter(Document.status == "ready").all()
    for doc in docs:
        doc.index_status = "pending"
    kb_db.commit()
    for doc in docs:
        background_tasks.add_task(process_document, doc.id)
    db.add(OperationLog(user_id=admin.id, user_name=admin.username, action="reindex", target=f"{len(docs)} 篇文档"))
    db.commit()
    return {"queued": len(docs)}


@router.get("/vector-status")
def vector_status(admin: User = Depends(get_current_admin)):
    return get_vector_status()


@router.post("/vector-repair")
def vector_repair(db: Session = Depends(get_sys_db), admin: User = Depends(get_current_admin)):
    result = repair_vector_store()
    db.add(OperationLog(user_id=admin.id, user_name=admin.username, action="vector_repair", target=settings.VECTOR_BACKEND))
    db.commit()
    return result
