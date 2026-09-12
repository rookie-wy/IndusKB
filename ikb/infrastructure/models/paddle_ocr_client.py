import logging

logger = logging.getLogger(__name__)

_ocr_instance = None

def get_ocr():
    global _ocr_instance
    if _ocr_instance is None:
        try:
            from paddleocr import PaddleOCR
            _ocr_instance = PaddleOCR(use_angle_cls=True, lang='ch', use_gpu=False)
            logger.info("PaddleOCR initialized")
        except Exception as e:
            logger.error(f"PaddleOCR init failed: {e}")
            _ocr_instance = None
    return _ocr_instance

def parse_image(image_path: str) -> str:
    ocr = get_ocr()
    if ocr is None:
        return ""
    try:
        result = ocr.ocr(image_path, cls=True)
        if not result or not result[0]:
            return ""
        texts = [line[1][0] for line in result[0]]
        return "\n".join(texts)
    except Exception as e:
        logger.error(f"OCR failed: {e}")
        return ""