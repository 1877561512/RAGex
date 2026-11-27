from datetime import datetime

import numpy as np
from sqlalchemy import Column, Integer, String, Text, Boolean, DateTime, JSON, ForeignKey, LargeBinary

from app.config import get_settings
from app.database import KnowledgeBase, SystemBase

settings = get_settings()
DIM = settings.EMBEDDING_DIM

if settings.DB_TYPE == "sqlite":
    EmbeddingType = LargeBinary
else:
    from pgvector.sqlalchemy import Vector

    EmbeddingType = Vector(DIM)


def encode_vector(vector: list[float]):
    if settings.DB_TYPE == "sqlite":
        return np.asarray(vector, dtype=np.float32).tobytes()
    return vector


def decode_vector(value) -> np.ndarray:
    if settings.DB_TYPE == "sqlite":
        return np.frombuffer(value, dtype=np.float32)
    return np.asarray(value, dtype=np.float32)


# ============ 知识库 ============
class Document(KnowledgeBase):
    __tablename__ = "documents"

    id = Column(Integer, primary_key=True, index=True)
    filename = Column(String(255), nullable=False)
    file_hash = Column(String(64), index=True)
    format = Column(String(16))
    file_path = Column(String(512))
    uploader_id = Column(Integer, index=True)  # 跨库，仅存 ID，不建外键
    status = Column(String(16), default="processing", nullable=False)
    error_message = Column(Text)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    source_type = Column(String(16), default="doc", nullable=False)
    group_id = Column(Integer, nullable=True)
    chunk_count = Column(Integer, default=0, nullable=False)
    index_status = Column(String(16), default="pending", nullable=False)
    indexed_at = Column(DateTime)
    index_error = Column(Text)
    embedding_model = Column(String(255))
    embedding_dim = Column(Integer)


class Chunk(KnowledgeBase):
    __tablename__ = "chunks"

    id = Column(Integer, primary_key=True, index=True)
    document_id = Column(Integer, ForeignKey("documents.id", ondelete="CASCADE"), index=True, nullable=False)
    chunk_index = Column(Integer, default=0, nullable=False)
    chroma_id = Column(String(64), index=True)
    content = Column(Text, nullable=False)
    keywords = Column(Text)
    meta = Column(JSON)
    embedding = Column(EmbeddingType)  # 兼容旧库与回滚，新检索不再依赖它


# ============ 系统库 ============
class User(SystemBase):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(64), unique=True, index=True, nullable=False)
    password_hash = Column(String(128), nullable=False)
    role = Column(String(16), default="user", nullable=False)
    disabled = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)


class ModelConfig(SystemBase):
    __tablename__ = "model_configs"

    id = Column(Integer, primary_key=True, index=True)
    owner_id = Column(Integer, ForeignKey("users.id"), index=True, nullable=False)
    name = Column(String(64), nullable=False)
    api_base = Column(String(512), nullable=False)
    api_key = Column(String(512), nullable=False)
    model_name = Column(String(128), nullable=False)
    is_active = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)


class OperationLog(SystemBase):
    __tablename__ = "operation_logs"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, index=True)
    user_name = Column(String(64), index=True)
    action = Column(String(64), nullable=False)
    target = Column(String(255))
    detail = Column(JSON)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)


class SystemConfig(SystemBase):
    __tablename__ = "system_configs"

    key = Column(String(64), primary_key=True)
    value = Column(JSON, nullable=False)
    description = Column(String(255))
