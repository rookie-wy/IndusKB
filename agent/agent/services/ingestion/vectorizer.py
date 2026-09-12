"""向量化入库：chunks → BGE-M3 → Chroma knowledge_chunks（cosine），并失效 BM25 索引。"""
from __future__ import annotations

from typing import Optional

from agent.core.clients import get_chroma_collection, get_embedding_client
from agent.core.constants import VECTOR_COLLECTION
from agent.core.exceptions import InfrastructureException
from agent.core.logging_config import logger
from agent.services.rag.sparse_retrieval import invalidate_index


def vectorize_chunks(
    chunks: list[str],
    tenant_id: str,
    document_id: str,
    *,
    chunk_type: str = "text",
    language: str = "zh",
    page_number: int = 0,
    weight: Optional[float] = None,
) -> int:
    """写入向量库并返回成功写入的分块数；失败抛 InfrastructureException。"""
    if not chunks:
        return 0
    try:
        vectors = get_embedding_client().embed(chunks)
        collection = get_chroma_collection(VECTOR_COLLECTION)
        ids = [f"{document_id}_chunk_{i}" for i in range(len(chunks))]
        metadatas = [
            {
                "tenant_id": tenant_id,
                "document_id": document_id,
                "chunk_type": chunk_type,
                "language": language,
                "page_number": page_number,
                **({"weight": weight} if weight is not None else {}),
            }
            for _ in chunks
        ]
        collection.upsert(ids=ids, documents=chunks, embeddings=vectors, metadatas=metadatas)
    except InfrastructureException:
        raise
    except Exception as exc:  # noqa: BLE001
        raise InfrastructureException(f"向量化写入失败：{exc}") from exc
    invalidate_index(tenant_id)
    logger.info(
        "向量化完成",
        extra={"extra_fields": {"tenant": tenant_id, "document": document_id, "chunks": len(chunks)}},
    )
    return len(chunks)
