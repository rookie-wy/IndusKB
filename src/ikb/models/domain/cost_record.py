from dataclasses import dataclass
from datetime import datetime
from typing import Optional

@dataclass
class CostRecord:
    id: str
    tenant_id: str
    trace_id: Optional[str]
    model_name: Optional[str]
    tokens_prompt: Optional[int]
    tokens_completion: Optional[int]
    cost: Optional[float]
    created_at: Optional[datetime] = None