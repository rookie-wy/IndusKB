"""pytest 公共夹具：环境变量隔离 + 可复用的伪客户端。"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

# 在导入 agent 之前固定测试环境（先确保 agent 包可导入）。
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
# 必须强制覆盖（不能 setdefault）：CI/本机若已注入 INTERNAL_TOKEN（如 ci-token），
# setdefault 会保留外部值，而 test_api_internal 发送的是固定 "test-internal-token"，
# 导致所有带鉴权的内部接口用例 401（CI 上 9 项失败的历史原因）。
os.environ["INTERNAL_TOKEN"] = "test-internal-token"
os.environ["APP_ENV"] = "test"
os.environ["DATA_DIR"] = "./.tmp-agent-data"
os.environ["OPENAI_API_KEY"] = "test-key"


class FakeLLM:
    """按 system 提示词特征返回固定内容的伪 LLM。"""

    def __init__(self, routes: dict[str, str] | None = None, fail: bool = False):
        self.routes = routes or {}
        self.fail = fail
        self.calls: list[dict] = []

    def completion(self, messages, *, temperature=None, max_tokens=None,
                   response_format=None, **kwargs):
        self.calls.append({"messages": messages, "temperature": temperature})
        if self.fail:
            raise RuntimeError("fake llm failure")
        system = messages[0]["content"] if messages else ""
        for key, value in self.routes.items():
            if key in system:
                return value
        return "OK"


class FakeEmbedding:
    def __init__(self, dim: int = 1024):
        self.dim = dim

    def embed(self, texts):
        return [[0.1] * self.dim for _ in texts]


class FakeReranker:
    def __init__(self, scores: list[float] | None = None):
        self.scores = scores or []

    def scores(self, query, docs):
        if self.scores:
            return self.scores[: len(docs)]
        return [0.9] * len(docs)


class FakeChromaCollection:
    def __init__(self, docs: list[dict] | None = None):
        # docs: [{"id","chunk","metadata"}]
        self.docs = docs or []
        self.upserts: list[dict] = []
        self.deletes: list[dict] = []

    def count(self):
        return len(self.docs)

    def get(self, where=None, include=None):
        tenant = (where or {}).get("tenant_id")
        matched = [d for d in self.docs if not tenant or d["metadata"].get("tenant_id") == tenant]
        return {
            "ids": [d["id"] for d in matched],
            "documents": [d["chunk"] for d in matched],
            "metadatas": [d["metadata"] for d in matched],
        }

    def query(self, query_embeddings=None, n_results=10, where=None, include=None):
        tenant = (where or {}).get("tenant_id")
        matched = [d for d in self.docs if not tenant or d["metadata"].get("tenant_id") == tenant]
        matched = matched[:n_results]
        n = len(query_embeddings[0]) if query_embeddings else 1
        return {
            "ids": [d["id"] for d in matched],
            "documents": [d["chunk"] for d in matched],
            "metadatas": [d["metadata"] for d in matched],
            "distances": [[0.2] * len(matched)],
        }

    def upsert(self, ids=None, documents=None, embeddings=None, metadatas=None):
        self.upserts.append({"ids": ids, "documents": documents, "metadatas": metadatas})
        for i, cid in enumerate(ids or []):
            self.docs = [d for d in self.docs if d["id"] != cid]
            self.docs.append({"id": cid, "chunk": documents[i], "metadata": metadatas[i]})

    def delete(self, where=None):
        """支持 {"$and":[{...},{...}]} 与单键过滤，模拟 Chroma 的 where 语义。"""
        self.deletes.append(where or {})
        clauses: list[dict] = []
        if isinstance(where, dict) and "$and" in where:
            clauses = list(where["$and"])
        elif isinstance(where, dict):
            clauses = [where]
        for clause in clauses:
            if not clause:
                continue
            key, value = next(iter(clause.items()))
            self.docs = [d for d in self.docs if d["metadata"].get(key) != value]


class FakeRedis:
    def __init__(self):
        self.store: dict[str, str] = {}
        self.ttls: dict[str, int] = {}

    def setex(self, key, ttl, value):
        self.store[key] = str(value)
        self.ttls[key] = ttl

    def incr(self, key):
        current = int(self.store.get(key, "0")) + 1
        self.store[key] = str(current)
        return current

    def expire(self, key, ttl):
        self.ttls[key] = ttl

    def ping(self):
        return True


@pytest.fixture
def fake_llm():
    return FakeLLM()


@pytest.fixture
def fake_chroma():
    return FakeChromaCollection()


@pytest.fixture
def fake_redis():
    return FakeRedis()


@pytest.fixture
def client():
    """FastAPI TestClient（清空 settings 缓存，保证读取测试环境变量）。"""
    from fastapi.testclient import TestClient

    from agent.api.app import create_app
    from agent.core.config import get_settings

    get_settings.cache_clear()
    return TestClient(create_app())
