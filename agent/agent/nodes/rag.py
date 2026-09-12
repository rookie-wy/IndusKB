"""节点：RAG 检索主管线 —— HyDE → 双路召回 → RRF → 重排 → Self-RAG → 上下文 → 结构化报告。

触发引导诊断的条件（继承 v2.2）：Top-1 重排分 < 阈值(0.6) 或 Self-RAG 判定不充分；
但已达最大追问轮次时不再追问，直接输出尽力而为的报告（对应设计文档「最多3轮，仍未唯一
确定则输出所有可能」）。会话轮次由网关维护并通过入参传入，节点保持无状态。
"""
from __future__ import annotations

from agent.core.config import get_settings
from agent.core.logging_config import logger
from agent.services.diagnosis.synthesizer import synthesize_diagnosis
from agent.services.rag.context_builder import build_context
from agent.services.rag.dense_retrieval import dense_retrieve
from agent.services.rag.hyde import hyde_rewrite
from agent.services.rag.rerank import rerank_documents
from agent.services.rag.rrf import reciprocal_rank_fusion
from agent.services.rag.self_rag import self_rag_check
from agent.services.rag.sparse_retrieval import sparse_retrieve
from agent.state import DiagnoseState


def rag_node(state: DiagnoseState) -> dict:
    s = get_settings()
    query = state["query"]
    tenant_id = state["tenant_id"]
    entity = state.get("fault_entity") or {}

    hyde_query = hyde_rewrite(query, entity.get("device_model"))
    try:
        dense = dense_retrieve(hyde_query, tenant_id)
        sparse = sparse_retrieve(query, tenant_id)
    except Exception as exc:  # noqa: BLE001 —— 检索基础设施故障直接进入 error 终态
        logger.error("检索失败", extra={"extra_fields": {"error": str(exc)}})
        return {"status": "error", "final_result": {"error": "知识库检索暂不可用，请稍后重试"}}

    fused = reciprocal_rank_fusion([[d.id for d in dense], [d.id for d in sparse]])
    by_id = {d.id: d for d in [*dense, *sparse]}
    candidates = [by_id[did] for did, _ in fused if did in by_id]

    reranked = rerank_documents(query, candidates)
    context = build_context(reranked)
    report = synthesize_diagnosis(query, context, entity)

    top_score = reranked[0].score if reranked else 0.0
    sufficient = self_rag_check(query, reranked)
    round_used = int(state.get("clarification_round") or 0)
    max_rounds = int(state.get("max_clarification_rounds") or s.max_clarify_rounds)

    low_confidence = top_score < s.clarify_score_threshold
    if (low_confidence or not sufficient) and round_used < max_rounds:
        logger.info(
            "触发引导诊断",
            extra={"extra_fields": {"tenant": tenant_id, "round": round_used,
                                    "top_score": round(top_score, 4), "sufficient": sufficient}},
        )
        return {
            "dense_results": [d.__dict__ for d in dense],
            "sparse_results": [d.__dict__ for d in sparse],
            "reranked_docs": [d.__dict__ for d in reranked],
            "context": context,
            "report": report,
            "need_clarification": True,
        }

    return {
        "dense_results": [d.__dict__ for d in dense],
        "sparse_results": [d.__dict__ for d in sparse],
        "reranked_docs": [d.__dict__ for d in reranked],
        "context": context,
        "report": report,
        "need_clarification": False,
        "status": "completed",
        "final_result": {
            "entity": entity,
            "method": "rag",
            "top_score": round(top_score, 4),
            **report,
        },
    }
