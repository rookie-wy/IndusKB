# 任务计划：IndusKB 企业级重构（Go 后端 + TS 前端 + Python Agent）

> **📦 归档文档（冻结，不再维护）**
> 本文记录 v2.2 → v3.0 重构的阶段划分、关键决策（D1–D8）与分阶段交付记录。全部阶段已完成，实施结论见 [../PROGRESS.md](../PROGRESS.md)。
> 同级归档：[findings.md](findings.md)（能力与缺陷清单）· [progress-log.md](progress-log.md)（会话流水）

## 目标
将 `D:\PythonProject\PythonProject3` 下的 IndusKB v2.2（FastAPI 单体 + Streamlit 原型，双副本、内嵌 git、30+ 处 bug）
重构为企业级 monorepo：**backend(Go) + frontend(React+TS) + agent(Python)**，核心能力 100% 保留，修复全部已知缺陷，
允许创新增强。每个模块完成 → git commit → 更新 docs/REQUIREMENTS.md 与 progress.md。

## 目标架构（已定，不再更改）
- 单一公共入口：Go 网关 `:8000`（JWT/RBAC/限流/trace/审计/业务库）
- Agent 内部服务：Python FastAPI `:8100`（LangGraph + RAG + 向量化），仅 Go 可调（internal token）
- 前端：React+TS+Vite+AntD，经 nginx 容器部署
- 数据：MySQL 8（业务库）、Redis 7（会话/暂存/锁）、ChromaDB（向量，cosine）
- 会话延续：无 LangGraph checkpointer，Go 在 Redis 管理会话状态（round/合并 query），agent 每次调用无状态 → 可水平扩展
- 仓库：根目录单一 git 仓库；legacy 代码存于 git 历史快照（提交 1），工作区仅新结构

## 阶段
| # | 阶段 | 状态 | 产出 |
|---|------|------|------|
| 0 | 仓库治理与版本控制修复 | done | .gitignore、git init、legacy 快照提交、删除 src/ 内嵌仓库与重复副本 |
| 1 | 需求文档 v3.0 + 架构文档 | done | docs/REQUIREMENTS.md、docs/ARCHITECTURE.md |
| 2 | Python Agent 模块 | done | agent/ 全量核心能力 + 修复 + internal API + pytest 通过 |
| 3 | Go 后端模块 | done | backend/ 全部 API + 中间件 + 迁移 SQL + go test 通过 |
| 4 | React+TS 前端模块 | done | frontend/ 登录/诊断/文档/案例/设备/审计/看板 |
| 5 | 部署与工程化 | done | Dockerfile×3、docker-compose、Makefile、CI、README |
| 6 | 端到端验证与收尾 | done | 集成冒烟验证、文档终稿、最终提交 |

## 关键决策记录
- D1 数据库沿用 MySQL 8（legacy 兼容 + 现有 compose），不切 PostgreSQL；SQL 全部显式列名（修 SELECT * 耦合）
- D2 高风险拦截双保险：agent 扫描标记 + Go 网关强制扫描，暂存/审计/确认全部在 Go（修 legacy final_result=None 崩溃）
- D3 BM25 中文分词用 jieba（需安装进 .venv311），索引按 tenant 隔离 + TTL 缓存
- D4 Chroma collection 建 `{"hnsw:space":"cosine"}`，score=1-distance 恢复语义
- D5 结构化诊断报告：新增 synthesize 节点（LLM JSON 输出 possible_causes/steps/spare_parts/references，失败回退启发式解析）
- D6 登录/RBAC 为新增能力：POST /auth/login，角色 admin/expert/engineer，启动时种子 admin
- D7 agent 依赖客户端全部走 `core/clients.py` 惰性单例 getter（修 legacy 测试 patch 不生效问题）
- D8 legacy src/.git（单提交 7af6466）在快照提交后删除；uv.lock 一并移除（新 agent 用 requirements.txt）

## 遇到的错误
| 错误 | 尝试次数 | 解决方案 |
|------|---------|---------|
| （空） | | |

## 阶段6 端到端验证结论（2026-09-13）
- 本地全栈真实验证：Go 网关(:8000) + Agent(:8100) + MySQL(本机) + Redis(docker) + Chroma(docker:8001)
- scripts/smoke_e2e.py **12/12 通过**：登录→文档上传→BGE-M3向量化→哈希查重→稠密检索(0.76)→BM25稀疏(8命中)→租户隔离→维修记录→快速分享→24h浏览计数(第5次触发审核)→诊断错误路径→统计→审计
- 验证中修复：LangGraph finalize 节点必须写 state 键（error 路径 500）、diagnose 路由异常收敛 JSON 信封、/internal/health 支持 POST 探活、HF 离线模式必须在 import 前设置（agent/__init__.py 引导）、迁移 SQL user_id/engineer_id 放宽 64 位存 UUID、compose 的 Chroma 端口映射(8001:8000)与 /data 卷
- 未验证项（需真实 DeepSeek API Key）：LLM 诊断 happy-path、引导追问、结构化报告生成——单元测试已覆盖，冒烟验证了无 Key 时的优雅报错
