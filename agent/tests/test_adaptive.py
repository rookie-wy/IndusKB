from tests.conftest import FakeLLM


def test_classify_simple_qa(monkeypatch):
    fake = FakeLLM()
    fake.completion = lambda *a, **k: "SIMPLE_QA"
    monkeypatch.setattr("agent.services.rag.adaptive.get_llm", lambda: fake)
    from agent.services.rag.adaptive import classify_query
    assert classify_query("什么是预防性保养？") == "simple_qa"


def test_classify_need_retrieval(monkeypatch):
    fake = FakeLLM()
    fake.completion = lambda *a, **k: "NEED_RETRIEVAL"
    monkeypatch.setattr("agent.services.rag.adaptive.get_llm", lambda: fake)
    from agent.services.rag.adaptive import classify_query
    assert classify_query("AH-850 压力不稳") == "need_retrieval"


def test_classify_fallback_on_error(monkeypatch):
    fake = FakeLLM(fail=True)
    monkeypatch.setattr("agent.services.rag.adaptive.get_llm", lambda: fake)
    from agent.services.rag.adaptive import classify_query
    assert classify_query("q") == "need_retrieval"


def test_simple_answer_generation(monkeypatch):
    fake = FakeLLM()
    fake.completion = lambda *a, **k: "建议每 2000 小时更换液压油。"
    monkeypatch.setattr("agent.services.rag.adaptive.get_llm", lambda: fake)
    from agent.services.rag.adaptive import generate_simple_answer
    assert "液压油" in generate_simple_answer("多久换液压油")
