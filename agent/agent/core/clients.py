"""外部依赖客户端层：全部通过惰性单例 getter 获取。

测试只需 monkeypatch 本模块的 `get_llm` / `get_embedding_client` / `get_reranker_client`
/ `get_chroma_collection` / `get_redis` / `get_ocr`，即可对整个 agent 做全链路 mock
（修复 v2.2 测试 patch 源模块属性不生效的问题）。
"""
from __future__ import annotations

import os
import threading
import time
from typing import Any

import litellm
import redis as redis_lib
import chromadb
from pybreaker import CircuitBreaker
from tenacity import Retrying, retry_if_exception_type, stop_after_attempt, wait_exponential

from agent.core.config import get_settings
from agent.core.exceptions import InfrastructureException, LLMException
from agent.core.logging_config import logger
from agent.core.usage import record_usage

# ---------------------------------------------------------------------------
# 可重试的异常集合
# ---------------------------------------------------------------------------
# 修复：原先写的是内建 ConnectionError / TimeoutError，但 litellm 抛出的
# APIConnectionError / Timeout 继承自 openai.* → APIError → Exception，
# **并不继承内建异常**，因此重试条件永远不成立，tenacity 重试实为死代码。
# 这里显式收集 litellm 的网络类异常（缺失的项在 import 时忽略）。
_RETRYABLE_EXCEPTIONS: tuple[type[BaseException], ...] = (ConnectionError, TimeoutError)
try:  # pragma: no cover - 取决于 litellm 版本导出的异常名
    from litellm import exceptions as _litellm_exc

    _extra: list[type[BaseException]] = []
    for _name in ("APIConnectionError", "Timeout", "APITimeoutError", "RateLimitError",
                  "ServiceUnavailableError", "InternalServerError"):
        _exc = getattr(_litellm_exc, _name, None)
        if isinstance(_exc, type) and issubclass(_exc, BaseException):
            _extra.append(_exc)
    if _extra:
        _RETRYABLE_EXCEPTIONS = tuple(dict.fromkeys((*_RETRYABLE_EXCEPTIONS, *_extra)))
except Exception:  # noqa: BLE001 - 无法导入时退回内建异常集合
    pass


# ---------------------------------------------------------------------------
# LLM 网关：熔断（外层）→ 多模型降级 + 指数退避重试（内层）
# ---------------------------------------------------------------------------


class LLMClient:
    def __init__(self) -> None:
        s = get_settings()
        self._model = s.llm_model
        self._backups = s.backup_model_list
        self._timeout = s.llm_timeout_seconds
        self.breaker = CircuitBreaker(fail_max=s.breaker_fail_max, reset_timeout=s.breaker_reset_timeout)

    @staticmethod
    def _api_key_for(model: str) -> str:
        s = get_settings()
        key = s.deepseek_api_key if model.startswith("deepseek/") else s.openai_api_key
        if not key:
            raise LLMException(
                f"模型 {model} 缺少 API Key：请配置 OPENAI_API_KEY / DEEPSEEK_API_KEY 环境变量"
            )
        return key

    def _call_once(self, model: str, messages: list[dict], temperature: float, max_tokens: int,
                   response_format: dict | None) -> str:
        started = time.monotonic()
        resp = litellm.completion(
            model=model,
            messages=messages,
            temperature=temperature,
            max_tokens=max_tokens,
            api_key=self._api_key_for(model),
            timeout=self._timeout,
            response_format=response_format,
        )
        elapsed_ms = (time.monotonic() - started) * 1000
        content = resp.choices[0].message.content
        self._record_usage(model, resp, elapsed_ms)
        if content is None:
            raise LLMException(f"模型 {model} 返回空内容")
        return content

    @staticmethod
    def _record_usage(model: str, resp: Any, elapsed_ms: float) -> None:
        """采集 token/费用/耗时（不参与业务逻辑，失败不得影响主流程）。

        用量由 agent 采集后随响应返回给网关，最终写入业务库 cost_records
        （agent 不直接写业务库，见 ARCHITECTURE §2）。
        """
        try:
            raw_usage = getattr(resp, "usage", None)
            prompt_tokens = int(getattr(raw_usage, "prompt_tokens", 0) or 0)
            completion_tokens = int(getattr(raw_usage, "completion_tokens", 0) or 0)
            try:
                cost = float(litellm.completion_cost(completion_response=resp) or 0.0)
            except Exception:  # noqa: BLE001 —— 模型单价未收录时无成本数据
                cost = 0.0
            record_usage(model, prompt_tokens, completion_tokens, cost)
            logger.info(
                "LLM 调用完成",
                extra={"extra_fields": {
                    "model": model,
                    "elapsed_ms": round(elapsed_ms, 1),
                    "prompt_tokens": prompt_tokens,
                    "completion_tokens": completion_tokens,
                    "cost": cost,
                }},
            )
        except Exception as exc:  # noqa: BLE001
            logger.warning("LLM 用量采集失败", extra={"extra_fields": {"error": str(exc)}})

    def _with_fallback(self, messages: list[dict], temperature: float, max_tokens: int,
                       response_format: dict | None) -> str:
        errors: list[str] = []
        for model in [self._model, *self._backups]:
            try:
                for attempt in Retrying(
                    stop=stop_after_attempt(3),
                    wait=wait_exponential(multiplier=1, min=1, max=10),
                    retry=retry_if_exception_type(_RETRYABLE_EXCEPTIONS),
                    reraise=True,
                ):
                    with attempt:
                        return self._call_once(model, messages, temperature, max_tokens, response_format)
            except Exception as exc:  # noqa: BLE001 —— 降级到下一模型
                errors.append(f"{model}: {exc}")
                logger.warning("LLM 调用失败，尝试备用模型", extra={"extra_fields": {"model": model, "error": str(exc)}})
        raise LLMException("所有 LLM 模型均调用失败：" + " | ".join(errors))

    def completion(
        self,
        messages: list[dict],
        *,
        temperature: float | None = None,
        max_tokens: int | None = None,
        response_format: dict | None = None,
    ) -> str:
        s = get_settings()
        try:
            return self.breaker.call(
                self._with_fallback, messages,
                s.llm_temperature if temperature is None else temperature,
                s.llm_max_tokens if max_tokens is None else max_tokens,
                response_format,
            )
        except LLMException:
            raise
        except Exception as exc:  # noqa: BLE001 —— 熔断开启（CircuitBreakerError）等统一收敛
            raise LLMException(f"LLM 网关暂不可用：{exc}") from exc


# ---------------------------------------------------------------------------
# Embedding：BGE-M3 优先，MiniLM 降级（降级时告警维度不匹配）
# ---------------------------------------------------------------------------


class EmbeddingClient:
    def __init__(self) -> None:
        s = get_settings()
        if s.hf_local_files_only:
            # FlagEmbedding 即使 local_files_only=True 也会请求 HF Hub API；
            # 离线部署需同时设置 HF_HUB_OFFLINE / TRANSFORMERS_OFFLINE 强制走本地缓存。
            os.environ.setdefault("HF_HUB_OFFLINE", "1")
            os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")
        self.model: Any = None
        self.dim: int = 0
        self.backend: str = ""
        try:
            from FlagEmbedding import BGEM3FlagModel

            self.model = BGEM3FlagModel(
                s.embedding_model_path,
                use_fp16=s.embedding_device != "cpu",
                device=s.embedding_device,
                local_files_only=s.hf_local_files_only,
            )
            self.dim = 1024
            self.backend = "bge-m3"
        except Exception as exc:  # noqa: BLE001
            logger.warning("BGE-M3 加载失败，尝试降级 embedding 模型", extra={"extra_fields": {"error": str(exc)}})
            try:
                from sentence_transformers import SentenceTransformer

                # 离线由 agent/__init__.py 的 HF_HUB_OFFLINE 环境变量保证；
                # 本版本 SentenceTransformer 不支持 local_files_only 参数
                self.model = SentenceTransformer(
                    s.fallback_embedding_model,
                    device=s.embedding_device,
                )
                self.dim = self.model.get_sentence_embedding_dimension() or 384
                self.backend = "minilm-fallback"
                if self.dim != 1024:
                    logger.error(
                        "降级 embedding 维度(%d)与向量库维度(1024)不一致，检索精度将受损；请安装 BGE-M3",
                        self.dim,
                    )
            except Exception as exc2:  # noqa: BLE001
                raise InfrastructureException(f"Embedding 模型加载失败：{exc2}") from exc2

    def embed(self, texts: list[str]) -> list[list[float]]:
        if self.backend == "bge-m3":
            out = self.model.encode(texts)["dense_vecs"]
            return [v.tolist() for v in out]
        return self.model.encode(texts, normalize_embeddings=True).tolist()


# ---------------------------------------------------------------------------
# Reranker：加载/推理失败返回全 0 分并告警（不静默——调用方可感知日志）
# ---------------------------------------------------------------------------


class RerankerClient:
    def __init__(self) -> None:
        from FlagEmbedding import FlagReranker

        s = get_settings()
        self.model = FlagReranker(
            s.reranker_model_path,
            use_fp16=s.reranker_device != "cpu",
            device=s.reranker_device,
        )

    def scores(self, query: str, docs: list[str]) -> list[float]:
        if not docs:
            return []
        try:
            return self.model.compute_score([[query, d] for d in docs], normalize=True)
        except Exception as exc:  # noqa: BLE001
            logger.error("Rerank 推理失败，返回零分占位", extra={"extra_fields": {"error": str(exc)}})
            return [0.0] * len(docs)


# ---------------------------------------------------------------------------
# OCR（懒加载，重型依赖）
# ---------------------------------------------------------------------------


class OcrClient:
    """PaddleOCR 封装，兼容 3.x（当前依赖）与 2.x 的构造参数及结果结构。

    修复：原实现固定使用 2.x 的参数（use_angle_cls/use_gpu/show_log）与
    `engine.ocr(img, cls=True)` + 两层嵌套结果解析。PaddleOCR 3.x 已移除这些
    构造参数、`cls` 关键字并把 `ocr()` 标记为废弃转发到 `predict()`，
    结果是构造阶段即抛 TypeError，OCR 通道（图片解析与扫描件降级）完全不可用。
    """

    def __init__(self) -> None:
        from paddleocr import PaddleOCR

        try:  # PaddleOCR 3.x
            self.engine = PaddleOCR(
                lang="ch",
                use_doc_orientation_classify=False,
                use_doc_unwarping=False,
                use_textline_orientation=True,
            )
            self._api = "v3"
        except TypeError:  # PaddleOCR 2.x
            self.engine = PaddleOCR(use_angle_cls=True, lang="ch", use_gpu=False, show_log=False)
            self._api = "v2"

    def extract(self, image_path: str) -> str:
        if self._api == "v3":
            return self._extract_v3(image_path)
        return self._extract_v2(image_path)

    def _extract_v3(self, image_path: str) -> str:
        results = self.engine.predict(image_path)
        lines: list[str] = []
        for res in results or []:
            texts = None
            # 3.x 结果对象同时支持属性与映射式访问，做双重兼容
            for getter in (lambda r: r.get("rec_texts"), lambda r: getattr(r, "rec_texts", None)):
                try:
                    texts = getter(res)
                except Exception:  # noqa: BLE001
                    texts = None
                if texts:
                    break
            if not texts and isinstance(res, dict):
                texts = res.get("rec_texts")
            lines.extend(str(t) for t in (texts or []) if str(t).strip())
        return "\n".join(lines)

    def _extract_v2(self, image_path: str) -> str:
        result = self.engine.ocr(image_path, cls=True)
        lines: list[str] = []
        for page in result or []:
            for line in page or []:
                # 结构为 [box, (text, score)]；对异常结构保持宽容，避免解析崩溃
                if not (isinstance(line, (list, tuple)) and len(line) >= 2):
                    continue
                payload = line[1]
                if isinstance(payload, (list, tuple)) and payload:
                    lines.append(str(payload[0]))
                elif isinstance(payload, str):
                    lines.append(payload)
        return "\n".join(ln for ln in lines if ln.strip())


# ---------------------------------------------------------------------------
# 惰性单例 getter（测试 patch 点）
# ---------------------------------------------------------------------------

_lock = threading.Lock()
_instances: dict[str, Any] = {}


def _singleton(key: str, factory):
    if key not in _instances:
        with _lock:
            if key not in _instances:
                _instances[key] = factory()
    return _instances[key]


def get_llm() -> LLMClient:
    return _singleton("llm", LLMClient)


def get_embedding_client() -> EmbeddingClient:
    return _singleton("embedding", EmbeddingClient)


def get_reranker_client() -> RerankerClient:
    return _singleton("reranker", RerankerClient)


def get_ocr() -> OcrClient:
    return _singleton("ocr", OcrClient)


def get_redis() -> redis_lib.Redis:
    def _build() -> redis_lib.Redis:
        s = get_settings()
        pool = redis_lib.ConnectionPool.from_url(
            s.redis_url, max_connections=20, socket_timeout=5, socket_connect_timeout=5
        )
        return redis_lib.Redis(connection_pool=pool)

    return _singleton("redis", _build)


def get_chroma_collection(name: str = "knowledge_chunks"):
    """获取（或首次创建）向量 collection；统一 cosine 空间。"""
    def _build():
        s = get_settings()
        client = chromadb.HttpClient(host=s.chroma_host, port=s.chroma_port)
        return client.get_or_create_collection(
            name=name, metadata={"hnsw:space": "cosine"}
        )

    return _singleton(f"chroma:{name}", _build)


def reset_clients() -> None:
    """测试与热重载用：清空全部单例缓存。"""
    with _lock:
        _instances.clear()
