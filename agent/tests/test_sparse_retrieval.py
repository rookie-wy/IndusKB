from agent.services.rag.sparse_retrieval import (
    _INDEX_CACHE,
    invalidate_index,
    sparse_retrieve,
    tokenize,
)
from agent.services.rag.types import RetrievedDoc


DOCS = [
    {"id": "doc1_chunk_0", "chunk": "液压系统压力不稳的排查步骤：检查溢流阀、油泵磨损情况", "metadata": {"tenant_id": "t1"}},
    {"id": "doc1_chunk_1", "chunk": "电气柜散热风扇停转会导致驱动器过热报警", "metadata": {"tenant_id": "t1"}},
    {"id": "doc2_chunk_0", "chunk": "租户二的私有文档：内部伺服参数调整方法", "metadata": {"tenant_id": "t2"}},
]


def test_tokenize_chinese():
    tokens = tokenize("射出单元压力不稳")
    assert "压力" in tokens and "单元" in tokens
    assert "溢流阀" in tokenize("溢流阀卡滞")


def test_sparse_retrieval_tenant_isolation(monkeypatch, fake_chroma):
    fake_chroma.docs = DOCS
    monkeypatch.setattr("agent.services.rag.sparse_retrieval.get_chroma_collection", lambda *a, **k: fake_chroma)
    invalidate_index()
    results_t1 = sparse_retrieve("压力不稳 溢流阀", "t1", top_k=5)
    assert results_t1, "租户 t1 应有命中"
    assert all(r.metadata.get("tenant_id") == "t1" for r in results_t1)

    results_t2 = sparse_retrieve("伺服参数", "t2", top_k=5)
    assert all(r.metadata.get("tenant_id") == "t2" for r in results_t2)

    # t1 的索引不可用于 t2 查询（分词不同但绝无 t1 文档混入）
    results_t2b = sparse_retrieve("压力", "t2", top_k=10)
    assert all(r.id != "doc1_chunk_0" for r in results_t2b)
    invalidate_index()


def test_sparse_retrieval_ranks_relevant_first(monkeypatch, fake_chroma):
    fake_chroma.docs = DOCS
    monkeypatch.setattr("agent.services.rag.sparse_retrieval.get_chroma_collection", lambda *a, **k: fake_chroma)
    invalidate_index("t1")
    results = sparse_retrieve("压力不稳", "t1", top_k=5)
    assert results[0].id == "doc1_chunk_0"
    assert results[0].score > 0
    invalidate_index("t1")


def test_cache_rebuild_after_invalidation(monkeypatch, fake_chroma):
    fake_chroma.docs = DOCS
    monkeypatch.setattr("agent.services.rag.sparse_retrieval.get_chroma_collection", lambda *a, **k: fake_chroma)
    invalidate_index()
    sparse_retrieve("压力", "t1")
    assert "t1" in _INDEX_CACHE
    fake_chroma.docs.append({"id": "doc3_chunk_0", "chunk": "新增冷却水泵故障案例", "metadata": {"tenant_id": "t1"}})
    invalidate_index("t1")
    results = sparse_retrieve("冷却水泵", "t1", top_k=5)
    assert any(r.id == "doc3_chunk_0" for r in results)
    invalidate_index()
