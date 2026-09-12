"""节点：实体提取（失败置 error）。"""
from __future__ import annotations

from agent.core.logging_config import logger
from agent.services.parsing.entity_extractor import extract_fault_entity
from agent.state import DiagnoseState


def extract_entity_node(state: DiagnoseState) -> dict:
    try:
        entity = extract_fault_entity(state["query"], state.get("language", "zh"))
        return {"fault_entity": entity.model_dump()}
    except Exception as exc:  # noqa: BLE001
        logger.error("实体提取失败", extra={"extra_fields": {"error": str(exc)}})
        return {
            "status": "error",
            "final_result": {"error": "实体提取失败，请重新描述故障现象"},
        }
