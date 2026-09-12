"""节点：终结，兜底构造最终结果。"""
from __future__ import annotations

from agent.state import DiagnoseState


def finalize_node(state: DiagnoseState) -> dict:
    if state.get("final_result") is not None:
        return {}
    report = state.get("report") or {}
    return {
        "status": "completed",
        "final_result": {
            "entity": state.get("fault_entity"),
            "method": "rag",
            **report,
        },
    }
