from ikb.agents.state import DiagnoseState
from ikb.services.rag.adaptive import classify_query

async def classify_node(state: DiagnoseState) -> DiagnoseState:
    query_text = state["fault_entity"]["normalized_text"] if state.get("fault_entity") else state["query"]
    qtype = await classify_query(query_text, state.get("language", "zh"))
    return {**state, "query_type": qtype}