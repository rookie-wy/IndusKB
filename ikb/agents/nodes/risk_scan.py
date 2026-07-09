from ikb.agents.state import DiagnoseState
from ikb.services.safety.high_risk_scanner import scan_high_risk
import json
from ikb.infrastructure.redis_client import get_redis
import logging

logger = logging.getLogger(__name__)

async def risk_scan_node(state: DiagnoseState) -> DiagnoseState:
    diagnosis = state.get("diagnosis", "")
    risk = scan_high_risk(diagnosis)
    if risk["is_high_risk"]:
        # 暂存结果到Redis
        redis = get_redis()
        key = f"risk:pending:{state['session_id']}"
        risk_data = {
            "result": state.get("final_result", {}),
            "risk": risk
        }
        redis.setex(key, 600, json.dumps(risk_data, default=str))
        return {**state, "risk_result": risk, "status": "need_risk_confirm", "final_result": {"risk": risk, "session_id": state["session_id"]}}
    return {**state, "risk_result": risk, "status": "completed"}