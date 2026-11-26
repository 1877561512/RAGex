from pathlib import Path

import httpx
from sentence_transformers import SentenceTransformer

from app.config import get_settings

settings = get_settings()
_model = None
CACHE_DIR = Path(__file__).resolve().parent.parent.parent.parent / "models"


def _get_model():
    global _model
    if _model is None:
        _model = SentenceTransformer(
            settings.EMBEDDING_MODEL, device="cpu", cache_folder=str(CACHE_DIR)
        )
    return _model


def embed_texts(texts: list[str]) -> list[list[float]]:
    if not texts:
        return []
    if settings.EMBEDDING_MODE == "api":
        return _embed_by_api(texts)
    vectors = _get_model().encode(texts, batch_size=16, normalize_embeddings=True)
    return [v.tolist() for v in vectors]


def _embed_by_api(texts: list[str]) -> list[list[float]]:
    resp = httpx.post(
        f"{settings.EMBEDDING_API_BASE}/embeddings",
        headers={"Authorization": f"Bearer {settings.EMBEDDING_API_KEY}"},
        json={"model": settings.EMBEDDING_MODEL, "input": texts},
        timeout=120,
    )
    resp.raise_for_status()
    data = sorted(resp.json()["data"], key=lambda item: item["index"])
    return [item["embedding"] for item in data]
