from ikb.agents.state import DiagnoseState

async def finalize_node(state: DiagnoseState) -> DiagnoseState:
    # 如果最终状态还未设置 final_result，则根据当前数据构造
    if state.get("final_result") is None:
        final_result = {
            "entity": state.get("fault_entity", {}),
            "diagnosis": state.get("diagnosis", ""),
            "context": state.get("context", ""),
            "method": "rag"
        }
        return {**state, "final_result": final_result, "status": state.get("status", "completed")}
    return state