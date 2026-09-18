# IndusKB API 参考（v3.0）

> 接口契约以 `backend/internal/api/router.go` 与 `agent/agent/api/routes_internal.py` 为准（共 **27 条**外部路由 + 5 条内部路由）。
> 配套：[REQUIREMENTS.md](REQUIREMENTS.md) · [ARCHITECTURE.md](ARCHITECTURE.md) · [PROGRESS.md](PROGRESS.md)

所有响应统一包裹：`{"code":200,"message":"success","data":...,"trace_id":"..."}`。
鉴权：除 `/api/v1/auth/login`、`/livez`、`/healthz`、`/metrics` 外均需 `Authorization: Bearer <JWT>`。
角色：`admin > expert > engineer`。全链路支持 `X-Trace-Id` 透传（缺省时由网关生成 32 位 hex）。

## 认证

### POST /api/v1/auth/login
```json
{"username": "admin", "password": "***"}
```
→ `{"token": "...", "expires_in": 28800, "user": {"id","tenant_id","username","role"}}`
失败：401 `{"code":40100,"message":"用户名或密码错误"}`

## 诊断（Go 网关 → Agent 编排）

### POST /api/v1/diagnose/agent
```json
{"query": "注塑机AH-850射出单元压力不稳", "device_id": "", "language": "zh"}
```
→
```json
{
  "session_id": "uuid",
  "status": "completed | need_clarification | need_risk_confirm",
  "question": "（need_clarification 时为反问 / need_risk_confirm 时为风险警示）",
  "result": {
    "summary": "油泵磨损导致压力不稳",
    "possible_causes": [{"cause": "油泵磨损", "probability": "高", "steps": ["检查油泵出油口压力"]}],
    "steps": ["检查溢流阀设定压力"],
    "spare_parts": ["油泵总成 AH850-P01"],
    "references": ["手册P3-22"],
    "top_score": 0.83,
    "method": "rag | simple_qa | clarify",
    "entity": {"device_model": "AH-850", "fault_code": null, "symptoms": ["压力不稳"], "normalized_text": "..."}
  },
  "trace_id": "..."
}
```
- `need_clarification`：前端展示 `question`，用户回答后调 continue。
- `need_risk_confirm`：结果已暂存（Redis TTL 600s），必须调用 confirm 才能拿到完整方案。
- `device_id` 可选：关联设备台账后随请求透传给 agent，作为实体提取的先验提示。
- 诊断完成时前端可调 `GET /api/v1/sessions/:id` 校验会话状态（刷新页面后恢复对话用）。

### POST /api/v1/diagnose/agent/continue
```json
{"session_id": "uuid", "answer": "液压表读数约55bar"}
```
→ 同上。最多 3 轮（服务端强制）。

### POST /api/v1/diagnose
与 agent 同请求；单次诊断（无追问延续语义时使用），响应无 `question` 字段。

## 高风险确认

### POST /api/v1/high-risk/confirm
```json
{"session_id": "uuid", "user_id": "E2025001", "comment": "已穿戴绝缘装备，已挂牌上锁"}
```
→ `{"session_id","status":"completed","result":{完整诊断报告}}`
写入 `high_risk_audit`（只追加）：用户、会话、trace、风险描述、原始建议、备注、时间。
查询（仅 admin）：`GET /api/v1/high-risk/audit?limit=20&offset=0`

## 知识文档

### POST /api/v1/documents/upload（multipart/form-data）
字段：`file`（pdf/png/jpg/jpeg/docx/xlsx/txt/md，≤ MAX_UPLOAD_MB）、`title`（可选）。
→ `{"document_id","title","chunks_count","status":"success | duplicate"}`
内容 SHA256 租户内查重；解析失败文档状态置 `failed` 并返回错误。

### GET /api/v1/documents?limit=&offset= · GET /api/v1/documents/:id
文档台账（类型 manual）。

## 案例

### POST /api/v1/cases/quick-share
```json
{"fault_record_id": "uuid", "summary": "油泵磨损导致压力不稳，更换油泵后正常"}
```
→ `{"case_id","status":"published","chunks_count"}`；临时案例权重 0.5，24h 内被查看 ≥5 次触发审核通知。

### GET /api/v1/cases/:id
案例详情。**访问临时案例（`doc_type=tmp_case`）会计入一次浏览**，网关内部调用 agent `/internal/cases/view`：
→ `{"id","title","doc_type","status","chunks_count","version","created_at","views":5,"notify_review":true}`

- `views` / `notify_review` 仅在 `tmp_case` 时返回；正式案例（已审核）不计数。
- `notify_review=true` 表示 24h 内累计浏览恰好达到阈值（5 次），前端应提示已进入审核流程。
- 浏览计数失败不阻断详情返回（降级为不返回这两个字段）。

### GET /api/v1/cases?limit=&offset=
案例列表（case + tmp_case，返回 `items/limit/offset/total`；前端对 tmp_case 显示「待审核」水印）。

## 设备 / 维修记录 / 会话 / 统计

- **设备**（完整 CRUD）：
  - `POST /api/v1/devices` `{"model","serial_number","subsystem","location"}`（`model` 必填）
  - `GET /api/v1/devices`（分页，返回 `total`）· `GET /api/v1/devices/:id`
  - `PUT /api/v1/devices/:id` 同上请求体；设备不存在返回 404
  - `DELETE /api/v1/devices/:id`；历史维修记录通过外键 `ON DELETE SET NULL` 保留（不级联删除）
- **维修记录**（完整 CRUD）：
  - `POST /api/v1/fault-records` `{"device_id","fault_code","symptoms","diagnosis","solution","parts_used":[{"code":"...","name":"..."}]}`（`symptoms` 必填）
  - `GET /api/v1/fault-records`（分页，返回 `total`）· `GET /api/v1/fault-records/:id`
  - `PUT /api/v1/fault-records/:id` 同上请求体（`symptoms` 必填）；不存在返回 404
    - `engineer_id`（创建人）与 `is_quick_shared`（分享状态）**不参与更新**，不会被改写
  - `DELETE /api/v1/fault-records/:id`；已生成的临时案例**不级联删除**（属独立知识条目，需在案例侧单独处理）
  - `parts_used` 写入为数组、读取亦为数组（非法/空值退化为 `[]`）
- `GET /api/v1/sessions/:id` 诊断会话状态（round/history/status/query/device_id；Redis TTL 24h，读时续期）
- `GET /api/v1/stats` → `{"documents":n,"cases":n,"devices":n,"fault_records":n,"quick_shared":n,"high_risk_audit":n}`
  - **带短 TTL 缓存**（`STATS_CACHE_SEC`，默认 30s，设 `0` 关闭）。缓存按租户隔离，Redis 不可用时自动退化为实时查询。看板数据最多滞后 `STATS_CACHE_SEC` 秒。

## 运维

- `GET /livez` → `{"status":"ok","service":"induskb-backend"}`：**纯存活探针**，容器健康检查用
- `GET /healthz` → `{"status":"ok|degraded","components":{"mysql","redis","agent"}}`（503 = degraded，就绪探针）
- `GET /metrics` Prometheus 业务指标（独立 Registry）：
  `induskb_http_requests_total{method,path,status}`（`path` 为**路由模板**，避免标签基数膨胀）、
  `induskb_http_request_duration_seconds`、`induskb_agent_calls_total{op,result}`、
  `induskb_agent_call_duration_seconds`、`induskb_agent_breaker_state`（0=closed/1=half-open/2=open），
  另含 Go runtime 与进程指标
- 错误码：200 成功；40000 业务校验；40100 未认证；40300 未授权；40400 不存在；42900 限流；50001 数据库；50002 依赖（agent/redis）；50003 LLM；50000 内部错误
  （5xx 只回显安全摘要，实现细节通过 `trace_id` 关联服务端日志）

## 内部接口（agent :8100，需 `X-Internal-Token`，不对外暴露）

| 方法与路径 | 请求体 | 说明 |
|-----------|--------|------|
| `POST /internal/diagnose` | `{query,tenant_id,user_id,session_id,mode,clarification_round,...}` | 诊断主入口；追问由 Go 合并 query 后**复用本接口**（无独立 continue 路由）。响应 `data` 额外含 `usage`（LLM 用量，供网关写 `cost_records`） |
| `POST /internal/documents/ingest` | `{tenant_id,document_id,title,file_path}` | 解析 + 分块 + 向量化入库（重新入库会先清理该文档旧分块） |
| `POST /internal/cases/quick-share` | `{tenant_id,case_id,fault_record,summary}` | 临时案例入库（权重 0.5） |
| `POST /internal/cases/view` | `{case_id}` → `{views,notify_review}` | 浏览计数；**仅在首次达到 5 次时** `notify_review=true` |
| `GET` / `POST /internal/health` | — | 健康检查（同时支持 GET 与 POST 探活） |

外部 `POST /api/v1/diagnose/agent/continue` 在 Go 网关侧完成历史合并与轮次校验（≤3 轮）后，再调用 `POST /internal/diagnose`，agent 本身无状态。
