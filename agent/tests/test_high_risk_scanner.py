from agent.services.safety.high_risk_scanner import scan_high_risk


def test_no_risk():
    r = scan_high_risk("检查冷却水泵运转状态")
    assert r["is_high_risk"] is False
    assert r["risk_level"] == "none"


def test_single_keyword():
    r = scan_high_risk("应急情况下可短接端子")
    assert r["is_high_risk"] is True
    assert r["keywords"] == ["短接"]


def test_multiple_keywords_sorted():
    r = scan_high_risk("先旁路传感器，再带电操作，必要时屏蔽报警")
    assert r["is_high_risk"] is True
    assert set(r["keywords"]) == {"旁路", "带电操作", "屏蔽报警"}


def test_empty_text():
    assert scan_high_risk("")["is_high_risk"] is False
