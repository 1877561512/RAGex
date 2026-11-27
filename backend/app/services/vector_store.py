from functools import lru_cache
from pathlib import Path
from typing import Any, Iterable

import chromadb

from app.config import get_settings

settings = get_settings()


def _safe_metadata(metadata: dict[str, Any]) -> dict[str, str | int | float | bool]:
    result: dict[str, str | int | float | bool] = {}
    for key, value in metadata.items():
        if value is None:
            continue
        if isinstance(value, (str, int, float, bool)):
            result[key] = value
        else:
            result[key] = str(value)
    return result


class ChromaVectorStore:
    def __init__(self, persist_dir: str | None = None, collection_name: str | None = None):
        self.persist_dir = Path(persist_dir or settings.CHROMA_PERSIST_DIR)
        self.collection_name = collection_name or settings.CHROMA_COLLECTION
        self.persist_dir.mkdir(parents=True, exist_ok=True)
        self.client = chromadb.PersistentClient(path=str(self.persist_dir))
        self.collection = self.client.get_or_create_collection(
            name=self.collection_name,
            metadata={"hnsw:space": "cosine"},
        )

    def upsert_chunks(self, items: Iterable[dict[str, Any]]) -> None:
        items = list(items)
        if not items:
            return
        self.collection.upsert(
            ids=[str(item["chroma_id"]) for item in items],
            embeddings=[[float(v) for v in item["vector"]] for item in items],
            documents=[str(item.get("content") or "") for item in items],
            metadatas=[_safe_metadata(item.get("metadata") or {}) for item in items],
        )

    def query(self, vector: list[float], limit: int) -> list[dict[str, Any]]:
        result = self.collection.query(
            query_embeddings=[[float(v) for v in vector]],
            n_results=max(1, int(limit)),
            include=["documents", "metadatas", "distances"],
        )
        ids = (result.get("ids") or [[]])[0]
        documents = (result.get("documents") or [[]])[0]
        metadatas = (result.get("metadatas") or [[]])[0]
        distances = (result.get("distances") or [[]])[0]

        hits: list[dict[str, Any]] = []
        for index, chunk_id in enumerate(ids):
            metadata = metadatas[index] if index < len(metadatas) else {}
            hits.append(
                {
                    "chroma_id": chunk_id,
                    "content": documents[index] if index < len(documents) else "",
                    "metadata": metadata or {},
                    "distance": distances[index] if index < len(distances) else None,
                }
            )
        return hits

    def get_all_ids(self) -> list[str]:
        result = self.collection.get(include=["metadatas"])
        return list(result.get("ids") or [])

    def get_document_ids(self, document_id: int) -> list[str]:
        result = self.collection.get(
            where={"document_id": int(document_id)},
            include=["metadatas"],
        )
        return list(result.get("ids") or [])

    def delete_document(self, document_id: int) -> None:
        self.collection.delete(where={"document_id": int(document_id)})

    def delete_ids(self, ids: Iterable[str]) -> None:
        ids = [str(item) for item in ids]
        if ids:
            self.collection.delete(ids=ids)

    def delete_document_except_ids(self, document_id: int, keep_ids: Iterable[str]) -> None:
        keep = {str(item) for item in keep_ids}
        stale = [item for item in self.get_document_ids(document_id) if item not in keep]
        self.delete_ids(stale)

    def clear(self) -> None:
        try:
            self.client.delete_collection(name=self.collection_name)
        except Exception:
            pass
        self.collection = self.client.get_or_create_collection(
            name=self.collection_name,
            metadata={"hnsw:space": "cosine"},
        )

    def count(self) -> int:
        return int(self.collection.count())


@lru_cache()
def get_vector_store() -> ChromaVectorStore:
    return ChromaVectorStore()
