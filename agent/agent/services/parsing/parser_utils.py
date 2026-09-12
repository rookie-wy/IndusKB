"""LLM 结构化输出的重试装饰器：JSON 解析失败自动重试，超限抛 ValidationException。"""
from __future__ import annotations

import functools
import json
import re
from typing import Type, TypeVar

from pydantic import BaseModel

from agent.core.exceptions import ValidationException
from agent.core.logging_config import logger

T = TypeVar("T", bound=BaseModel)

_FENCE_RE = re.compile(r"^```(?:json|markdown)?\s*|\s*```$", re.MULTILINE)


def safe_json_loads(text: str) -> dict:
    """剥离 ``` 围栏后解析 JSON。"""
    cleaned = _FENCE_RE.sub("", text.strip()).strip()
    return json.loads(cleaned)


def enforce_structured_output(model_cls: Type[T], max_retries: int = 2):
    """装饰返回 (prompt_str, llm_invoke_fn) 约定的函数：函数返回 JSON 字符串，
    装饰器负责解析并校验为 model_cls，失败重试。"""

    def decorator(fn):
        @functools.wraps(fn)
        def wrapper(*args, **kwargs) -> T:
            last_error: Exception | None = None
            for attempt in range(max_retries + 1):
                try:
                    raw = fn(*args, **kwargs)
                    data = safe_json_loads(raw)
                    return model_cls.model_validate(data)
                except (json.JSONDecodeError, ValueError) as exc:
                    last_error = exc
                    logger.warning(
                        "结构化输出解析失败，准备重试",
                        extra={"extra_fields": {"attempt": attempt + 1, "error": str(exc)}},
                    )
            raise ValidationException(f"LLM 结构化输出在 {max_retries + 1} 次尝试后仍无效：{last_error}")

        return wrapper

    return decorator
