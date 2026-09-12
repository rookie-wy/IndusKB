from pydantic import BaseModel

class HighRiskConfirmRequest(BaseModel):
    session_id: str
    user_id: str
    comment: str = ""   # 确认备注