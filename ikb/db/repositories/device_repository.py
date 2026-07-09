import uuid
from typing import Optional
from ikb.db.repositories.base_repository import BaseRepository
from ikb.models.domain.device import Device

class DeviceRepository(BaseRepository):
    def insert(self, device: Device) -> str:
        if not device.id:
            device.id = str(uuid.uuid4())
        query = """
            INSERT INTO devices (id, tenant_id, model, serial_number, subsystem, location)
            VALUES (%s, %s, %s, %s, %s, %s)
        """
        self._execute(query, (device.id, self.tenant_id, device.model, device.serial_number, device.subsystem, device.location))
        return device.id

    def find_by_id(self, device_id: str) -> Optional[Device]:
        query = "SELECT id, tenant_id, model, serial_number, subsystem, location, created_at FROM devices WHERE id=%s AND tenant_id=%s"
        row = self._fetchone(query, (device_id, self.tenant_id))
        if row:
            return Device(*row)
        return None

    def list_by_model(self, model: str) -> list[Device]:
        query = "SELECT * FROM devices WHERE tenant_id=%s AND model=%s"
        rows = self._fetchall(query, (self.tenant_id, model))
        return [Device(*row) for row in rows]