from dataclasses import dataclass
from datetime import datetime
from typing import Optional

@dataclass
class HighRiskAudit:
    id: str
    tenant_id: str
    user_id: Optional[str]
    session_id: Optional[str]
    trace_id: Optional[str]
    risk_description: Optional[str]
    original_suggestion: Optional[str]
    user_comment: Optional[str]
    created_at: Optional[datetime] = None