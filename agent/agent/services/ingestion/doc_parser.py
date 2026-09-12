"""文档解析：按扩展名路由解析器，全部为降级链设计。

- PDF：MinerU（若可用）→ pdfplumber →（扫描件）PaddleOCR
- 图片：PaddleOCR
- docx：python-docx（段落+表格）；doc 老格式明确报错要求转换
- xlsx：openpyxl 逐行拼接（故障代码表）
- txt/md：直接读取
"""
from __future__ import annotations

from pathlib import Path

from agent.core.exceptions import UnsupportedFormatError
from agent.core.logging_config import logger

SUPPORTED_EXTENSIONS = {".pdf", ".png", ".jpg", ".jpeg", ".docx", ".xlsx", ".txt", ".md"}


def _read_text_file(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="ignore")


def _parse_pdf(path: Path) -> str:
    text = _parse_pdf_mineru(path)
    if text and len(text.strip()) >= 20:
        return text
    logger.info("MinerU 无有效输出，回退 pdfplumber", extra={"extra_fields": {"file": path.name}})
    text = _parse_pdf_pdfplumber(path)
    if text and len(text.strip()) >= 20:
        return text
    logger.info("pdfplumber 无有效输出（疑似扫描件），回退 PaddleOCR", extra={"extra_fields": {"file": path.name}})
    return _parse_pdf_ocr(path)


def _parse_pdf_mineru(path: Path) -> str:
    """MinerU（magic-pdf 1.x）解析；任何失败返回空串交由上层降级。"""
    try:
        import fitz  # PyMuPDF
        from magic_pdf.data.data_reader_writer import FileBasedDataWriter
        from magic_pdf.data.dataset import PymuDocDataset

        pdf_bytes = path.read_bytes()
        dataset = PymuDocDataset(pdf_bytes)
        result = dataset.apply(lambda ds: ds.classify() and ds.analyze())  # 版面分析
        md_writer = FileBasedDataWriter(str(path.parent))
        md_content = result.md_content if hasattr(result, "md_content") else None
        if not md_content:
            return ""
        md_writer.write(f"{path.stem}.minerd.md", md_content.encode("utf-8"))
        return md_content
    except Exception as exc:  # noqa: BLE001 —— MinerU 可选组件，失败静默降级
        logger.warning("MinerU 解析不可用", extra={"extra_fields": {"error": str(exc)}})
        return ""


def _parse_pdf_pdfplumber(path: Path) -> str:
    try:
        import pdfplumber

        parts: list[str] = []
        with pdfplumber.open(str(path)) as pdf:
            for page in pdf.pages:
                page_text = page.extract_text() or ""
                if page_text.strip():
                    parts.append(page_text)
                # 表格转 Markdown 行，保留结构
                for table in page.extract_tables() or []:
                    for row in table:
                        cells = [str(c).strip() if c is not None else "" for c in row]
                        parts.append("| " + " | ".join(cells) + " |")
        return "\n".join(parts)
    except Exception as exc:  # noqa: BLE001
        logger.warning("pdfplumber 解析失败", extra={"extra_fields": {"error": str(exc)}})
        return ""


def _parse_pdf_ocr(path: Path) -> str:
    """扫描件：逐页渲染为位图后 OCR。"""
    try:
        import fitz

        from agent.core.clients import get_ocr

        ocr = get_ocr()
        parts: list[str] = []
        with fitz.open(str(path)) as doc:
            for page_index, page in enumerate(doc):
                pix = page.get_pixmap(dpi=200)
                image_path = path.with_suffix(f".p{page_index}.ocr.png")
                pix.save(str(image_path))
                try:
                    parts.append(ocr.extract(str(image_path)))
                finally:
                    image_path.unlink(missing_ok=True)
        return "\n".join(p for p in parts if p)
    except Exception as exc:  # noqa: BLE001
        logger.warning("PDF OCR 失败", extra={"extra_fields": {"error": str(exc)}})
        return ""


def _parse_image(path: Path) -> str:
    from agent.core.clients import get_ocr

    return get_ocr().extract(str(path))


def _parse_docx(path: Path) -> str:
    try:
        import docx  # python-docx

        document = docx.Document(str(path))
        parts = [p.text for p in document.paragraphs if p.text.strip()]
        for table in document.tables:
            for row in table.rows:
                cells = [c.text.strip() for c in row.cells]
                parts.append("| " + " | ".join(cells) + " |")
        return "\n".join(parts)
    except Exception as exc:  # noqa: BLE001
        raise UnsupportedFormatError(f"docx 解析失败：{exc}") from exc


def _parse_xlsx(path: Path) -> str:
    try:
        import openpyxl

        workbook = openpyxl.load_workbook(str(path), read_only=True, data_only=True)
        parts: list[str] = []
        for sheet in workbook.worksheets:
            for row in sheet.iter_rows(values_only=True):
                cells = [str(c).strip() if c is not None else "" for c in row]
                if any(cells):
                    parts.append(" | ".join(cells))
        return "\n".join(parts)
    except Exception as exc:  # noqa: BLE001
        raise UnsupportedFormatError(f"xlsx 解析失败：{exc}") from exc


def parse_document(file_path: str) -> str:
    """主入口：返回文档全文文本。不支持的格式抛 UnsupportedFormatError。"""
    path = Path(file_path)
    if not path.exists():
        raise UnsupportedFormatError(f"文件不存在：{file_path}")
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        return _parse_pdf(path)
    if suffix in {".png", ".jpg", ".jpeg"}:
        return _parse_image(path)
    if suffix == ".docx":
        return _parse_docx(path)
    if suffix == ".doc":
        raise UnsupportedFormatError("暂不支持 .doc 老格式，请另存为 .docx 后重新上传")
    if suffix == ".xlsx":
        return _parse_xlsx(path)
    if suffix in {".txt", ".md"}:
        return _read_text_file(path)
    raise UnsupportedFormatError(f"不支持的文件类型：{suffix}（支持 {', '.join(sorted(SUPPORTED_EXTENSIONS))}）")
