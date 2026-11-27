from app.config import get_settings

settings = get_settings()


def split_sections(
    sections: list[dict],
    chunk_size: int | None = None,
    chunk_overlap: int | None = None,
) -> list[dict]:
    """把解析出的章节切成目标长度的分块，保留来源位置。"""
    size = max(50, int(chunk_size or settings.CHUNK_SIZE))
    overlap = max(0, min(int(chunk_overlap or 0), size - 1))

    chunks = []
    for section in sections:
        location = section.get("meta", {}).get("location", "正文")
        parts = _split_text(section["content"], size, overlap)
        for index, part in enumerate(parts):
            loc = location if len(parts) == 1 else f"{location}（第{index + 1}段）"
            chunks.append({"content": part, "meta": {"location": loc}})
    return chunks


def _split_text(text: str, size: int, overlap: int) -> list[str]:
    if len(text) <= size:
        return [text] if text.strip() else []

    paragraphs = [p.strip() for p in text.split("\n") if p.strip()]
    parts: list[str] = []
    buffer = ""

    for para in paragraphs:
        if len(para) > size:
            if buffer:
                parts.append(buffer)
                buffer = ""
            parts.extend(_cut_long(para, size, overlap))
            continue
        candidate = f"{buffer}\n{para}" if buffer else para
        if len(candidate) <= size:
            buffer = candidate
        else:
            parts.append(buffer)
            tail = buffer[-overlap:] if overlap > 0 else ""
            buffer = f"{tail}\n{para}".strip() if tail else para

    if buffer:
        parts.append(buffer)
    return parts


def _cut_long(text: str, size: int, overlap: int) -> list[str]:
    parts = []
    step = max(1, size - overlap)
    for start in range(0, len(text), step):
        parts.append(text[start : start + size])
        if start + size >= len(text):
            break
    return parts
