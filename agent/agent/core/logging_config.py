"""结构化日志：JSON 行输出，trace_id 由上下文变量注入。"""
import contextvars
import json
import logging
import sys
from datetime import datetime, timezone

trace_id_var: contextvars.ContextVar[str] = contextvars.ContextVar("trace_id", default="-")


class JsonFormatter(logging.Formatter):
    _RESERVED = ("ts", "level", "logger", "msg", "trace_id", "exc")

    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "ts": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
            "level": record.levelname,
            "logger": record.name,
            "msg": record.getMessage(),
            "trace_id": trace_id_var.get(),
        }
        if record.exc_info and record.exc_info[0] is not None:
            payload["exc"] = self.formatException(record.exc_info)
        extra = getattr(record, "extra_fields", None)
        if isinstance(extra, dict):
            # 不允许 extra_fields 覆盖保留字段：否则一条日志可能改掉自己的
            # level/trace_id（排查时误导），例如 extra_fields={"level": "INFO"}。
            payload.update({k: v for k, v in extra.items() if k not in self._RESERVED})
        return json.dumps(payload, ensure_ascii=False)


def setup_logging(level: str = "INFO") -> None:
    root = logging.getLogger()
    root.handlers.clear()
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())
    root.addHandler(handler)
    root.setLevel(level.upper())
    # 压制三方库噪音
    for noisy in ("httpx", "chromadb", "pdfminer", "flagembedding", "urllib3"):
        logging.getLogger(noisy).setLevel(logging.WARNING)


def log_extra(**fields) -> dict:
    return {"extra_fields": fields}


logger = logging.getLogger("agent")
