"""统一异常体系：业务/基础设施异常均携带稳定错误码，禁止吞错。"""


class AgentError(Exception):
    code = 50000
    http_status = 500

    def __init__(self, message: str, *, code: int | None = None, http_status: int | None = None):
        super().__init__(message)
        if code is not None:
            self.code = code
        if http_status is not None:
            self.http_status = http_status


class ValidationException(AgentError):
    code = 40000
    http_status = 400


class AuthenticationException(AgentError):
    code = 40100
    http_status = 401


class NotFoundException(AgentError):
    code = 40400
    http_status = 404


class InfrastructureException(AgentError):
    """Redis / ChromaDB / OCR / 文件系统 等底层依赖故障。"""

    code = 50002
    http_status = 502


class LLMException(AgentError):
    """LLM 网关在重试与备用模型全部失败后抛出。"""

    code = 50003
    http_status = 502


class UnsupportedFormatError(AgentError):
    code = 40001
    http_status = 400
