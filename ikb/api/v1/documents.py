import os
import hashlib
import uuid
from fastapi import APIRouter, UploadFile, File, Depends, Request
from ikb.api.deps import get_current_user
from ikb.core.response import APIResponse, success
from ikb.db.repositories.document_repository import DocumentRepository
from ikb.db.session import get_db
from ikb.models.domain.document import Document
from ikb.services.ingestion.doc_parser import parse_document
from ikb.services.ingestion.chunking import chunk_text
from ikb.services.ingestion.vectorizer import vectorize_chunks
import logging

logger = logging.getLogger(__name__)
router = APIRouter()

@router.post("/documents/upload", response_model=APIResponse)
async def upload_document(
    file: UploadFile = File(...),
    request: Request = None,
    user=Depends(get_current_user)
):
    tenant_id = request.state.tenant_id
    # 保存临时文件
    suffix = os.path.splitext(file.filename)[1].lower()
    tmp_path = f"/tmp/{uuid.uuid4()}{suffix}"
    with open(tmp_path, "wb") as f:
        content = await file.read()
        f.write(content)

    # 计算内容哈希
    content_hash = hashlib.sha256(content).hexdigest()

    # 检查是否已存在
    with get_db() as conn:
        doc_repo = DocumentRepository(conn)
        existing = doc_repo.find_by_hash(content_hash)
        if existing:
            os.remove(tmp_path)
            return success(data=DocumentUploadResponse(
                document_id=existing.id,
                title=existing.title,
                chunks_count=0,  # 已存在，未重新分块
                status="duplicate"
            ).dict())

        # 解析文档
        try:
            full_text = await parse_document(tmp_path, suffix)
        except Exception as e:
            os.remove(tmp_path)
            logger.error(f"Document parse failed: {e}")
            return success(data={"error": str(e)})

        # 分块
        chunks = chunk_text(full_text)

        # 存入文档表
        doc = Document(
            id=str(uuid.uuid4()),
            tenant_id=tenant_id,
            title=file.filename,
            file_url=None,  # 暂时不存文件路径
            doc_type='manual',  # 可根据需求扩展判断逻辑
            content_hash=content_hash,
        )
        doc_repo.insert(doc)

        # 向量化并存储
        try:
            vectorize_chunks(chunks, tenant_id, doc.id)
        except Exception as e:
            logger.error(f"Vectorization failed: {e}")
            # 即使向量化失败也保存文档，返回部分成功状态
            os.remove(tmp_path)
            return success(data=DocumentUploadResponse(
                document_id=doc.id,
                title=doc.title,
                chunks_count=0,
                status="vectorization_failed"
            ).dict())

    os.remove(tmp_path)
    return success(data=DocumentUploadResponse(
        document_id=doc.id,
        title=doc.title,
        chunks_count=len(chunks),
        status="success"
    ).dict())