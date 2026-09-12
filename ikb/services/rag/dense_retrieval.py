from ikb.infrastructure.chroma_client import get_collection
from ikb.infrastructure.models.embedding_client import embed_texts
from ikb.core.constants import DEFAULT_RAG_TOP_K
from ikb.db.vector_schema import VectorCollectionConfig
import logging

logger = logging.getLogger(__name__)

def dense_retrieve(query_text: str, tenant_id: str, top_k=DEFAULT_RAG_TOP_K) -> list:
    """使用稠密向量检索知识库分块。"""
    embedding = embed_texts([query_text])
    if not embedding:
        logger.warning("Embedding failed, return empty")
        return []
    query_vec = embedding[0]
    collection = get_collection(VectorCollectionConfig.COLLECTION_KNOWLEDGE_CHUNKS)
    results = collection.query(
        query_embeddings=[query_vec],
        n_results=top_k,
        where={"tenant_id": tenant_id},
        include=["documents", "metadatas", "distances"]
    )
    docs = []
    for doc, meta, dist in zip(results['documents'][0], results['metadatas'][0], results['distances'][0]):
        docs.append({
            "document_id": meta.get("document_id", ""),
            "chunk": doc,
            "score": 1 - dist,  # 转换为相似度
            "metadata": meta
        })
    return docs