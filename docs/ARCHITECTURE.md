# IndusKB v3.0 架构设计

> 本文档与代码保持同步；如描述与实现冲突，**以代码为准**并提交修正。
> 配套：[REQUIREMENTS.md](REQUIREMENTS.md) 需求基线 · [API.md](API.md) 接口契约 · [PROGRESS.md](PROGRESS.md) 实施进度

## 1. 部署视图
```
                        ┌──────────────────────────── docker compose ────────────────────────────┐
 浏览器 ──:80──▶ nginx ─┤ static(frontend/dist) ──/api──▶ backend(go:8000)                        │
                        │                                        │                                │
                        │   mysql:3306 ◀── 业务库   redis:6379 ◀── 会话/暂存/锁                    │
                        │   chroma:8001 ◀── 向量                                    │             │
                        │                                        ▼  X-Internal-Token               │
                        │                          agent(python:8100) ── LLM(DeepSeek 云端)        │
                        └─────────────────────────────────────────────────────────────────────────┘
```
服务清单（**6 个**，见 `deploy/docker-compose.yml`）：`mysql` `redis` `chroma` `agent` `backend` `frontend(nginx)`。
端口映射：`frontend 80`、`backend 8000`、`agent 8100`、`chroma 8001:8000`（容器内 8000）、`mysql 3306`、`redis 6379`。
健康检查齐全，依赖就绪顺序由 `depends_on: condition: service_healthy` 保证。

## 2. 服务职责边界
| 服务 | 拥有的领域 | 禁止 |
|------|-----------|------|
| backend (Go) | 认证/RBAC/租户上下文、业务库全部读写、会话状态、风险暂存与审计、对 agent 的编排与降级、限流/超时/trace | 直接触向量库/LLM |
| agent (Python) | 全部 NLP/检索算法、向量库读写、文档解析、embedding/rerank/LLM 调用 | 直接写业务库（只读 fault_record 由内部接口代理） |
| frontend | 展示与交互 | 直连 agent/mysql |

## 3. 诊断主链路（时序）
```
FE ─ POST /diagnose/agent {query} ─▶ Go: 鉴权→限流→trace→会话创建(Redis sess:{tenant}:{id})
     Go ─ POST agent /internal/diagnose {query,tenant,session,mode,language,trace} ─▶ Agent:
          entity_extraction ─▶ classify ─┬─ simple_qa ─▶ generate_simple_answer ─▶ risk_scan ─▶ finalize
                                         └─ need_retrieval ─▶ rag[HyDE→dense→sparse→RRF→rerank→self_rag
                                                                 →build_context→synthesizer]
                                                                 └─(低置信)→ clarification(生成反问,直接 END)
          Agent ──▶ Chroma(cosine, where tenant) / BM25(租户索引) / LLM(熔断+重试+降级)
     Go ◀─ {status, result, risk} ；Go 二次扫描 risk → 命中: Redis 暂存 risk:pending:* → need_risk_confirm
     FE：need_clarification→追问(POST /diagnose/agent/continue {session_id,answer}
         Go: 合并历史 query=A+B，round+1≤3 再调 /internal/diagnose) ；need_risk_confirm→确认弹窗
         (POST /high-risk/confirm → 写审计 → 返回完整结果)
```
图节点共 7 个（`agent/agent/graph.py`）：`entity_extraction` → `classify` →（`generate_simple_answer` | `rag`）→ `risk_scan` → `finalize`；`clarification` 为低置信度分支，生成反问后直接结束。
要点：
- **agent 无状态**：轮次/历史由 Go 会话对象管理（Redis，TTL 24h），多副本可扩展（取代 v2.2 MemorySaver + update_state 方案）。
- **双保险高风险拦截**：agent 标记 + Go 网关强制扫描（词库同源可配），确认与审计全在 Go，杜绝 v2.2 暂存 None 崩溃。
- **诊断结果结构化**：`services/diagnosis/synthesizer.py`（由 `rag` 节点调用，**非独立图节点**）输出 possible_causes/steps/spare_parts/references；LLM 失败回退启发式解析。
- **命名约束**：LangGraph 节点名不可与 state 键同名，故直答节点名为 `generate_simple_answer` 而非 `simple_answer`。

## 4. Agent 模块结构（`agent/`）
```
agent/
├── agent/                 # LangGraph 图与节点
│   ├── graph.py  state.py
│   └── nodes/{entity_extraction,classify,simple_answer,rag,risk_scan,ask_clarification,finalize}.py
├── services/
│   ├── parsing/           # 实体提取 schema+重试装饰器
│   ├── rag/               # adaptive/hyde/dense_retrieval/sparse_retrieval/rrf/rerank/self_rag/context_builder
│   ├── diagnosis/         # synthesizer（结构化诊断报告，由 rag 节点调用）
│   ├── ingestion/         # doc_parser/chunking/vectorizer/quick_share
│   └── safety/            # high_risk_scanner
├── core/                  # config(环境注入)/clients(惰性单例)/logging/constants
├── api/                   # FastAPI /internal/* + token 校验
└── tests/                 # pytest（patch core.clients.* 惰性 getter，稳定可跑）
```
关键机制：
- `core/clients.py`：`get_llm()/get_embedding()/get_reranker()/get_chroma()/get_redis()` 惰性单例；测试 patch 这些 getter 即可全链路 mock（修复 v2.2 patch 不生效）。
- LLM 客户端：litellm；`completion()` 外层熔断（breaker），内层 tenacity 重试 + 备用模型逐个降级；全部异常收敛为 `LLMException`。
- Chroma collection 建立时固定 `{"hnsw:space":"cosine"}`；BM25 索引 `dict[(tenant)] -> (index, docs, expires_at)`，TTL 10min + 入库主动失效。
- 文档解析降级链：PDF: MinerU → pdfplumber → PaddleOCR；图片: PaddleOCR；docx: python-docx；xlsx: openpyxl（逐行拼接故障代码表）。
  - MinerU 走 magic_pdf 1.x 官方流程：`classify()` 判定 OCR/TXT → `apply(doc_analyze, ocr=)` → `pipe_txt_mode()/pipe_ocr_mode()` → `get_markdown()`，产物落盘 `{stem}.minerd.md`。
  - **实际可用性**：`doc_analyze` 依赖 `ultralytics` + 模型权重，两者缺失时该档不可用并按上述日志如实上报原因（`MinerU 解析不可用（ModuleNotFoundError），回退 pdfplumber`），由 pdfplumber 接管。
  - 链路验证见 `agent/tests/test_doc_parsing.py`：用真实 PDF 与真实 magic_pdf 类钉住调用序列与降级路径。
- 上传文件落盘 `DATA_DIR/uploads/{tenant}/{uuid}{ext}`（跨平台，`DATA_DIR` 默认 `./data`）。Go 侧落盘目录为 `UPLOAD_DIR`，二者须指向同一共享卷。

## 5. Go 后端结构（`backend/`）
```
backend/
├── cmd/server/main.go           # 装配：config→infra→repo→service→handler→router→HTTP
├── internal/
│   ├── api/
│   │   ├── router.go            # 21 条路由注册
│   │   ├── middleware.go        # auth/rbac/tenant/trace/ratelimit/recover/timeout/accesslog
│   │   └── handler/{handlers,resources}.go
│   ├── service/                 # auth_service / diagnose_service / document_service / resource_services + ports.go（接口）
│   ├── repository/              # MySQL：显式列名 SQL，强制 tenant_id 条件
│   ├── domain/                  # 实体与 DTO
│   └── infra/{mysql,redis,agentclient,breaker}
├── pkg/{errs,response}          # 错误码与统一响应
├── migrations/0001_init.sql     # 8 表 DDL + 索引（显式列，含 created_at 全表）
└── go.mod                       # go 1.27.1
```
- 依赖注入：`main.go` 手工装配（不引框架）；service 面向接口（`repository.UserRepo` 等）便于 mock 测试。
- agentclient：`net/http` + gobreaker 熔断 + 指数退避重试（仅幂等诊断调用）+ 5s/30s 分级超时。
- 错误码：`0=成功`；40100 未认证；40300 未授权；40400 不存在；42900 限流；50001 库错误；50002 依赖（agent/redis）错误；50003 LLM 错误；40000 业务校验。

## 6. 数据流与一致性
- 文档上传：Go 收文件→查重（content_hash 租户内唯一约束+查询）→台账插入(status=processing)→调 agent ingest→成功置 active/失败置 failed（台账状态可见，不再静默）。
- 快速分享：Go 校验 fault_record → 调 agent quick-share（向量入库 tmp_case 权重0.5 + documents 台账 tmp_case）→ 更新 is_quick_shared。
- 高风险：Redis 暂存 JSON {result, risk, user 上下文} TTL 600s；确认写 MySQL 审计（只追加），事务失败保留暂存可重试。
- 看板统计：COUNT 查询直出（初版），量大后接缓存。

## 7. 安全设计
- JWT HS256，`JWT_SECRET` 必填（空则拒绝启动）；exp 8h（可配）。
- RBAC：admin > expert > engineer；审计查询/用户管理限 admin。
- 内部调用：agent 校验 `X-Internal-Token`（常量时间比较）。
- 上传：扩展名白名单 `ALLOWED_UPLOAD_EXTS`（默认 pdf/png/jpg/jpeg/docx/xlsx/txt/md，**不含 .doc**，另支持 .doc 需显式配置）+ `MAX_UPLOAD_MB` 大小上限 + 魔数嗅探（PDF/JPEG/PNG/ZIP）。
- 注入防护：全 SQL 参数化；CORS 白名单；请求体大小限制。

## 8. 可观测性
- trace_id：Go 生成 32hex（优先透传 `X-Trace-Id`，做长度与字符集收敛防日志注入）→ contextvars/ctx → 日志字段 + 响应头 + agent 调用头。
- Go 访问日志：method path status latency tenant user trace。
- Prometheus `/metrics`（**独立 Registry**，`internal/infra/metrics`）：

  | 指标 | 类型 | 标签 |
  |------|------|------|
  | `induskb_http_requests_total` | Counter | method, path（**路由模板**）, status |
  | `induskb_http_request_duration_seconds` | Histogram | method, path |
  | `induskb_agent_calls_total` | Counter | op, result(success/failure) |
  | `induskb_agent_call_duration_seconds` | Histogram | op |
  | `induskb_agent_breaker_state` | GaugeFunc | —（0=closed 1=half-open 2=open，读时取值） |

  另含 Go runtime 与进程指标。`path` 必须取 `c.FullPath()`：用原始 URL 会让 `/documents/{uuid}` 这类路径使标签基数无限增长。已知 op 的 Counter 子指标在 `init()` 中预注册，避免冷启动阶段看板"无数据"。
- 告警规则：`deploy/prometheus/alerts.yml`（9 条，覆盖可用性/错误率/延迟/抓取健康）。
  监控组件**不参与默认拓扑**，需显式启用：`docker compose --profile monitoring up -d`（6 → 7 服务）+ `make monitoring`。
  `scripts/check_alerts.py`（`make check-alerts`）交叉校验「规则引用的指标 ↔ metrics.go 注册的指标」——
  引用不存在的指标会让规则**永久沉默**，比没有告警更危险，故纳入 CI。
- 看板统计缓存：`GET /stats` 需 6 次 COUNT，经 `repository.StatsCache`（Redis，key 含 tenant）做短 TTL 缓存（`STATS_CACHE_SEC`，默认 30s）；service 层用按租户互斥表防缓存击穿；Redis 异常时静默退化为直查。
- 探针分离：`/livez` 纯存活（容器健康检查）、`/healthz` 含依赖探测（503=degraded，就绪判断）。混用会导致下游抖动误判后端不可用并连带阻塞前端启动。
- LLM 用量：agent 侧 `core/usage.py` 以 contextvar 按请求累计 token/费用/调用次数（`LLMClient._record_usage`），随 `/internal/diagnose` 响应 `usage` 字段返回；**网关**写入 `cost_records`。遵循 §2「agent 不可写业务库」的边界。
- agent 结构化日志：JSON 行、trace_id 注入、LLM 调用耗时/Token 记录（`extra_fields` 不得覆盖 level/msg/trace_id 等保留字段）。
