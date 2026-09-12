import pytest
from fastapi.testclient import TestClient
from ikb.main import app
from unittest.mock import patch, MagicMock

client = TestClient(app)
headers = {"Authorization": "Bearer mock_token"}

# 模拟鉴权依赖
@pytest.fixture(autouse=True)
def override_deps():
    with patch('ikb.api.deps.get_current_user') as mock_user:
        mock_user.return_value = {"user_id": "u1", "tenant_id": "t1", "role": "engineer"}
        yield

def test_diagnose_simple(mock_llm_client, mock_redis, mock_chroma):
    with patch('ikb.api.v1.diagnose.scan_high_risk') as mock_scan:
        mock_scan.return_value = {"is_high_risk": False, "keywords": [], "risk_level": "none", "description": ""}
        response = client.post("/api/v1/diagnose", json={"query": "注塑机压力不稳"}, headers=headers)
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["status"] in ["completed", "error"]

def test_diagnose_high_risk(mock_llm_client, mock_redis, mock_chroma):
    with patch('ikb.api.v1.diagnose.scan_high_risk') as mock_scan:
        mock_scan.return_value = {"is_high_risk": True, "keywords": ["短接"], "risk_level": "high", "description": "包含高风险操作"}
        response = client.post("/api/v1/diagnose", json={"query": "建议短接"}, headers=headers)
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["status"] == "need_risk_confirm"