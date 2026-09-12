"""高风险操作扫描（继承 v2.2 词库，支持环境变量扩展）。"""
from __future__ import annotations

from agent.core.config import get_settings


def scan_high_risk(text: str) -> dict:
    """子串匹配高风险关键词；命中返回 risk_level=high 及词列表。"""
    if not text:
        return {"is_high_risk": False, "keywords": [], "risk_level": "none"}
    keywords = get_settings().risk_keywords or ["短接", "旁路", "带电操作", "拆卸安全装置", "屏蔽报警"]
    hits = sorted({kw for kw in keywords if kw and kw in text})
    if hits:
        return {
            "is_high_risk": True,
            "keywords": hits,
            "risk_level": "high",
            "description": (
                f"诊断建议中包含高风险操作：{'、'.join(hits)}。"
                "请确认您已了解相关风险并采取必要安全措施。"
            ),
        }
    return {"is_high_risk": False, "keywords": [], "risk_level": "none"}
