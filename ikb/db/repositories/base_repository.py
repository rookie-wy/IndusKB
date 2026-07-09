import json
from ikb.core.context import tenant_id_var

class BaseRepository:
    def __init__(self, conn):
        self.conn = conn
        self.cursor = conn.cursor()

    @property
    def tenant_id(self):
        return tenant_id_var.get()

    def _execute(self, query, params=None):
        self.cursor.execute(query, params)

    def _fetchone(self, query, params=None):
        self._execute(query, params)
        return self.cursor.fetchone()

    def _fetchall(self, query, params=None):
        self._execute(query, params)
        return self.cursor.fetchall()

    @staticmethod
    def _json_serialize(obj):
        return json.dumps(obj, default=str) if obj else None

    @staticmethod
    def _json_deserialize(data):
        if isinstance(data, str):
            return json.loads(data)
        return data if data else {}