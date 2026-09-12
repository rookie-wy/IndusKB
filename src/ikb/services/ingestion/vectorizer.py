import uuid
from ikb.infrastructure.chroma_client import get_collection
from ikb.infrastructure.models.embedding_client import embed_texts
from ikb.db.vector_schema import VectorCollectionConfig
import logging

logger = logging.getLogger(__name__)

def vectorize_chunks(chunks: list[str], tenant_id: str, document_id: str):
    """将文本块向量化并存入 ChromaDB 的 knowledge_chunks 集合。"""
    if not chunks:
        return

    collection = get_collection(VectorCollectionConfig.COLLECTION_KNOWLEDGE_CHUNKS)
    embeddings = embed_texts(chunks)
    if embeddings is None:
        raise RuntimeError("Embedding model unavailable")

    ids = [f"{document_id}_chunk_{i}" for i in range(len(chunks))]
    metadatas = [
        {
            "tenant_id": tenant_id,
            "document_id": document_id,
            "chunk_type": "text",
            "language": "zh",  # 可从解析时检测
            "page_number": 0    # 可后续增强
        }
        for _ in chunks
    ]

    collection.add(
        ids=ids,
        embeddings=embeddings,
        documents=chunks,
        metadatas=metadatas
    )
    logger.info(f"Vectorized {len(chunks)} chunks for document {document_id}")