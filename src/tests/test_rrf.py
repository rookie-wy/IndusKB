from ikb.services.rag.rrf import reciprocal_rank_fusion

def test_fusion():
    dense = [{"document_id": "d1", "chunk": "doc1", "score": 0.9}]
    sparse = [{"document_id": "d2", "chunk": "doc2", "score": 0.7}]
    fused_ids, scores = reciprocal_rank_fusion(dense, sparse)
    assert len(fused_ids) == 2