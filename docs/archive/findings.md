# 发现与素材（重构依据）

> **📦 归档文档（冻结，不再维护）**
> 本文是 v2.2 → v3.0 重构期间的勘察素材：legacy 能力清单、缺陷清单与当时的环境事实。
> 重构已于 2026-09-13 收官，清单中的缺陷已全部修复或有替代设计，**环境事实（缺失依赖等）已过期**。
> 现行基线：[../REQUIREMENTS.md](../REQUIREMENTS.md) · 进度：[../PROGRESS.md](../PROGRESS.md)
> 同级归档：[task_plan.md](task_plan.md)（阶段计划与决策）· [progress-log.md](progress-log.md)（会话流水）

## Legacy 核心能力清单（必须 100% 保留）
1. **LangGraph 诊断状态机**（agent/graph.py）：entity_extraction → classify →{simple_qa→simple_answer→risk_scan→finalize | rag→(clarify|risk_scan)→finalize}；引导触发 top_score<0.6 或 self_rag 不充分；最多 3 轮；clarify 后合并 query 重跑全流程
2. **实体提取**：LLM JSON 输出 FaultEntity{device_model*, part_name?, fault_code?, symptoms[], normalized_text*}，非中文先翻译，重试 3 次
3. **自适应分类**：LLM temp=0 输出 SIMPLE_QA/NEED_RETRIEVAL，异常兜底 need_retrieval；simple_qa 走专家直答 temp=0.3 max500
4. **HyDE**：50-100 字理想诊断文档片段改写，temp=0.1，失败回退原文
5. **双路召回**：dense=BGE-M3(1024维)+Chroma top30(带 tenant 过滤)；sparse=BM25 top30
6. **RRF 融合** k=60；**Rerank** bge-reranker-v2-m3 阈值0.4 取10；**Self-RAG** 前5篇×200字 LLM 判定；**context ≤3000 字符**
7. **高风险词库**：["短接","旁路","带电操作","拆卸安全装置","屏蔽报警"]，命中→暂存 Redis TTL600 → need_risk_confirm → 确认后写审计表
8. **文档入库**：PDF(MinerU→pdfplumber→PaddleOCR 降级链)/图片(OCR)/txt/md；chunk 512/64 字符 RecursiveCharacterTextSplitter；元数据 tenant_id/document_id/chunk_type/language/page_number
9. **快速分享**：fault_record 校验→tmp_case 权重0.5 入库→24h 查看计数 ≥5 提示审核
10. **API 面**：POST /diagnose、/diagnose/agent、/diagnose/agent/continue、/documents/upload、/cases/quick_share、/confirm_high_risk、GET /health；统一包裹 {code,message,data,trace_id}；JWT Bearer
11. **基础设施**：litellm(deepseek/deepseek-chat)+pybreaker(5,60s)+tenacity(3次指数退避)；Redis(池20)；Chroma HttpClient；embedding bge-m3 cpu fp16 降级 MiniLM；reranker cpu fp16 失败返回全 0

## Legacy 已确认 Bug（重构必须修复，共 30 项摘要）
- [P0] risk_scan 暂存 final_result=None → confirm 崩溃 AttributeError；审计 original_suggestion 恒空
- [P0] documents.py 未 import DocumentUploadResponse → 上传 500
- [P0] celery include ikb.tasks 不存在；无 Dockerfile；requirements 缺 langchain/streamlit
- [P0] 多租户失效：tenant_id_var 从未 set，SQL tenant_id 恒 ""
- [P0] BM25 跨租户泄漏 + 中文空格分词无效
- [P1] Chroma l2 空间下 1-dist 无意义（0.6/0.4 阈值失真）；MiniLM 384 维与 1024 collection 混用
- [P1] self_rag 精确 =="是" 误判；LLM breaker 装饰序错误 fallback 死代码；magic_pdf 单参调用必失败
- [P1] fused_ids 计算后弃用；increment_view 无调用点；JWT 默认 change-me；CORS *；上传无大小/类型校验、/tmp 路径 Windows 不可用
- [P1] 限流装饰器零使用；guardrails/langfuse/gptcache/lock/MCP/PII 全是死代码；错误吞掉返 200
- [P2] diagnosis=上下文拼接非 LLM 生成；risk_level 硬编码 low；possible_causes/spare_parts 恒空
- [P2] 测试 patch 源模块属性不生效（仅 rrf/high_risk_scanner 可跑）；docx TODO；SELECT * 位置解包

## 环境事实
- Go 1.27.1 / Node 24.18 + npm 11.16 / 系统 Python 3.13 / 项目 venv=.venv311 (Python 3.11.15)
- .venv311 已装：langgraph 0.2.0, langgraph-checkpoint 1.0.12, litellm 1.91.0, chromadb 1.5.9, FlagEmbedding 1.4.0, fastapi 0.115.0, redis 5.0.8, celery 5.3.6, rank-bm25 0.2.2, pytest 8.2.0, langchain 0.2.17, pymysql 1.2.0, pydantic 2.13.4, uvicorn 0.30.1, httpx 0.28.1
- 缺：jieba（BM25 中文分词需装）、python-docx、openpyxl（新增能力用）
- 根目录无 git；src/.git 单提交 7af6466 "IndusKB"，与根副本唯一差异是 config.py 的 API key 占位符
- legacy MySQL DDL：8 表（users/devices/fault_records/documents/knowledge_triplets/high_risk_audit/interaction_logs/cost_records），CHAR(36) 主键 + tenant_id VARCHAR(32)，utf8mb4
