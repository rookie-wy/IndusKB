# IndusKB 缺陷排查与优化清单

**排查范围**：`backend/`（Go 22 文件 / 3478 行）、`agent/`（Python 58 文件 / 2436 行）、`frontend/`（TS 15 文件 / 1330 行）、`deploy/` 与 Dockerfile。  
**方法**：全量审读源码 + 交叉验证文档声明，逐条以**实测或代码证据**确认（如 litellm 异常继承链、magic_pdf/PaddleOCR 真实 API、compose 插值结果），不采信注释与文档描述。  
**结论**：确认并修复 **47 项**缺陷（P0 致命 11 项、P1 重要 26 项、P2 改进 10 项），另按模块定义补全 **11 处未实现/未接线**的功能（见 §六、§七）。  
测试用例：Go 12 → **37**、Python 40 → **77**。

> 说明：本项目此前宣称"v2.2 的 30 项缺陷已全部修复"，但本轮仍发现多处 P0 级问题（含前端登录不可用、OCR 通道整体不可用、MinerU 解析分支必然失败），说明**文档声明不等于实现事实**——本轮所有结论均附证据与回归测试。

---

## 一、前端（`frontend/`）

| #  | 级别     | 问题                                                                                     | 影响                                                          | 修复                                                                                      |
| -- | ------ | -------------------------------------------------------------------------------------- | ----------------------------------------------------------- | --------------------------------------------------------------------------------------- |
| F1 | **P0** | `AuthContext` 用 `useState(() => ({token: getToken()}))` 初始化后**永不更新**，登录只写 localStorage | **登录后无法进入系统**：`RequireAuth` 读到空 token 立即跳回登录页，必须手动刷新浏览器才能进入 | 改为受控 state + 暴露 `login()`；`Login` 改用 `login()`；与 axios 拦截器通过 `SESSION_EXPIRED_EVENT` 联动 |
| F2 | **P0** | `@ant-design/icons` 被 6 个文件直接 import，但**未写入 package.json**，仅靠 antd 传递依赖提升              | pnpm / 严格安装或 antd 变更依赖即构建失败                                 | 显式加入 `dependencies`                                                                     |
| F3 | **P1** | 4 个列表页固定请求默认 `limit=20` 后用 Table 做**客户端**分页                                            | 界面显示多页，但**第 21 条起永远不可见**（静默数据截断）                            | 新增 `usePagedList` 服务端分页 Hook（含请求竞态防护）                                                   |
| F4 | **P1** | `/audit` 路由无角色守卫（仅菜单隐藏）                                                                | 非 admin 直接改 hash 即可进入管理员页面                                  | 新增 `RequireAdmin` 守卫                                                                    |
| F5 | **P2** | `FaultRecord.parts_used` 类型为 `{raw?: string} \| string`                                | 前端被迫为后端形状缺陷兜底（配合 B1 修复）                                     | 类型改为数组                                                                                  |
| F6 | **P2** | `<Spin tip="...">` 独立使用                                                                | antd v5 中 `tip` 仅在嵌套/fullscreen 生效，**提示文案不显示**              | 改为独立文本渲染                                                                                |
| F7 | **P2** | 401 拦截器只清 localStorage，内存态未同步                                                          | 状态与存储不一致，需依赖 hash 跳转掩盖                                      | 广播事件由 `AuthContext` 统一处理                                                                |
| F8 | **P2** | `Cases` 下拉对 `symptoms` 直接 `.slice()`                                                   | 脏数据为空时会渲染崩溃                                                 | 增加空值兜底                                                                                  |

## 二、Go 后端（`backend/`）

| #   | 级别     | 问题                                                                                                       | 影响                                                                                | 修复                                   |
| --- | ------ | -------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------- | ------------------------------------ |
| B1  | **P0** | `jsonRaw` 恒返回 `{"raw":"<json 字符串>"}`，而写入端提交的是 JSON 数组                                                    | **API 契约破坏**：同一字段写是数组、读是对象                                                        | 合法 JSON 原样内联，非法/空退化为 `[]`            |
| B2  | **P0** | `pageParams` 无边界校验，`strconv.Atoi` 错误被丢弃                                                                  | `?limit=-1` 生成 `LIMIT -1` → MySQL 语法错误、**接口 500**；`?limit=1000000` 可放大查询          | 收敛为非负且 ≤100，非法值回退默认                  |
| B3  | **P0** | `Recover` 先 `response.Fail` 再 `c.AbortWithStatus(500)`                                                   | 对同一响应**重复写 header**（`superfluous WriteHeader`），可能污染响应体；且**完全不记录 panic 堆栈**，线上无法定位 | 改为 `Abort()` + 记录堆栈与 trace_id        |
| B4  | **P0** | 上传查重命中 `status=failed` 的文档时仍返回 `duplicate`                                                               | 解析失败的文件**永久无法重传**（唯一约束 + 查重逻辑叠加）                                                  | failed 记录复用 ID 重新入库                  |
| B5  | **P0** | production 下 `ADMIN_DEFAULT_PASSWORD` 留空静默回退 `admin123`                                                  | **生产环境内置高危默认凭据**                                                                  | 与 JWT_SECRET 同等要求：缺失即拒绝启动            |
| B6  | **P1** | `err2app` 用 `err.(*AppError)` 类型断言                                                                       | 被 `fmt.Errorf("%w")` 包装的错误退化为 50000，**丢失 401/403/404 语义**                         | 改用 `errors.As`                       |
| B7  | **P1** | `scanRiskKeywords` 直接遍历 map 拼接命中词                                                                        | 顺序随机 → 同一结果每次生成不同的 `description`，**审计记录与前端展示不可复现**                                | `sort.Strings` 稳定排序                  |
| B8  | **P1** | 多个**可空列**（file_url / diagnosis / solution / parts_used / risk_description / user_comment）扫描进 Go `string` | 任一行 NULL 即 `converting NULL to string`，**整条列表/详情查询 500**                          | 统一 `sql.NullString` 承接               |
| B9  | **P1** | 未调用 `SetTrustedProxies`                                                                                  | gin 默认信任所有代理，`c.ClientIP()` 采信**客户端伪造的 X-Forwarded-For**，按 IP 限流可被单机绕过            | 新增 `PROXY_TRUSTED_CIDRS`，默认仅信任私有网段   |
| B10 | **P1** | 无请求体大小限制（`MaxMultipartMemory` 只管 multipart 缓冲）                                                           | 超大 JSON 请求可耗尽内存；ARCHITECTURE §7 已声明"请求体大小限制"但从未实现                                 | 新增 `BodyLimit` 中间件 + `MAX_BODY_KB`   |
| B11 | **P1** | `post()` 无条件把 agent 错误包装成 `errs.Infra(50002)`                                                            | LLM(50003)、格式不支持(40001) 等**可诊断原因被淹没**为"依赖故障"                                      | 保留 agent 语义错误码；熔断单独映射                |
| B12 | **P1** | `RunMigrations` 每次启动重放全部 `.sql`                                                                          | 当前靠 `IF NOT EXISTS` 侥幸幂等，**后续任何 ALTER/数据迁移都会被重复执行**                               | 新增 `schema_migrations` 版本表，每个文件只执行一次 |
| B13 | **P1** | `Login` 把 `FindByUsername` 的任何错误都返回 401                                                                  | **MySQL 故障伪装成"用户名或密码错误"**，掩盖真实故障                                                  | 仅 `ErrNoRows` → 401，其余上抛为 50001      |
| B14 | **P1** | `ConfirmHighRisk` 的 `user_id` 完全由客户端指定                                                                   | 审计表可被伪造成任意操作员，**审计完整性失效**                                                         | 记录登录身份（工号与登录账号不一致时并入备注）              |
| B15 | **P1** | `Fail` 回显 `appErr.Error()`（含被包装的底层错误）                                                                    | 5xx 响应**泄露 SQL 语句、依赖栈等实现细节**                                                      | 5xx 只回显安全摘要，详情靠 trace_id 关联日志        |
| B16 | **P2** | `X-Trace-Id` 透传值未收敛                                                                                      | 超长/含换行内容可污染日志（日志注入）或响应头                                                           | 限制 64 字符并过滤字符集                       |
| B17 | **P2** | 会话读取不续期 TTL                                                                                              | 持续活跃的会话在第 24 小时被硬性过期，丢失上下文轮次                                                      | 读时 `Expire` 续期                       |
| B18 | **P2** | 列表接口无 `total`                                                                                            | 前端无法计算总页数（与 F3 联动）                                                                | 补 `Count` 仓储方法与响应字段                  |
| B19 | **P2** | 缺少纯存活探针                                                                                                  | 无 `/livez` 时只能拿含依赖探测的 `/healthz` 做容器健康检查，下游抖动会误判                                  | 新增 `/livez`                          |

## 三、Python Agent（`agent/`）

| #   | 级别     | 问题                                                                             | 影响                                                                                                                                      | 修复                               |
| --- | ------ | ------------------------------------------------------------------------------ | --------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------- |
| A1  | **P0** | tenacity 重试条件写成内建 `ConnectionError/TimeoutError`                               | **实测确认**：litellm 的 `Timeout`/`APIConnectionError` 继承自 `openai.* → APIError → Exception`，**均不继承内建异常**，重试条件永不成立 → 文档宣称的"3 次指数退避"**实为死代码** | 显式收集 litellm 网络类异常               |
| A2  | **P0** | `build_context` 判断条件为 `total+len(chunk) > limit and parts`                     | **首个**分块超限时 `parts` 为空、条件为假 → 超长内容整体放行，3000 字符上限失效，可能撑爆 LLM 上下文窗口                                                                       | 首块同样按剩余额度截断                      |
| A3  | **P0** | `_parse_pdf_mineru` 调用 `ds.classify() and ds.analyze()` 并读 `result.md_content` | **实测确认**：`PymuDocDataset` **没有 `analyze` 方法**，结果也须经 `pipe_*_mode().get_markdown()` 获取 → 该分支必然抛错；日志还谎称"MinerU 无有效输出"，掩盖真实原因              | 按 magic_pdf 1.x 官方流程重写，失败原因如实上报  |
| A4  | **P0** | `OcrClient` 使用 PaddleOCR 2.x 参数与结果结构                                           | **实测确认**：已安装 PaddleOCR **3.7.0** 移除了 `use_angle_cls/use_gpu/show_log`，`cls` 关键字失效，结果结构也变了 → **OCR 通道（图片解析 + 扫描件降级）100% 不可用**            | 兼容 3.x/2.x 双版本构造与结果解析            |
| A5  | **P0** | `increment_view` 返回 `views >= threshold`                                       | 第 5 次之后**每次浏览都触发审核通知**，网关会反复通知知识工程师                                                                                                     | 改为仅在恰好命中阈值时触发一次                  |
| A6  | **P1** | 重排模型**加载失败**抛异常中断 RAG；而**推理失败**只返回全 0 分并被阈值过滤成空结果                              | 两种失败行为不一致，且都会让检索不可用                                                                                                                     | 统一降级：保留融合顺序与前序得分，跳过阈值过滤          |
| A7  | **P1** | `vectorize_chunks` 仅 upsert，不清理旧分块                                             | 重传更短文档后，旧的高序号分块**残留在向量库被检索到**（脏数据）                                                                                                      | 入库前按 (tenant, document) 删除；并分批提交 |
| A8  | **P1** | `FaultEntity.device_model` / `normalized_text` 无默认值                            | LLM 漏字段即校验失败 → 重试 2 次后抛错，**"设备漏油"这类未提型号的提问整条诊断失败**                                                                                      | 给予默认值                            |
| A9  | **P1** | `verify_internal_token` 抛 FastAPI `HTTPException`                              | 返回 `{"detail": ...}` 而非统一信封 → Go 侧解析出 `code=0`、`message` 为空，只能看到 `Agent 返回错误(HTTP 401): `                                               | 改抛 `AgentError(40100)`           |
| A10 | **P1** | 无全局异常处理器                                                                       | Pydantic 校验失败返回 FastAPI 默认 422 格式，非信封，调用方无法识别                                                                                           | 补 3 个异常处理器统一收敛                   |
| A11 | **P1** | `entity_extraction → classify` 是**无条件边**                                       | 实体提取已置 `status=error` 后仍会再发起一次**必然失败**的 LLM 调用，拉长故障响应并额外触发熔断计数                                                                          | 改为条件边，失败直接 `finalize`            |
| A12 | **P1** | 结构化输出重试用**完全相同的 prompt**（temperature=0）                                        | 几乎必然复现同一份非法输出，重试形同虚设                                                                                                                    | 把失败原因作为 `retry_hint` 回传，追加纠正指令   |
| A13 | **P1** | `simple_qa` 路径的 `final_result` 只有 `answer`，没有 `summary`                        | 前端报告区空白；Go 侧高风险审计的 `original_suggestion` 退化为整段 JSON                                                                                     | 补齐 `summary`，与 RAG 路径同形状         |
| A14 | **P1** | `_parse_xlsx` 用 `read_only=True` 打开但从不 `close()`                               | 文件句柄持续占用，Windows 上导致临时文件无法清理                                                                                                            | `try/finally` 关闭                 |
| A15 | **P2** | `_AFFIRMATIVE_PREFIXES` 含裸 `"y"`                                               | `"you are wrong"` 首字母匹配 → 被判为"检索充分"，抑制必要的追问                                                                                             | 收紧肯定判定，剔除单字母前缀                   |
| A16 | **P2** | `JsonFormatter` 允许 `extra_fields` 覆盖保留字段                                       | 一条日志可篡改自身的 `level`/`trace_id`，排查时误导                                                                                                     | 过滤保留键                            |
| A17 | **P2** | 向量数量与分块数不一致未校验                                                                 | 静默产生错位向量                                                                                                                                | 显式校验并报错                          |
| A18 | **P2** | 未使用的导入（`FastHTTPException`、`logging`）                                          | 噪声                                                                                                                                      | 清理                               |

## 四、部署与工程化（`deploy/`、Dockerfile）

| #  | 级别     | 问题                                                    | 影响                                                                        | 修复                                               |
| -- | ------ | ----------------------------------------------------- | ------------------------------------------------------------------------- | ------------------------------------------------ |
| D1 | **P0** | backend 容器以非 root（uid 10001）运行，但共享卷目录在镜像中不存在          | Docker 将命名卷建成 `root:root` → `os.MkdirAll(uploads)` 权限不足 → **首次部署即上传 500** | 镜像内预建目录并 `chown app`                             |
| D2 | **P0** | agent 容器以 root 运行且目录属主不一致                             | 若由 agent 先初始化卷，backend 同样无法写入（与 D1 同因）                                    | agent 也以 uid 10001 运行并统一属主                       |
| D3 | **P1** | `chromadb/chroma:latest` 与 agent 客户端版本脱钩              | 构建不可复现；服务端/客户端大版本不一致会使 `where` 过滤与 `hnsw:space` 语义漂移，**检索静默失真**           | 固定为与客户端一致的 `1.5.9`                               |
| D4 | **P1** | MySQL / Redis / Chroma 端口发布到 `0.0.0.0`                | 数据库与缓存直接暴露公网                                                              | 默认绑定 `127.0.0.1`，可用 `*_BIND` 放开                  |
| D5 | **P1** | backend 无健康检查                                         | 文档宣称"健康检查齐全"，实际 frontend 无法等待其后端就绪                                        | 补 `/livez` 健康检查，frontend 改 `service_healthy`     |
| D6 | **P1** | `ADMIN_DEFAULT_PASSWORD: ${ADMIN_DEFAULT_PASSWORD:-}` | 与 B5 叠加：生产部署静默使用 `admin123`                                               | 改用 `:?` 强制显式配置                                   |
| D7 | **P1** | `.env.example` 缺新增配置项                                 | 部署方无从得知                                                                   | 补 `MAX_BODY_KB`、`PROXY_TRUSTED_CIDRS`、各 `*_BIND` |

---

## 五、验证方式

| 模块     | 命令                                                               | 结果                               |
| ------ | ---------------------------------------------------------------- | -------------------------------- |
| Go     | `cd backend && go vet ./... && go test ./...`                    | vet 干净 + gofmt 无漂移；**37/37 通过**（原 12） |
| Python | `cd agent && ../.venv311/Scripts/python.exe -m pytest tests/ -q` | **77/77 通过**（原 40）               |
| 前端     | `cd frontend && npx tsc --noEmit && npm run build`               | 类型检查干净；构建成功                      |
| 告警规则   | `python scripts/check_alerts.py`                                 | 9 条规则引用的指标均已注册；抓取配置完整            |
| 部署     | `docker compose -f deploy/docker-compose.yml config`             | 默认 6 服务、`--profile monitoring` 为 7 服务 |

**新增回归测试均以"修复前的错误行为"为断言目标**，可防止回归：

- Go：`TestPageParamsAreClamped`（`?limit=-1` 不再 500）、`TestBodyLimitRejectsOversizedPayload`、`TestFaultRecordPartsUsedIsJSONArray`、`TestScanRiskKeywordsIsDeterministic`、`TestLivezIgnoresDownstreamDependencies`、`TestErrorResponseDoesNotLeakInternals`
- Python（`tests/test_regressions.py`）：上下文上限、重排降级、重入库清理、直答报告形状、实体缺字段容忍、实体失败短路（断言分类 LLM **零调用**）、鉴权信封、OCR 双版本、重试提示、LLM 配置错误不重试、用量累计/降级/响应透传
- Go（`internal/service/stats_service_test.go`）：统计缓存命中、**跨租户隔离**（回读 A 不得拿到 B 的值）、缓存故障降级、主动失效、无缓存可用、并发无击穿
- Python（`tests/test_doc_parsing.py`，真实 PDF/真实 magic_pdf）：MinerU TXT/OCR 分支调用序列、产物落盘、不可用时**如实上报原因**、降级到 pdfplumber、docx 表格/xlsx/不支持格式、xlsx 句柄释放、解析→分块→向量化全链路

## 六、模块实现补全（2026-09-18 第二轮）

按 `REQUIREMENTS.md §4` 的模块定义逐条核对实现，发现 **7 处「文档已定义但代码未实现 / 未接线」**，已全部补齐。

| #  | 对应模块                               | 缺口                                                                                       | 补全内容                                                                                                                                               |
| -- | ---------------------------------- | ---------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------- |
| M1 | **B6** devices CRUD                | 只有 POST/GET，缺 PUT/DELETE                                                                 | 仓储 `Update`/`Delete`（返回受影响行数）→ service（不存在返回 **404**，区分"无变更"与"不存在"）→ `PUT /devices/:id`、`DELETE /devices/:id` → 前端编辑/删除（Popconfirm 提示历史记录保留）       |
| M2 | **A13 + B5** 案例浏览计数                | agent 的 `/internal/cases/view` **从未被网关调用**（`AgentClient` 接口根本没这个方法）。冒烟脚本直接打 agent，掩盖了未接线 | `AgentClient.RecordCaseView` → 新增 `GET /cases/:id` 详情，访问 `tmp_case` 时累计浏览并返回 `views`/`notify_review`；正式案例不计数；计数失败降级不阻断详情                           |
| M3 | **F3** 文档详情                        | `GET /documents/:id` 存在但前端无详情视图                                                          | 文档列表增加「详情」抽屉（含解析失败时的重传引导）                                                                                                                          |
| M4 | **B7 + F2** 会话恢复                   | `GET /sessions/:id` 存在但前端从未调用，刷新即丢失对话                                                    | 诊断页对话与轮次持久化到 localStorage，挂载时经 `/sessions/:id` 校验有效性，过期则清理并提示                                                                                      |
| M5 | **F2** 诊断关联设备                      | 前端不传 `device_id`，设备台账未参与诊断                                                               | 诊断页顶部设备选择器（可搜索），随请求透传 `device_id`                                                                                                                  |
| M6 | **§4.6 / ARCH §8** Prometheus 业务指标 | 文档声明 http/agent/熔断指标，实际仅挂默认 handler（只有 runtime 指标）                                       | 新增 `internal/infra/metrics`（独立 Registry）：http 计数+时延、agent 调用计数+耗时、熔断状态 GaugeFunc；`path` 标签取**路由模板**防基数膨胀；已知 op 预注册避免冷启动"无数据"                       |
| M7 | **§4.4 / ARCH §8** `cost_records`  | 表与 domain 结构体已定义，**无任何写入路径**                                                             | agent 侧 `core/usage.py` 以 contextvar 按请求累计 token/费用；`usage` 随诊断响应返回；**网关**写 `cost_records`（遵循 ARCHITECTURE §2「agent 不写业务库」）；新增 `SumByTenant` 供成本核算 |

**顺带补强**：`/livez` 纯存活探针（容器健康检查与 `/healthz` 就绪探测分离）；路由 21 → **25 条**。

**测试**：Go **20 → 28**，Python **59 → 63**。新增用例包括设备 CRUD 全周期、更新/删除不存在资源须 404、临时案例浏览达阈值通知审核、正式案例不计数、manual 类型不可当案例读、`/metrics` 暴露全部业务指标且 path 非原始 URL、用量落库与零调用不落库、诊断响应含 `usage`。

## 七、遗留事项补全（2026-09-18 第三轮）

针对 §九留下的可落地项逐条处理，并补充 MinerU 链路验证。

| #  | 项                            | 处理                                                                                                                                                                       |
| -- | ---------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| M8 | 维修记录无更新与删除                   | 补 `PUT`/`DELETE /fault-records/:id`（仓储 `Update`/`Delete`；不存在返回 404；`engineer_id` 与 `is_quick_shared` 不参与更新，防篡改创建人与分享状态）。<br>**另发现**：`POST /fault-records` 此前**没有任何前端调用方**，导致 F4 案例中心的「关联维修记录」下拉永远为空——补齐 `frontend/src/pages/FaultRecords.tsx`（列表/登记/编辑/删除，备件以「编码\|名称」逐行录入）并加入导航 |
| M9 | 未接告警规则                       | 新增 `deploy/prometheus/{prometheus.yml,alerts.yml}`：9 条规则（进程不可达、熔断打开/长期半开、LLM 不可用、5xx 比例、agent 失败率、接口与 agent P95 延迟、指标陈旧）。<br>监控组件置于 compose **`monitoring` profile**，默认拓扑仍是 6 服务（`make monitoring` 启用为 7 服务）。<br>新增 `scripts/check_alerts.py`（`make check-alerts`）交叉校验「规则引用的指标 ↔ metrics.go 注册的指标」——**引用不存在的指标会让规则永久沉默，比没有告警更危险**，已纳入 CI |
| M10 | 看板统计为实时 COUNT                | `/stats` 加 Redis 短 TTL 缓存（`STATS_CACHE_SEC`，默认 30s，`0` 关闭）。key 含 tenant（跨租户复用缓存属安全红线）；service 层按租户互斥表防缓存击穿；Redis 异常静默退化为直查。测试覆盖租户隔离、降级、失效、并发无击穿 |
| M11 | MinerU 完整链路未验证                | 新增 `agent/tests/test_doc_parsing.py`（14 例）：用 **PyMuPDF 现场生成真实 PDF** + **真实 magic_pdf 类**验证调用序列（TXT/OCR 分支分别走 `pipe_txt_mode`/`pipe_ocr_mode`、`get_markdown` 取文、产物落盘）；仅 mock 必须模型权重的 `doc_analyze`。<br>固化证据测试：`assert not hasattr(PymuDocDataset, "analyze")` —— 直指原实现为何必然失败，若未来 magic_pdf 新增该方法会失败并提醒重新评估。<br>同时验证 docx/xlsx（真实文件，含表格）/txt/md/不支持格式/`xlsx 句柄释放`，以及 真实 PDF → 解析 → 分块 → 向量化 全链路 |

**顺带修正**：解析失败日志把原因补进**消息本身**（原先只在结构化字段里），保证 `docker logs` 等纯文本 sink 也能直接看出是「缺 ultralytics」还是「缺权重」；Go 侧统一 `gofmt` 并纳入 CI 阻断格式漂移。

**测试**：Go **28 → 37**，Python **63 → 77**。路由 25 → **27 条**。

## 八、遗留事项

| 项                          | 说明                                                                          | 建议                                   |
| -------------------------- | --------------------------------------------------------------------------- | ------------------------------------ |
| LLM happy-path 未真实验证       | 需 DeepSeek API Key；诊断全链路（实体提取→检索→结构化报告）当前仅由单测覆盖，冒烟验证的是无 Key 时的优雅报错 | 配置 Key 后跑端到端诊断                       |
| MinerU 真机推理未跑通             | **调用序列与降级路径已由测试钉住**（见 M11），但 `doc_analyze` 需 `ultralytics` + 模型权重，本环境无网络无法下载  | 部署环境安装 `[ocr]` extra 并预置权重后跑一次真实 PDF |
| token 存储于 localStorage      | XSS 可读取                                                                     | 视安全要求改用 HttpOnly Cookie（需后端配合）        |
| `knowledge_triplets` 表未写入   | 需求 §11 列为规划项（异步三元组抽取 + 审核转正）                                               | 规划实现                                 |
| 未接 Alertmanager 通知渠道        | 告警规则已就绪，但未配置接收器（邮件/企业微信等）                                                   | 按运维需要在 prometheus 配置中补充              |
| 维修记录的临时案例不随记录删除            | 属独立知识条目，需在案例侧单独处理（已在 API 文档注明）                                              | 按需增加级联清理                             |

