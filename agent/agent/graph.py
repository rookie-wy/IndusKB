"""LangGraph 诊断状态机（无 checkpointer：会话延续由网关管理，本服务保持无状态）。

流程（继承 v2.2 拓扑）：
  entity_extraction → classify ─┬─ simple_qa ──── simple_answer ──┐
                                ├─ need_retrieval ─ rag ─┬─ (需追问) ─ ask_clarification ─ END
                                │                        └─ (置信充分/轮次用尽) ─┐
                                └─ error ─────────────────────────────────────▶ risk_scan → finalize → END
"""
from __future__ import annotations

from langgraph.graph import END, StateGraph

from agent.nodes.ask_clarification import ask_clarification_node
from agent.nodes.classify import classify_node
from agent.nodes.entity_extraction import extract_entity_node
from agent.nodes.finalize import finalize_node
from agent.nodes.rag import rag_node
from agent.nodes.risk_scan import risk_scan_node
from agent.nodes.simple_answer import simple_answer_node
from agent.state import DiagnoseState


def after_entity_extraction(state: DiagnoseState) -> str:
    """实体提取失败时直接终结。

    修复：原先 entity_extraction → classify 是**无条件边**，即使实体提取已置
    status=error，classify 仍会再调用一次 LLM（在无 API Key / 熔断打开时是又一次
    必然失败的外部调用，还会额外计入熔断失败数），白白拉长故障响应时间。
    """
    if state.get("status") == "error":
        return "finalize"
    return "classify"


def should_use_rag(state: DiagnoseState) -> str:
    if state.get("status") == "error":
        return "finalize"
    if state["query_type"] == "simple_qa":
        return "simple_answer"
    return "rag"


def after_rag(state: DiagnoseState) -> str:
    if state.get("need_clarification"):
        return "clarification"
    return "risk_scan"


_app = None


def _build():
    builder = StateGraph(DiagnoseState)
    builder.add_node("entity_extraction", extract_entity_node)
    builder.add_node("classify", classify_node)
    # 注意：节点名不可与 state 键（simple_answer）同名，故命名为 generate_simple_answer
    builder.add_node("generate_simple_answer", simple_answer_node)
    builder.add_node("rag", rag_node)
    builder.add_node("clarification", ask_clarification_node)
    builder.add_node("risk_scan", risk_scan_node)
    builder.add_node("finalize", finalize_node)

    builder.set_entry_point("entity_extraction")
    builder.add_conditional_edges(
        "entity_extraction",
        after_entity_extraction,
        {"classify": "classify", "finalize": "finalize"},
    )
    builder.add_conditional_edges(
        "classify",
        should_use_rag,
        {"simple_answer": "generate_simple_answer", "rag": "rag", "finalize": "finalize"},
    )
    builder.add_edge("generate_simple_answer", "risk_scan")
    builder.add_conditional_edges(
        "rag",
        after_rag,
        {"clarification": "clarification", "risk_scan": "risk_scan"},
    )
    builder.add_edge("clarification", END)
    builder.add_edge("risk_scan", "finalize")
    builder.add_edge("finalize", END)
    return builder.compile()


def get_agent_app():
    """惰性编译（测试可 reset_agent_app() 重建）。"""
    global _app
    if _app is None:
        _app = _build()
    return _app


def reset_agent_app() -> None:
    global _app
    _app = None


def run_diagnosis(initial_state: DiagnoseState) -> DiagnoseState:
    """同步执行一次完整图运行，返回终态。"""
    final_state: DiagnoseState = get_agent_app().invoke(initial_state)
    return final_state
