"""稠密向量检索：BGE-M3 + ChromaDB（cosine 空间，租户过滤）。"""
from __future__ import annotations

from agent.core.clients import get_chroma_collection, get_embedding_client
from agent.core.config import get_settings
from agent.core.constants import VECTOR_COLLECTION
from agent.core.exceptions import InfrastructureException
from agent.core.logging_config import logger
from agent.services.rag.types import RetrievedDoc


def dense_retrieve(query: str, tenant_id: str, top_k: int | None = None) -> list[RetrievedDoc]:
    """对单个租户的知识块做稠密检索，score = 1 - cosine_distance ∈ [0, 2]。"""
    s = get_settings()
    k = top_k or s.rag_top_k
    try:
        collection = get_chroma_collection(VECTOR_COLLECTION)
        vectors = get_embedding_client().embed([query])
        res = collection.query(
            query_embeddings=vectors,
            n_results=min(k, max(collection.count(), 1)),
            where={"tenant_id": tenant_id},
            include=["documents", "metadatas", "distances"],
        )
    except InfrastructureException:
        raise
    except Exception as exc:  # noqa: BLE001
        raise InfrastructureException(f"稠密检索失败：{exc}") from exc

    docs: list[RetrievedDoc] = []
    ids = (res.get("ids") or [[]])[0]
    documents = (res.get("documents") or [[]])[0]
    metadatas = (res.get("metadatas") or [[]])[0]
    distances = (res.get("distances") or [[]])[0]
    for i, cid in enumerate(ids):
        distance = distances[i] if i < len(distances) else 1.0
        docs.append(
            RetrievedDoc.from_chroma(
                cid=cid,
                document=documents[i] if i < len(documents) else "",
                metadata=metadatas[i] if i < len(metadatas) else {},
                score=1.0 - float(distance),
                source="dense",
            )
        )
    if docs:
        logger.info("稠密检索完成", extra={"extra_fields": {"tenant": tenant_id, "hits": len(docs)}})
    return docs
