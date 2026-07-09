from dataclasses import dataclass
from datetime import datetime
from typing import Optional

@dataclass
class InteractionLog:
    id: str
    tenant_id: str
    session_id: Optional[str]
    user_id: Optional[str]
    query: Optional[str]
    response: Optional[dict]
    trace_id: Optional[str]
    feedback: Optional[str]
    created_at: Optional[datetime] = None