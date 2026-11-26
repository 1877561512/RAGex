"""在有外网的机器上预下载 Embedding 模型到项目根目录 models/。"""
import os
from pathlib import Path

# 国内环境使用 HF 镜像，避免直连 huggingface.co 超时
os.environ.setdefault("HF_ENDPOINT", "https://hf-mirror.com")

ROOT = Path(__file__).resolve().parent.parent
ENV_FILE = ROOT / "backend" / ".env"
CACHE = ROOT / "models"
CACHE.mkdir(parents=True, exist_ok=True)


def read_model_name() -> str:
    if ENV_FILE.exists():
        for line in ENV_FILE.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line.startswith("EMBEDDING_MODEL=") and not line.startswith("#"):
                return line.split("=", 1)[1].strip()
    return "BAAI/bge-small-zh-v1.5"


MODEL = read_model_name()
print(f"下载模型: {MODEL} -> {CACHE}")
from sentence_transformers import SentenceTransformer  # noqa: E402

SentenceTransformer(MODEL, device="cpu", cache_folder=str(CACHE))
print("完成。请把整个项目目录（含 models/）拷贝到内网电脑。")
