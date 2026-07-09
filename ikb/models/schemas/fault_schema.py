from pydantic import BaseModel, Field
from typing import List, Optional

class FaultEntity(BaseModel):
    device_model: str
    part_name: Optional[str] = None
    fault_code: Optional[str] = None
    symptoms: List[str] = Field(default_factory=list)
    normalized_text: str

class DiagnoseRequest(BaseModel):
    query: str
    device_id: Optional[str] = None
    language: str = "zh"
    attachments: List[str] = Field(default_factory=list)
    use_offline_rules: bool = False

class DiagnoseResponse(BaseModel):
    session_id: str
    status: str  # "need_clarify" or "completed"
    question: Optional[str] = None
    result: Optional[dict] = None
    trace_id: Optional[str] = None