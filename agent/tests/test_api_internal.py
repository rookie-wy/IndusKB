"""内部 API 契约测试：token 鉴权、诊断编排、文档入库、快速分享、健康检查。"""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from agent.api.app import create_app
from agent.core.config import get_settings

TOKEN = "test-internal-token"
HEADERS = {"X-Internal-Token": TOKEN}


@pytest.fixture
def client(monkeypatch):
    get_settings.cache_clear()
    app = create_app()
    return TestClient(app)


def test_diagnose_requires_token(client):
    resp = client.post("/internal/diagnose", json={"query": "q", "tenant_id": "t1"})
    assert resp.status_code == 401
    resp = client.post("/internal/diagnose", json={"query": "q", "tenant_id": "t1"},
                       headers={"X-Internal-Token": "wrong"})
    assert resp.status_code == 401


def test_diagnose_completed_path(client, monkeypatch):
    def fake_run(state):
        state["status"] = "completed"
        state["risk_result"] = {"is_high_risk": False, "risk_level": "none"}
        state["final_result"] = {"summary": "结论", "method": "rag",
                                 "possible_causes": [], "steps": [], "spare_parts": [], "references": []}
        return state

    monkeypatch.setattr("agent.api.routes_internal.run_diagnosis", fake_run)
    resp = client.post("/internal/diagnose", json={
        "query": "AH-850 压力不稳", "tenant_id": "t1", "user_id": "u1",
        "clarification_round": 0,
    }, headers=HEADERS)
    assert resp.status_code == 200
    body = resp.json()
    assert body["code"] == 200
    assert body["data"]["status"] == "completed"
    assert body["data"]["result"]["method"] == "rag"
    assert body["trace_id"]


def test_diagnose_need_clarification(client, monkeypatch):
    def fake_run(state):
        state["status"] = "need_clarification"
        state["need_clarification"] = True
        state["final_result"] = {"method": "clarify", "question": "液压表读数是多少？"}
        return state

    monkeypatch.setattr("agent.api.routes_internal.run_diagnosis", fake_run)
    resp = client.post("/internal/diagnose", json={"query": "q", "tenant_id": "t1"}, headers=HEADERS)
    assert resp.json()["data"]["question"] == "液压表读数是多少？"


def test_documents_ingest(client, monkeypatch):
    monkeypatch.setattr("agent.api.routes_internal.parse_document", lambda path: "内容一。\n内容二。" * 30)
    monkeypatch.setattr("agent.api.routes_internal.vectorize_chunks",
                        lambda chunks, tenant, doc_id, **kw: len(chunks))
    resp = client.post("/internal/documents/ingest", json={
        "tenant_id": "t1", "document_id": "doc-1", "title": "手册", "file_path": "/data/x.pdf",
    }, headers=HEADERS)
    assert resp.status_code == 200
    assert resp.json()["data"]["chunks_count"] > 0
    assert resp.json()["data"]["status"] == "success"


def test_documents_ingest_empty_content(client, monkeypatch):
    monkeypatch.setattr("agent.api.routes_internal.parse_document", lambda path: "")
    resp = client.post("/internal/documents/ingest", json={
        "tenant_id": "t1", "document_id": "doc-2", "file_path": "/x.pdf"}, headers=HEADERS)
    assert resp.status_code == 400
    assert resp.json()["code"] == 40002


def test_quick_share(client, monkeypatch, fake_redis):
    monkeypatch.setattr("agent.api.routes_internal.quick_share_case",
                        lambda tenant, case_id, record, summary: {
                            "case_id": case_id, "chunks_count": 2, "status": "published"})
    resp = client.post("/internal/cases/quick-share", json={
        "tenant_id": "t1", "case_id": "case-1",
        "fault_record": {"id": "r1", "fault_code": "E-107", "symptoms": "压力不稳",
                         "diagnosis": "油泵磨损", "solution": "更换油泵"},
        "summary": "更换油泵后恢复",
    }, headers=HEADERS)
    assert resp.json()["data"]["status"] == "published"


def test_case_view_counter(client, monkeypatch, fake_redis):
    monkeypatch.setattr("agent.services.ingestion.quick_share.get_redis", lambda: fake_redis)
    for i in range(1, 7):
        resp = client.post("/internal/cases/view", json={"case_id": "case-9"}, headers=HEADERS)
        data = resp.json()["data"]
        assert data["views"] == i
        assert data["notify_review"] == (i >= 5)


def test_health_degraded_without_deps(client, monkeypatch):
    def boom():
        raise RuntimeError("down")

    monkeypatch.setattr("agent.api.routes_internal.get_chroma_collection", boom)
    monkeypatch.setattr("agent.api.routes_internal.get_redis", lambda: type("R", (), {"ping": staticmethod(boom)})())
    resp = client.get("/internal/health", headers=HEADERS)
    assert resp.json()["data"]["status"] == "degraded"
