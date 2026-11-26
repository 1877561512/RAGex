import os
from typing import Iterator

from docx import Document as DocxDocument
from docx.oxml.ns import qn
from openpyxl import load_workbook


def parse_document(path: str, fmt: str) -> list[dict]:
    """返回 [{"content": str, "meta": {...}}]，保持段落/表格原始顺序。"""
    fmt = (fmt or "").lower().lstrip(".")
    if fmt == "doc":
        raise ValueError("旧版 .doc 不受支持，请先用 Office 另存为 .docx 后重新上传")
    if fmt == "docx":
        return _parse_word(path)
    if fmt == "xlsx":
        return _parse_excel(path)
    if fmt == "xls":
        return _parse_xls(path)
    if fmt in ("txt", "md"):
        return _parse_text(path)
    raise ValueError(f"不支持的格式: {fmt}")


def _iter_word_blocks(doc) -> Iterator:
    body = doc.element.body
    for child in body.iterchildren():
        if child.tag == qn("w:p"):
            yield "p", child
        elif child.tag == qn("w:tbl"):
            yield "tbl", child


def _heading_level(paragraph) -> int:
    name = (paragraph.style.name or "").lower()
    if name.startswith("heading"):
        tail = name.replace("heading", "").strip()
        return int(tail) if tail.isdigit() else 1
    if name.startswith("标题"):
        tail = name.replace("标题", "").strip()
        return int(tail) if tail.isdigit() else 1
    return 0


def _table_to_markdown(table) -> str:
    rows = []
    for row in table.rows:
        cells = [cell.text.replace("|", "\\|").replace("\n", " ").strip() for cell in row.cells]
        rows.append("| " + " | ".join(cells) + " |")
    if len(rows) < 2:
        return "\n".join(rows)
    cols = len(table.rows[0].cells)
    separator = "| " + " | ".join(["---"] * cols) + " |"
    return "\n".join([rows[0], separator] + rows[1:])


def _parse_word(path: str) -> list[dict]:
    from docx.text.paragraph import Paragraph
    from docx.table import Table

    doc = DocxDocument(path)
    sections: list[dict] = []
    current: list[str] = []
    breadcrumb: list[str] = []
    para_index = 0
    table_index = 0

    def flush():
        nonlocal current
        text = "\n".join(current).strip()
        current = []
        if text:
            sections.append(
                {
                    "content": text,
                    "meta": {"location": " > ".join(breadcrumb) if breadcrumb else "正文"},
                }
            )

    for kind, element in _iter_word_blocks(doc):
        if kind == "p":
            para_index += 1
            paragraph = Paragraph(element, doc)
            text = paragraph.text.strip()
            if not text:
                continue
            level = _heading_level(paragraph)
            if level:
                flush()
                breadcrumb = breadcrumb[: level - 1]
                while len(breadcrumb) < level - 1:
                    breadcrumb.append("")
                breadcrumb.append(text)
                current.append(text)
            else:
                # 图片占位：本期不识别图片内容，仅保留位置提示
                if element.findall(".//" + qn("w:drawing")):
                    current.append("[图片：暂未解析]")
                else:
                    current.append(text)
        else:
            table_index += 1
            flush()
            sections.append(
                {
                    "content": _table_to_markdown(Table(element, doc)),
                    "meta": {"location": ((" > ".join(breadcrumb)) if breadcrumb else "正文") + f" > 表格{table_index}"},
                }
            )

    flush()
    return sections


def _parse_excel(path: str) -> list[dict]:
    MAX_ROWS = 60
    result = []
    workbook = load_workbook(path, data_only=True, read_only=True)
    try:
        for sheet in workbook.worksheets:
            rows = list(sheet.iter_rows(values_only=True))
            non_empty = [r for r in rows if any(c is not None and str(c).strip() for c in r)]
            if not non_empty:
                continue
            for start in range(0, len(non_empty), MAX_ROWS):
                batch = non_empty[start : start + MAX_ROWS]
                lines = []
                for row in batch:
                    cells = ["" if c is None else str(c).replace("|", "\\|").replace("\n", " ") for c in row]
                    lines.append("| " + " | ".join(cells) + " |")
                cols = max(len(r) for r in batch)
                lines.insert(1, "| " + " | ".join(["---"] * cols) + " |")
                location = f"{sheet.title}!第{start + 1}-{start + len(batch)}行"
                result.append({"content": "\n".join(lines), "meta": {"location": location}})
    finally:
        workbook.close()
    return result


def _parse_xls(path: str) -> list[dict]:
    import xlrd

    MAX_ROWS = 60
    result = []
    book = xlrd.open_workbook(path)
    try:
        for sheet in book.sheets():
            rows = []
            for r in range(sheet.nrows):
                values = [str(sheet.cell_value(r, c)) for c in range(sheet.ncols)]
                if any(v.strip() for v in values):
                    rows.append(values)
            for start in range(0, len(rows), MAX_ROWS):
                batch = rows[start : start + MAX_ROWS]
                lines = ["| " + " | ".join(v.replace("|", "\\|") for v in row) + " |" for row in batch]
                cols = max(len(r) for r in batch)
                lines.insert(1, "| " + " | ".join(["---"] * cols) + " |")
                result.append(
                    {
                        "content": "\n".join(lines),
                        "meta": {"location": f"{sheet.name}!第{start + 1}-{start + len(batch)}行"},
                    }
                )
    finally:
        book.release_resources()
    return result


def _parse_text(path: str) -> list[dict]:
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        content = f.read()
    return [{"content": content, "meta": {"location": "全文"}}] if content.strip() else []
