from datetime import datetime
from functools import lru_cache
from pathlib import Path

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import KnowledgeSessionLocal, SystemSessionLocal
from app.models import Chunk, Document, User, decode_vector
from app.services.vector_store import get_vector_store

settings = get_settings()


def _marker_path() -> Path:
    return Path(settings.CHROMA_PERSIST_DIR) / ".sqlite_vectors_migrated"


@lru_cache()
def _uploader_name(user_id: int | None) -> str:
    if user_id is None:
        return "未知用户"
    db = SystemSessionLocal()
    try:
        row = db.query(User.username).filter(User.id == user_id).first()
        return row.username if row else "未知用户"
    finally:
        db.close()


def _metadata(chunk: Chunk, doc: Document) -> dict:
    return {
        "chunk_id": int(chunk.id),
        "document_id": int(chunk.document_id),
        "chunk_index": int(chunk.chunk_index or 0),
        "chroma_id": chunk.chroma_id or f"chunk-{chunk.id}",
        "filename": doc.filename or "",
        "uploader_name": _uploader_name(doc.uploader_id),
        "embedding_model": doc.embedding_model or settings.EMBEDDING_MODEL,
        "embedding_dim": int(doc.embedding_dim or settings.EMBEDDING_DIM),
        "chunking_version": settings.CHUNKING_VERSION,
    }


def _backfill_chunk_ids(db: Session) -> None:
    changed = False
    for chunk in db.query(Chunk).all():
        if not chunk.chroma_id:
            chunk.chroma_id = f"chunk-{chunk.id}"
            changed = True
        if chunk.chunk_index is None:
            chunk.chunk_index = 0
            changed = True
    if changed:
        db.commit()


def migrate_sqlite_vectors_to_chroma(force: bool = False) -> dict:
    if settings.VECTOR_BACKEND != "chroma":
        return {"skipped": "VECTOR_BACKEND 不是 chroma"}

    marker = _marker_path()
    if marker.exists() and not force:
        return {"skipped": "历史向量已迁移"}

    store = get_vector_store()
    db = KnowledgeSessionLocal()
    try:
        _backfill_chunk_ids(db)
        rows = (
            db.query(Chunk, Document)
            .join(Document, Chunk.document_id == Document.id)
            .all()
        )
        items = []
        success_by_doc: dict[int, int] = {}
        mismatch_by_doc: dict[int, int] = {}

        for chunk, doc in rows:
            if not chunk.embedding:
                continue
            vector = decode_vector(chunk.embedding)
            if vector.shape[0] != settings.EMBEDDING_DIM:
                mismatch_by_doc[doc.id] = mismatch_by_doc.get(doc.id, 0) + 1
                continue
            items.append(
                {
                    "chroma_id": chunk.chroma_id,
                    "content": chunk.content,
                    "vector": vector.tolist(),
                    "metadata": _metadata(chunk, doc),
                }
            )
            success_by_doc[doc.id] = success_by_doc.get(doc.id, 0) + 1

        store.upsert_chunks(items)

        now = datetime.utcnow()
        for doc in db.query(Document).all():
            chunk_count = db.query(func.count(Chunk.id)).filter(Chunk.document_id == doc.id).scalar() or 0
            doc.chunk_count = int(chunk_count)
            if chunk_count == 0:
                continue
            success = success_by_doc.get(doc.id, 0)
            mismatch = mismatch_by_doc.get(doc.id, 0)
            if success == chunk_count:
                doc.index_status = "indexed"
                doc.indexed_at = now
                doc.index_error = None
                doc.embedding_model = settings.EMBEDDING_MODEL
                doc.embedding_dim = settings.EMBEDDING_DIM
            else:
                doc.index_status = "failed"
                doc.index_error = (
                    f"向量迁移成功 {success}/{chunk_count}，维度不一致 {mismatch} 条；请重建索引"
                )

        db.commit()
        marker.parent.mkdir(parents=True, exist_ok=True)
        marker.touch()
        return {
            "chunks": len(rows),
            "migrated": len(items),
            "mismatch": sum(mismatch_by_doc.values()),
            "vector_count": store.count(),
        }
    finally:
        db.close()


def get_vector_status() -> dict:
    if settings.VECTOR_BACKEND != "chroma":
        return {
            "backend": "sqlite",
            "message": "当前使用旧 SQLite 向量方案",
        }

    store = get_vector_store()
    db = KnowledgeSessionLocal()
    try:
        _backfill_chunk_ids(db)
        db_ids = {
            row.chroma_id
            for row in db.query(Chunk.chroma_id).filter(Chunk.chroma_id.isnot(None)).all()
        }
        chroma_ids = set(store.get_all_ids())
        missing = sorted(db_ids - chroma_ids)
        orphan = sorted(chroma_ids - db_ids)
        return {
            "backend": "chroma",
            "collection": settings.CHROMA_COLLECTION,
            "persist_dir": settings.CHROMA_PERSIST_DIR,
            "db_chunks": len(db_ids),
            "vector_count": len(chroma_ids),
            "missing_count": len(missing),
            "orphan_count": len(orphan),
            "missing_sample": missing[:10],
            "orphan_sample": orphan[:10],
            "indexed_documents": db.query(func.count(Document.id))
            .filter(Document.index_status == "indexed")
            .scalar(),
            "failed_documents": db.query(func.count(Document.id))
            .filter(Document.index_status == "failed")
            .scalar(),
        }
    finally:
        db.close()


def repair_vector_store() -> dict:
    if settings.VECTOR_BACKEND != "chroma":
        return {"skipped": "当前使用旧 SQLite 向量方案，无需修复 Chroma"}

    store = get_vector_store()
    db = KnowledgeSessionLocal()
    try:
        _backfill_chunk_ids(db)
        db_ids = {
            row.chroma_id
            for row in db.query(Chunk.chroma_id).filter(Chunk.chroma_id.isnot(None)).all()
        }
        chroma_ids = set(store.get_all_ids())
        missing_ids = db_ids - chroma_ids
        orphan_ids = chroma_ids - db_ids

        rows = (
            db.query(Chunk, Document)
            .join(Document, Chunk.document_id == Document.id)
            .filter(Chunk.chroma_id.in_(missing_ids))
            .all()
            if missing_ids
            else []
        )
        items = []
        unreparable = 0
        for chunk, doc in rows:
            if not chunk.embedding:
                unreparable += 1
                continue
            vector = decode_vector(chunk.embedding)
            if vector.shape[0] != settings.EMBEDDING_DIM:
                unreparable += 1
                continue
            items.append(
                {
                    "chroma_id": chunk.chroma_id,
                    "content": chunk.content,
                    "vector": vector.tolist(),
                    "metadata": _metadata(chunk, doc),
                }
            )

        store.upsert_chunks(items)
        store.delete_ids(orphan_ids)

        return {
            "missing": len(missing_ids),
            "repaired": len(items),
            "unreparable": unreparable,
            "orphan_deleted": len(orphan_ids),
            "vector_count": store.count(),
        }
    finally:
        db.close()


if __name__ == "__main__":
    result = migrate_sqlite_vectors_to_chroma(force=True)
    print(result)
    print(get_vector_status())
