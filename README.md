## 工业设备售后知识库Agent – README

**工业设备智能诊断与知识管理平台**  
基于大语言模型和检索增强生成（RAG）技术，为注塑机、CNC、包装线等大型设备制造商提供全链路售后服务支持。系统支持多语言故障输入、混合检索、引导式交互诊断、高风险操作拦截、经验快速沉淀，显著降低平均故障修复时间（MTTR），并将隐性知识转化为可复用的企业资产。

---

### ✨ 核心功能

- **多语言实体提取与翻译**  
  自动识别设备型号、故障代码、症状并翻译为中文标准术语，支持中、英、德等多语言输入。
- **知识文档自动入库**  
  上传设备手册、故障代码表（PDF/图片/Excel），系统通过 MinerU + OCR 双链路解析，智能分块（512 tokens）并向量化存储至 ChromaDB。
- **增强混合检索**  
  执行 HyDE 查询改写 → 稠密向量 + BM25 稀疏双路召回 → RRF 融合 → Cross-Encoder 重排序 → Self-RAG 自校验，确保 Top3 准确率 ≥ 90%。
- **引导式多轮诊断**  
  当首轮检索置信度不足时，系统主动反问工程师以补充症状，最多交互 3 轮，模拟资深专家的诊断思路。
- **高风险操作二次确认与审计**  
  自动识别“短接”“带电操作”等危险操作关键词，前端强制二次确认，确认动作记录至不可篡改审计日志，满足工业安全合规要求。
- **临时知识快速发布**  
  工程师解决故障后可一键分享案例，秒级进入向量库并被全局检索，24 小时内被查看 5 次则自动通知知识工程师审核转正。
- **Agent 状态机编排**  
  基于 LangGraph 的完整诊断流程（实体提取→分类→检索→风险扫描→引导→终结），支持状态持久化与断点恢复。
- **安全与可靠性**  
  JWT 鉴权 + slowapi 限流；LLM 调用三态熔断 + 指数退避重试；高风险操作 100% 拦截；结构化日志与 trace_id 追踪。

---

### 🛠️ 技术栈

| 类别 | 技术选型 | 说明 |
|------|----------|------|
| 后端框架 | FastAPI + Uvicorn | 高性能异步 API 网关 |
| 大模型网关 | LiteLLM (DeepSeek) | 统一接入云端模型，支持熔断/重试 |
| Agent 编排 | LangGraph | 多步骤流程、条件分支、状态检查点 |
| 向量数据库 | ChromaDB | 存储知识块向量及元数据 |
| 关系数据库 | MySQL | 设备、文档、案例、审计日志等业务数据 |
| 缓存与锁 | Redis | 会话状态、高风险暂存、分布式锁、幂等键 |
| 消息队列 | Celery + Redis | 异步文档解析、三元组抽取（预留） |
| 嵌入模型 | BGE‑M3 (优先) / MiniLM (降级) | 生成文本向量用于稠密检索 |
| 重排序模型 | BGE‑Reranker‑v2‑m3 | Cross‑Encoder 精排 |
| 文档解析 | MinerU / pdfplumber | PDF 文本与结构提取 |
| 图像OCR | PaddleOCR | 图片型文档与扫描件文本提取 |
| 语义缓存 | GPTCache (预留) | 减少重复 LLM 调用 |
| 监控 | LangFuse + Prometheus (预留) | 链路追踪与指标暴露 |
| 部署 | Docker Compose | 一键启动 MySQL、Redis、ChromaDB |
| 前端 | Streamlit (原型) | 对话诊断、文档上传、案例分享 |

---

### 🚀 快速开始

#### 环境要求
- Python 3.11（**必须**，3.13 存在库兼容问题）
- Docker 20.10+（用于运行 MySQL、Redis、ChromaDB）
- DeepSeek API Key（或兼容的 OpenAI 格式 Key）

#### 1. 克隆仓库并安装依赖
```bash
git clone <your-repo-url>
cd industrial_kb_agent
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

#### 2. 配置环境变量
```bash
cp .env.example .env
# 编辑 .env，填入 DEEPSEEK_API_KEY 和 OPENAI_API_KEY（可使用同一个 DeepSeek Key）
# 根据需要修改数据库连接、Redis 地址等
```

#### 3. 启动依赖服务
```bash
docker-compose up -d db redis chroma
```

#### 4. 初始化数据库
```bash
# 连接 MySQL（默认端口 3306，root 密码为 password）
mysql -u root -ppassword < ikb/db/init_db.sql
```

#### 5. 启动后端服务
```bash
export PYTHONPATH=src   # Windows PowerShell: $env:PYTHONPATH="src"
uvicorn ikb.main:app --host 0.0.0.0 --port 8000 --reload
```
访问 `http://localhost:8000/docs` 可查看交互式 API 文档。

#### 6. 启动前端（可选）
```bash
streamlit run frontend_app.py --server.port 8501
```
浏览器打开 `http://localhost:8501` 进入对话诊断界面。

#### 7. （可选）启动 Celery Worker
```bash
celery -A ikb.infrastructure.celery_app worker -l info -Q default
```

---

### 📁 项目结构

```
industrial_kb_agent/
├── ikb/                        # 主应用包
│   ├── main.py                 # FastAPI 入口
│   ├── core/                   # 配置、异常、安全、日志
│   ├── api/v1/                 # 路由：diagnose, diagnose_agent, documents, cases, confirm_high_risk
│   ├── db/                     # MySQL 会话、DDL、Repository
│   ├── models/                 # 领域实体、Pydantic 模型
│   ├── services/               # 业务逻辑
│   │   ├── parsing/            # 实体提取、工具
│   │   ├── rag/                # 检索、重排序、HyDE、自适应分类
│   │   ├── ingestion/          # 文档解析、分块、向量化、快速分享
│   │   └── safety/             # 高风险扫描
│   ├── agents/                 # LangGraph 状态图与节点
│   └── infrastructure/         # LLM、Redis、Chroma、Celery、MCP、模型封装
├── frontend_app.py             # Streamlit 原型界面
├── docker-compose.yml          # 依赖服务编排
├── requirements.txt            # Python 依赖
├── .env.example                # 环境变量模板
└── README.md                   # 本文件
```

---

### 📖 API 参考

#### 诊断接口
`POST /api/v1/diagnose`  
单次诊断请求。  
请求体：
```json
{
  "query": "注塑机AH-850射出单元压力不稳",
  "device_id": "dev-001",
  "language": "zh"
}
```
响应：
```json
{
  "code": 200,
  "data": {
    "session_id": "...",
    "status": "completed | need_risk_confirm",
    "result": {
      "possible_causes": [...],
      "steps": [...],
      "spare_parts": [...],
      "references": ["手册P3-22"]
    }
  }
}
```

`POST /api/v1/diagnose/agent`  
Agent 多轮诊断（支持引导）。请求类似，返回可能包含 `question` 字段，前端需展示问题并调用 `/diagnose/agent/continue` 继续。

`POST /api/v1/diagnose/agent/continue`  
传入 `thread_id` 和 `answer`，恢复暂存的诊断流程。

#### 文档管理
`POST /api/v1/documents/upload`  
上传 PDF 或图片文件，自动解析并向量化。

#### 案例分享
`POST /api/v1/cases/quick_share`  
将故障记录快速发布为临时案例。

#### 高风险确认
`POST /api/v1/confirm_high_risk`  
确认高风险操作并记录审计日志。

（详细接口说明请访问 Swagger UI：`/docs`）

---

### ⚙️ 配置说明

主要环境变量见 `.env.example`，关键参数：

| 变量 | 说明 | 默认值 |
|------|------|--------|
| `DATABASE_URL` | MySQL 连接串 | `mysql+pymysql://root:password@localhost:3306/industrial_kb` |
| `REDIS_URL` | Redis 连接串 | `redis://localhost:6379/0` |
| `CHROMA_HOST` / `CHROMA_PORT` | ChromaDB 地址 | `localhost` / `8001` |
| `LITELLM_MODEL` | 默认 LLM 模型 | `deepseek/deepseek-chat` |
| `EMBEDDING_DEVICE` | 嵌入模型设备 | `cpu` |
| `HIGH_RISK_KEYWORDS` | 高风险关键词列表 | 见 `ikb/core/constants.py` |

---

### 🧪 测试

```bash
pytest tests/ -v
```
测试覆盖实体提取、自适应分类、HyDE 改写、高风险扫描、RRF 融合、API 端点等核心模块。

---

### 📌 已知限制与后续计划

- **知识图谱**：当前仅依赖文本 RAG，未来将集成 Neo4j 以支持故障树推理。
- **多模态诊断**：振动、热像分析工具接口已预留，待对接具体模型服务。
- **边缘端离线部署**：尚未实现，建议作为独立项目开发。
- **移动端前端**：当前为 Streamlit 原型，企业部署需使用 React/Vue 重建。

---

### 📄 许可证

本项目采用 [MIT License](LICENSE)。