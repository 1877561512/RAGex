import re
from collections import defaultdict

import jieba
import numpy as np

from app.config import get_settings
from app.database import KnowledgeSessionLocal
from app.models import Chunk, Document, decode_vector
from app.services.embedding import embed_texts
from app.services.vector_store import get_vector_store

jieba.setLogLevel(30)
settings = get_settings()


def _vector_search_chroma(db, question: str, limit: int) -> tuple[list[int], dict[int, str]]:
    vector = embed_texts([question])[0]
    hits = get_vector_store().query(vector, limit)
    if not hits:
        return [], {}

    chroma_ids = [hit["chroma_id"] for hit in hits]
    rows = db.query(Chunk.id, Chunk.chroma_id).filter(Chunk.chroma_id.in_(chroma_ids)).all()
    id_by_chroma = {row.chroma_id: row.id for row in rows}

    ranking: list[int] = []
    contents: dict[int, str] = {}
    for hit in hits:
        chunk_id = id_by_chroma.get(hit["chroma_id"])
        if chunk_id is None or chunk_id in ranking:
            continue
        ranking.append(chunk_id)
        contents[chunk_id] = hit.get("content") or ""
    return ranking, contents


def _vector_search_sqlite(db, question: str, limit: int) -> list[int]:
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
        if not row.embedding:
            scores.append(0.0)
            continue
        item = decode_vector(row.embedding)
        if item.shape[0] != vector.shape[0]:
            continue
        item_norm = np.linalg.norm(item)
        scores.append(float(np.dot(item / item_norm, vector)) if item_norm else 0.0)

    if not scores or len(scores) != len(ids):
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
        content_by_id: dict[int, str] = {}

        if settings.VECTOR_BACKEND == "chroma":
            try:
                vector_ranking, vector_contents = _vector_search_chroma(db, question, pool)
                content_by_id.update(vector_contents)
            except Exception as exc:
                print(f"Chroma 检索失败，回退 SQLite 向量：{exc}")
                vector_ranking = _vector_search_sqlite(db, question, pool)
            if not vector_ranking:
                vector_ranking = _vector_search_sqlite(db, question, pool)
        else:
            vector_ranking = _vector_search_sqlite(db, question, pool)

        rankings = [ranking for ranking in [vector_ranking, _keyword_search(db, question, pool)] if ranking]
        selected = _fuse(rankings)[:top_k]
        if not selected:
            return []

        rows = (
            db.query(Chunk, Document.filename)
            .join(Document, Chunk.document_id == Document.id)
            .filter(Chunk.id.in_(selected))
            .filter(Document.status == "ready")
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
                    "content": content_by_id.get(chunk_id) or chunk.content,
                }
            )
        return result
    finally:
        db.close()
