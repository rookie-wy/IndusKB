from tests.conftest import FakeLLM


def test_hyde_returns_rewrite(monkeypatch):
    fake = FakeLLM()
    fake.completion = lambda *a, **k: "射出单元压力不稳，可能为油泵磨损或溢流阀卡滞，建议检查系统压力表读数并排查溢流阀。"
    monkeypatch.setattr("agent.services.rag.hyde.get_llm", lambda: fake)
    from agent.services.rag.hyde import hyde_rewrite
    out = hyde_rewrite("AH-850 压力不稳")
    assert "溢流阀" in out


def test_hyde_fallback_on_error(monkeypatch):
    fake = FakeLLM(fail=True)
    monkeypatch.setattr("agent.services.rag.hyde.get_llm", lambda: fake)
    from agent.services.rag.hyde import hyde_rewrite
    assert hyde_rewrite("原始查询") == "原始查询"
