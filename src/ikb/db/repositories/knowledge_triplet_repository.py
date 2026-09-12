import uuid
from typing import Optional
from ikb.db.repositories.base_repository import BaseRepository
from ikb.models.domain.knowledge_triplet import KnowledgeTriplet

class KnowledgeTripletRepository(BaseRepository):
    def insert(self, triplet: KnowledgeTriplet) -> str:
        if not triplet.id:
            triplet.id = str(uuid.uuid4())
        query = """
            INSERT INTO knowledge_triplets (id, tenant_id, symptom, root_cause, solution, confidence, source_doc_id, status)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
        """
        self._execute(query, (triplet.id, self.tenant_id, triplet.symptom, triplet.root_cause, triplet.solution, triplet.confidence, triplet.source_doc_id, triplet.status))
        return triplet.id

    def find_by_symptom(self, symptom: str) -> list[KnowledgeTriplet]:
        query = "SELECT * FROM knowledge_triplets WHERE tenant_id=%s AND symptom LIKE %s"
        rows = self._fetchall(query, (self.tenant_id, f'%{symptom}%'))
        return [KnowledgeTriplet(*row) for row in rows]