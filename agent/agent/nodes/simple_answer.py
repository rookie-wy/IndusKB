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
            # summary 与 rag 路径保持同一形状：前端报告组件与 Go 侧高风险审计的
            # original_suggestion 都优先读取 result.summary，缺失会导致直答场景
            # 报告区空白、审计建议退化为整段 JSON。
            "summary": answer,
            "method": "simple_qa",
        },
    }
