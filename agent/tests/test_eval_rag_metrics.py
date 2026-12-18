"""RAG 评测纯指标函数单测（不加载模型 / 不调用 LLM）。"""
from __future__ import annotations

import importlib.util
from pathlib import Path

_REPO = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("eval_rag_script", _REPO / "scripts" / "eval_rag.py")
mod = importlib.util.module_from_spec(_spec)
assert _spec and _spec.loader
_spec.loader.exec_module(mod)


def test_doc_id_of():
    assert mod.doc_id_of("im_01_chunk_0") == "im_01"
    assert mod.doc_id_of("cnc_03_chunk_12") == "cnc_03"
    assert mod.doc_id_of("plain") == "plain"


def test_hit_and_mrr():
    ranked = ["x", "im_01", "y"]
    assert mod.hit_at_k(ranked, "im_01", 1) == 0.0
    assert mod.hit_at_k(ranked, "im_01", 3) == 1.0
    assert mod.mrr_at_k(ranked, "im_01", 5) == 0.5
    assert mod.mrr_at_k(["z"], "im_01", 5) == 0.0


def test_aggregate_variant():
    rows = [
        {"hit@1": 1.0, "hit@3": 1.0, "mrr@5": 1.0, "latency_ms": 100.0},
        {"hit@1": 0.0, "hit@3": 1.0, "mrr@5": 0.5, "latency_ms": 300.0},
    ]
    agg = mod.aggregate_variant(rows)
    assert agg["queries"] == 2
    assert agg["hit@1"] == 0.5 and agg["hit@3"] == 1.0 and agg["mrr@5"] == 0.75
    assert agg["avg_latency_ms"] == 200.0
    assert mod.aggregate_variant([])["hit@1"] == 0.0
