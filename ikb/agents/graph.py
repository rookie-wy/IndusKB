from langgraph.graph import StateGraph, END
from langgraph.checkpoint.memory import MemorySaver
from ikb.agents.state import DiagnoseState
from ikb.agents.nodes.entity_extraction import extract_entity_node
from ikb.agents.nodes.classify import classify_node
from ikb.agents.nodes.simple_answer import simple_answer_node          # 函数名不变
from ikb.agents.nodes.rag_node import rag_node
from ikb.agents.nodes.risk_scan import risk_scan_node
from ikb.agents.nodes.ask_clarification import ask_clarification_node
from ikb.agents.nodes.finalize import finalize_node


def should_use_rag(state: DiagnoseState) -> str:
    if state.get("status") == "error":
        return "finalize"
    if state["query_type"] == "simple_qa":
        return "generate_simple_answer"          # 修改：返回新节点名
    return "rag"


def after_rag(state: DiagnoseState) -> str:
    if state.get("need_clarification"):
        return "ask_clarification"
    return "risk_scan"


def after_clarification(state: DiagnoseState) -> str:
    if state.get("need_clarification"):
        return END
    return "entity_extraction"


# 构建图
builder = StateGraph(DiagnoseState)

builder.add_node("entity_extraction", extract_entity_node)
builder.add_node("classify", classify_node)
builder.add_node("generate_simple_answer", simple_answer_node)        # 修改：节点名改为 generate_simple_answer
builder.add_node("rag", rag_node)
builder.add_node("risk_scan", risk_scan_node)
builder.add_node("ask_clarification", ask_clarification_node)
builder.add_node("finalize", finalize_node)

builder.set_entry_point("entity_extraction")
builder.add_edge("entity_extraction", "classify")

builder.add_conditional_edges(
    "classify",
    should_use_rag,
    {
        "generate_simple_answer": "generate_simple_answer",          # 修改
        "rag": "rag",
        "finalize": "finalize"
    }
)

builder.add_edge("generate_simple_answer", "risk_scan")               # 修改：边起点

builder.add_conditional_edges(
    "rag",
    after_rag,
    {
        "risk_scan": "risk_scan",
        "ask_clarification": "ask_clarification"
    }
)

builder.add_conditional_edges(
    "ask_clarification",
    after_clarification,
    {
        "entity_extraction": "entity_extraction",
        END: END
    }
)

builder.add_edge("risk_scan", "finalize")
builder.add_edge("finalize", END)

memory = MemorySaver()
agent_app = builder.compile(checkpointer=memory)