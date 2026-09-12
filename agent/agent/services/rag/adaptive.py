"""Adaptive 自适应分类：判断 simple_qa / need_retrieval，并生成专家直答。"""
from __future__ import annotations

from agent.core.clients import get_llm
from agent.core.logging_config import logger

_CLASSIFY_PROMPT = (
    "判断用户的问题属于哪一类：\n"
    "SIMPLE_QA：通用设备保养常识、概念解释等无需查询知识库即可回答的问题；\n"
    "NEED_RETRIEVAL：具体故障诊断、故障代码、部件维修等需要检索知识库的问题。\n"
    "仅回复 SIMPLE_QA 或 NEED_RETRIEVAL 两个词之一。"
)

_SIMPLE_ANSWER_PROMPT = (
    "你是一名资深工业设备售后专家。请基于通用专业知识回答用户问题，"
    "不要编造具体设备型号的参数；若问题涉及具体型号请建议查阅对应手册。回答控制在 300 字以内。"
)


def classify_query(query: str) -> str:
    """返回 'simple_qa' 或 'need_retrieval'；LLM 异常时兜底 need_retrieval（宁可多检索）。"""
    try:
        answer = get_llm().completion(
            [
                {"role": "system", "content": _CLASSIFY_PROMPT},
                {"role": "user", "content": query},
            ],
            temperature=0.0,
            max_tokens=10,
        )
    except Exception as exc:  # noqa: BLE001
        logger.warning("分类 LLM 调用失败，兜底 need_retrieval", extra={"extra_fields": {"error": str(exc)}})
        return "need_retrieval"
    normalized = answer.strip().upper()
    if "SIMPLE_QA" in normalized:
        return "simple_qa"
    return "need_retrieval"


def generate_simple_answer(query: str) -> str:
    return get_llm().completion(
        [
            {"role": "system", "content": _SIMPLE_ANSWER_PROMPT},
            {"role": "user", "content": query},
        ],
        temperature=0.3,
        max_tokens=500,
    )
