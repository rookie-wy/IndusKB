# IndusKB API 参考（v3.0）

所有响应统一包裹：`{"code":200,"message":"success","data":...,"trace_id":"..."}`。
鉴权：除 `/api/v1/auth/login`、`/healthz`、`/metrics` 外均需 `Authorization: Bearer <JWT>`。
角色：`admin > expert > engineer`。全链路支持 `X-Trace-Id` 透传。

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
→ `{"case_id","status":"published","chunks_count"}`；临时案例权重 0.5，24h 内被查看 ≥5 次触发审核通知（`POST agent /internal/cases/view` 由网关内部调用）。

### GET /api/v1/cases?limit=&offset=
案例列表（case + tmp_case，前端对 tmp_case 显示「待审核」水印）。

## 设备 / 维修记录 / 会话 / 统计

- `POST /api/v1/devices` `{"model","serial_number","subsystem","location"}` · `GET /devices` · `GET /devices/:id`
- `POST /api/v1/fault-records` `{"device_id","fault_code","symptoms","diagnosis","solution","parts_used":[{"code":"...","name":"..."}]}` · `GET /fault-records` · `GET /fault-records/:id`
- `GET /api/v1/sessions/:id` 诊断会话状态（round/history/status）
- `GET /api/v1/stats` → `{"documents":n,"cases":n,"devices":n,"fault_records":n,"quick_shared":n,"high_risk_audit":n}`

## 运维

- `GET /healthz` → `{"status":"ok|degraded","components":{"mysql","redis","agent"}}`（503 = degraded）
- `GET /metrics` Prometheus 指标
- 错误码：200 成功；40000 业务校验；40100 未认证；40300 未授权；40400 不存在；42900 限流；50001 数据库；50002 依赖（agent/redis）；50003 LLM；50000 内部错误

## 内部接口（agent → :8100，需 X-Internal-Token）

- `POST /internal/diagnose` `{query,tenant_id,user_id,session_id,mode,clarification_round,...}`
- `POST /internal/documents/ingest` `{tenant_id,document_id,title,file_path}`
- `POST /internal/cases/quick-share` `{tenant_id,case_id,fault_record,summary}`
- `POST /internal/cases/view` `{case_id}` → `{views,notify_review}`
- `GET /internal/health`
