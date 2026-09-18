"""内部路由：诊断 / 文档入库 / 快速分享 / 浏览计数 / 健康。"""
from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Request

from agent.api.app import verify_internal_token
from agent.core.clients import get_chroma_collection, get_redis
from agent.core.config import get_settings
from agent.core.constants import VECTOR_COLLECTION
from agent.core.exceptions import AgentError
from agent.core.logging_config import logger, trace_id_var
from agent.core.usage import begin_usage, current_usage
from agent.graph import run_diagnosis
from agent.schemas.internal import (
    DiagnoseRequest,
    DiagnoseResponse,
    DocumentIngestRequest,
    DocumentIngestResponse,
    Envelope,
    HealthResponse,
    QuickShareRequest,
    QuickShareResponse,
    ViewEventRequest,
    ViewEventResponse,
)
from agent.services.ingestion.doc_parser import parse_document
from agent.services.ingestion.chunking import chunk_text
from agent.services.ingestion.quick_share import increment_view, quick_share_case
from agent.services.ingestion.vectorizer import vectorize_chunks
from agent.state import DiagnoseState

router = APIRouter(prefix="/internal", dependencies=[Depends(verify_internal_token)])


def _initial_state(req: DiagnoseRequest) -> DiagnoseState:
    s = get_settings()
    return DiagnoseState(
        query=req.query,
        language=req.language or "zh",
        device_id=req.device_id,
        tenant_id=req.tenant_id,
        user_id=req.user_id,
        session_id=req.session_id or uuid.uuid4().hex,
        trace_id=trace_id_var.get(),
        clarification_round=req.clarification_round or 0,
        max_clarification_rounds=req.max_clarification_rounds or s.max_clarify_rounds,
        status="running",
    )


def _to_response(state: DiagnoseState) -> DiagnoseResponse:
    result = state.get("final_result") or {}
    return DiagnoseResponse(
        status=state.get("status", "completed"),
        result=result,
        question=(result or {}).get("question"),
        risk=state.get("risk_result") or {},
    )


@router.post("/diagnose", response_model=Envelope)
def diagnose(req: DiagnoseRequest):
    # 开启 LLM 用量累计：本次请求内所有 LLM 调用（实体提取/分类/HyDE/self-RAG/合成/反问）
    # 的 token 与费用会随响应返回，由网关写入 cost_records 表。
    begin_usage()
    try:
        state = run_diagnosis(_initial_state(req))
    except AgentError:
        raise
    except Exception as exc:  # noqa: BLE001 —— 图执行异常统一收敛为 JSON 错误信封
        logger.error("诊断图执行异常", extra={"extra_fields": {"error": str(exc)}})
        raise AgentError(f"诊断执行失败：{exc}")
    data = _to_response(state)
    payload = data.model_dump()
    usage = current_usage()
    if usage is not None:
        payload["usage"] = usage.to_dict()
    return Envelope(data=payload, trace_id=trace_id_var.get())


@router.post("/documents/ingest", response_model=Envelope)
def documents_ingest(req: DocumentIngestRequest):
    text = parse_document(req.file_path)
    chunks = chunk_text(text)
    if not chunks:
        raise AgentError("文档解析后无有效内容", code=40002, http_status=400)
    count = vectorize_chunks(chunks, req.tenant_id, req.document_id, chunk_type="manual")
    return Envelope(
        data=DocumentIngestResponse(document_id=req.document_id, chunks_count=count).model_dump(),
        trace_id=trace_id_var.get(),
    )


@router.post("/cases/quick-share", response_model=Envelope)
def cases_quick_share(req: QuickShareRequest):
    data = quick_share_case(req.tenant_id, req.case_id, req.fault_record, req.summary)
    return Envelope(data=QuickShareResponse(**data).model_dump(), trace_id=trace_id_var.get())


@router.post("/cases/view", response_model=Envelope)
def cases_view(req: ViewEventRequest):
    counter = increment_view(req.case_id)
    if counter["notify_review"]:
        logger.info("临时案例达到审核阈值", extra={"extra_fields": {"case": req.case_id}})
    return Envelope(
        data=ViewEventResponse(case_id=req.case_id, **counter).model_dump(),
        trace_id=trace_id_var.get(),
    )


@router.api_route("/health", methods=["GET", "POST"], response_model=Envelope)
def health():
    s = get_settings()
    chroma_status = "ok"
    redis_status = "ok"
    try:
        get_chroma_collection(VECTOR_COLLECTION).count()
    except Exception as exc:  # noqa: BLE001
        chroma_status = f"error: {exc}"
    try:
        get_redis().ping()
    except Exception as exc:  # noqa: BLE001
        redis_status = f"error: {exc}"
    overall = "ok" if chroma_status == "ok" and redis_status == "ok" else "degraded"
    return Envelope(
        data=HealthResponse(status=overall, service=s.service_name, chroma=chroma_status,
                            redis=redis_status).model_dump(),
        trace_id=trace_id_var.get(),
    )
