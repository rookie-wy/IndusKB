# IndusKB v3.0 架构设计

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
服务清单：`mysql` `redis` `chroma` `agent` `backend` `frontend(nginx)` `（可选 adminer）`。健康检查齐全，依赖就绪顺序由 `depends_on: condition: service_healthy` 保证。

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
          entity_extraction ─▶ classify ─┬─ simple_qa ─▶ simple_answer ─────────────▶ risk_scan ─▶ synthesize?
                                         └─ need_retrieval ─▶ rag[HyDE→dense→sparse→RRF→rerank→self_rag
                                                                 →build_context→synthesize]
                                                                 └─(低置信)→ ask_clarification(生成反问)
          Agent ──▶ Chroma(cosine, where tenant) / BM25(租户索引) / LLM(熔断+重试+降级)
     Go ◀─ {status, result, risk} ；Go 二次扫描 risk → 命中: Redis 暂存 risk:pending:* → need_risk_confirm
     FE：need_clarification→追问(POST /diagnose/agent/continue {session_id,answer}
         Go: 合并历史 query=A+B，round+1≤3 再调 agent) ；need_risk_confirm→确认弹窗
         (POST /high-risk/confirm → 写审计 → 返回完整结果)
```
要点：
- **agent 无状态**：轮次/历史由 Go 会话对象管理（Redis，TTL 24h），多副本可扩展（取代 v2.2 MemorySaver + update_state 方案）。
- **双保险高风险拦截**：agent 标记 + Go 网关强制扫描（词库同源可配），确认与审计全在 Go，杜绝 v2.2 暂存 None 崩溃。
- **诊断结果结构化**：synthesize 节点输出 possible_causes/steps/spare_parts/references；LLM 失败回退启发式解析。

## 4. Agent 模块结构（`agent/`）
```
agent/
├── agent/                 # LangGraph 图与节点
│   ├── graph.py  state.py
│   └── nodes/{entity_extraction,classify,simple_answer,rag,synthesize,risk_scan,ask_clarification,finalize}.py
├── services/
│   ├── parsing/           # 实体提取 schema+重试装饰器
│   ├── rag/               # adaptive/hyde/dense/sparse/rrf/rerank/self_rag/context_builder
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
- 上传文件落盘 `AGENT_DATA_DIR/uploads/{tenant}/{uuid}{ext}`（跨平台）。

## 5. Go 后端结构（`backend/`）
```
backend/
├── cmd/server/main.go           # 装配：config→infra→repo→service→handler→router→HTTP
├── internal/
│   ├── api/                     # router.go + middleware/{auth,rbac,tenant,trace,ratelimit,recover,timeout,accesslog}
│   │   └── handler/{auth,diagnose,documents,cases,devices,faultrecords,risk,stats,health}.go
│   ├── service/                 # 业务编排（agentclient 熔断重试、会话状态、风险强制）
│   ├── repository/              # MySQL：显式列名 SQL，强制 tenant_id 条件
│   ├── domain/                  # 实体与 DTO
│   └── infra/{mysql,redis,agentclient,breaker}
├── migrations/0001_init.sql     # 9 表 DDL + 索引（显式列，含 created_at 全表）
└── go.mod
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
- 上传：扩展名白名单（pdf/png/jpg/jpeg/doc/docx/xlsx/txt/md）+ 大小上限 + 魔数嗅探（PDF/JPEG/PNG/ZIP）。
- 注入防护：全 SQL 参数化；CORS 白名单；请求体大小限制。

## 8. 可观测性
- trace_id：Go 生成 32hex（优先透传 `X-Trace-Id`）→ contextvars/ctx → 日志字段 + 响应头 + agent 调用头。
- Go 访问日志：method path status latency tenant user trace。
- Prometheus `/metrics`：http 请求计数/时延直方图、agent 调用计数/失败、熔断状态。
- agent 结构化日志：JSON 行、trace_id 注入、LLM 调用耗时/Token 记录（Langfuse 预留接口）。
