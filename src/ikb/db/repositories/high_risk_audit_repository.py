import uuid
from ikb.db.repositories.base_repository import BaseRepository
from ikb.models.domain.high_risk_audit import HighRiskAudit

class HighRiskAuditRepository(BaseRepository):
    def insert(self, audit: HighRiskAudit) -> str:
        if not audit.id:
            audit.id = str(uuid.uuid4())
        query = """
            INSERT INTO high_risk_audit (id, tenant_id, user_id, session_id, trace_id, risk_description, original_suggestion, user_comment)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
        """
        self._execute(query, (audit.id, self.tenant_id, audit.user_id, audit.session_id, audit.trace_id,
                             audit.risk_description, audit.original_suggestion, audit.user_comment))
        return audit.id

    def list_by_session(self, session_id: str) -> list[HighRiskAudit]:
        query = "SELECT * FROM high_risk_audit WHERE tenant_id=%s AND session_id=%s"
        rows = self._fetchall(query, (self.tenant_id, session_id))
        return [HighRiskAudit(*row) for row in rows]