from types import SimpleNamespace

from agent.services.rag.self_rag import is_sufficient_reply, self_rag_check


def test_affirmative_variants():
    for text in ["是", "是的", "是。", "YES", "yes,", "True"]:
        assert is_sufficient_reply(text) is True


def test_negative():
    for text in ["否", "否，信息不足", "no", "not sufficient"]:
        assert is_sufficient_reply(text) is False


def test_empty_is_negative():
    assert is_sufficient_reply("") is False


def test_self_rag_check_with_docs(monkeypatch):
    fake = SimpleNamespace(chunk="液压压力不稳的排查：检查溢流阀与油泵。")
    monkeypatch.setattr("agent.services.rag.self_rag.get_llm",
                        lambda: SimpleNamespace(completion=lambda *a, **k: "是"))
    assert self_rag_check("压力不稳", [fake]) is True


def test_self_rag_check_llm_failure_defaults_true(monkeypatch):
    fake = SimpleNamespace(chunk="x")

    def boom(*a, **k):
        raise RuntimeError("down")

    monkeypatch.setattr("agent.services.rag.self_rag.get_llm",
                        lambda: SimpleNamespace(completion=boom))
    assert self_rag_check("q", [fake]) is True


def test_self_rag_check_no_docs():
    assert self_rag_check("q", []) is False
