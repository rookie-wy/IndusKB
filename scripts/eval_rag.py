#!/usr/bin/env python
"""IndusKB RAG 检索评测与分阶段消融（离线语料）。

对固定语料（16 段工业设备手册片段，见 `scripts/eval_data/rag_corpus.json`）与 20 条问题
（16 条可回答 + 4 条领域外，见 `rag_queries.json`）逐阶段对比：

    sparse_bm25      仅 BM25（jieba 中文分词）
    dense            仅 BGE-M3 稠密检索
    dense_hyde       HyDE 改写 + BGE-M3 稠密检索（需 LLM）
    hybrid_rrf       稠密 + 稀疏 + RRF 融合（不重排）
    hybrid_rerank    混合召回 + bge-reranker-v2-m3 Cross-Encoder 重排（走真实阈值/截断）

以及 Self-RAG 闸门（16 条可回答是否判充分、4 条领域外是否判不足）与一次真实 LLM 的
全链路诊断（`run_diagnosis`，需 LLM Key），用于验证 LLM happy-path 可用。

用法（模型权重与密钥不入库，通过环境变量给出）：

    set EMBEDDING_MODEL_PATH=D:/models/bge-m3
    set RERANKER_MODEL_PATH=D:/models/bge-reranker-v2-m3
    set DEEPSEEK_API_KEY=sk-xxx
    ..\\.venv311\\Scripts\\python.exe scripts\\eval_rag.py
    ..\\.venv311\\Scripts\\python.exe scripts\\eval_rag.py --no-llm   # 只跑不依赖 LLM 的检索阶段
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

ROOT = Path(__file__).resolve().parent.parent
AGENT_DIR = ROOT / "agent"
if str(AGENT_DIR) not in sys.path:
    sys.path.insert(0, str(AGENT_DIR))

DEFAULT_CORPUS = Path(__file__).resolve().parent / "eval_data" / "rag_corpus.json"
DEFAULT_QUERIES = Path(__file__).resolve().parent / "eval_data" / "rag_queries.json"
DEFAULT_OUT = ROOT / "results" / "rag_eval.json"
TENANT = "eval"
TOP_K = 5
CANDIDATES = 8  # 混合召回时每路取前 8 个候选再 RRF


# ---------------------------------------------------------------------------
# 纯指标函数（可离线单测）
# ---------------------------------------------------------------------------


def doc_id_of(retrieved_id: str) -> str:
    """'im_01_chunk_0' -> 'im_01'。"""
    return retrieved_id.split("_chunk_", 1)[0]


def hit_at_k(ranked_ids: List[str], expected: str, k: int) -> float:
    return 1.0 if expected in ranked_ids[:k] else 0.0


def mrr_at_k(ranked_ids: List[str], expected: str, k: int) -> float:
    for idx, did in enumerate(ranked_ids[:k]):
        if did == expected:
            return 1.0 / (idx + 1)
    return 0.0


def mean(values: List[float]) -> float:
    vals = [float(v) for v in values if v is not None]
    return round(sum(vals) / len(vals), 4) if vals else 0.0


def aggregate_variant(rows: List[Dict[str, Any]]) -> Dict[str, Any]:
    """rows: [{ranked, expected, latency_ms, hit@1, hit@3, mrr@5}]（只含可回答题）。"""
    return {
        "queries": len(rows),
        "hit@1": mean([r["hit@1"] for r in rows]),
        "hit@3": mean([r["hit@3"] for r in rows]),
        "mrr@5": mean([r["mrr@5"] for r in rows]),
        "avg_latency_ms": round(mean([r["latency_ms"] for r in rows]), 1),
    }


# ---------------------------------------------------------------------------
# 评测环境搭建
# ---------------------------------------------------------------------------


def _preflight(no_llm: bool) -> List[str]:
    problems: List[str] = []
    for env_name, desc in (("EMBEDDING_MODEL_PATH", "BGE-M3 权重目录"),
                           ("RERANKER_MODEL_PATH", "bge-reranker-v2-m3 权重目录")):
        path = os.environ.get(env_name, "")
        if not path or not Path(path).is_dir():
            problems.append(f"{env_name} 未指向存在的目录（{desc}，权重不入库）")
    if not no_llm and not os.environ.get("DEEPSEEK_API_KEY"):
        problems.append("DEEPSEEK_API_KEY 未设置（HyDE / Self-RAG / 全链路诊断需要；可加 --no-llm 跳过）")
    return problems


def _build_collection(corpus_docs: List[Dict[str, Any]]):
    """内存 Chroma 集合（不依赖 Chroma 服务），用真实 BGE-M3 写入语料。"""
    import chromadb

    from agent.core.clients import get_embedding_client

    client = chromadb.EphemeralClient()
    collection = client.get_or_create_collection(
        name="knowledge_chunks", metadata={"hnsw:space": "cosine"}
    )
    texts = [d["text"] for d in corpus_docs]
    vectors = get_embedding_client().embed(texts)
    collection.add(
        ids=[f"{d['doc_id']}_chunk_0" for d in corpus_docs],
        documents=texts,
        metadatas=[{"tenant_id": TENANT, "doc_id": d["doc_id"], "title": d.get("title", "")} for d in corpus_docs],
        embeddings=vectors,
    )
    return collection


def _patch_collection(collection) -> None:
    """把 rag 模块的 Chroma 取数指向内存集合（评测专用，不改生产代码）。"""
    import agent.services.rag.dense_retrieval as dense_mod
    import agent.services.rag.sparse_retrieval as sparse_mod

    dense_mod.get_chroma_collection = lambda name="knowledge_chunks": collection  # type: ignore[assignment]
    sparse_mod.get_chroma_collection = lambda name="knowledge_chunks": collection  # type: ignore[assignment]
    sparse_mod.invalidate_index()


# ---------------------------------------------------------------------------
# 主流程
# ---------------------------------------------------------------------------


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="IndusKB RAG 评测与消融")
    ap.add_argument("--corpus", default=str(DEFAULT_CORPUS))
    ap.add_argument("--queries", default=str(DEFAULT_QUERIES))
    ap.add_argument("--out", default=str(DEFAULT_OUT))
    ap.add_argument("--no-llm", action="store_true", help="跳过 HyDE / Self-RAG / 全链路诊断")
    ap.add_argument("--no-e2e", action="store_true", help="不跑全链路诊断")
    ap.add_argument("--question", default="", help="全链路诊断使用的故障描述（默认取第一条可回答题）")
    args = ap.parse_args(argv)

    problems = _preflight(args.no_llm)
    if problems:
        print("环境未就绪：", file=sys.stderr)
        for p in problems:
            print("  -", p, file=sys.stderr)
        return 2

    from agent.services.rag.dense_retrieval import dense_retrieve
    from agent.services.rag.hyde import hyde_rewrite
    from agent.services.rag.rerank import rerank_documents
    from agent.services.rag.rrf import reciprocal_rank_fusion
    from agent.services.rag.self_rag import self_rag_check
    from agent.services.rag.sparse_retrieval import sparse_retrieve

    corpus = json.loads(Path(args.corpus).read_text(encoding="utf-8"))
    qset = json.loads(Path(args.queries).read_text(encoding="utf-8"))
    corpus_docs: List[Dict[str, Any]] = corpus["docs"]
    queries: List[Dict[str, Any]] = qset["queries"]

    print(f"[eval] 构建内存向量库：{len(corpus_docs)} 段语料 ...", flush=True)
    t_build = time.perf_counter()
    collection = _build_collection(corpus_docs)
    _patch_collection(collection)
    build_s = round(time.perf_counter() - t_build, 2)

    per_query: List[Dict[str, Any]] = []
    variant_rows: Dict[str, List[Dict[str, Any]]] = {
        "sparse_bm25": [], "dense": [], "dense_hyde": [], "hybrid_rrf": [], "hybrid_rerank": [],
    }
    self_rag_rows: List[Dict[str, Any]] = []

    for qi, item in enumerate(queries, 1):
        qid, query, expected = item["id"], item["query"], item.get("expected")
        row: Dict[str, Any] = {"id": qid, "query": query, "expected": expected, "variants": {}}

        # 基础召回：稠密 + 稀疏（各取 CANDIDATES 个）
        t0 = time.perf_counter()
        dense = dense_retrieve(query, TENANT, top_k=CANDIDATES)
        t_dense = (time.perf_counter() - t0) * 1000
        t0 = time.perf_counter()
        sparse = sparse_retrieve(query, TENANT, top_k=CANDIDATES)
        t_sparse = (time.perf_counter() - t0) * 1000

        dense_ids = [doc_id_of(d.id) for d in dense]
        sparse_ids = [doc_id_of(d.id) for d in sparse]

        # RRF 融合（取全部融合候选，供 hybrid_rrf 截断 / hybrid_rerank 重排）
        fused = reciprocal_rank_fusion([[d.id for d in dense], [d.id for d in sparse]])
        by_id = {d.id: d for d in [*dense, *sparse]}
        fused_docs = [by_id[did] for did, _ in fused if did in by_id]
        fused_ids = [doc_id_of(d.id) for d in fused_docs]

        # 重排（走真实 rerank_documents：阈值 + top_n）
        t0 = time.perf_counter()
        reranked = rerank_documents(query, fused_docs, top_n=TOP_K)
        t_rerank = (time.perf_counter() - t0) * 1000
        reranked_ids = [doc_id_of(d.id) for d in reranked]
        rerank_applied = bool(reranked) and reranked[0].source == "reranked"

        # HyDE（可选，需 LLM）
        hyde_ids: Optional[List[str]] = None
        hyde_text = ""
        t_hyde = 0.0
        if not args.no_llm:
            t0 = time.perf_counter()
            hyde_text = hyde_rewrite(query)
            t_hyde = (time.perf_counter() - t0) * 1000
            hyde_docs = dense_retrieve(hyde_text, TENANT, top_k=TOP_K)
            hyde_ids = [doc_id_of(d.id) for d in hyde_docs]

        results = {
            "sparse_bm25": (sparse_ids[:TOP_K], t_sparse),
            "dense": (dense_ids[:TOP_K], t_dense),
            "hybrid_rrf": (fused_ids[:TOP_K], t_dense + t_sparse),
            "hybrid_rerank": (reranked_ids, t_dense + t_sparse + t_rerank),
        }
        if hyde_ids is not None:
            results["dense_hyde"] = (hyde_ids, t_dense + t_hyde)

        for name, (ranked, latency_ms) in results.items():
            row["variants"][name] = {"ranked": ranked, "latency_ms": round(latency_ms, 1)}
            if expected:
                v = {
                    "ranked": ranked, "latency_ms": latency_ms, "hit@1": hit_at_k(ranked, expected, 1),
                    "hit@3": hit_at_k(ranked, expected, 3), "mrr@5": mrr_at_k(ranked, expected, 5),
                }
                variant_rows[name].append(v)
        row["rerank_applied"] = rerank_applied
        row["fused_candidates"] = len(fused_docs)

        # Self-RAG 闸门（需 LLM）：在 hybrid_rerank 的最终片段上判断是否充分
        if not args.no_llm:
            try:
                sufficient = bool(self_rag_check(query, reranked, top_n=TOP_K))
            except Exception as exc:  # noqa: BLE001
                sufficient = None
                row["self_rag_error"] = str(exc)[:200]
            row["self_rag_sufficient"] = sufficient
            if sufficient is not None:
                self_rag_rows.append({"id": qid, "expected": expected, "sufficient": sufficient})

        per_query.append(row)
        print(f"[eval] {qi:2d}/{len(queries)} {qid} expected={expected} "
              f"dense={dense_ids[:1]} rerank={reranked_ids[:1]}", flush=True)

    summary = {name: aggregate_variant(variant_rows[name]) for name in variant_rows if variant_rows[name]}

    self_rag_summary: Dict[str, Any] = {}
    if self_rag_rows:
        ans = [r for r in self_rag_rows if r["expected"]]
        ood = [r for r in self_rag_rows if not r["expected"]]
        self_rag_summary = {
            "answerable": {"n": len(ans), "sufficient": sum(1 for r in ans if r["sufficient"]),
                           "sufficient_rate": mean([1.0 if r["sufficient"] else 0.0 for r in ans])},
            "out_of_domain": {"n": len(ood), "rejected": sum(1 for r in ood if not r["sufficient"]),
                              "reject_rate": mean([0.0 if r["sufficient"] else 1.0 for r in ood])},
        }

    # 全链路诊断（真实 LLM + 同一内存语料）：验证 LLM happy-path
    e2e: Dict[str, Any] = {}
    if not args.no_llm and not args.no_e2e:
        from agent.core.config import get_settings
        from agent.graph import run_diagnosis

        question = args.question or next(q["query"] for q in queries if q.get("expected"))
        s = get_settings()
        state: Dict[str, Any] = {
            "query": question, "language": "zh", "tenant_id": TENANT, "user_id": "eval-user",
            "session_id": "eval-session", "trace_id": "eval-trace", "clarification_round": 0,
            "max_clarification_rounds": s.max_clarify_rounds, "status": "running",
        }
        t0 = time.perf_counter()
        try:
            final_state = run_diagnosis(state)  # type: ignore[arg-type]
            elapsed = round(time.perf_counter() - t0, 2)
            fr = final_state.get("final_result") or {}
            e2e = {
                "question": question,
                "status": final_state.get("status"),
                "need_clarification": bool(final_state.get("need_clarification")),
                "method": fr.get("method"),
                "summary": str(fr.get("summary") or "")[:300],
                "possible_causes": [c.get("cause") for c in (fr.get("possible_causes") or [])][:5],
                "steps_count": len(fr.get("steps") or []),
                "references": fr.get("references") or [],
                "top_score": fr.get("top_score"),
                "risk_result": final_state.get("risk_result"),
                "elapsed_seconds": elapsed,
            }
        except Exception as exc:  # noqa: BLE001 —— 失败如实记录
            e2e = {"question": question, "status": "error", "error": str(exc)[:300],
                   "elapsed_seconds": round(time.perf_counter() - t0, 2)}

    payload = {
        "meta": {
            "dataset": corpus.get("meta", {}),
            "query_set": qset.get("meta", {}),
            "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "corpus_docs": len(corpus_docs),
            "queries_total": len(queries),
            "queries_answerable": sum(1 for q in queries if q.get("expected")),
            "top_k": TOP_K,
            "candidates_per_route": CANDIDATES,
            "embedding_model": "BAAI/bge-m3",
            "reranker_model": "BAAI/bge-reranker-v2-m3",
            "llm_used": not args.no_llm,
            "collection_build_seconds": build_s,
        },
        "summary": summary,
        "self_rag": self_rag_summary,
        "e2e_diagnosis": e2e,
        "per_query": per_query,
    }
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    print("\n=== IndusKB RAG 分阶段消融（16 条可回答题）===")
    print(f"{'variant':<16}{'Hit@1':>8}{'Hit@3':>8}{'MRR@5':>8}{'latency_ms':>12}")
    for name, m in summary.items():
        print(f"{name:<16}{m['hit@1']:>8.3f}{m['hit@3']:>8.3f}{m['mrr@5']:>8.3f}{m['avg_latency_ms']:>12.1f}")
    if self_rag_summary:
        a, o = self_rag_summary["answerable"], self_rag_summary["out_of_domain"]
        print(f"\nSelf-RAG：可回答判充分 {a['sufficient']}/{a['n']}（{a['sufficient_rate']:.1%}）| "
              f"领域外判不足 {o['rejected']}/{o['n']}（{o['reject_rate']:.1%}）")
    if e2e:
        print(f"\n全链路诊断：status={e2e.get('status')} method={e2e.get('method')} "
              f"causes={len(e2e.get('possible_causes') or [])} refs={len(e2e.get('references') or [])} "
              f"耗时={e2e.get('elapsed_seconds')}s")
        if e2e.get("error"):
            print("错误：", e2e["error"])
    print(f"\n报告已写入: {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
