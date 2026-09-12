import logging
logger = logging.getLogger(__name__)

try:
    import pdfplumber
    PDFPLUMBER_AVAILABLE = True
except ImportError:
    PDFPLUMBER_AVAILABLE = False
    logger.error("pdfplumber not installed")

try:
    from magic_pdf import do_parse
    MAGIC_PDF_AVAILABLE = True
except ImportError:
    MAGIC_PDF_AVAILABLE = False

def parse_pdf(pdf_path: str) -> str:
    if MAGIC_PDF_AVAILABLE:
        try:
            result = do_parse(pdf_path)
            if result and isinstance(result, dict):
                text = result.get('content') or result.get('markdown') or ''
                if text.strip():
                    return text.strip()
        except Exception as e:
            logger.warning(f"MinerU failed: {e}")

    if PDFPLUMBER_AVAILABLE:
        try:
            with pdfplumber.open(pdf_path) as pdf:
                texts = [page.extract_text() for page in pdf.pages if page.extract_text()]
            combined = "\n".join(texts)
            if combined.strip():
                return combined.strip()
        except Exception as e:
            logger.error(f"pdfplumber failed: {e}")

    return ""