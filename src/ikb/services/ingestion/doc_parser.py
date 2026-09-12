from ikb.infrastructure.models.mineru_client import parse_pdf as mineru_parse
from ikb.infrastructure.models.paddle_ocr_client import parse_image as ocr_parse
import logging

logger = logging.getLogger(__name__)

async def parse_document(file_path: str, file_type: str) -> str:
    """
    根据文件类型调用对应解析器，返回提取的纯文本。
    """
    # PDF 文件
    if file_type in ['.pdf']:
        text = mineru_parse(file_path)   # 已包含 pdfplumber 后备
        if text.strip():
            return text
        else:
            # 如果文本为空，可能是扫描版，尝试OCR
            logger.info("PDF text extraction empty, trying OCR")
            return ocr_parse(file_path)

    # 图片文件
    if file_type in ['.png', '.jpg', '.jpeg']:
        return ocr_parse(file_path)

    # Word 文档（暂未集成 python-docx，可扩展）
    if file_type in ['.doc', '.docx']:
        # TODO: 使用 python-docx 提取文本
        raise NotImplementedError("Word parsing not implemented yet")

    # 其他文本文件直接读取
    if file_type in ['.txt', '.md']:
        with open(file_path, 'r', encoding='utf-8') as f:
            return f.read()

    raise ValueError(f"Unsupported file type: {file_type}")