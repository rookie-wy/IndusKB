from ikb.agents.state import DiagnoseState
from ikb.services.rag.hyde import hyde_rewrite
from ikb.services.rag.dense_retrieval import dense_retrieve
from ikb.services.rag.sparse_retrieval import sparse_retrieve
from ikb.services.rag.rrf import reciprocal_rank_fusion
from ikb.services.rag.rerank import rerank_documents
from ikb.services.rag.self_rag import self_rag_check
from ikb.services.rag.context_builder import build_context
import logging

logger = logging.getLogger(__name__)

async def rag_node(state: DiagnoseState) -> DiagnoseState:
    tenant_id = state["tenant_id"]
    query_text = state["fault_entity"]["normalized_text"]
    device_model = state["fault_entity"].get("device_model", "")

    # HyDE
    try:
        hyde_q = await hyde_rewrite(query_text, device_model)
    except:
        hyde_q = query_text

    # Dense & Sparse
    dense_res = dense_retrieve(hyde_q, tenant_id)
    sparse_res = sparse_retrieve(hyde_q, tenant_id)

    # RRF
    fused_ids, fused_scores = reciprocal_rank_fusion(dense_res, sparse_res)

    # 收集所有chunk用于重排
    all_chunks = list(set([d["chunk"] for d in dense_res] + [d.get("chunk", "") for d in sparse_res]))

    # Rerank
    reranked = rerank_documents(hyde_q, all_chunks)

    # Self-RAG
    try:
        sufficient = await self_rag_check(query_text, reranked)
    except:
        sufficient = True  # 默认通过

    context = build_context(reranked)
    # 简单拼接作为诊断（后续可LLM生成）
    diagnosis = context if context else "未找到相关知识库内容"

    # 检查是否需要引导诊断（条件：最高分 < 0.6 或 sufficient 为 False）
    top_score = reranked[0][1] if reranked else 0
    need_clarify = (top_score < 0.6 or not sufficient) and state.get("clarification_round", 0) < state.get("max_clarification_rounds", 3)

    return {
        **state,
        "hyde_query": hyde_q,
        "dense_results": dense_res,
        "sparse_results": sparse_res,
        "reranked_docs": reranked,
        "context": context,
        "diagnosis": diagnosis,
        "need_clarification": need_clarify
    }