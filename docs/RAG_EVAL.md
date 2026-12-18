# RAG 检索评测与全链路验证（IndusKB Agent）

用一套**固定的小语料 + 人工标注问题**把 IndusKB 的 RAG 检索拆成 5 个阶段分别量一遍：
Hit@1 / Hit@3 / MRR@5、单查询延迟、Self-RAG 闸门、以及一次真实 LLM 的全链路诊断。

- 运行脚本：`scripts/eval_rag.py`（入库，纯标准库 + 项目已有依赖）
- 评测数据：`scripts/eval_data/rag_corpus.json`（16 段**人工编写**的虚构设备手册片段：注塑机 / CNC / 包装线 / 通用安全）、`rag_queries.json`（16 条可回答 + 4 条领域外问题，每条人工标注唯一出处 `doc_id`）
- 结果：`results/rag_eval.json`
- 指标纯函数单测：`agent/tests/test_eval_rag_metrics.py`（3 项，不加载模型、不调 LLM）

## 复现方式

模型权重（BGE-M3 / bge-reranker-v2-m3，不入库）与密钥均不入库，用环境变量指向本机路径：

```bat
set EMBEDDING_MODEL_PATH=D:/models/bge-m3
set RERANKER_MODEL_PATH=D:/models/bge-reranker-v2-m3
set HF_LOCAL_FILES_ONLY=true
set DEEPSEEK_API_KEY=sk-xxx
.venv311\Scripts\python.exe scripts\eval_rag.py              :: 全量（含 HyDE / Self-RAG / 全链路诊断）
.venv311\Scripts\python.exe scripts\eval_rag.py --no-llm     :: 只跑不依赖 LLM 的检索阶段
```

脚本会在内存 Chroma 中写入语料（不依赖 Chroma 服务），并把 `dense_retrieval` / `sparse_retrieval` 的取数指向该集合，其余直接调用生产实现（`dense_retrieve` / `sparse_retrieve` / `reciprocal_rank_fusion` / `rerank_documents` / `self_rag_check` / `run_diagnosis`），不改生产代码。

## 实测结果（2026-12-18，`.venv311`，CPU，BGE-M3 + bge-reranker-v2-m3 + DeepSeek）

配置：每路召回候选 8 个，最终 Top-5；可回答 16 题。

| 阶段 | 做法 | Hit@1 | Hit@3 | MRR@5 | 平均延迟 / 查询 |
|---|---|---:|---:|---:|---:|
| `sparse_bm25` | 仅 BM25（jieba 分词），取前 5 | 1.000 | 1.000 | 1.000 | 97.7 ms |
| `dense` | 仅 BGE-M3 向量，取前 5 | 1.000 | 1.000 | 1.000 | 456.0 ms |
| `dense_hyde` | HyDE 改写（1 次 LLM）后 BGE-M3，取前 5 | **0.938** | 0.938 | 0.938 | 1795.9 ms |
| `hybrid_rrf` | 稠密 + 稀疏各 8 路 → RRF(k=60) → 前 5 | 1.000 | 1.000 | 1.000 | 553.7 ms |
| `hybrid_rerank` | RRF 候选 → Cross-Encoder 重排（阈值 0.4，Top-5） | 1.000 | 1.000 | 1.000 | **10930.7 ms** |

- **Self-RAG 闸门**（在 `hybrid_rerank` 的最终片段上判断）：可回答题判「充分」**16/16（100%）**；领域外问题判「不足」**4/4（100%）**；且 4 条领域外问题经重排阈值 0.4 过滤后结果为空（`reranked=[]`），与 Self-RAG 判定一致。
- **全链路诊断（真实 LLM，`run_diagnosis`）**：问题「注塑机螺杆打滑，计量不稳导致产品缺料怎么办」→ `status=completed`、`method=rag`、`top_score=0.9981`、输出 4 条可能原因（背压设定过低 / 螺杆料筒磨损间隙过大 / 原料受潮结块 / 止逆环磨损卡滞）、4 步排查、引用 1 条出处，`risk_result` 无高风险词，耗时 22.2s。说明 **LLM happy-path 在评测语料上已跑通**（此前 README 列为待验证项）。

## 结论与负结果（如实记录）

1. **这套语料上各检索阶段都到顶（Hit@1=1.0）**：16 段语料主题互不重叠、每段都有强关键词且只有 1 个正确出处，区分度太低。它只能验证「链路能通、单路由无短板」，**不能用来论证混合检索/重排优于单路**；要测出差异需要更大、更多同主题干扰项的语料（如同一故障的不同型号手册）。
2. **HyDE 在这里是负收益**：16 题里错 1 题（0.938），且每查询多 ~1.3s（一次 LLM 调用）。改写后的"理想文档"引入了语料里不存在的措辞，反而稀释了原查询的关键词。适合在**查询极短/表述口语化**且语料丰富的场景再评估，不建议在当前口径下默认开启。
3. **Cross-Encoder 重排延迟很高**：CPU 上平均 **10.9s/查询**（中位 10.5s；送入重排的 RRF 候选 8–13 个、均值 10.2 个），是稠密检索的 ~24 倍，而在这套语料上没有可见收益（已是天花板）。生产上应保留 `rerank_top_n` 截断、只对 RRF 前 N 个重排，或换更轻的 reranker/GPU；这点与 README「CPU 部署默认收窄重排」的取向一致，也说明需要按真实语料重新标定候选数。
4. **重排阈值天然具备 OOD 过滤效果**：4 条领域外查询在重排后全被 0.4 阈值过滤为空，配合 Self-RAG 形成两道闸门（一个打分、一个 LLM 判定），二者本次结论一致（4/4）。

## 局限

- 语料 16 段、问题 20 条，均为人工编写的虚构手册片段与人工标注；**样本小且偏易**，数字只用于回归和链路验证，不代表真实知识库上的检索效果。
- 只评测检索与诊断主链路；文档解析（MinerU/pdfplumber/PaddleOCR）、向量入库（`vectorize_chunks`）与多租户隔离未在本脚本覆盖（前两者另有单测与冒烟）。
- 延迟为单进程 CPU 实测（含首次调用的预热差异，如 BM25 首查询含索引构建），不作为线上 SLA。
- LLM 非确定（温度 0.1），HyDE / Self-RAG / 诊断文本每次可能有措辞波动；检索指标本身是确定性的（仅取决于向量与打分）。
