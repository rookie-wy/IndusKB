import pytest
from fastapi.testclient import TestClient
from ikb.main import app
from unittest.mock import patch, MagicMock

client = TestClient(app)
headers = {"Authorization": "Bearer mock_token"}

@pytest.fixture(autouse=True)
def override_deps():
    with patch('ikb.api.deps.get_current_user') as mock_user:
        mock_user.return_value = {"user_id": "u1", "tenant_id": "t1", "role": "engineer"}
        yield

def test_quick_share(mock_db_session, mock_redis, mock_chroma):
    with patch('ikb.services.ingestion.quick_share.FaultRecordRepository.find_by_id') as mock_find:
        mock_find.return_value = MagicMock(fault_code="E-107", symptoms="压力不稳", diagnosis="油泵磨损", solution="更换油泵")
        response = client.post("/api/v1/cases/quick_share", json={
            "fault_record_id": "rec-123",
            "summary": "更换油泵后正常"
        }, headers=headers)
    assert response.status_code == 200
    data = response.json()["data"]
    assert "case_id" in data