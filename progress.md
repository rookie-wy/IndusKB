# 进度日志

## 会话 1（2026-09-12）

- [x] 全量代码勘察（Explore 代理完成 98 文件能力清单，存 findings.md）
- [x] 工具链确认：Go 1.27.1 / Node 24 / .venv311(Python 3.11.15) 依赖齐全，缺 jieba/python-docx/openpyxl
- [x] task_plan.md / findings.md / progress.md 建立
- [ ] 阶段0：仓库治理与版本控制修复
- [ ] 阶段1：需求文档 v3.0 + 架构文档
- [ ] 阶段2：Python Agent 模块
- [ ] 阶段3：Go 后端模块
- [ ] 阶段4：React+TS 前端模块
- [ ] 阶段5：部署与工程化
- [ ] 阶段6：端到端验证与收尾

## 测试记录
（随阶段填写）

## 会话备忘
- legacy 快照将保存在 git 历史提交 1；src/.git（7af6466）确认无独有价值后删除

## 阶段记录（2026-09-12）
- [x] 阶段0 仓库治理：git init(main)、legacy 快照 61438f5（234 文件）、删除 src/ 内嵌仓库与重复副本、monorepo 骨架 462a4fa
- [x] 阶段1 文档：docs/REQUIREMENTS.md（v3.0 基线+追溯矩阵+验收标准）、docs/ARCHITECTURE.md（0298a44）
- [x] 阶段2 Python Agent（69ef93b）：
  - agent/agent 包：graph（7 节点无 checkpointer）+ 8 节点 + core/clients 惰性单例 + FastAPI internal API（6 路由）
  - 修复：多租户三层隔离、jieba 中文 BM25+小语料重叠兜底、Chroma cosine、self-RAG 变体判定、LLM 熔断序/多模型降级、跨平台路径、docx/xlsx 支持、结构化诊断报告（新）
  - 测试：40/40 通过（pytest，patch 点为使用方模块名）
  - 坑：LangGraph 节点名不可与 state 键同名（simple_answer 撞名，节点改名 generate_simple_answer）；BM25 小语料 IDF≈0 为数学事实，非库 bug
  - 依赖补装：jieba / python-docx / openpyxl（uv pip --python .venv311）
