from agent.services.diagnosis.synthesizer import synthesize_diagnosis


def test_synthesize_llm_success(monkeypatch):
    import json

    payload = {
        "summary": "油泵磨损导致压力不稳",
        "possible_causes": [{"cause": "油泵磨损", "probability": "高",
                             "steps": ["检查油泵出油口压力", "拆检油泵叶片"]}],
        "spare_parts": ["油泵总成 AH850-P01"],
        "references": ["手册P3-22"],
    }

    class Fake:
        def completion(self, *a, **k):
            return json.dumps(payload, ensure_ascii=False)

    monkeypatch.setattr("agent.services.diagnosis.synthesizer.get_llm", lambda: Fake())
    report = synthesize_diagnosis("压力不稳", "油泵磨损相关上下文")
    assert report["summary"].startswith("油泵磨损")
    assert report["possible_causes"][0]["cause"] == "油泵磨损"
    assert report["steps"] == ["检查油泵出油口压力", "拆检油泵叶片"]
    assert report["spare_parts"] == ["油泵总成 AH850-P01"]


def test_synthesize_fallback_when_llm_down(monkeypatch):
    class Dead:
        def completion(self, *a, **k):
            raise RuntimeError("llm down")

    monkeypatch.setattr("agent.services.diagnosis.synthesizer.get_llm", lambda: Dead())
    context = ("检查溢流阀设定压力\n更换油泵\n详见手册P3-22\n可能原因：油泵磨损")
    report = synthesize_diagnosis("AH-850 压力不稳", context)
    assert "summary" in report and "possible_causes" in report
    assert any("溢流阀" in s for s in report["steps"])
    assert report["references"] == ["详见手册P3-22"]


def test_synthesize_fallback_rejects_empty_causes(monkeypatch):
    class Empty:
        def completion(self, *a, **k):
            return '{"summary":"s","possible_causes":[],"spare_parts":[],"references":[]}'

    monkeypatch.setattr("agent.services.diagnosis.synthesizer.get_llm", lambda: Empty())
    report = synthesize_diagnosis("q", "第一行上下文\n第二步操作")
    assert report["possible_causes"], "空原因应触发启发式兜底"
