from typing import TypedDict, List, Optional, Dict, Any

class DiagnoseState(TypedDict):
    # 输入
    query: str
    language: str
    device_id: Optional[str]
    tenant_id: str
    user_id: str
    trace_id: str
    session_id: str
    # 中间结果
    fault_entity: Optional[Dict[str, Any]]
    query_type: str               # 'simple_qa' or 'need_retrieval'
    simple_answer: Optional[str]
    hyde_query: Optional[str]
    dense_results: List[Dict]
    sparse_results: List[Dict]
    fused_ids: List[str]
    fused_scores: Dict[str, float]
    reranked_docs: List[Any]
    context: str
    diagnosis: Optional[str]      # 生成的诊断文本
    risk_result: Optional[Dict]
    # 引导
    clarification_question: Optional[str]
    clarification_round: int      # 当前引导轮次
    max_clarification_rounds: int
    need_clarification: bool
    user_answer: Optional[str]    # 用户对反问的回答
    # 最终响应
    status: str                   # 'completed' | 'need_clarification' | 'need_risk_confirm' | 'error'
    final_result: Optional[Dict]