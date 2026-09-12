from dataclasses import dataclass
from datetime import datetime
from typing import Optional

@dataclass
class KnowledgeTriplet:
    id: str
    tenant_id: str
    symptom: Optional[str]
    root_cause: Optional[str]
    solution: Optional[str]
    confidence: Optional[float]
    source_doc_id: Optional[str]
    status: str = 'pending_review'
    created_at: Optional[datetime] = None