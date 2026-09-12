"""节点：自适应分类。"""
from __future__ import annotations

from agent.services.rag.adaptive import classify_query
from agent.state import DiagnoseState


def classify_node(state: DiagnoseState) -> dict:
    entity = state.get("fault_entity") or {}
    text = entity.get("normalized_text") or state["query"]
    return {"query_type": classify_query(text)}
