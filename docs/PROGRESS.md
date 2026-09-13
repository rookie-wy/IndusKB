# IndusKB 重构进度文档（自动快照版）

> 本文件由重构会话维护，记录项目当前状态；并设有定时任务每 30 分钟自动保存快照。
> 详细过程日志见根目录 `progress.md`（会话流水），规划决策见 `task_plan.md` / `findings.md`。

**快照时间**：2026-09-13（定时快照 · 重构已收官，工作区干净）
**总体进度**：6/6 阶段全部完成 ✅ 端到端冒烟 12/12 通过

---

## 一、阶段状态总览

| # | 阶段 | 状态 | 产出物 | Git 提交 |
|---|------|------|--------|----------|
| 0 | 仓库治理与版本控制修复 | ✅ 完成 | 根目录 git 仓库(main)、.gitignore/.gitattributes、legacy 快照、删除 src/ 内嵌仓库与双副本 | `61438f5` `462a4fa` |
| 1 | 需求文档 v3.0 + 架构文档 | ✅ 完成 | docs/REQUIREMENTS.md（能力基线+追溯矩阵+验收标准）、docs/ARCHITECTURE.md | `0298a44` |
| 2 | Python Agent 模块 | ✅ 完成（40/40 测试通过） | agent/ 完整 LangGraph 服务 + internal API + pytest | `69ef93b` |
| 3 | Go 后端模块 | ✅ 完成（12 测试全绿，vet 干净） | backend/ 20 条路由 + 中间件 + 迁移 SQL | `884f40d` |
| 4 | React+TS 前端模块 | ✅ 完成（tsc + vite build 通过，vendor 分包） | frontend/ 7 页面 + API 客户端 + 布局/报告组件 | `c572053` |
| 5 | 部署与工程化 | ✅ 完成 | Dockerfile×3、deploy/docker-compose.yml、Makefile、CI、.env.example、README、docs/API.md | `4a65516` |
| 6 | 端到端验证与收尾 | ✅ 完成 | scripts/smoke_e2e.py 12/12 通过；验证中发现的问题已全部修复 | `9cfc4b0` |

## 二、已完成模块明细

### 阶段 0：仓库治理
- 版本控制修复：根目录 `git init -b main`；`src/.git`（单提交 7af6466）确认无独有价值后删除
- legacy 全量快照入 git 历史（提交 1，234 文件），工作区切换为 monorepo：`backend/ agent/ frontend/ deploy/ docs/ scripts/`

### 阶段 2：Python Agent（`agent/`，Python 3.11 + .venv311）
- 核心能力 100% 保留：实体提取/翻译、自适应分类、HyDE、双路召回、RRF(k=60)、bge-reranker 重排(0.4/Top10)、Self-RAG、引导追问(≤3轮)、高风险词库、文档入库管线、快速分享(权重0.5/24h计数)
- v2.2 缺陷修复：多租户三层隔离（Chroma where / BM25 按租户索引+TTL / SQL 强制 tenant_id）、jieba 中文分词+小语料重叠兜底、Chroma cosine 空间、self-RAG 变体判定、LLM 熔断序与多模型降级、跨平台路径、docx/xlsx 支持
- 新增：结构化诊断报告（synthesize 节点，possible_causes/steps/spare_parts/references，失败启发式兜底）、无状态图（会话由网关管）、`core/clients.py` 惰性单例（稳定测试 patch 点）
- 测试：**40/40 通过**（test_rrf/high_risk_scanner/self_rag/chunking/entity_extractor/adaptive/hyde/sparse_retrieval/synthesizer/api_internal）
- 依赖补装：jieba、python-docx、openpyxl（uv pip --python .venv311）

### 阶段 3：Go 后端（`backend/`，Go 1.27 + Gin）
- 路由 20 条：`/api/v1/auth/login`、diagnose(single/agent/continue)、high-risk/confirm+audit(admin)、documents(upload/list/get)、cases(quick-share/list)、devices CRUD、fault-records、sessions/:id、stats、healthz、/metrics
- 中间件：Trace 透传、JWT+RBAC(admin/expert/engineer)、租户注入、IP 令牌桶限流、访问日志、panic 恢复、CORS 白名单、优雅停机
- 诊断编排：Redis 会话（TTL 24h，轮次/合并 query）；agentclient 带 gobreaker 熔断+重试+X-Internal-Token；**网关级高风险强制扫描（双保险）+ 暂存/确认/审计闭环（修复 v2.2 暂存 None 崩溃）**
- 迁移：`migrations/0001_init.sql` 8 表幂等 DDL（CHECK/唯一哈希/外键/索引），启动自动迁移 + admin 种子
- 测试：service 层 8 用例 + api 层 4 用例（登录→诊断→契约）全绿

### 阶段 4：前端（`frontend/`，React 18 + TS + Vite + AntD 5）—— ✅ 已完成
- 页面：登录页、诊断工作台（对话流+追问应答+高风险强制确认弹窗+结构化报告渲染）、知识文档（拖拽上传/列表）、案例中心（快速分享+待审核水印）、设备台账（登记/列表）、高风险审计（admin）、运营看板
- API 层：axios 封装（token 注入/401 跳登录/统一错误提示/trace 透传）、完整 TS 类型契约
- 构建验证：`npm run build`（tsc --noEmit + vite build）通过，antd/react vendor 分包；产物 frontend/dist 已生成

## 三、近期提交

```
ae4dcd2 docs: finalize requirements acceptance and progress records (all 6 phases complete)
9cfc4b0 fix: end-to-end verification findings across the stack
4a65516 build: deployment tooling, CI and project docs
c572053 feat(frontend): React+TS admin console for diagnosis and knowledge ops
884f40d feat(backend): Go gateway with auth/RBAC, diagnosis orchestration and audit
50ae1d2 docs: record phase 0-2 progress in planning files
69ef93b feat(agent): rebuild Python agent service with LangGraph pipeline and internal API
0298a44 docs: requirements v3.0 and architecture design for the Go/TS/Python restructuring
462a4fa refactor: restructure repository into Go/TS/Python monorepo skeleton
61438f5 chore: legacy snapshot of IndusKB v2.2 (pre-refactor archive)
```

## 四、验证结论与剩余事项

**已验证（本地真实全栈）**：`scripts/smoke_e2e.py` 12/12 —— 登录(JWT)/文档上传(BGE-M3 向量化 3 块)/SHA256 查重/稠密检索 top=0.76/BM25 稀疏 8 命中/租户隔离/维修记录/快速分享/浏览计数第 5 次触发审核/诊断无 Key 优雅报错(50003)/统计/审计查询。三套件回归：agent pytest 40/40、backend go test 全绿、frontend tsc 干净。

**待用户操作**：配置 DeepSeek API Key 后即可走通 LLM 诊断 happy-path（实体提取/引导追问/结构化报告已由单测覆盖）。生产部署：复制 .env.example → 填 JWT_SECRET/INTERNAL_TOKEN/Key → `docker compose -f deploy/docker-compose.yml up -d --build`。

**本地运行实例**（验证后保留）：backend :8000、agent :8100、chroma 容器 induskb-chroma(:8001)、redis(:6379)。停止方式见 README。

## 五、已知风险与备忘

- 本地模型（BGE-M3/reranker）首次加载需下载或配置 `HF_LOCAL_FILES_ONLY`；无 GPU 时 CPU 推理慢
- DeepSeek API Key 需配置（`OPENAI_API_KEY`/`DEEPSEEK_API_KEY`），缺失时诊断链路显式报错
- Docker 共享卷：Go 与 agent 需挂同一 uploads 目录（compose 中统一 `/data/agent-data`）
- production 环境强制要求 `JWT_SECRET`、`INTERNAL_TOKEN` 显式配置
