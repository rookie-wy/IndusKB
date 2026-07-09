from dataclasses import dataclass
from datetime import datetime
from typing import Optional

@dataclass
class Document:
    id: str
    tenant_id: str
    title: str
    file_url: Optional[str]
    doc_type: str              # 'manual','case','tmp_case'
    status: str = 'active'
    version: int = 1
    content_hash: Optional[str] = None
    created_at: Optional[datetime] = None