import hashlib
from datetime import datetime

import jieba

from app.config import get_settings
from app.database import KnowledgeSessionLocal, SystemSessionLocal
from app.models import Chunk, Document, User, encode_vector
from app.services.chunker import split_sections
from app.services.embedding import embed_texts
from app.services.parser import parse_document
from app.services.runtime_config import get_config_int
from app.services.vector_store import get_vector_store

jieba.setLogLevel(30)
settings = get_settings()
SUPPORTED = {"docx", "doc", "xlsx", "xls", "txt", "md"}


def file_sha256(path: str) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def build_chroma_id(document_id: int, chunk_index: int) -> str:
    return f"doc-{document_id}-chunk-{chunk_index}"


def get_chunk_config() -> tuple[int, int]:
    sys_db = SystemSessionLocal()
    try:
        chunk_size = get_config_int(sys_db, "chunk_size", settings.CHUNK_SIZE)
        chunk_overlap = get_config_int(sys_db, "chunk_overlap", settings.CHUNK_OVERLAP)
        return chunk_size, chunk_overlap
    finally:
        sys_db.close()


def get_uploader_name(user_id: int | None) -> str:
    if user_id is None:
        return "未知用户"
    sys_db = SystemSessionLocal()
    try:
        row = sys_db.query(User.username).filter(User.id == user_id).first()
        return row.username if row else "未知用户"
    finally:
        sys_db.close()


def process_document(document_id: int):
    """后台任务：解析 → 分块 → 向量化 → 写入 Chroma 与 SQLite 索引记录。"""
    db = KnowledgeSessionLocal()
    try:
        doc = db.query(Document).filter(Document.id == document_id).first()
        if not doc:
            return
        doc.status = "processing"
        doc.index_status = "reindexing"
        doc.index_error = None
        db.commit()

        sections = parse_document(doc.file_path, doc.format)
        chunk_size, chunk_overlap = get_chunk_config()
        uploader_name = get_uploader_name(doc.uploader_id)
        chunks = split_sections(sections, chunk_size, chunk_overlap)
        if not chunks:
            raise ValueError("文档中未提取到有效内容")

        vectors = embed_texts([c["content"] for c in chunks])
        if len(vectors) != len(chunks):
            raise ValueError("向量数量与分块数量不一致")

        keep_ids: list[str] = []
        if settings.VECTOR_BACKEND == "chroma":
            store = get_vector_store()
            items = []
            for index, (chunk, vector) in enumerate(zip(chunks, vectors)):
                chroma_id = build_chroma_id(doc.id, index)
                keep_ids.append(chroma_id)
                items.append(
                    {
                        "chroma_id": chroma_id,
                        "content": chunk["content"],
                        "vector": vector,
                        "metadata": {
                            "document_id": int(doc.id),
                            "chunk_index": int(index),
                            "chroma_id": chroma_id,
                            "filename": doc.filename or "",
                            "uploader_name": uploader_name,
                            "embedding_model": settings.EMBEDDING_MODEL,
                            "embedding_dim": int(settings.EMBEDDING_DIM),
                            "chunking_version": settings.CHUNKING_VERSION,
                            "chunk_size": int(chunk_size),
                            "chunk_overlap": int(chunk_overlap),
                        },
                    }
                )
            store.upsert_chunks(items)

        db.query(Chunk).filter(Chunk.document_id == doc.id).delete()
        for index, (chunk, vector) in enumerate(zip(chunks, vectors)):
            chroma_id = keep_ids[index] if keep_ids else None
            db.add(
                Chunk(
                    document_id=doc.id,
                    chunk_index=index,
                    chroma_id=chroma_id,
                    content=chunk["content"],
                    keywords=" ".join(jieba.cut(chunk["content"])),
                    meta=chunk["meta"],
                    embedding=encode_vector(vector),
                )
            )

        doc.status = "ready"
        doc.index_status = "indexed"
        doc.indexed_at = datetime.utcnow()
        doc.index_error = None
        doc.chunk_count = len(chunks)
        doc.embedding_model = settings.EMBEDDING_MODEL
        doc.embedding_dim = settings.EMBEDDING_DIM
        db.commit()

        if settings.VECTOR_BACKEND == "chroma":
            store.delete_document_except_ids(doc.id, keep_ids)
    except Exception as exc:
        db.rollback()
        doc = db.query(Document).filter(Document.id == document_id).first()
        if doc:
            doc.status = "failed"
            doc.index_status = "failed"
            doc.index_error = str(exc)[:1000]
            db.commit()
    finally:
        db.close()
