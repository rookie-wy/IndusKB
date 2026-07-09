from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from ikb.core.security import decode_access_token

security = HTTPBearer()

async def get_current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials = Depends(security)
):
    token = credentials.credentials
    payload = decode_access_token(token)
    if payload is None:
        raise HTTPException(status_code=401, detail="Invalid token")
    request.state.user_id = payload.get("user_id")
    request.state.tenant_id = payload.get("tenant_id")
    request.state.role = payload.get("role")
    return payload