from agent.services.ingestion.chunking import chunk_text


def test_chunk_long_chinese_text():
    text = "故障现象：射出单元压力不稳。\n可能原因：油泵磨损。\n排查步骤：检查溢流阀。\n" * 20
    chunks = chunk_text(text)
    assert len(chunks) > 1
    assert all(len(c) <= 512 + 10 for c in chunks)  # 允许分块器少量溢出


def test_chunk_short_text_single():
    assert chunk_text("短文本") == ["短文本"]


def test_chunk_empty():
    assert chunk_text("") == []
    assert chunk_text("   \n  ") == []
