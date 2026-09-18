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
    """MinerU（magic-pdf 1.x）解析；任何失败返回空串交由上层降级。

    修复：原实现调用 `dataset.apply(lambda ds: ds.classify() and ds.analyze())` 并读取
    `result.md_content`。magic_pdf 1.x 的 `PymuDocDataset` **没有 `analyze` 方法**，
    解析结果也必须经 `pipe_*_mode(...).get_markdown(...)` 获取，因此该分支必然抛
    AttributeError 静默降级——日志还谎称"MinerU 无有效输出"。现按官方 1.x 流程实现，
    并把失败原因如实上报（缺模型/缺 ultralytics 等），便于部署时判断是否装了 MinerU 依赖。
    """
    try:
        import fitz  # noqa: F401  PyMuPDF：magic_pdf 的 PDF 后端
        from magic_pdf.config.enums import SupportedPdfParseMethod
        from magic_pdf.data.data_reader_writer import FileBasedDataWriter
        from magic_pdf.data.dataset import PymuDocDataset
        from magic_pdf.model.doc_analyze_by_custom_model import doc_analyze

        pdf_bytes = path.read_bytes()
        dataset = PymuDocDataset(pdf_bytes)
        image_writer = FileBasedDataWriter(str(path.parent))

        if dataset.classify() == SupportedPdfParseMethod.OCR:
            infer_result = dataset.apply(doc_analyze, ocr=True)
            pipe_result = infer_result.pipe_ocr_mode(image_writer)
        else:
            infer_result = dataset.apply(doc_analyze, ocr=False)
            pipe_result = infer_result.pipe_txt_mode(image_writer)

        md_content = pipe_result.get_markdown(str(path.parent))
        if not md_content:
            return ""
        md_writer = FileBasedDataWriter(str(path.parent))
        md_writer.write(f"{path.stem}.minerd.md", md_content.encode("utf-8"))
        return md_content
    except Exception as exc:  # noqa: BLE001 —— MinerU 可选组件，失败静默降级
        # 原因同时写入日志消息与结构化字段：前者保证 docker logs / 纯文本 sink 也能直接看出
        # 是「缺 ultralytics」还是「缺模型权重」，后者供日志系统检索。
        reason = f"{type(exc).__name__}: {exc}"
        logger.warning(
            f"MinerU 解析不可用（{type(exc).__name__}），回退 pdfplumber",
            extra={"extra_fields": {"file": path.name, "error": reason}},
        )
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

        # read_only 模式会持有文件句柄，必须显式 close；
        # 原实现未关闭，Windows 上会持续占用句柄并导致临时文件无法清理。
        workbook = openpyxl.load_workbook(str(path), read_only=True, data_only=True)
        try:
            parts: list[str] = []
            for sheet in workbook.worksheets:
                for row in sheet.iter_rows(values_only=True):
                    cells = [str(c).strip() if c is not None else "" for c in row]
                    if any(cells):
                        parts.append(" | ".join(cells))
            return "\n".join(parts)
        finally:
            workbook.close()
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
