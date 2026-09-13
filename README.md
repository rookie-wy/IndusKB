# IndusKB · 工业设备售后知识库 Agent

**工业设备智能诊断与知识管理平台** —— 基于大语言模型和检索增强生成（RAG）技术，为注塑机、CNC、包装线等大型设备制造商提供全链路售后服务支持：多语言故障输入、混合检索、引导式交互诊断、高风险操作强制确认、经验快速沉淀，显著降低平均故障修复时间（MTTR）。

> 本仓库为 v3.0 企业级重构版：**Go 后端网关 + React/TS 前端 + Python Agent 服务** 的 monorepo。
> v2.2（FastAPI 单体 + Streamlit 原型）完整保留在 git 历史（提交 `61438f5`），能力与缺陷对照见 [docs/REQUIREMENTS.md](docs/REQUIREMENTS.md)。

---

## ✨ 核心功能（全部继承 v2.2 并增强）

- **多语言实体提取与翻译**：自动识别设备型号、故障代码、症状并标准化为中文。
- **知识文档自动入库**：PDF / 图片 / docx / xlsx / txt / md，MinerU → pdfplumber → OCR 三级降级解析，512/64 智能分块，BGE-M3 向量化入 ChromaDB（cosine）。
- **增强混合检索**：HyDE 改写 → 稠密（BGE-M3）+ 稀疏（BM25 + jieba 中文分词）双路召回 → RRF 融合（k=60）→ Cross-Encoder 重排 → Self-RAG 自校验。
- **引导式多轮诊断**：置信度不足时主动反问，最多 3 轮，轮次与会话由网关 Redis 管理（agent 无状态、可水平扩展）。
- **结构化诊断报告**：可能原因（按概率排序）+ 排查步骤 + 备件清单 + 手册出处溯源。
- **高风险操作二次确认与审计**：Agent 标记 + 网关强制扫描双保险；确认需工号+备注，写入只追加审计表（admin 可查）。
- **临时知识快速发布**：维修案例秒级入库（权重 0.5、待审核水印），24h 内被查看 ≥5 次自动进入审核流程。
- **企业级工程**：JWT 登录 + RBAC 三角色、多租户三层强制隔离、统一错误码与 trace_id 全链路、限流/熔断/重试/优雅停机、Prometheus 指标、健康检查、CI、一键部署。

## 🏗️ 架构

```
浏览器 ── nginx(frontend:80) ── /api ──▶ backend(Go :8000) ── X-Internal-Token ──▶ agent(Python :8100)
                                          │                                        │
                                       MySQL 8                                 ChromaDB
                                       Redis 7                                 LLM(DeepSeek)
```

| 模块 | 技术 | 职责 |
|------|------|------|
| [backend/](backend) | Go 1.22+ / Gin | 统一入口：认证/RBAC/租户/限流/审计/业务库/会话编排 |
| [agent/](agent) | Python 3.11 / FastAPI / LangGraph | 实体提取、RAG 全管线、结构化诊断、文档解析向量化 |
| [frontend/](frontend) | React 18 + TypeScript + AntD 5 | 诊断工作台、知识/案例/设备管理、审计、看板 |
| [deploy/](deploy) | Docker Compose | 6 服务编排（mysql/redis/chroma/agent/backend/frontend） |
| [docs/](docs) | Markdown | [需求文档 v3.0](docs/REQUIREMENTS.md) · [架构设计](docs/ARCHITECTURE.md) · [API 参考](docs/API.md) · [进度](docs/PROGRESS.md) |

## 🚀 快速开始（Docker Compose 一键部署）

```bash
cp .env.example .env        # 填写 JWT_SECRET / INTERNAL_TOKEN / LLM API Key
docker compose -f deploy/docker-compose.yml up -d --build
# 首次启动 agent 需下载 BGE-M3 模型（约 2.3GB），可设 HF_LOCAL_FILES_ONLY=true 离线
```

- 前端：http://localhost （默认账号 `admin / admin123`，请立即修改 `ADMIN_DEFAULT_PASSWORD`）
- 后端 API：http://localhost:8000/healthz · Swagger 契约见 [docs/API.md](docs/API.md)
- Agent 内部健康：http://localhost:8100/internal/health（需 X-Internal-Token）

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
make test        # 全部：agent pytest(40) + backend go test + frontend tsc
make test-agent
make test-backend
```

## ⚙️ 关键配置

| 变量 | 说明 | 默认 |
|------|------|------|
| `JWT_SECRET` | JWT 签名密钥（production 必填，拒绝 change-me） | dev 临时值 |
| `INTERNAL_TOKEN` | 网关 ↔ agent 内部调用鉴权（production 必填） | - |
| `MYSQL_DSN` | 业务库连接串 | localhost:3306/industrial_kb |
| `REDIS_URL` | 会话/暂存/计数 | redis://localhost:6379/0 |
| `CHROMA_HOST/PORT` | 向量库 | localhost:8001 |
| `LLM_MODEL` / `LLM_BACKUP_MODELS` | 主/备模型（LiteLLM 格式） | deepseek/deepseek-chat |
| `EMBEDDING_MODEL_PATH` | BGE-M3 路径 | BAAI/bge-m3 |
| `HIGH_RISK_KEYWORDS` | 高风险词库（逗号分隔，网关与 agent 同源） | 短接,旁路,带电操作… |
| `UPLOAD_DIR` | 上传目录（backend 与 agent 须共享） | ./data/uploads |

全量见 [.env.example](.env.example)。

## 📁 项目结构

```
induskb/
├── backend/          # Go 网关（cmd/server + internal/{api,service,repository,infra,config} + migrations）
├── agent/            # Python Agent（agent/{graph,nodes,services,core,api,schemas} + tests）
├── frontend/         # React+TS（src/{pages,components,api,auth}）
├── deploy/           # docker-compose.yml
├── docs/             # REQUIREMENTS / ARCHITECTURE / API / PROGRESS
├── scripts/          # 辅助脚本
├── Makefile          # make test / up / down / build
└── .github/workflows # CI（agent + backend + frontend）
```

## 📌 已知限制与路线图（v3.x → v4.0）

- 知识图谱（Neo4j）与故障树编辑器、多模态诊断（振动/热像）、IoT 接入、规则编译器与边缘离线包、翻译质量抽检 —— 继承 v2.2 规划，见 [docs/REQUIREMENTS.md §11](docs/REQUIREMENTS.md)。
- 本镜像未打包 PaddleOCR/MinerU（扫描件 OCR 自动降级）；需要时在 agent 镜像追加 `[ocr]` extra。
- LLM 无 Key 时诊断链路显式报错（不静默降级）。

## 📄 许可证

MIT License
