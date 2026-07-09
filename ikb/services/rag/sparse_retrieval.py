from rank_bm25 import BM25Okapi
from ikb.infrastructure.chroma_client import get_collection
from ikb.db.vector_schema import VectorCollectionConfig
import logging

logger = logging.getLogger(__name__)

# 简单内存缓存索引，生产环境应定期更新
_bm25_index = None
_bm25_docs = []

def _build_index(tenant_id: str):
    """从 ChromaDB 加载当前租户的所有分块，构建 BM25 索引。"""
    global _bm25_index, _bm25_docs
    collection = get_collection(VectorCollectionConfig.COLLECTION_KNOWLEDGE_CHUNKS)
    # 获取所有文档（注意：数据量大时需分页，这里仅加载少量演示）
    results = collection.get(where={"tenant_id": tenant_id}, include=["documents", "metadatas"])
    _bm25_docs = results.get("documents", [])
    if not _bm25_docs:
        _bm25_index = None
        return
    tokenized_docs = [doc.split() for doc in _bm25_docs]
    _bm25_index = BM25Okapi(tokenized_docs)
    logger.info(f"BM25 index built with {len(_bm25_docs)} documents")

def sparse_retrieve(query: str, tenant_id: str, top_k=30) -> list:
    """使用 BM25 进行稀疏检索，返回文档索引及分数。"""
    global _bm25_index
    if _bm25_index is None:
        _build_index(tenant_id)
    if _bm25_index is None:
        return []
    tokenized_query = query.split()
    scores = _bm25_index.get_scores(tokenized_query)
    # 获取 top_k 索引
    indices = sorted(range(len(scores)), key=lambda i: scores[i], reverse=True)[:top_k]
    results = []
    for idx in indices:
        results.append({
            "chunk": _bm25_docs[idx],
            "score": float(scores[idx])
        })
    return results