import uuid
from typing import Optional
from ikb.db.repositories.base_repository import BaseRepository
from ikb.models.domain.fault_record import FaultRecord

class FaultRecordRepository(BaseRepository):
    def insert(self, record: FaultRecord) -> str:
        if not record.id:
            record.id = str(uuid.uuid4())
        query = """
            INSERT INTO fault_records (id, tenant_id, device_id, fault_code, symptoms, diagnosis, solution, parts_used, engineer_id, status, is_quick_shared)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        """
        self._execute(query, (
            record.id, self.tenant_id, record.device_id, record.fault_code, record.symptoms,
            record.diagnosis, record.solution, self._json_serialize(record.parts_used),
            record.engineer_id, record.status, record.is_quick_shared
        ))
        return record.id

    def find_by_id(self, record_id: str) -> Optional[FaultRecord]:
        query = "SELECT * FROM fault_records WHERE id=%s AND tenant_id=%s"
        row = self._fetchone(query, (record_id, self.tenant_id))
        if row:
            # 注意：parts_used 需反序列化
            data = list(row)
            data[7] = self._json_deserialize(data[7])  # parts_used 索引
            return FaultRecord(*data)
        return None

    def find_by_device(self, device_id: str) -> list[FaultRecord]:
        query = "SELECT * FROM fault_records WHERE tenant_id=%s AND device_id=%s ORDER BY created_at DESC"
        rows = self._fetchall(query, (self.tenant_id, device_id))
        records = []
        for row in rows:
            data = list(row)
            data[7] = self._json_deserialize(data[7])
            records.append(FaultRecord(*data))
        return records

    def update_status(self, record_id: str, status: str):
        query = "UPDATE fault_records SET status=%s WHERE id=%s AND tenant_id=%s"
        self._execute(query, (status, record_id, self.tenant_id))

    def update_quick_shared(self, record_id: str):
        query = "UPDATE fault_records SET is_quick_shared=true WHERE id=%s AND tenant_id=%s"
        self._execute(query, (record_id, self.tenant_id))