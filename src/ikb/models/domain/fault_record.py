from dataclasses import dataclass
from datetime import datetime
from typing import Optional

@dataclass
class FaultRecord:
    id: str
    tenant_id: str
    device_id: Optional[str]
    fault_code: Optional[str]
    symptoms: Optional[str]
    diagnosis: Optional[str]
    solution: Optional[str]
    parts_used: Optional[dict]
    engineer_id: Optional[str]
    status: Optional[str]
    is_quick_shared: bool = False
    created_at: Optional[datetime] = None