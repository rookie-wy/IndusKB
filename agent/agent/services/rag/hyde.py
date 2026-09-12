"""HyDE：为复杂查询生成一份「理想诊断文档片段」用于稠密检索；失败回退原文。"""
from __future__ import annotations

from agent.core.clients import get_llm
from agent.core.logging_config import logger

_PROMPT = (
    "假设你正在编写一份工业设备维修手册。请针对以下故障现象，写一段 50-100 字的理想技术诊断文档片段，"
    "内容包含故障现象、可能原因与排查步骤。直接输出正文，不要任何前缀或解释。"
)


def hyde_rewrite(query: str, device_model: str | None = None) -> str:
    prompt_text = f"设备型号：{device_model}\n故障现象：{query}" if device_model else query
    try:
        hypothetical = get_llm().completion(
            [
                {"role": "system", "content": _PROMPT},
                {"role": "user", "content": prompt_text},
            ],
            temperature=0.1,
            max_tokens=300,
        )
        return hypothetical.strip() or query
    except Exception as exc:  # noqa: BLE001
        logger.warning("HyDE 改写失败，回退原始查询", extra={"extra_fields": {"error": str(exc)}})
        return query
