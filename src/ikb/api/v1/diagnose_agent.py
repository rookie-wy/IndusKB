import uuid
from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel
from ikb.api.deps import get_current_user
from ikb.core.response import APIResponse, success
from ikb.agents.graph import agent_app
from ikb.agents.state import DiagnoseState
import logging

logger = logging.getLogger(__name__)
router = APIRouter()


class DiagnoseAgentRequest(BaseModel):
    query: str
    device_id: str = None
    language: str = "zh"
    thread_id: str = None   # 用于恢复会话


class ContinueRequest(BaseModel):
    thread_id: str
    answer: str


@router.post("/diagnose/agent", response_model=APIResponse)
async def diagnose_agent(req: DiagnoseAgentRequest, request: Request, user=Depends(get_current_user)):
    tenant_id = request.state.tenant_id
    user_id = request.state.user_id
    trace_id = request.state.trace_id
    session_id = req.thread_id or str(uuid.uuid4())

    initial_state: DiagnoseState = {
        "query": req.query,
        "language": req.language,
        "device_id": req.device_id,
        "tenant_id": tenant_id,
        "user_id": user_id,
        "trace_id": trace_id,
        "session_id": session_id,
        "fault_entity": None,
        "query_type": "",
        "simple_answer": None,
        "hyde_query": None,
        "dense_results": [],
        "sparse_results": [],
        "fused_ids": [],
        "fused_scores": {},
        "reranked_docs": [],
        "context": "",
        "diagnosis": "",
        "risk_result": None,
        "clarification_question": None,
        "clarification_round": 0,
        "max_clarification_rounds": 3,
        "need_clarification": False,
        "user_answer": None,
        "status": "running",
        "final_result": None
    }

    config = {"configurable": {"thread_id": session_id, "tenant_id": tenant_id}}
    final_state = await agent_app.ainvoke(initial_state, config)

    return success(data={
        "session_id": session_id,
        "status": final_state.get("status", "completed"),
        "question": final_state.get("clarification_question", None),
        "result": final_state.get("final_result", {}),
        "trace_id": trace_id
    })


@router.post("/diagnose/agent/continue", response_model=APIResponse)
async def continue_agent(req: ContinueRequest, request: Request, user=Depends(get_current_user)):
    config = {"configurable": {"thread_id": req.thread_id}}
    # 更新状态，注入用户回答
    agent_app.update_state(config, {"user_answer": req.answer})
    # 继续执行图（从上次中断的节点开始）
    final_state = await agent_app.ainvoke(None, config)
    return success(data={
        "session_id": req.thread_id,
        "status": final_state.get("status", "completed"),
        "result": final_state.get("final_result", {}),
        "question": final_state.get("clarification_question")
    })