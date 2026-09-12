"""内部 API 的请求/响应模型（调用方：Go 网关）。"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class DiagnoseRequest(BaseModel):
    query: str = Field(min_length=1, max_length=4000)
    language: str = "zh"
    device_id: Optional[str] = None
    tenant_id: str = Field(min_length=1)
    user_id: str = ""
    session_id: str = ""
    trace_id: str = ""
    mode: str = "agent"            # single / agent（目前共用同一图，single 保留契约位）
    clarification_round: int = 0
    max_clarification_rounds: Optional[int] = None


class DiagnoseResponse(BaseModel):
    status: str
    result: Dict[str, Any]
    question: Optional[str] = None
    risk: Dict[str, Any] = Field(default_factory=dict)


class DocumentIngestRequest(BaseModel):
    tenant_id: str = Field(min_length=1)
    document_id: str = Field(min_length=1)
    title: str = ""
    file_path: str = Field(min_length=1)


class DocumentIngestResponse(BaseModel):
    document_id: str
    chunks_count: int
    status: str = "success"


class QuickShareRequest(BaseModel):
    tenant_id: str = Field(min_length=1)
    case_id: str = Field(min_length=1)
    fault_record: Dict[str, Any]
    summary: str = Field(min_length=1, max_length=2000)


class QuickShareResponse(BaseModel):
    case_id: str
    chunks_count: int
    status: str


class ViewEventRequest(BaseModel):
    case_id: str = Field(min_length=1)


class ViewEventResponse(BaseModel):
    case_id: str
    views: int
    notify_review: bool


class HealthResponse(BaseModel):
    status: str
    service: str
    chroma: str
    redis: str


class Envelope(BaseModel):
    code: int = 200
    message: str = "success"
    data: Optional[Any] = None
    trace_id: str = ""
