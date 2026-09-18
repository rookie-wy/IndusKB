"""LLM 结构化输出的重试装饰器：JSON 解析失败自动重试，超限抛 ValidationException。

改进：原先重试用**完全相同的 prompt**（temperature=0.0）重新调用，模型极可能复现同一份
非法输出，重试形同虚设。现在把失败原因作为 `retry_hint` 回传给被装饰函数，由调用方
追加「上次输出无法解析，请只输出严格 JSON」之类的纠正指令，使重试真正有效。
"""
from __future__ import annotations

import functools
import inspect
import json
import re
from typing import Type, TypeVar

from pydantic import BaseModel

from agent.core.exceptions import LLMException, ValidationException
from agent.core.logging_config import logger

T = TypeVar("T", bound=BaseModel)

_FENCE_RE = re.compile(r"^```(?:json|markdown)?\s*|\s*```$", re.MULTILINE)


def safe_json_loads(text: str) -> dict:
    """剥离 ``` 围栏后解析 JSON。"""
    cleaned = _FENCE_RE.sub("", text.strip()).strip()
    return json.loads(cleaned)


def _accepts_retry_hint(fn) -> bool:
    try:
        return "retry_hint" in inspect.signature(fn).parameters
    except (TypeError, ValueError):  # pragma: no cover - 内建/不可签名对象
        return False


def enforce_structured_output(model_cls: Type[T], max_retries: int = 2):
    """装饰返回 JSON 字符串的函数，解析并校验为 model_cls，失败重试。"""

    def decorator(fn):
        supports_hint = _accepts_retry_hint(fn)

        @functools.wraps(fn)
        def wrapper(*args, **kwargs) -> T:
            last_error: Exception | None = None
            for attempt in range(max_retries + 1):
                try:
                    if supports_hint and attempt > 0:
                        kwargs["retry_hint"] = (
                            f"上一次输出无法解析（{type(last_error).__name__}: {last_error}）。"
                            f"请仅输出合法 JSON 对象，包含全部必填字段，不要包含解释或代码块标记。"
                        )
                    raw = fn(*args, **kwargs)
                    data = safe_json_loads(raw)
                    return model_cls.model_validate(data)
                except LLMException:
                    # 配置/传输类失败（无 API Key、熔断打开）不可通过重试恢复，
                    # 必须立即上抛，否则会放大为 3 倍无效调用并掩盖真实原因。
                    raise
                except Exception as exc:  # noqa: BLE001 —— 解析/校验失败均可重试
                    last_error = exc
                    logger.warning(
                        "结构化输出解析失败，准备重试",
                        extra={"extra_fields": {"attempt": attempt + 1, "error": str(exc)}},
                    )
            raise ValidationException(
                f"LLM 结构化输出在 {max_retries + 1} 次尝试后仍无效：{last_error}"
            )

        return wrapper

    return decorator
