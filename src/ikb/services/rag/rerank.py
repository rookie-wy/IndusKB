from ikb.infrastructure.models.reranker_client import rerank as rerank_model
from ikb.core.constants import DEFAULT_RERANK_THRESHOLD
import logging

logger = logging.getLogger(__name__)

def rerank_documents(query: str, chunks: list[str], top_n=10) -> list:
    """使用 Cross-Encoder 对文档列表进行精排，返回分数和原文档。"""
    if not chunks:
        return []
    scores = rerank_model(query, chunks)
    # 组合分数和文本，过滤低分
    results = [(chunk, score) for chunk, score in zip(chunks, scores) if score >= DEFAULT_RERANK_THRESHOLD]
    results.sort(key=lambda x: x[1], reverse=True)
    return results[:top_n]