import functools
import logging
import json
from pydantic import BaseModel, ValidationError

logger = logging.getLogger(__name__)

def enforce_structured_output(model_cls: BaseModel, max_retries=2):
    def decorator(func):
        @functools.wraps(func)
        async def wrapper(*args, **kwargs):
            last_exc = None
            for attempt in range(max_retries + 1):
                try:
                    result = await func(*args, **kwargs)
                    if isinstance(result, str):
                        # 尝试解析 JSON，若失败尝试修复
                        result = _safe_json_parse(result)
                    if isinstance(result, dict):
                        return model_cls.model_validate(result)
                    if isinstance(result, model_cls):
                        return result
                except (ValidationError, json.JSONDecodeError, ValueError) as e:
                    logger.warning(f"Structured output validation failed (attempt {attempt+1}): {e}")
                    last_exc = e
            raise ValueError(f"Failed to parse structured output after {max_retries} retries") from last_exc
        return wrapper
    return decorator

def _safe_json_parse(text: str) -> dict:
    """尝试解析 JSON，清理 markdown 标记"""
    if text.startswith("```"):
        parts = text.split("```", 2)
        if len(parts) >= 2:
            text = parts[1]
            if text.startswith("json"):
                text = text[4:]
    return json.loads(text)