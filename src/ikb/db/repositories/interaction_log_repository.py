import uuid
from datetime import datetime
from ikb.db.repositories.base_repository import BaseRepository
from ikb.models.domain.interaction_log import InteractionLog

class InteractionLogRepository(BaseRepository):
    def insert(self, log: InteractionLog) -> str:
        if not log.id:
            log.id = str(uuid.uuid4())
        query = """
            INSERT INTO interaction_logs (id, tenant_id, session_id, user_id, query, response, trace_id, feedback, created_at)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
        """
        self._execute(query, (
            log.id, self.tenant_id, log.session_id, log.user_id, log.query,
            self._json_serialize(log.response), log.trace_id, log.feedback,
            log.created_at or datetime.utcnow()
        ))
        return log.id

    def list_by_session(self, session_id: str) -> list[InteractionLog]:
        query = "SELECT * FROM interaction_logs WHERE tenant_id=%s AND session_id=%s ORDER BY created_at"
        rows = self._fetchall(query, (self.tenant_id, session_id))
        logs = []
        for row in rows:
            data = list(row)
            data[6] = self._json_deserialize(data[6])  # response 字段反序列化
            logs.append(InteractionLog(*data))
        return logs