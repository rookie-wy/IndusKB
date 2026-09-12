from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel
from ikb.api.deps import get_current_user
from ikb.core.response import APIResponse, success
from ikb.services.ingestion.quick_share import quick_share_case

router = APIRouter()

class QuickShareRequest(BaseModel):
    fault_record_id: str
    summary: str

@router.post("/cases/quick_share", response_model=APIResponse)
async def quick_share(req: QuickShareRequest, request: Request, user=Depends(get_current_user)):
    tenant_id = request.state.tenant_id
    try:
        result = quick_share_case(tenant_id, req.fault_record_id, req.summary)
        return success(data=result)
    except Exception as e:
        return success(data={"error": str(e)})