"""检索结果共享类型。"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, Optional


@dataclass
class RetrievedDoc:
    id: str                       # Chroma 向量 id，形如 {document_id}_chunk_{i}
    chunk: str
    metadata: Dict[str, Any] = field(default_factory=dict)
    score: float = 0.0            # 稠密: 1-cosine距离；稀疏: BM25 分；重排: cross-encoder 分
    source: str = ""              # dense / sparse / fused

    @classmethod
    def from_chroma(cls, cid: str, document: str, metadata: Optional[dict], score: float,
                    source: str) -> "RetrievedDoc":
        return cls(id=cid, chunk=document or "", metadata=metadata or {}, score=score, source=source)
