import re
from ikb.core.constants import HIGH_RISK_KEYWORDS

def scan_high_risk(text: str) -> dict:
    """
    扫描文本中是否包含高风险关键词。
    返回：
    {
        "is_high_risk": bool,
        "keywords": [匹配到的关键词列表],
        "risk_level": str,  # 'high' or 'none'
        "description": str  # 风险描述
    }
    """
    if not text:
        return {"is_high_risk": False, "keywords": [], "risk_level": "none", "description": ""}

    matched = []
    for keyword in HIGH_RISK_KEYWORDS:
        if keyword in text:
            matched.append(keyword)

    if matched:
        return {
            "is_high_risk": True,
            "keywords": matched,
            "risk_level": "high",
            "description": f"诊断建议中包含高风险操作：{', '.join(matched)}。请确认您已了解相关风险并采取必要安全措施。"
        }
    return {"is_high_risk": False, "keywords": [], "risk_level": "none", "description": ""}