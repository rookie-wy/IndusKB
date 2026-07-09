import json
import uuid
from fastapi import APIRouter, Depends, Request
from ikb.api.deps import get_current_user
from ikb.models.schemas.risk_schema import HighRiskConfirmRequest
from ikb.core.response import APIResponse, success
from ikb.infrastructure.redis_client import get_redis
from ikb.db.repositories.high_risk_audit_repository import HighRiskAuditRepository
from ikb.db.session import get_db
from ikb.models.domain.high_risk_audit import HighRiskAudit
import logging

logger = logging.getLogger(__name__)
router = APIRouter()

@router.post("/confirm_high_risk", response_model=APIResponse)
async def confirm_high_risk(req: HighRiskConfirmRequest, request: Request, user=Depends(get_current_user)):
    tenant_id = request.state.tenant_id
    trace_id = request.state.trace_id
    session_id = req.session_id

    # 从Redis获取暂存的高风险结果
    redis = get_redis()
    risk_data_json = redis.get(f"risk:pending:{session_id}")
    if not risk_data_json:
        return success(data={"error": "暂存会话不存在或已过期"})

    risk_data = json.loads(risk_data_json)
    result = risk_data["result"]
    risk_info = risk_data["risk"]

    # 记录高风险审计日志
    with get_db() as conn:
        audit_repo = HighRiskAuditRepository(conn)
        audit = HighRiskAudit(
            id=str(uuid.uuid4()),
            tenant_id=tenant_id,
            user_id=req.user_id,
            session_id=session_id,
            trace_id=trace_id,
            risk_description=risk_info["description"],
            original_suggestion=result.get("diagnosis", "")[:500],  # 截取部分原始建议
            user_comment=req.comment
        )
        audit_repo.insert(audit)

    # 删除Redis暂存
    redis.delete(f"risk:pending:{session_id}")

    logger.info(f"High risk confirmed by user {req.user_id} for session {session_id}")

    # 返回完整诊断结果
    return success(data={
        "session_id": session_id,
        "status": "completed",
        "result": result,
        "trace_id": trace_id
    })