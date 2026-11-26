from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.routers import admin, auth, chat, documents, models_config

app = FastAPI(title="内网知识库问答系统")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(documents.router)
app.include_router(chat.router)
app.include_router(admin.router)
app.include_router(models_config.router)


@app.get("/api/health")
def health():
    return {"status": "ok"}


# 托管前端构建产物，使内网只需启动一个 Python 进程
DIST_DIR = Path(__file__).resolve().parent.parent.parent / "frontend" / "dist"
ASSETS_DIR = DIST_DIR / "assets"


@app.get("/assets/{filename}")
def frontend_asset(filename: str):
    """静态资源；旧文件名（浏览器缓存）兜底为当前最新的同类文件。"""
    if not DIST_DIR.exists():
        raise HTTPException(status_code=404)
    path = ASSETS_DIR / filename
    if not path.exists():
        suffix = filename.rsplit(".", 1)[-1]
        candidates = sorted(ASSETS_DIR.glob(f"*.{suffix}"), key=lambda p: p.stat().st_mtime)
        if candidates:
            path = candidates[-1]
    if not path.exists():
        raise HTTPException(status_code=404)
    return FileResponse(path)


@app.get("/{full_path:path}")
def frontend_index(full_path: str):
    """所有前端路由返回入口页，并禁止缓存以便更新立即生效。"""
    if not DIST_DIR.exists():
        raise HTTPException(status_code=404, detail="前端未构建")
    return FileResponse(
        DIST_DIR / "index.html",
        headers={"Cache-Control": "no-store, must-revalidate"},
    )
