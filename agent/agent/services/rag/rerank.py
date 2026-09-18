"""Cross-Encoder 重排：bge-reranker-v2-m3，阈值过滤 + Top-N 截断（继承 v2.2 参数）。

降级策略（修复）：重排模型**加载失败**（未安装 FlagEmbedding / 无本地模型）原先会让
整个 RAG 链路抛异常、诊断直接失败；而**推理失败**却只返回全 0 分并被阈值过滤成空结果。
两者行为不一致且都会使检索不可用。现在统一为：
  - 推理失败 → 保留前序（RRF/稠密）顺序与前序得分，跳过阈值过滤；
  - 加载失败 → 同上，并打印一次明确告警（含真实原因）。
"""
from __future__ import annotations

from agent.core.clients import get_reranker_client
from agent.core.config import get_settings
from agent.core.logging_config import logger
from agent.services.rag.types import RetrievedDoc

_warned_unavailable = False


def _score_or_none(query: str, docs: list[RetrievedDoc]) -> list[float] | None:
    """返回重排分；重排不可用时返回 None（由调用方降级）。"""
    global _warned_unavailable
    try:
        scores = get_reranker_client().scores(query, [d.chunk for d in docs])
    except Exception as exc:  # noqa: BLE001 —— 加载/推理失败均降级，不中断诊断
        if not _warned_unavailable:
            logger.error(
                "重排模型不可用，本次跳过重排（保留融合顺序）",
                extra={"extra_fields": {"error": str(exc)}},
            )
            _warned_unavailable = True
        return None
    if not scores or len(scores) != len(docs):
        logger.warning(
            "重排返回的分数数量与文档不一致，跳过重排",
            extra={"extra_fields": {"docs": len(docs), "scores": len(scores or [])}},
        )
        return None
    return [float(s) for s in scores]


def rerank_documents(query: str, docs: list[RetrievedDoc],
                     top_n: int | None = None) -> list[RetrievedDoc]:
    """对候选文档精排；score≥阈值保留，降序取前 top_n。重排不可用时降级为保留原顺序。"""
    s = get_settings()
    n = top_n or s.rerank_top_n
    if not docs:
        return []

    scores = _score_or_none(query, docs)
    if scores is None:
        ordered = sorted(docs, key=lambda d: float(d.score or 0.0), reverse=True)
        return [
            RetrievedDoc(id=d.id, chunk=d.chunk, metadata=d.metadata,
                         score=float(d.score or 0.0), source="rerank-skipped")
            for d in ordered[:n]
        ]

    rescored = [
        RetrievedDoc(id=doc.id, chunk=doc.chunk, metadata=doc.metadata,
                     score=float(score), source="reranked")
        for doc, score in zip(docs, scores)
    ]
    filtered = [d for d in rescored if d.score >= s.rerank_threshold]
    filtered.sort(key=lambda d: d.score, reverse=True)
    return filtered[:n]
