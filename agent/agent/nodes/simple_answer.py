"""节点：simple_qa 专家直答。"""
from __future__ import annotations

from agent.core.logging_config import logger
from agent.services.rag.adaptive import generate_simple_answer
from agent.state import DiagnoseState


def simple_answer_node(state: DiagnoseState) -> dict:
    try:
        answer = generate_simple_answer(state["query"])
    except Exception as exc:  # noqa: BLE001
        logger.error("直答生成失败", extra={"extra_fields": {"error": str(exc)}})
        return {"status": "error", "final_result": {"error": "回答生成失败，请稍后重试"}}
    return {
        "simple_answer": answer,
        "status": "completed",
        "final_result": {
            "entity": state.get("fault_entity"),
            "answer": answer,
            "method": "simple_qa",
        },
    }
