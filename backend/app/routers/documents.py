import os
import uuid
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, UploadFile, File
from fastapi.responses import FileResponse
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.auth import get_current_user
from app.config import get_settings
from app.database import get_kb_db, get_sys_db
from app.models import Document, Chunk, User, OperationLog
from app.schemas import DocumentOut
from app.services.ingest import process_document, file_sha256, SUPPORTED
from app.services.vector_store import get_vector_store

settings = get_settings()
router = APIRouter(prefix="/api/documents", tags=["文档管理"])

DATA_DIR = Path(__file__).resolve().parent.parent.parent / "data" / "files"
DATA_DIR.mkdir(parents=True, exist_ok=True)


def _uploader_names(sys_db: Session, ids: list[int]) -> dict[int, str]:
    user_ids = {int(item) for item in ids if item is not None}
    if not user_ids:
        return {}
    rows = sys_db.query(User.id, User.username).filter(User.id.in_(user_ids)).all()
    return {user_id: username for user_id, username in rows}


def _document_payload(doc: Document, sys_db: Session, uploader_name: str | None = None) -> dict:
    if uploader_name is None:
        uploader_name = _uploader_names(sys_db, [doc.uploader_id]).get(doc.uploader_id)
    payload = DocumentOut.model_validate(doc).model_dump(mode="json")
    payload["uploader_name"] = uploader_name or "未知用户"
    return payload


@router.get("/stats")
def document_stats(db: Session = Depends(get_kb_db), user: User = Depends(get_current_user)):
    total = db.query(func.count(Document.id)).scalar()
    ready = db.query(func.count(Document.id)).filter(Document.status == "ready").scalar()
    processing = db.query(func.count(Document.id)).filter(Document.status == "processing").scalar()
    failed = db.query(func.count(Document.id)).filter(Document.status == "failed").scalar()
    chunks = db.query(func.count(Chunk.id)).scalar()
    formats = (
        db.query(Document.format, func.count(Document.id))
        .group_by(Document.format)
        .all()
    )
    vector_count = get_vector_store().count() if settings.VECTOR_BACKEND == "chroma" else None
    return {
        "total": total,
        "ready": ready,
        "processing": processing,
        "failed": failed,
        "chunks": chunks,
        "vector_backend": settings.VECTOR_BACKEND,
        "vector_count": vector_count,
        "formats": [{"name": f or "未知", "count": c} for f, c in formats],
    }


@router.post("/upload", response_model=DocumentOut)
async def upload(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    db: Session = Depends(get_kb_db),
    sys_db: Session = Depends(get_sys_db),
    current_user: User = Depends(get_current_user),
):
    filename = file.filename or "unnamed"
    fmt = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if fmt not in SUPPORTED:
        raise HTTPException(status_code=400, detail=f"不支持的文件格式，仅支持: {', '.join(sorted(SUPPORTED))}")

    content = await file.read()
    if len(content) > settings.MAX_FILE_SIZE_MB * 1024 * 1024:
        raise HTTPException(status_code=413, detail=f"文件超过 {settings.MAX_FILE_SIZE_MB}MB 限制")

    # 同名覆盖：删除旧记录及其分块
    existing = db.query(Document).filter(Document.filename == filename).first()
    if existing:
        if settings.VECTOR_BACKEND == "chroma":
            get_vector_store().delete_document(existing.id)
        db.query(Chunk).filter(Chunk.document_id == existing.id).delete()
        old_path = existing.file_path
        if old_path and os.path.exists(old_path):
            os.remove(old_path)
        db.delete(existing)
        db.flush()

    saved_path = DATA_DIR / f"{uuid.uuid4().hex}.{fmt}"
    with open(saved_path, "wb") as f:
        f.write(content)

    doc = Document(
        filename=filename,
        file_hash=file_sha256(str(saved_path)),
        format=fmt,
        file_path=str(saved_path),
        uploader_id=current_user.id,
        status="processing",
    )
    db.add(doc)
    sys_db.add(
        OperationLog(
            user_id=current_user.id,
            user_name=current_user.username,
            action="upload",
            target=filename,
        )
    )
    sys_db.commit()
    db.commit()
    db.refresh(doc)

    background_tasks.add_task(process_document, doc.id)
    return _document_payload(doc, sys_db, current_user.username)


@router.get("", response_model=list[DocumentOut])
def list_documents(
    db: Session = Depends(get_kb_db),
    sys_db: Session = Depends(get_sys_db),
    user: User = Depends(get_current_user),
):
    docs = db.query(Document).order_by(Document.created_at.desc()).all()
    names = _uploader_names(sys_db, [doc.uploader_id for doc in docs])
    return [
        _document_payload(doc, sys_db, names.get(doc.uploader_id))
        for doc in docs
    ]


@router.delete("/{doc_id}")
def delete_document(doc_id: int, db: Session = Depends(get_kb_db), sys_db: Session = Depends(get_sys_db), user: User = Depends(get_current_user)):
    doc = db.query(Document).filter(Document.id == doc_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="文档不存在")
    if user.role != "admin" and doc.uploader_id != user.id:
        raise HTTPException(status_code=403, detail="只能删除自己上传的文档")
    if settings.VECTOR_BACKEND == "chroma":
        get_vector_store().delete_document(doc_id)
    if doc.file_path and os.path.exists(doc.file_path):
        os.remove(doc.file_path)
    db.query(Chunk).filter(Chunk.document_id == doc_id).delete()
    db.delete(doc)
    sys_db.add(
        OperationLog(
            user_id=user.id,
            user_name=user.username,
            action="delete",
            target=doc.filename,
        )
    )
    sys_db.commit()
    db.commit()
    return {"ok": True}


@router.post("/{doc_id}/reprocess", response_model=DocumentOut)
def reprocess(
    doc_id: int,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_kb_db),
    sys_db: Session = Depends(get_sys_db),
    user: User = Depends(get_current_user),
):
    doc = db.query(Document).filter(Document.id == doc_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="文档不存在")
    doc.index_status = "pending"
    db.commit()
    background_tasks.add_task(process_document, doc.id)
    return _document_payload(doc, sys_db)


@router.get("/{doc_id}/download")
def download(doc_id: int, db: Session = Depends(get_kb_db), user: User = Depends(get_current_user)):
    doc = db.query(Document).filter(Document.id == doc_id).first()
    if not doc or not doc.file_path or not os.path.exists(doc.file_path):
        raise HTTPException(status_code=404, detail="文件不存在")
    return FileResponse(doc.file_path, filename=doc.filename)
