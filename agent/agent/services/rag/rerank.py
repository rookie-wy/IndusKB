"""Cross-Encoder 重排：bge-reranker-v2-m3，阈值过滤 + Top-N 截断（继承 v2.2 参数）。"""
from __future__ import annotations

from agent.core.clients import get_reranker_client
from agent.core.config import get_settings
from agent.services.rag.types import RetrievedDoc


def rerank_documents(query: str, docs: list[RetrievedDoc],
                     top_n: int | None = None) -> list[RetrievedDoc]:
    """对候选文档精排；score≥阈值保留，降序取前 top_n。"""
    s = get_settings()
    n = top_n or s.rerank_top_n
    if not docs:
        return []
    scores = get_reranker_client().scores(query, [d.chunk for d in docs])
    rescored: list[RetrievedDoc] = []
    for doc, score in zip(docs, scores):
        rescored.append(
            RetrievedDoc(id=doc.id, chunk=doc.chunk, metadata=doc.metadata,
                         score=float(score), source="reranked")
        )
    filtered = [d for d in rescored if d.score >= s.rerank_threshold]
    filtered.sort(key=lambda d: d.score, reverse=True)
    return filtered[:n]
