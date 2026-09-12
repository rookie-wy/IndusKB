from ikb.agents.state import DiagnoseState
from ikb.services.parsing.entity_extractor import extract_fault_entity
import logging

logger = logging.getLogger(__name__)

async def extract_entity_node(state: DiagnoseState) -> DiagnoseState:
    try:
        entity = await extract_fault_entity(state["query"], state.get("language", "zh"))
        return {**state, "fault_entity": entity.dict(), "status": "running"}
    except Exception as e:
        logger.error(f"Entity extraction failed: {e}")
        return {**state, "status": "error", "final_result": {"error": "实体提取失败"}}