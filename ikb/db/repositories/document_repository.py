import uuid
from typing import Optional
from ikb.db.repositories.base_repository import BaseRepository
from ikb.models.domain.document import Document

class DocumentRepository(BaseRepository):
    def insert(self, doc: Document) -> str:
        if not doc.id:
            doc.id = str(uuid.uuid4())
        query = """
            INSERT INTO documents (id, tenant_id, title, file_url, doc_type, status, version, content_hash)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
        """
        self._execute(query, (doc.id, self.tenant_id, doc.title, doc.file_url, doc.doc_type, doc.status, doc.version, doc.content_hash))
        return doc.id

    def find_by_id(self, doc_id: str) -> Optional[Document]:
        query = "SELECT * FROM documents WHERE id=%s AND tenant_id=%s"
        row = self._fetchone(query, (doc_id, self.tenant_id))
        if row:
            return Document(*row)
        return None

    def find_by_hash(self, content_hash: str) -> Optional[Document]:
        query = "SELECT * FROM documents WHERE tenant_id=%s AND content_hash=%s LIMIT 1"
        row = self._fetchone(query, (self.tenant_id, content_hash))
        if row:
            return Document(*row)
        return None

    def list_by_type(self, doc_type: str) -> list[Document]:
        query = "SELECT * FROM documents WHERE tenant_id=%s AND doc_type=%s ORDER BY created_at DESC"
        rows = self._fetchall(query, (self.tenant_id, doc_type))
        return [Document(*row) for row in rows]