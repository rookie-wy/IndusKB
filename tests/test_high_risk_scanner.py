from ikb.services.safety.high_risk_scanner import scan_high_risk

def test_no_risk():
    res = scan_high_risk("检查油泵压力，正常操作")
    assert not res["is_high_risk"]

def test_detect_high_risk():
    res = scan_high_risk("建议短接安全开关")
    assert res["is_high_risk"]
    assert "短接" in res["keywords"]

def test_multiple_keywords():
    res = scan_high_risk("短接后带电操作，旁路保护")
    assert res["is_high_risk"]
    assert len(res["keywords"]) >= 2