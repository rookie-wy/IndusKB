def reciprocal_rank_fusion(dense_results, sparse_results, k=60):
    """合并稠密和稀疏搜索结果，按 RRF 分数排序。"""
    scores = {}
    for rank, item in enumerate(dense_results):
        doc_id = item.get("document_id") + "_" + item.get("chunk", "")[:50]  # 简单标识
        scores[doc_id] = scores.get(doc_id, 0) + 1 / (k + rank)
    for rank, item in enumerate(sparse_results):
        doc_id = item.get("document_id", "sparse") + "_" + item.get("chunk", "")[:50]
        scores[doc_id] = scores.get(doc_id, 0) + 1 / (k + rank)
    # 按分数降序排序，返回文档标识列表
    sorted_ids = sorted(scores, key=scores.get, reverse=True)
    return sorted_ids, scores