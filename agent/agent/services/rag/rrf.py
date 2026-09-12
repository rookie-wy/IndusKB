"""RRF 融合：对多路检索的 doc_id 排名做 Reciprocal Rank Fusion（k=60，继承 v2.2）。"""
from __future__ import annotations

from typing import List, Sequence, Tuple

from agent.core.constants import RRF_K


def reciprocal_rank_fusion(ranked_lists: Sequence[Sequence[str]], k: int = RRF_K) -> List[Tuple[str, float]]:
    """输入若干按相关性排序的 doc_id 列表，输出 [(doc_id, rrf_score)] 降序。"""
    scores: dict[str, float] = {}
    for ranked in ranked_lists:
        for rank, doc_id in enumerate(ranked):
            scores[doc_id] = scores.get(doc_id, 0.0) + 1.0 / (k + rank + 1)
    return sorted(scores.items(), key=lambda pair: pair[1], reverse=True)
