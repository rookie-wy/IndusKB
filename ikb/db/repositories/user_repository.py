import uuid
from typing import Optional
from ikb.db.repositories.base_repository import BaseRepository
from ikb.models.domain.user import User

class UserRepository(BaseRepository):
    def insert(self, user: User) -> str:
        if not user.id:
            user.id = str(uuid.uuid4())
        query = """
            INSERT INTO users (id, tenant_id, username, password_hash, role)
            VALUES (%s, %s, %s, %s, %s)
        """
        self._execute(query, (user.id, self.tenant_id, user.username, user.password_hash, user.role))
        return user.id

    def find_by_username(self, username: str) -> Optional[User]:
        query = "SELECT id, tenant_id, username, password_hash, role, created_at FROM users WHERE username=%s AND tenant_id=%s"
        row = self._fetchone(query, (username, self.tenant_id))
        if row:
            return User(*row)
        return None

    def find_by_id(self, user_id: str) -> Optional[User]:
        query = "SELECT * FROM users WHERE id=%s AND tenant_id=%s"
        row = self._fetchone(query, (user_id, self.tenant_id))
        if row:
            return User(*row)
        return None