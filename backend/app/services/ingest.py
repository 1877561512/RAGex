import hashlib

import jieba

from app.database import KnowledgeSessionLocal
from app.models import Chunk, Document, encode_vector
from app.services.chunker import split_sections
from app.services.embedding import embed_texts
from app.services.parser import parse_document

jieba.setLogLevel(30)
SUPPORTED = {"docx", "doc", "xlsx", "xls", "txt", "md"}


def file_sha256(path: str) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def process_document(document_id: int):
    """后台任务：解析 → 分块 → 向量化 → 入库。失败时记录状态与原因。"""
    db = KnowledgeSessionLocal()
    try:
        doc = db.query(Document).filter(Document.id == document_id).first()
        if not doc:
            return
        doc.status = "processing"
        doc.error_message = None
        db.commit()

        sections = parse_document(doc.file_path, doc.format)
        chunks = split_sections(sections)
        if not chunks:
            raise ValueError("文档中未提取到有效内容")

        vectors = embed_texts([c["content"] for c in chunks])
        db.query(Chunk).filter(Chunk.document_id == doc.id).delete()
        for chunk, vector in zip(chunks, vectors):
            db.add(
                Chunk(
                    document_id=doc.id,
                    content=chunk["content"],
                    keywords=" ".join(jieba.cut(chunk["content"])),
                    meta=chunk["meta"],
                    embedding=encode_vector(vector),
                )
            )
        doc.status = "ready"
        db.commit()
    except Exception as exc:
        db.rollback()
        doc = db.query(Document).filter(Document.id == document_id).first()
        if doc:
            doc.status = "failed"
            doc.error_message = str(exc)[:1000]
            db.commit()
    finally:
        db.close()
