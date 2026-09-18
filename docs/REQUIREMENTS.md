# 工业设备售后知识库 Agent 项目需求文档

**版本**：v3.0（企业级重构版）
**日期**：2026-09
**前身**：v2.2（FastAPI 单体 + Streamlit 原型，快照见 git 提交 `61438f5`）
**本文档地位**：项目唯一需求基线。v2.2 文档中所有核心能力需求全部继承并保留；差异与增强见 §10。

> **配套文档**：[README.md](../README.md) 快速上手 · [ARCHITECTURE.md](ARCHITECTURE.md) 架构设计 · [API.md](API.md) 接口契约 · [PROGRESS.md](PROGRESS.md) 实施进度 · [docs/README.md](README.md) 文档索引
> **历史归档**：v2.2 能力与缺陷清单、重构阶段计划见 [archive/](archive/)

---

## 1. 项目概述

### 1.1 项目背景
大型设备制造商（注塑机、CNC、包装线）的售后服务长期面临：经验断层、响应迟缓（停机以天计）、知识分散、备件链路长、工业现场交互环境恶劣五大痛点。本系统基于 AI Agent 与知识库技术，为现场工程师提供智能诊断助手：隐性知识结构化、显性知识图谱化，实现秒级故障检索、交互式引导诊断、备件推荐与经验沉淀的全链路支持。

### 1.2 核心定位
「端 + 云」协同的工业知识智能系统：
- **云端**：知识管理、复杂推理、图谱维护、多租户运营。
- **边缘端**（规划，见 §11）：工业一体机离线手册检索、轻量规则诊断。

### 1.3 核心价值
缩短停机时间（天级 → 分钟级）、经验固化传承、精准溯源（回答附手册页码/备件编码/推理路径）、全链路闭环（发现→诊断→备件申领→归档）、安全合规（高风险强制二次确认 + 不可篡改审计）。

### 1.4 关键指标（目标值，继承 v2.2）
| 指标 | 目标值 |
|------|--------|
| 知识库问答 Top3 准确率 | ≥ 90% |
| 故障代码精确匹配响应时间 | < 500ms |
| 完整诊断流程平均耗时（含人机交互） | < 3 分钟 |
| 离线手册检索可用性 | ≥ 99.9%（本地服务，规划） |
| 规则编译器生成规则准确率 | ≥ 98%（规划） |
| 高风险操作二次确认覆盖率 | 100%（所有含高风险词的结果，网关级强制） |
| 多租户数据隔离 | 100%（SQL/向量/稀疏索引三层强制） |

---

## 2. 业务流程设计（继承 v2.2 §2，全量保留）

1. **故障上报**：语音/文字/图片/IoT 告警 → 多语言识别与翻译 → 标准化术语（默认中文）→ 多模态文件进入分析队列。
2. **多模态分析**（规划）：振动/热像特征提取 → 图谱匹配预激活原因节点。
3. **混合检索与推理**：Adaptive 分类 → HyDE 改写 → 双路召回（稠密+BM25）→ RRF 融合 → Cross-Encoder 重排 → Self-RAG 校验 → 知识图谱/向量融合 → 结构化诊断报告。
4. **引导式诊断**：置信度低或多个原因概率相近时反问补充症状，最多 3 轮；图谱路径缺失降级自由文本 RAG 并记录未命中。
5. **生成诊断报告**：可能原因（按概率排序）、排查步骤、备件清单、出处页码、推理路径；**高风险关键词 → 网关强制二次确认（工号+备注）→ 不可篡改审计日志**。
6. **知识沉淀**：快速分享临时案例（权重 0.5，待审核水印）→ 异步三元组抽取/规则编译（规划）→ 24h 内被查看 ≥5 次自动通知知识工程师审核转正。

---

## 3. 总体架构（v3.0 重构核心变化）

### 3.1 技术栈
| 层级 | v3.0 选型 | 职责 |
|------|-----------|------|
| 前端 | **React 18 + TypeScript + Vite + Ant Design** | 登录、对话诊断、文档/案例/设备管理、审计、看板 |
| 接入层 | **Go 1.22+（Gin）** | 统一入口：JWT 鉴权、RBAC、限流、trace_id、CORS、优雅停机 |
| 业务服务 | **Go** | 登录/用户、设备台账、维修记录、文档台账、案例、高风险审计、会话状态、统计 |
| Agent 服务 | **Python 3.11 + FastAPI + LangGraph** | 实体提取、分类、RAG 全管线、结构化诊断、风险标记、向量化入库 |
| LLM 网关 | LiteLLM（DeepSeek）+ 熔断/重试/多模型降级 | 统一模型接入 |
| 向量库 | ChromaDB（cosine 空间） | knowledge_chunks |
| 业务库 | MySQL 8 | 8 张业务表（迁移脚本管理，见 §4.4） |
| 缓存 | Redis 7 | 会话状态（含诊断会话）、风险暂存、案例浏览计数、分布式锁 |
| 可观测 | 结构化日志（trace_id 全链路）+ Prometheus 指标（Go）+ Langfuse（预留） | |
| 部署 | Docker Compose（6 服务）+ Makefile + GitHub Actions CI | |

### 3.2 服务边界与调用关系
```
浏览器 ──HTTP──> 前端(nginx:80 / vite dev:5173)
                      │ /api/v1/*
                      ▼
              Go 网关 backend(:8000)  ── 业务库 MySQL / Redis / 指标
                      │  X-Internal-Token + X-Trace-Id
                      ▼
              Agent 服务 agent(:8100) ── ChromaDB / Redis / LLM(DeepSeek)
```
- Agent 服务不直接暴露公网，仅接受带 `X-Internal-Token` 的 Go 网关调用。
- `trace_id` 由 Go 生成（或透传前端 `X-Trace-Id`），贯穿 Go → Agent → LLM 调用链。

---

## 4. 模块需求

### 4.1 Agent 服务（Python，`agent/`）——核心算法域
**A1 实体提取与翻译**（继承）：LLM 强制 JSON 输出 `FaultEntity{device_model*, part_name?, fault_code?, symptoms[], normalized_text*}`；非中文先翻译；结构化解析失败重试 3 次。
**A2 自适应分类**（继承）：`simple_qa`（专家直答 temp=0.3）与 `need_retrieval` 两类；LLM 异常兜底 `need_retrieval`。
**A3 HyDE 改写**（继承）：复杂查询生成 50–100 字理想诊断文档片段；失败回退原文。
**A4 双路召回**（继承+修复）：BGE-M3 稠密 top30（Chroma cosine 空间，`where tenant_id` 过滤）；BM25 稀疏 top30（**jieba 中文分词；按租户独立索引 + TTL 缓存**）。
**A5 RRF 融合**（继承）：k=60，doc_id=`document_id + chunk 定位`，去重。
**A6 Cross-Encoder 重排**（继承）：bge-reranker-v2-m3，score≥0.4 过滤，top10。
**A7 Self-RAG 校验**（继承+修复）：前 5 篇×200 字判定充分性；接受「是/yes/true」前缀匹配；不充分触发引导。
**A8 上下文构建**（继承）：≤3000 字符拼接。
**A9 结构化诊断报告**（**新增**）：LLM JSON 输出 `{summary, possible_causes[{cause, probability, steps[]}], spare_parts[], references[]}`；失败回退启发式行解析，杜绝 possible_causes/spare_parts 恒空。
**A10 引导式诊断**（继承）：top_score<0.6 或 self-RAG 不充分 → LLM 生成反问；轮次控制由网关会话状态承担（agent 无状态，支持水平扩展）。
**A11 高风险扫描**（继承）：词库 `短接/旁路/带电操作/拆卸安全装置/屏蔽报警`（可配置），命中标记返回，**暂存/审计/确认由网关执行**。
**A12 文档入库管线**（继承+修复）：PDF（MinerU→pdfplumber→PaddleOCR 降级链）/图片 OCR/txt/md/**docx（新增）**/**xlsx 故障代码表（新增）**；内容哈希查重；512/64 字符分块；metadata：tenant_id/document_id/chunk_type/language/page_number。
**A13 快速分享**（继承）：故障记录校验 → tmp_case 权重 0.5 入库 → 浏览计数（≥5 次/24h 通知审核）。
**A14 内部接口**（均要求 `X-Internal-Token`，完整契约见 [API.md §内部接口](API.md)）：
`POST /internal/diagnose`（单次/agent 模式；追问由 Go 侧合并 query 后再调用本接口，故无独立 continue 路由）、`POST /internal/documents/ingest`、`POST /internal/cases/quick-share`、`POST /internal/cases/view`、`GET|POST /internal/health`。

### 4.2 Go 后端（`backend/`）——业务与安全域
**B1 认证与 RBAC**（**新增能力**）：`POST /api/v1/auth/login` 签发 HS256 JWT（user_id/tenant_id/role）；角色 admin/expert/engineer；启动时种子管理员；密码 bcrypt。
**B2 诊断编排代理**（继承）：`POST /diagnose`（单次）、`POST /diagnose/agent`、`POST /diagnose/agent/continue`；会话状态存 Redis（TTL 24h，记录合并历史与轮次）；对 agent 结果做**网关级高风险强制扫描**，命中则暂存 `risk:pending:{tenant}:{session}`（TTL 600s）并返回 `need_risk_confirm`。
**B3 高风险确认与审计**（继承+修复）：`POST /high-risk/confirm` 校验会话归属 → 写 `high_risk_audit`（含原始建议全文）→ 删暂存 → 返回完整诊断；`GET /high-risk/audit`（admin）分页查询。
**B4 文档管理**（继承+修复）：`POST /documents/upload`（大小 ≤ `MAX_UPLOAD_MB`、扩展名白名单 `ALLOWED_UPLOAD_EXTS`、SHA256 查重；文件落盘 `UPLOAD_DIR`（默认 `./data/uploads`），台账入 MySQL，解析+向量化调 agent）；`GET /documents`、`GET /documents/{id}`（补齐读取闭环）。
**B5 案例管理**（继承+补齐）：`POST /cases/quick-share`；`GET /cases` 列表；`GET /cases/{id}` 详情——**访问临时案例时由网关调用 agent `/internal/cases/view` 累计浏览**，达到阈值（24h 内 5 次）返回 `notify_review=true`，前端提示进入审核流程（A13 的网关触发点）。
**B6 设备与维修记录**（**新增能力**）：devices **完整 CRUD**（`POST`/`GET` 列表/`GET` 详情/`PUT` 更新/`DELETE` 删除；删除通过外键 `ON DELETE SET NULL` 保留历史维修记录）；fault-records 创建/列表/详情。
**B7 会话与统计**（**新增能力**）：`GET /sessions/{id}` 查询诊断会话（前端用于刷新后恢复对话）；`GET /stats` 看板（文档/案例/设备/维修记录/已沉淀案例/高风险确认计数）。
**B8 横切**：统一响应 `{code,message,data,trace_id}`；错误码表；按 IP 限流（可配置）；请求超时；panic recover；访问日志；优雅停机；健康检查 `/healthz`（含 MySQL/Redis/Agent 依赖探测）。
**B9 多租户隔离**（修复）：JWT claims → context；**所有**业务 SQL 强制 `tenant_id` 条件并建索引；调 agent 时透传 tenant。

### 4.3 前端（`frontend/`，React+TS）
**F1 登录页**；**F2 诊断工作台**（对话式，支持 need_clarification 追问流与 need_risk_confirm 强制确认弹窗：显示风险词/后果警告，要求工号+备注；可**关联设备台账**作为诊断先验；对话与轮次持久化，刷新后经 `GET /sessions/{id}` 校验并恢复）；**F3 知识文档**（上传/列表/**详情抽屉**/状态）；**F4 案例中心**（快速分享表单+列表+待审核水印+**详情抽屉**，打开临时案例触发浏览计数并在达阈值时提示审核）；**F5 设备台账**（登记/**编辑**/**删除**）；**F6 审计日志**（admin）；**F7 看板**；统一 axios 客户端（token 注入、401 跳登录、trace_id 透传、错误码提示）；中文界面。

### 4.4 数据模型（`backend/migrations/0001_init.sql`，继承 v2.2 §5 全部表 + 修复）
**8 张表**：users（新增 password_hash/role/status）、devices、fault_records、documents（content_hash 租户内唯一）、knowledge_triplets、high_risk_audit（只追加）、interaction_logs、cost_records。
全部：CHAR(36) 主键、tenant_id VARCHAR(32) + 索引、created_at DATETIME(3) DEFAULT CURRENT_TIMESTAMP(3)、utf8mb4。

> **设计说明**：诊断会话（`diagnostic_sessions`）**不建表**，由 Redis 承载（TTL 24h，记录合并历史与轮次），以保证 agent 无状态、可水平扩展。向量库 collection：`knowledge_chunks`（cosine）。

### 4.5 API 契约（继承 v2.2 §6 并扩展，完整定义见 `docs/API.md`）
响应统一包裹 `{"code":200,"message":"success","data":{...},"trace_id":"..."}`。
- `POST /api/v1/auth/login` `{username,password}` → `{token,expires_in,user}`（新增）
- `POST /api/v1/diagnose` `{query,device_id?,language="zh"}` → `{session_id,status,result{summary,possible_causes,steps,spare_parts,references,risk_level},trace_id}`
- `POST /api/v1/diagnose/agent` / `POST /api/v1/diagnose/agent/continue` `{session_id,answer}` → status ∈ completed/need_clarification/need_risk_confirm/error
- `POST /api/v1/documents/upload`（multipart）→ `{document_id,title,chunks_count,status}`
- `POST /api/v1/cases/quick-share` `{fault_record_id,summary}` → `{case_id,status}`
- `POST /api/v1/high-risk/confirm` `{session_id,user_id,comment}` → 完整诊断结果
- 其余：devices / fault-records / cases / documents / high-risk/audit / stats / sessions / healthz

### 4.6 非功能需求
- **安全**：JWT 密钥强制环境注入（拒绝默认值上线）、bcrypt、内部 token 隔离 agent、CORS 白名单可配、上传类型/大小校验、审计表只追加。
- **可靠性**：LLM 熔断（失败率阈值 + 半开）→ 备用模型 → 结构化兜底；agent 调用超时 + 重试 + 熔断（Go 侧）；全部下游错误显式映射错误码（禁止吞错返 200）。
- **可观测**：trace_id 全链路；访问日志；Prometheus `/metrics`（Go，**独立 Registry**：http 请求计数/时延直方图（path 用路由模板避免标签基数膨胀）、agent 调用计数/耗时、熔断状态；另含 runtime/进程指标）；**LLM 用量记录**——agent 累计 token/费用并随响应返回，网关写入 `cost_records`（agent 不直连业务库）；Langfuse 预留。
- **可测试**：agent 客户端全部经 `core/clients.py` 惰性单例（可 patch）；Go service 层接口化 mock；核心算法（RRF/风险扫描/self-rag 判定/分块/映射）单测覆盖。
- **可部署**：`docker compose up` 一键 6 服务（mysql / redis / chroma / agent / backend / frontend）；健康检查；数据卷持久化；`.env.example` 全量模板。

---

## 5. 验收标准（重构完成定义）
> 达成情况见 [PROGRESS.md §四](PROGRESS.md)；本节只定义"做到什么算完成"，不记录进度。

1. agent pytest 40/40 全绿；backend `go test ./...` 全绿；frontend `tsc --noEmit` + build 通过。
2. 本地真实全栈冒烟 12/12 通过（`scripts/smoke_e2e.py`）：登录→上传→向量化→检索→分享→计数→审计闭环；诊断 LLM happy-path 需配置 DeepSeek API Key 后验证（单测已覆盖）。
3. v2.2 能力清单（[docs/archive/findings.md](archive/findings.md) §Legacy 核心能力 1–11）逐项可在新系统找到对应实现 —— 见 §6 追溯矩阵。
4. v2.2 缺陷清单（同文档 30 项）全部修复或有明确替代设计。

## 6. 能力追溯矩阵（v2.2 → v3.0）
| v2.2 能力 | v3.0 实现位置 |
|-----------|---------------|
| LangGraph 诊断状态机 | `agent/agent/graph.py`（7 节点：entity_extraction / classify / generate_simple_answer / rag / clarification / risk_scan / finalize） |
| 实体提取/翻译 | `agent/agent/nodes/entity_extraction.py` |
| 自适应分类/直答 | `agent/agent/nodes/classify.py`、`simple_answer.py`（节点名 `generate_simple_answer`，避免与 state 键同名） |
| HyDE/双路召回/RRF/Rerank/Self-RAG/Context | `agent/agent/services/rag/*` |
| 结构化诊断报告 | `agent/agent/services/diagnosis/synthesizer.py`（由 `rag` 节点调用，非独立图节点） |
| 引导式诊断 | `agent/agent/nodes/ask_clarification.py`（节点名 `clarification`）+ Go 会话状态 |
| 高风险扫描/确认/审计 | `agent/agent/services/safety/` + `backend/internal/service/diagnose_service.go`（网关强制） |
| 文档解析/分块/向量化 | `agent/agent/services/ingestion/*` |
| 快速分享/浏览计数 | `agent/agent/services/ingestion/quick_share.py` + `backend` |
| JWT 鉴权 | `backend/internal/api/middleware/middleware.go`（新增登录签发） |
| 统一响应/错误码/trace | Go `pkg/response`、`pkg/errs`、trace 中间件 |
| Redis/Chroma/MySQL/LiteLLM 客户端 | agent `core/clients.py` + Go `internal/infra` |
| Streamlit 前端 | `frontend/`（React+TS 重写并扩展） |

## 7. 配置项（摘要，全量见 `.env.example`）
`JWT_SECRET`、`INTERNAL_TOKEN`、`ADMIN_DEFAULT_PASSWORD`、`MYSQL_DSN`、`REDIS_URL`、`AGENT_BASE_URL`、`AGENT_TIMEOUT_SEC`、`RATE_LIMIT_RPS`、`UPLOAD_DIR`、`MAX_UPLOAD_MB`、`ALLOWED_UPLOAD_EXTS`、`CHROMA_HOST/PORT`、`LLM_MODEL`、`LLM_BACKUP_MODELS`、`OPENAI_API_KEY`/`DEEPSEEK_API_KEY`、`EMBEDDING_MODEL_PATH`、`HF_LOCAL_FILES_ONLY`、`HIGH_RISK_KEYWORDS`（逗号分隔可覆盖）、`CORS_ORIGINS`、agent 侧 `DATA_DIR`。

> **命名约定**：backend（Go）读取 `UPLOAD_DIR`；agent（Python）读取 `DATA_DIR`，其上传目录为 `DATA_DIR/uploads`。两者必须指向同一共享卷（compose 中统一为 `/data/agent-data`），否则 agent 无法读取 Go 落盘的文件。

## 8. 里程碑与模块推进顺序
M0 仓库治理 → M1 需求文档 → M2 Agent → M3 Go 后端 → M4 前端 → M5 部署工程化 → M6 端到端验证。每模块完成即 git commit，并更新本档与 [PROGRESS.md](PROGRESS.md)。

## 9. 风险与限制
- 本地 LLM/Embedding/Rerank 首次加载需下载模型（可 `HF_LOCAL_FILES_ONLY` 离线）；无 GPU 时 CPU 推理较慢。
- DeepSeek Key 需用户自备；缺失时诊断链路降级报错（不静默）。
- LangGraph 会话不再用进程内 checkpointer，改为 Redis 会话状态（单请求无状态），多副本安全。
- 知识图谱（Neo4j）、多模态分析、IoT、边缘端、翻译质量抽检：v2.2 亦未实现，保持规划态（§11）。

## 10. 相对 v2.2 的变更清单（Changelog）
**修复**（30 项缺陷，摘 P0/P1）：高风险暂存 None 崩溃、上传 NameError、多租户隔离失效、BM25 跨租户泄漏与中文分词、Chroma l2 相似度失真、self-rag 误判、LLM 熔断 fallback 死代码、测试 patch 失效、吞错返 200、上传无校验/路径不可移植、JWT 默认密钥、CORS \*、限流未启用。
**新增**：登录/RBAC、结构化诊断报告、Excel/docx 入库、文档/案例/设备/维修记录/审计查询 API、会话持久化、看板统计、Prometheus 指标、CI/Makefile/一键部署、健康检查、请求超时与优雅停机。
**移除**：Streamlit 原型（由 React 替代）、GPTCache/guardrails/MCP 死代码占位（由真实设计取代：语义缓存与多模态列入 §11 规划）。

## 11. 规划路线（v3.x → v4.0）
Neo4j 知识图谱与故障树编辑器；振动/热像多模态 MCP 工具；规则编译器与边缘离线包；翻译质量抽检；Celery 异步任务（三元组抽取）；IoT/EMQX 接入；边缘端 llama.cpp 离线引擎。
