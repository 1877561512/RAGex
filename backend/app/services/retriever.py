import re
from collections import defaultdict

import jieba
import numpy as np

from app.database import KnowledgeSessionLocal
from app.models import Chunk, Document, decode_vector
from app.services.embedding import embed_texts

jieba.setLogLevel(30)


def _vector_search(db, question: str, limit: int) -> list[int]:
    vector = np.asarray(embed_texts([question])[0], dtype=np.float32)
    norm = np.linalg.norm(vector)
    if norm == 0:
        return []
    vector = vector / norm

    rows = db.query(Chunk.id, Chunk.embedding).all()
    if not rows:
        return []

    ids = [row.id for row in rows]
    scores = []
    for row in rows:
        item = decode_vector(row.embedding)
        if item.shape[0] != vector.shape[0]:
            continue  # 旧维度向量（换模型前入库），跳过
        item_norm = np.linalg.norm(item)
        scores.append(float(np.dot(item / item_norm, vector)) if item_norm else 0.0)

    if not scores:
        return []
    order = np.argsort(-np.asarray(scores))[:limit]
    return [ids[i] for i in order]


def _keyword_search(db, question: str, limit: int) -> list[int]:
    words = [w.strip() for w in jieba.cut(question) if len(w.strip()) > 1]
    words = [re.sub(r"[^\w\u4e00-\u9fff]", "", w) for w in words]
    words = [w for w in words if w]
    if not words:
        return []

    scored = []
    for row in db.query(Chunk.id, Chunk.keywords).all():
        keywords = row.keywords or ""
        hits = sum(1 for word in words if word in keywords)
        if hits:
            scored.append((hits, row.id))
    scored.sort(key=lambda item: -item[0])
    return [chunk_id for _, chunk_id in scored[:limit]]


def _fuse(rankings: list[list[int]], k: int = 60) -> list[int]:
    scores: dict[int, float] = defaultdict(float)
    for ranking in rankings:
        for rank, chunk_id in enumerate(ranking, start=1):
            scores[chunk_id] += 1.0 / (k + rank)
    return sorted(scores, key=scores.get, reverse=True)


def retrieve(question: str, top_k: int) -> list[dict]:
    db = KnowledgeSessionLocal()
    try:
        pool = max(top_k * 3, 15)
        rankings = [
            _vector_search(db, question, pool),
            _keyword_search(db, question, pool),
        ]
        selected = _fuse([r for r in rankings if r])[:top_k]
        if not selected:
            return []

        rows = (
            db.query(Chunk, Document.filename)
            .join(Document, Chunk.document_id == Document.id)
            .filter(Chunk.id.in_(selected))
            .all()
        )
        by_id = {chunk.id: (chunk, filename) for chunk, filename in rows}
        result = []
        for chunk_id in selected:
            if chunk_id not in by_id:
                continue
            chunk, filename = by_id[chunk_id]
            result.append(
                {
                    "document_id": chunk.document_id,
                    "filename": filename,
                    "location": (chunk.meta or {}).get("location", "正文"),
                    "content": chunk.content,
                }
            )
        return result
    finally:
        db.close()
