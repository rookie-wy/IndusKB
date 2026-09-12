"""诊断状态机状态定义。"""
from __future__ import annotations

from typing import Any, Dict, List, Optional, TypedDict


class DiagnoseState(TypedDict, total=False):
    # —— 输入（由网关传入）——
    query: str
    language: str
    device_id: Optional[str]
    tenant_id: str
    user_id: str
    session_id: str
    trace_id: str
    clarification_round: int          # 网关维护的已追问轮次（0 起）
    max_clarification_rounds: int

    # —— 中间产物 ——
    fault_entity: Optional[Dict[str, Any]]
    query_type: str                   # simple_qa / need_retrieval
    simple_answer: Optional[str]
    dense_results: List[Dict[str, Any]]
    sparse_results: List[Dict[str, Any]]
    reranked_docs: List[Any]          # RetrievedDoc 列表（dataclass）
    context: str
    report: Optional[Dict[str, Any]]  # 结构化诊断报告（synthesize 产物）

    # —— 输出 ——
    risk_result: Optional[Dict[str, Any]]
    need_clarification: bool
    clarification_question: Optional[str]
    status: str                       # completed / need_clarification / error
    final_result: Optional[Dict[str, Any]]
