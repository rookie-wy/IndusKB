"""稀疏检索：BM25（rank_bm25）+ jieba 中文分词，索引按租户隔离并带 TTL。

修复 v2.2 两个缺陷：
1. 中文按空格分词基本无效 → jieba.lcut；
2. 全局单例索引跨租户污染 → 每租户独立索引 + TTL 过期重建。
"""
from __future__ import annotations

import threading
import time
from typing import Dict, List, Tuple

import jieba
from rank_bm25 import BM25Okapi

from agent.core.clients import get_chroma_collection
from agent.core.config import get_settings
from agent.core.constants import VECTOR_COLLECTION
from agent.core.exceptions import InfrastructureException
from agent.core.logging_config import logger
from agent.services.rag.types import RetrievedDoc


def tokenize(text: str) -> List[str]:
    """jieba 中文分词（小写化，去空白）。"""
    return [t for t in jieba.lcut(text.lower()) if t.strip()]


# 索引缓存：tenant_id -> (expires_at, index, docs)
_INDEX_CACHE: Dict[str, Tuple[float, BM25Okapi, List[RetrievedDoc]]] = {}
_CACHE_LOCK = threading.Lock()


def _load_tenant_docs(tenant_id: str) -> List[RetrievedDoc]:
    try:
        collection = get_chroma_collection(VECTOR_COLLECTION)
        res = collection.get(where={"tenant_id": tenant_id}, include=["documents", "metadatas"])
    except Exception as exc:  # noqa: BLE001
        raise InfrastructureException(f"稀疏检索加载语料失败：{exc}") from exc
    docs: List[RetrievedDoc] = []
    for i, cid in enumerate(res.get("ids") or []):
        docs.append(
            RetrievedDoc.from_chroma(
                cid=cid,
                document=(res.get("documents") or [])[i] if i < len(res.get("documents") or []) else "",
                metadata=(res.get("metadatas") or [])[i] if i < len(res.get("metadatas") or []) else {},
                score=0.0,
                source="sparse",
            )
        )
    return docs


def _get_index(tenant_id: str, ttl_seconds: int) -> Tuple[BM25Okapi, List[RetrievedDoc]]:
    now = time.monotonic()
    with _CACHE_LOCK:
        cached = _INDEX_CACHE.get(tenant_id)
        if cached and cached[0] > now:
            return cached[1], cached[2]
    docs = _load_tenant_docs(tenant_id)
    corpus = [tokenize(d.chunk) for d in docs]
    if not corpus or all(not c for c in corpus):
        index = None
    else:
        index = BM25Okapi(corpus)
    with _CACHE_LOCK:
        _INDEX_CACHE[tenant_id] = (now + ttl_seconds, index, docs)  # type: ignore[arg-type]
    return index, docs  # type: ignore[return-value]


def invalidate_index(tenant_id: str | None = None) -> None:
    """文档入库/删除后调用，使稀疏索引失效重建。"""
    with _CACHE_LOCK:
        if tenant_id is None:
            _INDEX_CACHE.clear()
        else:
            _INDEX_CACHE.pop(tenant_id, None)
    logger.info("BM25 索引已失效", extra={"extra_fields": {"tenant": tenant_id or "*"}})


def _overlap_scores(query_tokens: List[str], docs: List[RetrievedDoc]) -> List[float]:
    """小语料下 BM25 的 IDF 可能全为 0（log((N-f+0.5)/(f+0.5)) 在 N≈f 时趋零），
    此时退化为词面重叠率，保证稀疏检索在冷启动/边缘小语料下仍可用。"""
    qset = set(query_tokens)
    if not qset:
        return [0.0] * len(docs)
    return [len(qset & set(tokenize(d.chunk))) / len(qset) for d in docs]


def sparse_retrieve(query: str, tenant_id: str, top_k: int | None = None) -> List[RetrievedDoc]:
    s = get_settings()
    k = top_k or s.rag_top_k
    index, docs = _get_index(tenant_id, s.sparse_index_ttl_seconds)
    if index is None or not docs:
        return []
    query_tokens = tokenize(query)
    scores = list(index.get_scores(query_tokens))
    if max(scores, default=0.0) <= 0:
        scores = _overlap_scores(query_tokens, docs)
    ranked = sorted(zip(docs, scores), key=lambda pair: pair[1], reverse=True)[:k]
    results: List[RetrievedDoc] = []
    for doc, score in ranked:
        if score <= 0:
            continue
        results.append(RetrievedDoc(id=doc.id, chunk=doc.chunk, metadata=doc.metadata,
                                    score=float(score), source="sparse"))
    return results
