from ikb.agents.state import DiagnoseState
from ikb.services.rag.adaptive import generate_simple_answer
import logging

logger = logging.getLogger(__name__)

async def simple_answer_node(state: DiagnoseState) -> DiagnoseState:
    query_text = state["fault_entity"]["normalized_text"] if state.get("fault_entity") else state["query"]
    language = state.get("language", "zh")
    try:
        answer = await generate_simple_answer(query_text, language)
        final_result = {
            "entity": state.get("fault_entity", {}),
            "answer": answer,
            "method": "simple_qa"
        }
        return {**state, "simple_answer": answer, "final_result": final_result, "status": "completed"}
    except Exception as e:
        logger.error(f"Simple answer generation failed: {e}")
        return {**state, "status": "error", "final_result": {"error": "简单问答生成失败"}}