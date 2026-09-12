from agent.services.rag.rrf import reciprocal_rank_fusion


def test_rrf_merges_two_lists():
    result = reciprocal_rank_fusion([["a", "b", "c"], ["b", "d"]])
    ids = [r[0] for r in result]
    assert set(ids) == {"a", "b", "c", "d"}
    # b 在两路均靠前，应排第一
    assert ids[0] == "b"


def test_rrf_scores_follow_rank_order():
    result = reciprocal_rank_fusion([["a", "b"], ["a", "b"]], k=60)
    score_a, score_b = dict(result)["a"], dict(result)["b"]
    assert score_a > score_b
    assert abs(score_a - 2 * (1 / 61)) < 1e-9


def test_rrf_empty():
    assert reciprocal_rank_fusion([]) == []
