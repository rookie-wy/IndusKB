import json

import pytest

from agent.core.exceptions import ValidationException
from agent.services.parsing.entity_extractor import extract_fault_entity


def _patch_llm(monkeypatch, reply: str, fail: bool = False):
    from tests.conftest import FakeLLM

    fake = FakeLLM(fail=fail)
    fake.completion = lambda *a, **k: reply
    monkeypatch.setattr("agent.services.parsing.entity_extractor.get_llm", lambda: fake)
    return fake


def test_extract_valid(monkeypatch):
    reply = json.dumps({
        "device_model": "AH-850",
        "part_name": "油泵",
        "fault_code": "E-107",
        "symptoms": ["压力不稳"],
        "normalized_text": "注塑机AH-850射出单元压力不稳",
    })
    _patch_llm(monkeypatch, reply)
    entity = extract_fault_entity("AH-850 pressure unstable")
    assert entity.device_model == "AH-850"
    assert entity.fault_code == "E-107"
    assert entity.symptoms == ["压力不稳"]


def test_extract_with_code_fence(monkeypatch):
    reply = "```json\n" + json.dumps({
        "device_model": "AH-850", "part_name": None, "fault_code": None,
        "symptoms": [], "normalized_text": "压力不稳"}) + "\n```"
    _patch_llm(monkeypatch, reply)
    assert extract_fault_entity("q").normalized_text == "压力不稳"


def test_extract_invalid_json_retries_then_raises(monkeypatch):
    calls = []

    def flaky(*a, **k):
        calls.append(1)
        return "not-json"

    fake = _patch_llm(monkeypatch, "ignored")
    fake.completion = flaky
    with pytest.raises(ValidationException):
        extract_fault_entity("q")
    assert len(calls) == 3  # 1 次初始 + 2 次重试
