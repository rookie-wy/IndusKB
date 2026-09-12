import uuid
from ikb.db.repositories.fault_record_repository import FaultRecordRepository
from ikb.db.repositories.document_repository import DocumentRepository
from ikb.db.session import get_db
from ikb.models.domain.document import Document
from ikb.services.ingestion.chunking import chunk_text
from ikb.services.ingestion.vectorizer import vectorize_chunks
from ikb.infrastructure.redis_client import get_redis
import logging

logger = logging.getLogger(__name__)

def quick_share_case(tenant_id: str, fault_record_id: str, summary: str):
    with get_db() as conn:
        fault_repo = FaultRecordRepository(conn)
        record = fault_repo.find_by_id(fault_record_id)
        if not record:
            raise ValueError("Fault record not found")

        # 拼接用于向量化的文本
        full_text = f"症状：{record.symptoms}\n诊断：{record.diagnosis}\n解决方案：{record.solution}\n总结：{summary}"

        # 创建临时文档记录
        doc_repo = DocumentRepository(conn)
        doc = Document(
            id=str(uuid.uuid4()),
            tenant_id=tenant_id,
            title=f"临时案例-{record.fault_code or '无代码'}",
            file_url=None,
            doc_type='tmp_case',
            status='active',
            version=1,
            content_hash=str(uuid.uuid4())  # 临时案例哈希用uuid避免重复检测
        )
        doc_repo.insert(doc)

        # 分块与向量化
        chunks = chunk_text(full_text)
        # 向量化时传入自定义metadata，带上权重信息
        vectorize_chunks_with_weight(chunks, tenant_id, doc.id, weight=0.5)

        # 更新故障记录标记为快速分享
        fault_repo.update_quick_shared(fault_record_id)

        # 初始化查看计数器（24小时过期）
        redis = get_redis()
        redis.setex(f"quick_share:views:{doc.id}", 86400, 0)

        return {"case_id": doc.id, "status": "published"}

def increment_view(case_id: str):
    """增加临时案例查看计数，达到阈值时记录通知日志。"""
    redis = get_redis()
    key = f"quick_share:views:{case_id}"
    current = redis.incr(key)
    if current >= 5:
        logger.info(f"临时案例 {case_id} 24小时内被查看 {current} 次，建议优先审核转正。")
        # 真实环境可调用通知服务
    return current

def vectorize_chunks_with_weight(chunks, tenant_id, doc_id, weight=1.0):
    """与普通向量化类似，增加 weight 元数据。"""
    import uuid as uuid_lib
    from ikb.infrastructure.chroma_client import get_collection
    from ikb.infrastructure.models.embedding_client import embed_texts
    from ikb.db.vector_schema import VectorCollectionConfig

    if not chunks:
        return
    collection = get_collection(VectorCollectionConfig.COLLECTION_KNOWLEDGE_CHUNKS)
    embeddings = embed_texts(chunks)
    if embeddings is None:
        raise RuntimeError("Embedding model unavailable")

    ids = [f"{doc_id}_chunk_{i}" for i in range(len(chunks))]
    metadatas = [
        {
            "tenant_id": tenant_id,
            "document_id": doc_id,
            "chunk_type": "tmp_case",
            "weight": weight,
            "language": "zh",
            "page_number": 0
        }
        for _ in chunks
    ]
    collection.add(ids=ids, embeddings=embeddings, documents=chunks, metadatas=metadatas)
    logger.info(f"Quick share case {doc_id} vectorized with {len(chunks)} chunks (weight={weight})")