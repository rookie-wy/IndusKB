"""节点：终结，兜底构造最终结果。"""
from __future__ import annotations

from agent.state import DiagnoseState


def finalize_node(state: DiagnoseState) -> dict:
    # LangGraph 要求节点至少写一个 state 键（error 路径 final_result 已由上游构造）
    if state.get("final_result") is not None:
        return {"status": state.get("status", "completed")}
    report = state.get("report") or {}
    return {
        "status": "completed",
        "final_result": {
            "entity": state.get("fault_entity"),
            "method": "rag",
            **report,
        },
    }
