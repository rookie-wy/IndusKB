# IndusKB 文档索引

> 文档入口。按**阅读目的**选择，不要并行维护重复内容：需求只看 REQUIREMENTS，进度只看 PROGRESS。

## 现行文档（持续维护）

| 文档 | 定位 | 什么时候看 |
|------|------|-----------|
| [REQUIREMENTS.md](REQUIREMENTS.md) | **需求基线**（唯一）：业务流程、模块需求 A/B/F、数据模型、验收标准、追溯矩阵、路线图 | 要确认"系统应该做什么" |
| [ARCHITECTURE.md](ARCHITECTURE.md) | 架构设计：部署视图、服务边界、诊断时序、模块结构、安全与可观测性 | 要理解"系统怎么做的" |
| [API.md](API.md) | 接口契约：21 条外部路由 + 5 条内部路由、错误码 | 对接联调 |
| [PROGRESS.md](PROGRESS.md) | **实施进度**（唯一）：阶段状态、交付明细、验收结论、已知限制 | 要确认"做到哪了" |
| [OPTIMIZATION.md](OPTIMIZATION.md) | **缺陷排查与优化清单**：按模块列出 47 项缺陷（级别/影响/修复/证据）与回归测试 | 要了解已修复了什么、还剩什么 |
| [RAG_EVAL.md](RAG_EVAL.md) | **RAG 评测报告**：16 段虚构语料 + 20 题的分阶段消融（Hit@1/MRR/延迟）、Self-RAG 闸门、全链路诊断验证与负结果 | 要复现/审视检索效果与成本 |

根 [README.md](../README.md) 提供快速上手（部署/开发/测试/配置）。

## 归档文档（冻结，仅追溯）

| 文档 | 内容 | 为何归档 |
|------|------|---------|
| [archive/findings.md](archive/findings.md) | v2.2 核心能力清单（11 项）、缺陷清单（30 项）、重构前环境事实 | 重构依据，已全部落地；环境事实已过期 |
| [archive/task_plan.md](archive/task_plan.md) | 阶段划分、关键决策 D1–D8 | 6 阶段全部完成，结论已并入 PROGRESS |
| [archive/progress-log.md](archive/progress-log.md) | 原始会话流水、踩坑与修复细节 | 时序日志已被 PROGRESS 结构化汇总 |

## 文档维护约定

1. **单一真相源**：需求只在 REQUIREMENTS，进度只在 PROGRESS。禁止在两处写同一事实（原根目录 `progress.md` 与 `docs/PROGRESS.md` 重复已合并）。
2. **文档服从代码**：描述与实现冲突时以代码为准并即时修正文档。已修正的历史偏差包括：业务表 9→8（`diagnostic_sessions` 由 Redis 承载）、Compose 服务 7→6、Go 路由 20→21、合成节点为 `services/diagnosis/synthesizer.py` 而非图节点、上传目录 `UPLOAD_DIR`/`DATA_DIR`（非 `AGENT_UPLOAD_DIR`/`AGENT_DATA_DIR`）。
3. **归档不修改**：归档文件只可追加归档说明，不更新内容；新结论写回现行文档。
4. **交叉引用**：文档间使用相对链接，移动文件时同步更新（`docs/` 内部互链，回到根目录用 `../README.md`）。
