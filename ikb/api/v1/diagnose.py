from fastapi import APIRouter, Depends, Request
from ikb.api.deps import get_current_user
from ikb.models.schemas.fault_schema import DiagnoseRequest, DiagnoseResponse
from ikb.core.response import APIResponse, success
from ikb.services.parsing.entity_extractor import extract_fault_entity
from ikb.services.rag.adaptive import classify_query, generate_simple_answer
from ikb.services.rag.hyde import hyde_rewrite
from ikb.services.rag.dense_retrieval import dense_retrieve
from ikb.services.rag.sparse_retrieval import sparse_retrieve
from ikb.services.rag.rrf import reciprocal_rank_fusion
from ikb.services.rag.rerank import rerank_documents
from ikb.services.rag.self_rag import self_rag_check
from ikb.services.rag.context_builder import build_context
import uuid
import logging
from ikb.services.safety.high_risk_scanner import scan_high_risk

logger = logging.getLogger(__name__)
router = APIRouter()

@router.post("/diagnose", response_model=APIResponse)
async def diagnose(req: DiagnoseRequest, request: Request, user=Depends(get_current_user)):
    tenant_id = request.state.tenant_id
    session_id = str(uuid.uuid4())
    trace_id = request.state.trace_id

    # 1. 实体提取
    try:
        fault_entity = await extract_fault_entity(req.query, req.language)
    except Exception as e:
        logger.error(f"Entity extraction failed: {e}")
        return success(data=DiagnoseResponse(
            session_id=session_id,
            status="error",
            question="未能提取有效故障信息，请重新描述",
            trace_id=trace_id
        ).dict())

    # 2. 分类
    qtype = await classify_query(fault_entity.normalized_text, req.language)
    if qtype == "simple_qa":
        answer = await generate_simple_answer(fault_entity.normalized_text, req.language)
        return success(data=DiagnoseResponse(
            session_id=session_id,
            status="completed",
            result={"answer": answer, "method": "simple_qa"},
            trace_id=trace_id
        ).dict())

    # 3. RAG 流程
    hyde_q = await hyde_rewrite(fault_entity.normalized_text, fault_entity.device_model)
    dense_res = dense_retrieve(hyde_q, tenant_id)
    sparse_res = sparse_retrieve(hyde_q, tenant_id)
    fused_ids, fused_scores = reciprocal_rank_fusion(dense_res, sparse_res)
    all_chunks = list(set([d["chunk"] for d in dense_res] + [d.get("chunk", "") for d in sparse_res]))
    reranked = rerank_documents(hyde_q, all_chunks)
    context = build_context(reranked)

    # 4. 生成诊断报告 (可调用 LLM 总结，这里暂时用上下文)
    diagnosis = context if context else "未找到相关知识，建议联系设备厂商。"

    # 5. 高风险扫描
    risk_check = scan_high_risk(diagnosis)
    if risk_check["is_high_risk"]:
        # 暂存到 Redis 并返回需确认
        import json
        from ikb.infrastructure.redis_client import get_redis
        redis = get_redis()
        risk_data = {
            "diagnosis": diagnosis,
            "entity": fault_entity.dict(),
            "risk": risk_check
        }
        redis.setex(f"risk:pending:{session_id}", 600, json.dumps(risk_data, default=str))
        return success(data=DiagnoseResponse(
            session_id=session_id,
            status="need_risk_confirm",
            question=risk_check["description"],
            result={"risk_keywords": risk_check["keywords"]},
            trace_id=trace_id
        ).dict())

    # 正常返回
    result = {
        "possible_causes": [],  # 可后续增强解析
        "steps": [{"step": i+1, "description": chunk[:100]} for i, chunk in enumerate(context.split("\n")[:5])],
        "spare_parts": [],
        "references": [item[0][:100] for item in reranked[:3]],
        "risk_level": "low"
    }
    return success(data=DiagnoseResponse(
        session_id=session_id,
        status="completed",
        result=result,
        trace_id=trace_id
    ).dict())
