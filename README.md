# IndusKB · 工业设备售后知识库 Agent

**工业设备智能诊断与知识管理平台** —— 基于大语言模型和检索增强生成（RAG）技术，为注塑机、CNC、包装线等大型设备制造商提供全链路售后服务支持：多语言故障输入、混合检索、引导式交互诊断、高风险操作强制确认、经验快速沉淀，显著降低平均故障修复时间（MTTR）。

> 本仓库为 v3.0 企业级重构版：**Go 后端网关 + React/TS 前端 + Python Agent 服务** 的 monorepo。
> v2.2（FastAPI 单体 + Streamlit 原型）完整保留在 git 历史（提交 `61438f5`），能力与缺陷对照见 [docs/REQUIREMENTS.md](docs/REQUIREMENTS.md)。

**📚 文档**：[docs/README.md](docs/README.md) 索引 · [需求基线](docs/REQUIREMENTS.md) · [架构设计](docs/ARCHITECTURE.md) · [API 契约](docs/API.md) · [实施进度](docs/PROGRESS.md) · [缺陷与优化清单](docs/OPTIMIZATION.md) · [RAG 评测报告](docs/RAG_EVAL.md) · [归档](docs/archive/)

---

## ✨ 核心功能（全部继承 v2.2 并增强）

- **多语言实体提取与翻译**：自动识别设备型号、故障代码、症状并标准化为中文。
- **知识文档自动入库**：PDF / 图片 / docx / xlsx / txt / md，三级降级解析（MinerU → pdfplumber → PaddleOCR），512/64 智能分块，BGE-M3 向量化入 ChromaDB（cosine）。
- **增强混合检索**：HyDE 改写 → 稠密（BGE-M3）+ 稀疏（BM25 + jieba 中文分词）双路召回 → RRF 融合（k=60）→ Cross-Encoder 重排 → Self-RAG 自校验。
- **引导式多轮诊断**：置信度不足时主动反问，最多 3 轮，轮次与会话由网关 Redis 管理（agent 无状态、可水平扩展）；对话可恢复（刷新不丢失）。
- **结构化诊断报告**：可能原因（按概率排序）+ 排查步骤 + 备件清单 + 手册出处溯源。
- **高风险操作二次确认与审计**：Agent 标记 + 网关强制扫描双保险；确认需工号+备注，写入只追加审计表（admin 可查）。
- **临时知识快速发布**：维修案例秒级入库（权重 0.5、待审核水印），查看详情即累计浏览，24h 内达 5 次自动提示进入审核流程。
- **企业级工程**：JWT 登录 + RBAC 三角色、多租户三层强制隔离、统一错误码与 trace_id 全链路、限流/熔断/重试/优雅停机、Prometheus 业务指标 + 告警规则、健康检查、CI、一键部署。

## 📊 评测与验证（2026-12-18 实测）

固定小语料：16 段**人工编写**的虚构设备手册片段（注塑机/CNC/包装线/通用安全）+ 20 条问题（16 条可回答、4 条领域外），脚本 `scripts/eval_rag.py` 直接调用生产检索实现（仅把 Chroma 取数指向内存集合），完整方法/命令/负结果见 [docs/RAG_EVAL.md](docs/RAG_EVAL.md)，原始 JSON 见 [results/rag_eval.json](results/rag_eval.json)。

| 检索阶段（Top-5） | Hit@1 | Hit@3 | MRR@5 | 平均延迟/查询 |
|---|---:|---:|---:|---:|
| 稀疏 BM25（jieba） | 1.000 | 1.000 | 1.000 | 98 ms |
| 稠密 BGE-M3 | 1.000 | 1.000 | 1.000 | 456 ms |
| 稠密 + HyDE 改写 | **0.938** | 0.938 | 0.938 | 1796 ms |
| 稠密 + 稀疏 → RRF(k=60) | 1.000 | 1.000 | 1.000 | 554 ms |
| RRF + Cross-Encoder 重排（阈值 0.4） | 1.000 | 1.000 | 1.000 | **10931 ms** |

- **Self-RAG 闸门**：可回答判「充分」**16/16**；领域外判「不足」**4/4**（且重排阈值 0.4 已把这 4 条过滤为空，双闸门结论一致）。
- **全链路诊断（真实 DeepSeek + 内存向量库）**：`run_diagnosis` 对「注塑机螺杆打滑，计量不稳导致产品缺料怎么办」输出 `status=completed`、`top_score=0.9981`、4 条可能原因 + 4 步排查 + 1 条出处引用，耗时 22.2s，高风险扫描无命中 —— 验证 LLM happy-path 可跑通。
- **如实记录的负结果**：本语料主题区分度低、指标触顶，**不能**证明混合检索/重排更优；HyDE 反而 1/16 错检且每查询多 ~1.3s；Cross-Encoder 在 CPU 上 10.9s/查询、无可见收益（候选 8–13 个/查询）。结论与后续口径见 [docs/RAG_EVAL.md](docs/RAG_EVAL.md)。

## 🏗️ 架构

```
浏览器 ── nginx(frontend:80) ── /api ──▶ backend(Go :8000) ── X-Internal-Token ──▶ agent(Python :8100)
                                          │                                        │
                                       MySQL 8                                 ChromaDB
                                       Redis 7                                 LLM(DeepSeek)
```

| 模块 | 技术 | 职责 |
|------|------|------|
| [backend/](backend) | Go 1.27.1 / Gin | 统一入口：认证/RBAC/租户/限流/审计/业务库/会话编排（27 条路由） |
| [agent/](agent) | Python 3.11 / FastAPI / LangGraph | 实体提取、RAG 全管线、结构化诊断、文档解析向量化（7 节点图 + 5 条内部接口） |
| [frontend/](frontend) | React 18 + TypeScript + AntD 5 | 诊断工作台、知识/案例/设备/维修记录管理、审计、看板（9 页面） |
| [deploy/](deploy) | Docker Compose | 6 服务编排（mysql/redis/chroma/agent/backend/frontend）；`--profile monitoring` 追加 Prometheus |
| [docs/](docs) | Markdown | [索引](docs/README.md) · [需求 v3.0](docs/REQUIREMENTS.md) · [架构](docs/ARCHITECTURE.md) · [API](docs/API.md) · [进度](docs/PROGRESS.md) · [缺陷清单](docs/OPTIMIZATION.md) |

## 🚀 快速开始（Docker Compose 一键部署）

```bash
cp .env.example .env        # 必填 JWT_SECRET / INTERNAL_TOKEN / ADMIN_DEFAULT_PASSWORD / LLM API Key
make up                     # 等价于 docker compose -f deploy/docker-compose.yml up -d --build
# 首次启动 agent 需下载 BGE-M3 模型（约 2.3GB），可设 HF_LOCAL_FILES_ONLY=true 离线
```

> 生产环境缺少 `JWT_SECRET` / `INTERNAL_TOKEN` / `ADMIN_DEFAULT_PASSWORD` 时会**拒绝启动**（不允许内置默认凭据上线）。

- 前端：http://localhost （默认账号 `admin`，密码为 `.env` 中的 `ADMIN_DEFAULT_PASSWORD`；开发环境缺省为 `admin123`）
- 后端 API：http://localhost:8000/livez（存活）· /healthz（依赖就绪）· /metrics（Prometheus）· 接口契约见 [docs/API.md](docs/API.md)
- Agent 内部健康：http://localhost:8100/internal/health（需 `X-Internal-Token`，支持 GET/POST）

## ✅ 质量与验证

| 项 | 命令 | 当前状态 |
|---|---|---|
| Go 后端 | `make test-backend`（`go vet` + `gofmt` + `go test`） | **37/37 通过** |
| Python Agent | `make test-agent`（pytest） | **80/80 通过**（含 RAG 评测指标 3 项） |
| RAG 评测 | `.venv311\Scripts\python scripts\eval_rag.py` | 见上节「评测与验证」，结果写入 `results/rag_eval.json` |
| 前端 | `make test-frontend`（`tsc --noEmit`） | 类型检查干净，构建通过 |
| 告警规则 | `make check-alerts` | 9 条规则引用的指标均已注册 |
| 端到端冒烟 | `python scripts/smoke_e2e.py` | 12/12 通过（需依赖服务就绪） |

项目历经全量缺陷排查与模块补全：确认并修复 **47 项**缺陷（含前端登录不可用、OCR 通道不可用、MinerU 解析分支必然失败等 P0 问题），并补全 **11 处「文档已定义但未实现/未接线」** 的功能。所有结论均附代码证据与回归测试，明细见 [docs/OPTIMIZATION.md](docs/OPTIMIZATION.md)。

## 🧑‍💻 本地开发

```bash
# 1. 依赖服务
docker compose -f deploy/docker-compose.yml up -d mysql redis chroma

# 2. Python Agent（使用项目 .venv311，Python 3.11）
uv pip install --python .venv311 -r agent/requirements.txt
cd agent && ../.venv311/Scripts/python -m uvicorn agent.api.app:create_app --factory --port 8100 --reload

# 3. Go 后端（migrations 自动执行、admin 自动种子）
cd backend && go run ./cmd/server        # :8000

# 4. 前端
cd frontend && npm install && npm run dev   # :5173（/api 代理到 :8000）
```

## 🧪 测试

```bash
make test           # 全部：agent pytest + backend go test + frontend tsc
make test-agent     # Python Agent（pytest）
make test-backend   # Go 后端（go test）
make test-frontend  # 前端类型检查（tsc --noEmit）
make check-alerts   # 校验 Prometheus 告警规则引用的指标均存在
```

端到端冒烟（需先启动依赖服务，见 [docs/PROGRESS.md §四](docs/PROGRESS.md)）：

```bash
python scripts/smoke_e2e.py
```

## 📊 监控（可选）

```bash
make monitoring     # 启动全栈 + Prometheus（6 → 7 服务），访问 http://localhost:9090
```

- 指标来自 backend `/metrics`（业务指标 + runtime/进程）；agent 不单独暴露指标，其调用情况经 backend 侧 `induskb_agent_*` 观测。
- 告警规则：[deploy/prometheus/alerts.yml](deploy/prometheus/alerts.yml)（9 条）。**未配置 Alertmanager 接收渠道**，需按运维环境补充。
- 规则引用了不存在的指标会**永久沉默**，故 `make check-alerts` 已纳入 CI 强制校验。

## ⚙️ 关键配置

Docker Compose 部署时，服务间地址由 compose 自动注入（服务名即主机名），**只需填写安全与 LLM 相关变量**：

| 变量 | 说明 | 默认 |
|------|------|------|
| `JWT_SECRET` | JWT 签名密钥（production 必填，拒绝默认值启动） | 需自行生成 |
| `INTERNAL_TOKEN` | 网关 ↔ agent 内部调用鉴权（production 必填） | 需自行生成 |
| `ADMIN_DEFAULT_PASSWORD` | 种子管理员密码（**production 必填**，缺失拒绝启动；首次登录后请立即修改） | 开发环境 admin123 |
| `DEEPSEEK_API_KEY` / `OPENAI_API_KEY` | LLM 凭据，缺失时诊断链路显式报错（不静默降级） | 空 |
| `LLM_MODEL` / `LLM_BACKUP_MODELS` | 主/备模型（LiteLLM 格式），逗号分隔按序降级 | deepseek/deepseek-chat |
| `EMBEDDING_MODEL_PATH` | BGE-M3 路径（约 2.3GB，首次启动下载） | BAAI/bge-m3 |
| `RERANKER_MODEL_PATH` | bge-reranker-v2-m3 路径（重排，未配置/加载失败时降级为保留融合顺序） | BAAI/bge-reranker-v2-m3 |
| `HF_LOCAL_FILES_ONLY` | 离线模式（模型已预置时设 true） | false |
| `HIGH_RISK_KEYWORDS` | 高风险词库（逗号分隔，网关与 agent 同源） | 短接,旁路,带电操作,拆卸安全装置,屏蔽报警 |
| `MAX_UPLOAD_MB` / `ALLOWED_UPLOAD_EXTS` | 上传大小上限 / 扩展名白名单（默认不含 `.doc`） | 50 / pdf,png,jpg,jpeg,docx,xlsx,txt,md |
| `MAX_BODY_KB` | 非 multipart 请求体上限（防超大 JSON 耗尽内存） | 1024 |
| `STATS_CACHE_SEC` | 看板统计缓存 TTL（`0` 关闭，退化为实时 COUNT） | 30 |
| `PROXY_TRUSTED_CIDRS` | 可信反向代理网段；`none` 表示不信任任何代理（防 XFF 伪造绕过限流） | 私有网段 |
| `CORS_ORIGINS` | 前端访问地址白名单 | http://localhost |
| `MYSQL_BIND` / `REDIS_BIND` / `CHROMA_BIND` / `BACKEND_BIND` | 各服务端口绑定地址（默认仅回环，不暴露公网） | 127.0.0.1 |

**本地开发**（非 compose）还需自行设置：`MYSQL_DSN`、`REDIS_URL`、`CHROMA_HOST`/`CHROMA_PORT`、`UPLOAD_DIR`（Go 侧）、`DATA_DIR`（agent 侧）。

> ⚠️ `UPLOAD_DIR`（Go 落盘）与 `DATA_DIR`（agent 读取，上传目录为 `DATA_DIR/uploads`）**必须指向同一共享卷**，否则 agent 无法读取上传文件。

全量模板见 [.env.example](.env.example)，配置说明见 [docs/REQUIREMENTS.md §7](docs/REQUIREMENTS.md)。

## 📁 项目结构

```
induskb/
├── backend/          # Go 网关（cmd/server + internal/{api,service,repository,domain,infra,metrics} + pkg + migrations）
├── agent/            # Python Agent（agent/{graph,nodes,services,core,api} + tests）
├── frontend/         # React+TS（src/{pages,components,api,auth}）
├── deploy/           # docker-compose.yml（6 服务）
│   └── prometheus/   # 抓取配置 + 告警规则（monitoring profile）
├── docs/             # README(索引) / REQUIREMENTS / ARCHITECTURE / API / PROGRESS / OPTIMIZATION / RAG_EVAL
│   └── archive/      # 重构过程归档（findings / task_plan / progress-log，冻结）
├── scripts/          # smoke_e2e.py 端到端冒烟 · check_alerts.py 告警规则校验 · eval_rag.py RAG 评测
│   └── eval_data/    # 虚构评测语料（16 段手册片段）+ 20 条标注问题
├── results/          # 评测产物（含 rag_eval.json）
├── Makefile          # make test / check-alerts / up / monitoring / down / build
└── .github/workflows # CI（agent + backend + frontend + ops）
```

## 📌 已知限制与路线图（v3.x → v4.0）

- **LLM happy-path 已在评测语料上跑通，真实业务语料仍待验证**：`scripts/eval_rag.py` 在 16 段虚构手册 / 20 条问题上用真实 DeepSeek 跑通「实体提取→分类→HyDE→混合检索→重排→Self-RAG→结构化报告→风险扫描」全链路（1 条查询，22.2s）；更大规模真实手册上的稳定性和指标（含 MinerU 路径）仍需继续验证。
- **MinerU 真机推理未跑通**：调用序列与降级路径已由 `agent/tests/test_doc_parsing.py`（真实 PDF + 真实 magic_pdf 类）钉住，但 `doc_analyze` 需 `ultralytics` + 模型权重，需在部署环境安装。当前缺依赖时由 pdfplumber 接管并在日志中如实上报原因。
- **token 存于 localStorage**：XSS 可读取，视安全要求可改 HttpOnly Cookie（需后端配合）。
- `knowledge_triplets` 表未写入（异步三元组抽取属 §11 规划项）；告警规则已就绪但未接 Alertmanager 接收渠道。
- 知识图谱（Neo4j）与故障树编辑器、多模态诊断（振动/热像）、IoT 接入、规则编译器与边缘离线包、翻译质量抽检 —— 继承 v2.2 规划，见 [docs/REQUIREMENTS.md §11](docs/REQUIREMENTS.md)。

完整清单见 [docs/OPTIMIZATION.md §八](docs/OPTIMIZATION.md)。

## 📄 许可证

MIT License
