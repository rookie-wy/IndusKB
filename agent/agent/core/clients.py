"""外部依赖客户端层：全部通过惰性单例 getter 获取。

测试只需 monkeypatch 本模块的 `get_llm` / `get_embedding_client` / `get_reranker_client`
/ `get_chroma_collection` / `get_redis` / `get_ocr`，即可对整个 agent 做全链路 mock
（修复 v2.2 测试 patch 源模块属性不生效的问题）。
"""
from __future__ import annotations

import logging
import os
import threading
from typing import Any

import litellm
import redis as redis_lib
import chromadb
from pybreaker import CircuitBreaker
from tenacity import Retrying, retry_if_exception_type, stop_after_attempt, wait_exponential

from agent.core.config import get_settings
from agent.core.exceptions import InfrastructureException, LLMException
from agent.core.logging_config import logger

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
        resp = litellm.completion(
            model=model,
            messages=messages,
            temperature=temperature,
            max_tokens=max_tokens,
            api_key=self._api_key_for(model),
            timeout=self._timeout,
            response_format=response_format,
        )
        content = resp.choices[0].message.content
        if content is None:
            raise LLMException(f"模型 {model} 返回空内容")
        return content

    def _with_fallback(self, messages: list[dict], temperature: float, max_tokens: int,
                       response_format: dict | None) -> str:
        errors: list[str] = []
        for model in [self._model, *self._backups]:
            try:
                for attempt in Retrying(
                    stop=stop_after_attempt(3),
                    wait=wait_exponential(multiplier=1, min=1, max=10),
                    retry=retry_if_exception_type((ConnectionError, TimeoutError)),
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
    def __init__(self) -> None:
        from paddleocr import PaddleOCR

        self.engine = PaddleOCR(use_angle_cls=True, lang="ch", use_gpu=False, show_log=False)

    def extract(self, image_path: str) -> str:
        result = self.engine.ocr(image_path, cls=True)
        lines: list[str] = []
        for page in result or []:
            for line in page or []:
                if line and len(line) >= 2 and line[1]:
                    lines.append(str(line[1][0]))
        return "\n".join(lines)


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
