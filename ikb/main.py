import uuid
from fastapi import FastAPI, Request, Depends
from fastapi.middleware.cors import CORSMiddleware
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded
from ikb.core.config import settings
from ikb.core.logging_config import setup_logging, trace_id_var
from ikb.core.exceptions import AppException
from ikb.api.v1 import health
from ikb.api.deps import get_current_user
from ikb.api.exception_handlers import app_exception_handler, general_exception_handler
from ikb.api.v1 import diagnose
from ikb.api.v1 import documents
from ikb.api.v1 import cases
from ikb.api.v1 import confirm_high_risk
from ikb.api.v1 import diagnose_agent




setup_logging()
limiter = Limiter(key_func=get_remote_address)
app = FastAPI(title="Industrial KB Agent", version="2.2")
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

@app.middleware("http")
async def trace_middleware(request: Request, call_next):
    trace_id = request.headers.get("X-Trace-Id", str(uuid.uuid4()))
    trace_id_var.set(trace_id)
    request.state.trace_id = trace_id
    response = await call_next(request)
    response.headers["X-Trace-Id"] = trace_id
    return response

app.add_exception_handler(AppException, app_exception_handler)
app.add_exception_handler(Exception, general_exception_handler)

app.include_router(health.router, prefix="/api/v1")
app.include_router(diagnose.router, prefix="/api/v1", dependencies=[Depends(get_current_user)])
app.include_router(documents.router, prefix="/api/v1", dependencies=[Depends(get_current_user)])
app.include_router(cases.router, prefix="/api/v1", dependencies=[Depends(get_current_user)])
app.include_router(confirm_high_risk.router, prefix="/api/v1", dependencies=[Depends(get_current_user)])
app.include_router(diagnose_agent.router, prefix="/api/v1", dependencies=[Depends(get_current_user)])



if __name__ == "__main__":
    import uvicorn
    uvicorn.run("ikb.main:app", host="0.0.0.0", port=8000, reload=True)