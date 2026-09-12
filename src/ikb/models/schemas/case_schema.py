from pydantic import BaseModel

class QuickShareRequest(BaseModel):
    fault_record_id: str
    summary: str