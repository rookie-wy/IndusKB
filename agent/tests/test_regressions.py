"""本轮修复的回归测试：上下文上限、重排降级、向量重入库清理、直答报告形状、
实体缺字段容忍、实体失败短路、内部鉴权信封。

每个用例都对应一个已修复的缺陷，注释写明修复前的错误行为。
"""
from __future__ import annotations

import pytest

from agent.services.rag.context_builder import build_context
from agent.services.rag.types import RetrievedDoc

# ---------------------------------------------------------------------------
# 上下文上限
# ---------------------------------------------------------------------------


def test_context_respects_limit_for_single_oversized_chunk():
    """修复前：首个分块自身超限时因 `parts` 为空而整体放行，实际上限失效。"""
    docs = [RetrievedDoc(id="c1", chunk="甲" * 8000)]
    ctx = build_context(docs, max_chars=3000)
    assert len(ctx) <= 3000, f"单个超长分块也必须被截断，实际 {len(ctx)}"


def test_context_accumulates_until_limit():
    docs = [RetrievedDoc(id=f"c{i}", chunk="乙" * 700) for i in range(5)]
    ctx = build_context(docs, max_chars=2000)
    assert len(ctx) <= 2000
    assert len(ctx.splitlines()) >= 2  # 至少拼入了多个片段


def test_context_not_inflated_by_boundary_chunk():
    """边界：正好等于上限时应原样保留，不丢内容也不超限。"""
    docs = [RetrievedDoc(id="c1", chunk="丙" * 2999)]
    ctx = build_context(docs, max_chars=3000)
    assert ctx == "丙" * 2999


def test_context_zero_limit_returns_empty():
    assert build_context([RetrievedDoc(id="c1", chunk="x")], max_chars=0) == ""


# ---------------------------------------------------------------------------
# 重排降级
# ---------------------------------------------------------------------------


def test_rerank_degrades_when_model_unavailable(monkeypatch):
    """修复前：重排模型加载失败会让整个 RAG 链路抛异常、诊断直接失败。"""
    import agent.services.rag.rerank as rerank_mod

    def boom():
        raise RuntimeError("FlagReranker not installed")

    monkeypatch.setattr(rerank_mod, "get_reranker_client", boom)
    docs = [
        RetrievedDoc(id="a", chunk="内容A", score=0.3),
        RetrievedDoc(id="b", chunk="内容B", score=0.9),
    ]
    out = rerank_mod.rerank_documents("压力不稳", docs)
    assert [d.id for d in out] == ["b", "a"], "降级时应保留前序得分顺序"
    assert all(d.source == "rerank-skipped" for d in out)
    assert out[0].score == pytest.approx(0.9)


def test_rerank_filters_by_threshold_when_available(monkeypatch):
    import agent.services.rag.rerank as rerank_mod

    class R:
        def scores(self, query, chunks):
            return [0.9, 0.1, 0.7]

    monkeypatch.setattr(rerank_mod, "get_reranker_client", lambda: R())
    docs = [RetrievedDoc(id=str(i), chunk=f"c{i}", score=0.1) for i in range(3)]
    out = rerank_mod.rerank_documents("q", docs)
    assert [d.id for d in out] == ["0", "2"], "低于阈值 0.4 的应被过滤"


def test_rerank_handles_score_count_mismatch(monkeypatch):
    """修复前：分数数量不一致时 zip 静默截断，文档被无声丢弃。"""
    import agent.services.rag.rerank as rerank_mod

    class R:
        def scores(self, query, chunks):
            return [0.9]

    monkeypatch.setattr(rerank_mod, "get_reranker_client", lambda: R())
    docs = [RetrievedDoc(id=str(i), chunk=f"c{i}", score=0.5) for i in range(3)]
    out = rerank_mod.rerank_documents("q", docs)
    assert len(out) == 3, "数量不一致应降级为保留原顺序，而非丢弃文档"


# ---------------------------------------------------------------------------
# 向量入库：重新入库需清理旧分块
# ---------------------------------------------------------------------------


def test_vectorize_deletes_stale_chunks_on_reingest(monkeypatch, fake_chroma):
    """修复前：重传更短的同名文档，旧的高序号分块会残留在向量库中被检索到。"""
    import agent.services.ingestion.vectorizer as vec

    monkeypatch.setattr(vec, "get_chroma_collection", lambda name=None: fake_chroma)
    monkeypatch.setattr(vec, "get_embedding_client", lambda: type("E", (), {
        "embed": staticmethod(lambda texts: [[0.1] * 8 for _ in texts])})())
    monkeypatch.setattr(vec, "invalidate_index", lambda tenant_id=None: None)

    vec.vectorize_chunks(["块1", "块2", "块3", "块4"], "t1", "doc-1")
    assert len([d for d in fake_chroma.docs if d["metadata"]["document_id"] == "doc-1"]) == 4

    vec.vectorize_chunks(["新块1", "新块2"], "t1", "doc-1")
    remaining = [d for d in fake_chroma.docs if d["metadata"]["document_id"] == "doc-1"]
    assert len(remaining) == 2, f"旧分块应被清理，残留 {len(remaining)}"
    assert {d["chunk"] for d in remaining} == {"新块1", "新块2"}


def test_vectorize_batches_large_documents(monkeypatch, fake_chroma):
    """超过 Chroma 单批上限时分批提交，而不是一次超大 upsert。"""
    import agent.services.ingestion.vectorizer as vec

    monkeypatch.setattr(vec, "get_chroma_collection", lambda name=None: fake_chroma)
    monkeypatch.setattr(vec, "get_embedding_client", lambda: type("E", (), {
        "embed": staticmethod(lambda texts: [[0.1] * 8 for _ in texts])})())
    monkeypatch.setattr(vec, "invalidate_index", lambda tenant_id=None: None)

    n = vec._UPSERT_BATCH + 10
    count = vec.vectorize_chunks([f"块{i}" for i in range(n)], "t1", "doc-big")
    assert count == n
    assert len(fake_chroma.upserts) >= 2


# ---------------------------------------------------------------------------
# 直答路径的报告形状
# ---------------------------------------------------------------------------


def test_simple_answer_report_has_summary(monkeypatch):
    """修复前：直答结果只有 answer 没有 summary，前端报告区空白、
    高风险审计的 original_suggestion 退化为整段 JSON。"""
    import agent.nodes.simple_answer as node_mod

    monkeypatch.setattr(node_mod, "generate_simple_answer", lambda q: "请每 500 小时更换液压油。")
    out = node_mod.simple_answer_node({"query": "保养周期", "fault_entity": {"device_model": "AH-850"}})
    result = out["final_result"]
    assert result["summary"] == "请每 500 小时更换液压油。"
    assert result["answer"] == result["summary"]
    assert result["method"] == "simple_qa"
    assert out["status"] == "completed"


# ---------------------------------------------------------------------------
# 实体提取：缺字段容忍 + 失败短路
# ---------------------------------------------------------------------------


def test_entity_missing_optional_fields_is_accepted():
    """修复前：device_model 无默认值，模型漏字段即触发校验失败，
    「设备漏油」这类未提型号的提问会直接让整条诊断报错。"""
    from agent.services.parsing.entity_extractor import FaultEntity

    entity = FaultEntity.model_validate({"symptoms": ["漏油"]})
    assert entity.device_model == "unknown"
    assert entity.normalized_text == ""
    assert entity.symptoms == ["漏油"]


def test_entity_extraction_failure_short_circuits_without_second_llm_call(fake_llm, monkeypatch):
    """修复前：entity_extraction → classify 是无条件边，实体提取已置 error 后
    仍会再发起一次必然失败的 LLM 调用，拉长故障响应并额外触发熔断计数。"""
    import agent.graph as graph_mod

    llm = fake_llm
    monkeypatch.setattr("agent.nodes.entity_extraction.extract_fault_entity",
                        lambda *a, **k: (_ for _ in ()).throw(RuntimeError("no api key")))
    monkeypatch.setattr("agent.services.rag.adaptive.classify_query",
                        lambda _q: llm.calls.append("classify-should-not-run") or "need_retrieval")

    graph_mod.reset_agent_app()
    final = graph_mod.run_diagnosis({
        "query": "AH-850 压力不稳", "tenant_id": "t1", "language": "zh",
        "session_id": "s1", "clarification_round": 0, "max_clarification_rounds": 3,
    })
    graph_mod.reset_agent_app()

    assert final["status"] == "error"
    assert llm.calls == [], "实体提取失败后不应再调用分类 LLM"


# ---------------------------------------------------------------------------
# 内部鉴权：统一信封
# ---------------------------------------------------------------------------


def test_internal_token_failure_uses_envelope(client):
    """修复前：返回 {"detail": "invalid internal token"}，
    Go 侧解析出 code=0 且 message 为空，报错信息无从判断。"""
    resp = client.post("/internal/cases/view", json={"case_id": "c1"},
                       headers={"X-Internal-Token": "wrong-token"})
    assert resp.status_code == 401
    body = resp.json()
    assert body.get("code") == 40100, f"应使用统一错误码，得到 {body}"
    assert body.get("message"), "错误信息不应为空"
    assert "trace_id" in body


def test_request_validation_failure_uses_envelope(client):
    """入参校验失败也必须走统一信封（默认 422 {"detail":[...]} 无法被 Go 侧识别）。"""
    resp = client.post("/internal/diagnose", json={"query": "", "tenant_id": ""},
                       headers={"X-Internal-Token": "test-internal-token"})
    assert resp.status_code == 400
    body = resp.json()
    assert body.get("code") == 40000
    assert body.get("message")


# ---------------------------------------------------------------------------
# Self-RAG 肯定判定
# ---------------------------------------------------------------------------


def test_self_rag_does_not_treat_english_y_words_as_affirmative():
    """修复前：前缀匹配包含裸 "y"，"you are wrong" 会被判为「充分」。"""
    from agent.services.rag.self_rag import is_sufficient_reply

    assert is_sufficient_reply("you are wrong") is False
    assert is_sufficient_reply("y") is True          # 明确的单字母肯定仍应识别
    assert is_sufficient_reply("否，片段与故障无关") is False
    assert is_sufficient_reply("不是") is False
    assert is_sufficient_reply("是的") is True


# ---------------------------------------------------------------------------
# OCR：PaddleOCR 3.x 兼容
# ---------------------------------------------------------------------------


def test_ocr_client_initialises_with_v3_compatible_args(monkeypatch):
    """修复前：固定传 use_angle_cls/use_gpu/show_log，PaddleOCR 3.x 已移除这些参数，
    构造阶段即 TypeError，OCR 通道完全不可用。"""
    import agent.core.clients as clients_mod

    captured: dict = {}

    class FakePaddleOCR:
        def __init__(self, **kwargs):
            captured.update(kwargs)
            if "use_angle_cls" in kwargs or "show_log" in kwargs or "use_gpu" in kwargs:
                raise TypeError("unexpected keyword argument (PaddleOCR 3.x)")

        def predict(self, path):
            return [{"rec_texts": ["液压压力不足", "检查溢流阀"]}]

    monkeypatch.setitem(__import__("sys").modules, "paddleocr",
                        type("m", (), {"PaddleOCR": FakePaddleOCR}))
    ocr = clients_mod.OcrClient()
    assert ocr._api == "v3"
    assert "use_angle_cls" not in captured
    assert ocr.extract("x.png") == "液压压力不足\n检查溢流阀"


def test_ocr_client_falls_back_to_v2_signature(monkeypatch):
    """只有 2.x 可用时仍应可用（保留向后兼容）。"""
    import agent.core.clients as clients_mod

    class FakePaddleOCR:
        def __init__(self, **kwargs):
            if "use_textline_orientation" in kwargs:
                raise TypeError("PaddleOCR 2.x 不识别该参数")

        def ocr(self, path, cls=True):
            # 2.x 真实结构：[page][line][box, (text, score)]
            return [[[[[0, 0], [1, 1]], ("旧版识别文本", 0.99)]]]

    monkeypatch.setitem(__import__("sys").modules, "paddleocr",
                        type("m", (), {"PaddleOCR": FakePaddleOCR}))
    ocr = clients_mod.OcrClient()
    assert ocr._api == "v2"
    assert ocr.extract("x.png") == "旧版识别文本"


# ---------------------------------------------------------------------------
# 结构化输出重试：应携带纠正提示，而非原样重发
# ---------------------------------------------------------------------------


def test_structured_output_retry_passes_correction_hint():
    """修复前：重试使用完全相同的 prompt（temperature=0），几乎必然复现同一份非法输出。"""
    from agent.services.parsing.parser_utils import enforce_structured_output
    from agent.services.parsing.entity_extractor import FaultEntity

    seen: list[str | None] = []

    @enforce_structured_output(FaultEntity, max_retries=2)
    def flaky(retry_hint: str | None = None) -> str:
        seen.append(retry_hint)
        if retry_hint is None:
            return "这不是 JSON"
        return '{"device_model": "AH-850", "symptoms": ["压力不稳"], "normalized_text": "压力不稳"}'

    entity = flaky()
    assert entity.device_model == "AH-850"
    assert seen[0] is None, "首次调用不应带提示"
    assert seen[1] and "JSON" in seen[1], "重试必须携带纠正提示"


def test_structured_output_does_not_retry_llm_configuration_error():
    """修复前：无 API Key / 熔断等配置类错误也会被重试 3 次，
    放大无效调用并掩盖真实原因。"""
    from agent.core.exceptions import LLMException
    from agent.services.parsing.parser_utils import enforce_structured_output
    from agent.services.parsing.entity_extractor import FaultEntity

    calls = {"n": 0}

    @enforce_structured_output(FaultEntity, max_retries=2)
    def broken(retry_hint: str | None = None) -> str:
        calls["n"] += 1
        raise LLMException("缺少 API Key")

    with pytest.raises(LLMException):
        broken()
    assert calls["n"] == 1, "配置类错误必须立即上抛，不应重试"


# ---------------------------------------------------------------------------
# LLM 用量采集（写入 cost_records 的前置环节）
# ---------------------------------------------------------------------------


def test_llm_usage_accumulates_across_calls(monkeypatch):
    """§4.4/ARCHITECTURE §8 要求记录 LLM 调用 Token/耗时。
    此前 cost_records 表无任何写入路径；现在 agent 采集用量并随响应返回。"""
    import agent.core.clients as clients_mod
    from agent.core import usage as usage_mod

    acc = usage_mod.begin_usage()

    class Resp:
        class U:
            prompt_tokens = 100
            completion_tokens = 20

        usage = U()
        choices = [type("C", (), {"message": type("M", (), {"content": "ok"})()})()]

    monkeypatch.setattr(clients_mod.litellm, "completion", lambda **kw: Resp())
    monkeypatch.setattr(clients_mod.litellm, "completion_cost", lambda **kw: 0.0012)

    client = clients_mod.LLMClient.__new__(clients_mod.LLMClient)
    client._model = "deepseek/deepseek-chat"
    client._backups = []
    client._timeout = 5.0
    client._record_usage("deepseek/deepseek-chat", Resp(), 12.3)
    client._record_usage("deepseek/deepseek-chat", Resp(), 8.0)

    assert acc.calls == 2
    assert acc.tokens_prompt == 200
    assert acc.tokens_completion == 40
    assert acc.cost == pytest.approx(0.0024)

    payload = acc.to_dict()
    assert payload["model"] == "deepseek/deepseek-chat"
    assert payload["calls"] == 2 and payload["tokens_prompt"] == 200


def test_usage_record_is_noop_without_accumulator():
    """未开启累计时记录用量不应抛错（如单次工具调用或测试路径）。"""
    from agent.core import usage as usage_mod

    usage_mod._usage_var.set(None)
    usage_mod.record_usage("m", 1, 1, 0.0)  # 不应抛错
    assert usage_mod.current_usage() is None


def test_usage_does_not_break_when_cost_unavailable(monkeypatch):
    """模型单价未收录时 completion_cost 会抛错，用量采集必须降级而非影响主流程。"""
    import agent.core.clients as clients_mod
    from agent.core import usage as usage_mod

    acc = usage_mod.begin_usage()

    class Resp:
        class U:
            prompt_tokens = 5
            completion_tokens = 5

        usage = U()

    def boom(**kwargs):
        raise RuntimeError("model not in cost map")

    monkeypatch.setattr(clients_mod.litellm, "completion_cost", boom)
    client = clients_mod.LLMClient.__new__(clients_mod.LLMClient)
    client._record_usage("unknown/model", Resp(), 1.0)

    assert acc.calls == 1
    assert acc.cost == 0.0
    assert acc.tokens_prompt == 5


def test_diagnose_response_includes_usage(client, monkeypatch):
    """诊断响应必须携带 usage 字段，供网关写入 cost_records。"""
    def fake_run(state):
        state["status"] = "completed"
        state["final_result"] = {"summary": "结论", "method": "rag"}
        return state

    monkeypatch.setattr("agent.api.routes_internal.run_diagnosis", fake_run)
    resp = client.post("/internal/diagnose", json={
        "query": "AH-850 压力不稳", "tenant_id": "t1",
    }, headers={"X-Internal-Token": "test-internal-token"})
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert "usage" in data, "响应应包含 LLM 用量"
    assert set(data["usage"]) >= {"model", "calls", "tokens_prompt", "tokens_completion", "cost"}


