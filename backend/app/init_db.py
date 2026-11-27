import os
import sqlite3
from pathlib import Path

import bcrypt

from app.config import get_settings
from app.database import knowledge_engine, system_engine, SystemSessionLocal, KnowledgeSessionLocal
from app.models import KnowledgeBase, SystemBase, User, SystemConfig

settings = get_settings()

KNOWLEDGE_TABLES = ["documents", "chunks"]
SYSTEM_TABLES = ["users", "model_configs", "operation_logs", "system_configs"]


def _ensure_sqlite_column(conn, table: str, column: str, ddl: str) -> None:
    columns = {row[1] for row in conn.exec_driver_sql(f"PRAGMA table_info({table})").fetchall()}
    if column not in columns:
        conn.exec_driver_sql(f"ALTER TABLE {table} ADD COLUMN {column} {ddl}")


def _ensure_system_schema() -> None:
    """为旧系统库补充日志用户名快照字段。"""
    with system_engine.begin() as conn:
        _ensure_sqlite_column(conn, "operation_logs", "user_name", "VARCHAR(64)")


def _ensure_vector_schema() -> None:
    """为旧 SQLite 表补充向量库管理字段。"""
    with knowledge_engine.begin() as conn:
        _ensure_sqlite_column(conn, "documents", "chunk_count", "INTEGER DEFAULT 0 NOT NULL")
        _ensure_sqlite_column(conn, "documents", "index_status", "VARCHAR(16) DEFAULT 'pending' NOT NULL")
        _ensure_sqlite_column(conn, "documents", "indexed_at", "DATETIME")
        _ensure_sqlite_column(conn, "documents", "index_error", "TEXT")
        _ensure_sqlite_column(conn, "documents", "embedding_model", "VARCHAR(255)")
        _ensure_sqlite_column(conn, "documents", "embedding_dim", "INTEGER")
        _ensure_sqlite_column(conn, "chunks", "chunk_index", "INTEGER DEFAULT 0 NOT NULL")
        _ensure_sqlite_column(conn, "chunks", "chroma_id", "VARCHAR(64)")
        conn.exec_driver_sql(
            "UPDATE chunks SET chroma_id = 'chunk-' || id WHERE chroma_id IS NULL OR chroma_id = ''"
        )
        conn.exec_driver_sql("CREATE UNIQUE INDEX IF NOT EXISTS idx_chunks_chroma_id ON chunks (chroma_id)")


def _migrate_old_db():
    """首次运行时，把旧 rag.db 的数据迁移到两个新库。"""
    old = Path(settings.SQLITE_PATH)
    new_knowledge = Path(settings.KNOWLEDGE_DB_PATH)
    new_system = Path(settings.SYSTEM_DB_PATH)
    marker = Path(settings.SYSTEM_DB_PATH).parent / ".migrated"
    if not old.exists() or marker.exists():
        return

    print(f"检测到旧数据库 {old}，正在迁移到 knowledge.db / system.db ...")
    src = sqlite3.connect(str(old))
    src.row_factory = sqlite3.Row

    # 知识库
    dst_k = sqlite3.connect(str(new_knowledge))
    for table in KNOWLEDGE_TABLES:
        try:
            rows = src.execute(f"SELECT * FROM {table}").fetchall()
        except sqlite3.OperationalError:
            continue
        if not rows:
            continue
        cols = rows[0].keys()
        placeholders = ",".join("?" * len(cols))
        dst_k.executemany(
            f"INSERT INTO {table} ({','.join(cols)}) VALUES ({placeholders})",
            [tuple(r[c] for c in cols) for r in rows],
        )
    dst_k.commit()
    dst_k.close()

    # 系统库
    dst_s = sqlite3.connect(str(new_system))
    for table in SYSTEM_TABLES:
        try:
            rows = src.execute(f"SELECT * FROM {table}").fetchall()
        except sqlite3.OperationalError:
            continue
        if not rows:
            continue
        cols = rows[0].keys()
        placeholders = ",".join("?" * len(cols))
        dst_s.executemany(
            f"INSERT INTO {table} ({','.join(cols)}) VALUES ({placeholders})",
            [tuple(r[c] for c in cols) for r in rows],
        )
    dst_s.commit()
    dst_s.close()
    src.close()
    import shutil
    shutil.copy2(old, str(old) + ".bak")
    marker.touch()
    print("迁移完成，旧库已备份为 rag.db.bak")


def init_db():
    if settings.DB_TYPE == "postgres":
        with system_engine.begin() as conn:
            conn.exec_driver_sql("CREATE EXTENSION IF NOT EXISTS vector")
    else:
        Path(settings.KNOWLEDGE_DB_PATH).parent.mkdir(parents=True, exist_ok=True)

    KnowledgeBase.metadata.create_all(bind=knowledge_engine)
    SystemBase.metadata.create_all(bind=system_engine)

    if settings.DB_TYPE == "sqlite":
        _migrate_old_db()
        # 重新建表以覆盖迁移过来的数据（create_all 不会重复建）
        KnowledgeBase.metadata.create_all(bind=knowledge_engine)
        SystemBase.metadata.create_all(bind=system_engine)
        _ensure_system_schema()
        _ensure_vector_schema()

        if settings.VECTOR_BACKEND == "chroma":
            try:
                from app.migrate_chroma import migrate_sqlite_vectors_to_chroma

                result = migrate_sqlite_vectors_to_chroma()
                if result.get("migrated"):
                    print(f"已迁移 {result['migrated']} 条历史向量到 Chroma")
            except Exception as exc:
                print(f"Chroma 向量迁移未完成，可在管理页执行修复或重建索引：{exc}")

    with system_engine.begin() as conn:
        conn.exec_driver_sql(
            "CREATE UNIQUE INDEX IF NOT EXISTS idx_users_username_nocase "
            "ON users (username COLLATE NOCASE)"
        )

    db = SystemSessionLocal()
    try:
        admin = db.query(User).filter(User.username == settings.ADMIN_USERNAME).first()
        if not admin:
            db.add(
                User(
                    username=settings.ADMIN_USERNAME,
                    password_hash=bcrypt.hashpw(
                        settings.ADMIN_PASSWORD.encode(), bcrypt.gensalt()
                    ).decode(),
                    role="admin",
                )
            )
        defaults = {
            "top_k": ({"value": 5}, "检索返回的分块数量"),
            "chunk_size": ({"value": 700}, "分块目标长度"),
            "chunk_overlap": ({"value": 100}, "分块重叠长度"),
        }
        for key, (value, desc) in defaults.items():
            if not db.query(SystemConfig).filter(SystemConfig.key == key).first():
                db.add(SystemConfig(key=key, value=value, description=desc))
        db.commit()
        print(f"数据库初始化完成。管理员 {settings.ADMIN_USERNAME} / {settings.ADMIN_PASSWORD}")
        print(f"知识库: {settings.KNOWLEDGE_DB_PATH} | 系统库: {settings.SYSTEM_DB_PATH}")
    finally:
        db.close()


if __name__ == "__main__":
    init_db()
