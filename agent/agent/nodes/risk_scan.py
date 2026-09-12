"""节点：高风险扫描（标记用途；强制拦截/暂存/审计由 Go 网关执行）。"""
from __future__ import annotations

import json

from agent.services.safety.high_risk_scanner import scan_high_risk
from agent.state import DiagnoseState


def risk_scan_node(state: DiagnoseState) -> dict:
    result = state.get("final_result") or {}
    text = json.dumps(result, ensure_ascii=False, default=str)
    return {"risk_result": scan_high_risk(text)}
