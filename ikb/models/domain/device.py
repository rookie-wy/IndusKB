from dataclasses import dataclass
from datetime import datetime
from typing import Optional

@dataclass
class Device:
    id: str
    tenant_id: str
    model: Optional[str]
    serial_number: Optional[str]
    subsystem: Optional[str]
    location: Optional[str]
    created_at: Optional[datetime] = None