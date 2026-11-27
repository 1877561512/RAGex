from functools import lru_cache
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    POSTGRES_USER: str = "raguser"
    POSTGRES_PASSWORD: str = "change_me"
    POSTGRES_DB: str = "ragdb"
    DATABASE_HOST: str = "db"

    # sqlite = 免安装数据库（推荐无 Docker 环境）；postgres = 需外部 PostgreSQL + pgvector
    DB_TYPE: str = "sqlite"
    SQLITE_PATH: str = "data/rag.db"  # 兼容旧配置，新版本拆分为下面两个
    KNOWLEDGE_DB_PATH: str = "data/knowledge.db"
    SYSTEM_DB_PATH: str = "data/system.db"

    # 向量库：sqlite=旧方案，chroma=本地持久化向量数据库
    VECTOR_BACKEND: str = "chroma"
    CHROMA_PERSIST_DIR: str = "data/chroma"
    CHROMA_COLLECTION: str = "rag_chunks"

    SECRET_KEY: str = "change_me"

    # 初始管理员账号（仅在数据库无 admin 用户时创建）
    ADMIN_USERNAME: str = "admin"
    ADMIN_PASSWORD: str = "admin123"

    LLM_API_BASE: str = "http://llm-gateway.internal/v1"
    LLM_API_KEY: str = "key"
    LLM_MODEL: str = "qwen3.8-27b"

    EMBEDDING_MODE: str = "local"
    EMBEDDING_MODEL: str = "BAAI/bge-small-zh-v1.5"
    EMBEDDING_DIM: int = 512
    EMBEDDING_API_BASE: str = ""
    EMBEDDING_API_KEY: str = ""

    CHUNK_SIZE: int = 700
    CHUNK_OVERLAP: int = 100
    CHUNKING_VERSION: str = "v1"
    TOP_K: int = 5

    MAX_FILE_SIZE_MB: int = 50

    @property
    def DATABASE_URL(self) -> str:
        if self.DB_TYPE == "sqlite":
            return f"sqlite:///{self.SQLITE_PATH}"
        return (
            f"postgresql+psycopg2://{self.POSTGRES_USER}:{self.POSTGRES_PASSWORD}"
            f"@{self.DATABASE_HOST}:5432/{self.POSTGRES_DB}"
        )

    class Config:
        env_file = ".env"


@lru_cache()
def get_settings() -> Settings:
    return Settings()
