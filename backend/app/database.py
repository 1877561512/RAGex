from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, DeclarativeBase

from app.config import get_settings

settings = get_settings()

for path in (settings.KNOWLEDGE_DB_PATH, settings.SYSTEM_DB_PATH):
    Path(path).parent.mkdir(parents=True, exist_ok=True)

connect_args = {"check_same_thread": False} if settings.DB_TYPE == "sqlite" else {}


def _make_engine(path: str):
    url = f"sqlite:///{path}" if settings.DB_TYPE == "sqlite" else None
    if url is None:
        url = (
            f"postgresql+psycopg2://{settings.POSTGRES_USER}:{settings.POSTGRES_PASSWORD}"
            f"@{settings.DATABASE_HOST}:5432/{path}"
        )
    return create_engine(url, connect_args=connect_args if settings.DB_TYPE == "sqlite" else {}, pool_pre_ping=True)


# 知识库：documents + chunks（向量）
knowledge_engine = _make_engine(settings.KNOWLEDGE_DB_PATH)
KnowledgeSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=knowledge_engine)


class KnowledgeBase(DeclarativeBase):
    pass


# 系统库：users + logs + model_configs + system_configs
system_engine = _make_engine(settings.SYSTEM_DB_PATH)
SystemSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=system_engine)


class SystemBase(DeclarativeBase):
    pass


def get_kb_db():
    db = KnowledgeSessionLocal()
    try:
        yield db
    finally:
        db.close()


def get_sys_db():
    db = SystemSessionLocal()
    try:
        yield db
    finally:
        db.close()
