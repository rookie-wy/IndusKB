"""向量化入库：chunks → BGE-M3 → Chroma knowledge_chunks（cosine），并失效 BM25 索引。"""
from __future__ import annotations

from typing import Optional

from agent.core.clients import get_chroma_collection, get_embedding_client
from agent.core.constants import VECTOR_COLLECTION
from agent.core.exceptions import InfrastructureException
from agent.core.logging_config import logger
from agent.services.rag.sparse_retrieval import invalidate_index

# Chroma 单次写入上限（服务端默认 max_batch_size 约 5461），留出余量分批提交。
_UPSERT_BATCH = 512


def _delete_existing(collection, tenant_id: str, document_id: str) -> None:
    """删除该文档的既有向量。

    修复：重传/重新解析同一文档时分块数可能变少（如修正后的手册更短），
    原先只做 upsert，旧的 `{document_id}_chunk_{i}` 中序号超出新分块数的部分会残留，
    导致检索命中已不存在的旧内容（脏数据），且删除文档后无法清理。
    """
    try:
        collection.delete(where={"$and": [{"tenant_id": tenant_id}, {"document_id": document_id}]})
    except TypeError:
        # 兼容不支持 $and 的旧版本：退化为按 document_id 删除（document_id 为 UUID，足够唯一）
        collection.delete(where={"document_id": document_id})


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
        collection = get_chroma_collection(VECTOR_COLLECTION)
        _delete_existing(collection, tenant_id, document_id)

        vectors = get_embedding_client().embed(chunks)
        if len(vectors) != len(chunks):
            raise InfrastructureException(
                f"向量数量与分块数不一致：{len(vectors)} != {len(chunks)}"
            )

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

        for start in range(0, len(chunks), _UPSERT_BATCH):
            end = start + _UPSERT_BATCH
            batch_ids = [f"{document_id}_chunk_{i}" for i in range(start, min(end, len(chunks)))]
            collection.upsert(
                ids=batch_ids,
                documents=chunks[start:end],
                embeddings=vectors[start:end],
                metadatas=metadatas[start:end],
            )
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
