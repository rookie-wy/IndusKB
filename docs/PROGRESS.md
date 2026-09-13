# IndusKB 重构进度文档（自动快照版）

> 本文件由重构会话维护，记录项目当前状态；并设有定时任务每 30 分钟自动保存快照。
> 详细过程日志见根目录 `progress.md`（会话流水），规划决策见 `task_plan.md` / `findings.md`。

**快照时间**：2026-09-13（会话实时更新）
**总体进度**：6 个阶段中 5 个已完成，前端模块编码完成、构建验证进行中

---

## 一、阶段状态总览

| # | 阶段 | 状态 | 产出物 | Git 提交 |
|---|------|------|--------|----------|
| 0 | 仓库治理与版本控制修复 | ✅ 完成 | 根目录 git 仓库(main)、.gitignore/.gitattributes、legacy 快照、删除 src/ 内嵌仓库与双副本 | `61438f5` `462a4fa` |
| 1 | 需求文档 v3.0 + 架构文档 | ✅ 完成 | docs/REQUIREMENTS.md（能力基线+追溯矩阵+验收标准）、docs/ARCHITECTURE.md | `0298a44` |
| 2 | Python Agent 模块 | ✅ 完成（40/40 测试通过） | agent/ 完整 LangGraph 服务 + internal API + pytest | `69ef93b` |
| 3 | Go 后端模块 | ✅ 完成（12 测试全绿，vet 干净） | backend/ 20 条路由 + 中间件 + 迁移 SQL | `884f40d` |
| 4 | React+TS 前端模块 | 🔄 进行中（编码完成，npm install 已完成，待 tsc+build 验证） | frontend/ 7 页面 + API 客户端 + 布局/报告组件 | 待提交 |
| 5 | 部署与工程化 | ⬜ 未开始 | Dockerfile×3、docker-compose、Makefile、CI、README | - |
| 6 | 端到端验证与收尾 | ⬜ 未开始 | 集成冒烟、文档终稿 | - |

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

### 阶段 4：前端（`frontend/`，React 18 + TS + Vite + AntD 5）——当前进行中
- 已写完：登录页、诊断工作台（对话流+追问应答+高风险强制确认弹窗+结构化报告渲染）、知识文档（拖拽上传/列表）、案例中心（快速分享+待审核水印）、设备台账（登记/列表）、高风险审计（admin）、运营看板
- API 层：axios 封装（token 注入/401 跳登录/统一错误提示/trace 透传）、完整 TS 类型契约
- **npm install 已完成（exit 0）**；待执行 `npm run build`（tsc --noEmit + vite build）验证

## 三、近期提交

```
884f40d feat(backend): Go gateway with auth/RBAC, diagnosis orchestration and audit
50ae1d2 docs: record phase 0-2 progress in planning files
69ef93b feat(agent): rebuild Python agent service with LangGraph pipeline and internal API
0298a44 docs: requirements v3.0 and architecture design for the Go/TS/Python restructuring
462a4fa refactor: restructure repository into Go/TS/Python monorepo skeleton
61438f5 chore: legacy snapshot of IndusKB v2.2 (pre-refactor archive)
```

## 四、下一步计划

1. **阶段 4 收尾**：`npm run build` 通过后 git 提交前端模块
2. **阶段 5 部署工程化**：backend/agent/frontend 三个 Dockerfile、deploy/docker-compose.yml（7 服务+健康检查+共享上传卷）、Makefile、GitHub Actions CI、.env.example、根 README 重写
3. **阶段 6 端到端验证**：起 docker compose 冒烟（登录→上传→诊断→追问→高风险确认→快速分享→审计查询），核对 docs/REQUIREMENTS.md 验收标准，更新需求文档与任务进度终稿

## 五、已知风险与备忘

- 本地模型（BGE-M3/reranker）首次加载需下载或配置 `HF_LOCAL_FILES_ONLY`；无 GPU 时 CPU 推理慢
- DeepSeek API Key 需配置（`OPENAI_API_KEY`/`DEEPSEEK_API_KEY`），缺失时诊断链路显式报错
- Docker 共享卷：Go 与 agent 需挂同一 uploads 目录（compose 中统一 `/data/agent-data`）
- production 环境强制要求 `JWT_SECRET`、`INTERNAL_TOKEN` 显式配置
