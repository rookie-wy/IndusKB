"""FastAPI 应用工厂：仅暴露 /internal/* 与 /healthz，供 Go 网关调用。"""
from __future__ import annotations

import hmac
import uuid

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from agent.core.config import get_settings
from agent.core.exceptions import AgentError
from agent.core.logging_config import logger, setup_logging, trace_id_var


def _envelope(code: int, message: str, data: object = None) -> dict:
    return {"code": code, "message": message, "data": data, "trace_id": trace_id_var.get()}


def verify_internal_token(request: Request) -> None:
    """X-Internal-Token 校验；development 且未配置 token 时放行。

    校验失败抛 AgentError（而非 FastAPI HTTPException），
    保证响应与其余接口一致地使用 {code,message,data,trace_id} 信封。
    原实现返回 {"detail": "invalid internal token"}，Go 侧解析后 code=0、
    message 为空，调用方只能看到「Agent 返回错误(HTTP 401): 」这种无信息量的报错。
    """
    s = get_settings()
    if not s.internal_token and s.app_env == "development":
        return
    supplied = request.headers.get("X-Internal-Token", "")
    if not s.internal_token or not hmac.compare_digest(supplied, s.internal_token):
        raise AgentError("内部调用鉴权失败（X-Internal-Token 无效）", code=40100, http_status=401)


async def _trace_middleware(request: Request, call_next):
    trace_id = request.headers.get("X-Trace-Id") or ""
    if not trace_id:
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
        return JSONResponse(status_code=exc.http_status, content=_envelope(exc.code, str(exc)))

    @app.exception_handler(RequestValidationError)
    async def validation_handler(_: Request, exc: RequestValidationError):
        # 入参校验失败也必须走统一信封（默认 422 {"detail": [...]} 无法被 Go 侧识别）
        return JSONResponse(
            status_code=400,
            content=_envelope(40000, f"请求参数校验失败：{exc.errors()[:3]}"),
        )

    @app.exception_handler(StarletteHTTPException)
    async def http_exception_handler(_: Request, exc: StarletteHTTPException):
        return JSONResponse(
            status_code=exc.status_code,
            content=_envelope(exc.status_code * 100 or 50000, str(exc.detail)),
        )

    @app.exception_handler(Exception)
    async def unhandled_handler(_: Request, exc: Exception):
        # 兜底：任何未预期异常都收敛为信封，避免 FastAPI 默认纯文本 500
        logger.error("未处理异常", extra={"extra_fields": {"error": f"{type(exc).__name__}: {exc}"}})
        return JSONResponse(status_code=500, content=_envelope(50000, "服务内部错误"))

    from agent.api.routes_internal import router as internal_router

    app.include_router(internal_router, dependencies=[])
    return app
