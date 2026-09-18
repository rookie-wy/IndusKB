# IndusKB 实施进度（单一真相源）

> 本文汇总 v2.2 → v3.0 重构的最终实施状态。**查询进度只看本文。**
> 原始会话流水与阶段决策已归档至 [archive/](archive/)（冻结，仅供追溯）。
> 配套：[REQUIREMENTS.md](REQUIREMENTS.md) 需求基线（验收标准 §5）· [ARCHITECTURE.md](ARCHITECTURE.md) · [API.md](API.md) · [README.md](README.md) 文档索引

**状态**：6/6 阶段全部完成 ✅ ｜ 端到端冒烟 12/12 通过 ｜ 模块实现已按需求文档补齐
**最后更新**：2026-09-18

> **后续轮次**：
> 1. 2026-09-18 全量缺陷排查，确认并修复 47 项缺陷（含前端登录不可用、OCR 通道不可用、
>    MinerU 解析分支必然失败等 P0 问题）——见 [OPTIMIZATION.md](OPTIMIZATION.md) §一~§五。
> 2. 2026-09-18 按 `REQUIREMENTS.md §4` 模块定义逐条核对，补齐 **7 处「文档已定义但未实现/未接线」**
>    的功能（设备 CRUD、案例浏览计数接线、文档/案例详情、会话恢复、诊断关联设备、
>    Prometheus 业务指标、cost_records 用量记录）——见 §六。
> 3. 2026-09-18 补全遗留事项：维修记录 CRUD（含前端页面，此前 `POST /fault-records` 无调用方导致
>    案例中心下拉恒为空）、Prometheus 告警规则 9 条（`--profile monitoring`）、看板统计缓存、
>    MinerU 链路验证（真实 PDF + 真实 magic_pdf）——见 §七。
>
> 测试基线：Go **37** 用例、Python **77** 用例、前端 tsc + 构建通过、`make check-alerts` 通过。路由 **27** 条。

---

## 一、阶段状态总览

| # | 阶段 | 状态 | 产出物 | Git 提交 |
|---|------|------|--------|----------|
| 0 | 仓库治理与版本控制修复 | ✅ 完成 | 根目录 git 仓库(main)、.gitignore/.gitattributes、legacy 快照、删除 src/ 内嵌仓库与双副本 | `61438f5` `462a4fa` |
| 1 | 需求文档 v3.0 + 架构文档 | ✅ 完成 | docs/REQUIREMENTS.md（能力基线+追溯矩阵+验收标准）、docs/ARCHITECTURE.md | `0298a44` |
| 2 | Python Agent 模块 | ✅ 完成（40/40 测试通过） | agent/ 完整 LangGraph 服务 + internal API + pytest | `69ef93b` |
| 3 | Go 后端模块 | ✅ 完成（12 测试全绿，vet 干净） | backend/ 21 条路由 + 中间件 + 迁移 SQL | `884f40d` |
| 4 | React+TS 前端模块 | ✅ 完成（tsc + vite build 通过，vendor 分包） | frontend/ 7 页面 + API 客户端 + 布局/报告组件 | `c572053` |
| 5 | 部署与工程化 | ✅ 完成 | Dockerfile×3、deploy/docker-compose.yml、Makefile、CI、.env.example、README、docs/API.md | `4a65516` |
| 6 | 端到端验证与收尾 | ✅ 完成 | scripts/smoke_e2e.py 12/12 通过；验证中发现的问题已全部修复 | `9cfc4b0` |

## 二、模块交付明细

### 阶段 2：Python Agent（`agent/`，Python 3.11 + .venv311）
- 核心能力 100% 保留：实体提取/翻译、自适应分类、HyDE、双路召回、RRF(k=60)、bge-reranker 重排(0.4/Top10)、Self-RAG、引导追问(≤3轮)、高风险词库、文档入库管线、快速分享(权重0.5/24h计数)
- v2.2 缺陷修复：多租户三层隔离（Chroma where / BM25 按租户索引+TTL / SQL 强制 tenant_id）、jieba 中文分词+小语料重叠兜底、Chroma cosine 空间、self-RAG 变体判定、LLM 熔断序与多模型降级、跨平台路径、docx/xlsx 支持
- 新增：结构化诊断报告（`services/diagnosis/synthesizer.py`，由 `rag` 节点调用）、无状态图（会话由网关管）、`core/clients.py` 惰性单例（稳定测试 patch 点）
- 测试：**40/40 通过**（test_rrf/high_risk_scanner/self_rag/chunking/entity_extractor/adaptive/hyde/sparse_retrieval/synthesizer/api_internal）
- 依赖补装：jieba、python-docx、openpyxl

### 阶段 3：Go 后端（`backend/`，go 1.27.1 + Gin）
- 路由 **21 条**：`/healthz`、`/metrics`、`/auth/login`、diagnose(single/agent/continue)、high-risk/confirm+audit(admin)、documents(upload/list/get)、cases(quick-share/list)、devices(创建/列表/详情)、fault-records(创建/列表/详情)、sessions/:id、stats
- 中间件：Trace 透传、JWT+RBAC(admin/expert/engineer)、租户注入、IP 令牌桶限流、访问日志、panic 恢复、CORS 白名单、优雅停机
- 诊断编排：Redis 会话（TTL 24h，轮次/合并 query）；agentclient 带 gobreaker 熔断+重试+X-Internal-Token；**网关级高风险强制扫描（双保险）+ 暂存/确认/审计闭环**（修复 v2.2 暂存 None 崩溃）
- 迁移：`migrations/0001_init.sql` **8 表**幂等 DDL（CHECK/唯一哈希/外键/索引），启动自动迁移 + admin 种子。诊断会话不建表，由 Redis 承载
- 测试：service 层 8 用例 + api 层 4 用例（登录→诊断→契约）全绿，`go vet` 干净

### 阶段 4：前端（`frontend/`，React 18 + TS + Vite + AntD 5）
- 页面：登录页、诊断工作台（对话流+追问应答+高风险强制确认弹窗+结构化报告渲染）、知识文档（拖拽上传/列表）、案例中心（快速分享+待审核水印）、设备台账（登记/列表）、高风险审计（admin）、运营看板
- API 层：axios 封装（token 注入/401 跳登录/统一错误提示/trace 透传）、完整 TS 类型契约
- 构建验证：`npm run build`（tsc --noEmit + vite build）通过，antd/react vendor 分包

### 阶段 5：部署工程化
- `deploy/docker-compose.yml`：**6 服务**（mysql / redis / chroma / agent / backend / frontend(nginx)）+ 健康检查 + 共享卷
- Dockerfile×3、Makefile（`make test/up/down/build`）、GitHub Actions CI、.env.example

## 三、近期提交

```
a0a6247 docs: auto-save progress snapshot (scheduled)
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

## 四、验收结论

对应 [REQUIREMENTS.md §5](REQUIREMENTS.md) 的四条验收标准，**全部达成**：

| 项 | 结论 |
|----|------|
| 1. 三套件回归 | ✅ agent pytest 40/40、backend `go test ./...` 全绿、frontend `tsc --noEmit` + build 通过 |
| 2. 端到端冒烟 | ✅ 本地真实全栈 12/12（`scripts/smoke_e2e.py`）：登录(JWT)→文档上传(BGE-M3 向量化)→SHA256 查重→稠密检索(top 0.76)→BM25 稀疏(8 命中)→租户隔离→维修记录→快速分享→24h 浏览计数第 5 次触发审核→诊断无 Key 优雅报错(50003)→统计→审计查询 |
| 3. v2.2 能力追溯 | ✅ 11 项核心能力逐项对应新实现，见 REQUIREMENTS §6 追溯矩阵 |
| 4. v2.2 缺陷修复 | ✅ 30 项缺陷全部修复或有明确替代设计 |

**⚠️ 唯一未覆盖路径**：LLM 诊断 happy-path（实体提取→检索→结构化报告全链路真实调用）、引导追问、报告生成 —— 需配置 DeepSeek API Key 后验证。单元测试已覆盖逻辑，冒烟仅验证了**无 Key 时的优雅报错**（50003，不静默降级）。

## 五、已知限制

| 限制 | 说明 | 影响 |
|------|------|------|
| LLM happy-path 未真实验证 | 需自备 DeepSeek Key（`DEEPSEEK_API_KEY` 或 `OPENAI_API_KEY`） | 功能已实现，待真实调用验证 |
| 设备/维修记录无更新与删除 | 路由仅 POST / GET / GET by id，未提供 PUT/DELETE | 台账数据需直连 MySQL 维护 |
| `.doc` 不在默认上传白名单 | `ALLOWED_UPLOAD_EXTS` 默认含 docx 不含旧版 doc | 旧格式需先转 docx 或显式配置白名单 |
| 未打包 PaddleOCR/MinerU | 扫描件 OCR 自动降级 | 需要时在 agent 镜像追加 `[ocr]` extra |
| 看板统计为实时 COUNT | 未接缓存 | 数据量增大后需优化 |
| 知识图谱/多模态/IoT/边缘端 | v2.2 亦未实现，保持规划态 | 见 REQUIREMENTS §11 |

## 六、风险与备忘

- 本地模型（BGE-M3/reranker）首次加载需下载或配置 `HF_LOCAL_FILES_ONLY`；无 GPU 时 CPU 推理慢
- Docker 共享卷：Go 的 `UPLOAD_DIR` 与 agent 的 `DATA_DIR` 须指向同一目录（compose 中统一 `/data/agent-data`），否则 agent 读不到上传文件
- production 环境强制要求显式配置 `JWT_SECRET`、`INTERNAL_TOKEN`（拒绝默认值启动）
- 本地验证实例（如仍运行）：backend :8000、agent :8100、chroma 容器 induskb-chroma(:8001)、redis(:6379)
