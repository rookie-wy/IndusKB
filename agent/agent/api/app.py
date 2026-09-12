"""FastAPI 应用工厂：仅暴露 /internal/* 与 /healthz，供 Go 网关调用。"""
from __future__ import annotations

import hmac

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from agent.core.config import get_settings
from agent.core.exceptions import AgentError
from agent.core.logging_config import logger, setup_logging, trace_id_var


def verify_internal_token(request: Request) -> None:
    """X-Internal-Token 校验；development 且未配置 token 时放行。"""
    s = get_settings()
    if not s.internal_token and s.app_env == "development":
        return
    supplied = request.headers.get("X-Internal-Token", "")
    if not s.internal_token or not hmac.compare_digest(supplied, s.internal_token):
        from fastapi import HTTPException

        raise HTTPException(status_code=401, detail="invalid internal token")


async def _trace_middleware(request: Request, call_next):
    trace_id = request.headers.get("X-Trace-Id") or ""
    if not trace_id:
        import uuid

        trace_id = uuid.uuid4().hex
    trace_id_var.set(trace_id)
    response = await call_next(request)
    response.headers["X-Trace-Id"] = trace_id
    return response


def create_app() -> FastAPI:
    s = get_settings()
    setup_logging(s.log_level)
    app = FastAPI(title="IndusKB Agent", version="3.0", docs_url=None, redoc_url=None)
    app.middleware("http")(_trace_middleware)

    @app.exception_handler(AgentError)
    async def agent_error_handler(_: Request, exc: AgentError):
        return JSONResponse(
            status_code=exc.http_status,
            content={"code": exc.code, "message": str(exc), "data": None,
                     "trace_id": trace_id_var.get()},
        )

    from agent.api.routes_internal import router as internal_router

    app.include_router(internal_router, dependencies=[])
    return app
