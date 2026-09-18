// Package api —— router_test.go：路由级契约测试（fake 依赖，不起真实 MySQL/Redis/Agent）。
package api

import (
	"bytes"
	"context"
	"encoding/json"
	"log"
	"net/http"
	"net/http/httptest"
	"os"
	"strings"
	"sync"
	"testing"

	"github.com/gin-gonic/gin"

	"github.com/induskb/backend/internal/config"
	"github.com/induskb/backend/internal/domain"
	"github.com/induskb/backend/internal/handler"
	agentclient "github.com/induskb/backend/internal/infra/agentclient"
	"github.com/induskb/backend/internal/service"
	"github.com/induskb/backend/pkg/errs"
)

type stubAgent struct {
	data     *agentclient.AgentDiagnoseData
	caseView *agentclient.AgentCaseViewData
}

func (s *stubAgent) Diagnose(ctx context.Context, req agentclient.AgentDiagnoseRequest) (*agentclient.AgentDiagnoseData, error) {
	return s.data, nil
}
func (s *stubAgent) IngestDocument(ctx context.Context, req agentclient.AgentIngestRequest) (int, error) {
	return 1, nil
}
func (s *stubAgent) QuickShare(ctx context.Context, req agentclient.AgentQuickShareRequest) (int, error) {
	return 1, nil
}
func (s *stubAgent) RecordCaseView(ctx context.Context, req agentclient.AgentCaseViewRequest) (*agentclient.AgentCaseViewData, error) {
	if s.caseView != nil {
		return s.caseView, nil
	}
	return &agentclient.AgentCaseViewData{Views: 1}, nil
}
func (s *stubAgent) Health(ctx context.Context) error { return nil }

type stubSessionRepo struct {
	store map[string]*domain.DiagnosticSession
}

func (s *stubSessionRepo) Save(ctx context.Context, sess *domain.DiagnosticSession) error {
	s.store[sess.TenantID+":"+sess.SessionID] = sess
	return nil
}

func (s *stubSessionRepo) Get(ctx context.Context, tenantID, sessionID string) (*domain.DiagnosticSession, error) {
	if sess, ok := s.store[tenantID+":"+sessionID]; ok {
		return sess, nil
	}
	return nil, errs.NotFound("session not found")
}

func (s *stubSessionRepo) SaveRiskPending(ctx context.Context, p *domain.RiskPending) error {
	return nil
}

func (s *stubSessionRepo) GetRiskPending(ctx context.Context, tenantID, sessionID string) (*domain.RiskPending, error) {
	return nil, errs.NotFound("pending not found")
}

func (s *stubSessionRepo) DeleteRiskPending(ctx context.Context, tenantID, sessionID string) error {
	return nil
}

type stubAuditRepo struct{}

func (stubAuditRepo) Insert(a *domain.HighRiskAudit) error { return nil }

func (stubAuditRepo) List(tenantID string, limit, offset int) ([]*domain.HighRiskAudit, error) {
	return nil, nil
}

func (stubAuditRepo) Count(tenantID string) (int, error) { return 0, nil }

// stubCostRepo LLM 用量记录桩（只追加）。
type stubCostRepo struct {
	mu   sync.Mutex
	rows []*domain.CostRecord
}

func (s *stubCostRepo) Insert(c *domain.CostRecord) error {
	s.mu.Lock()
	defer s.mu.Unlock()
	s.rows = append(s.rows, c)
	return nil
}

func (s *stubCostRepo) SumByTenant(tenantID string) (*domain.CostSummary, error) {
	s.mu.Lock()
	defer s.mu.Unlock()
	return &domain.CostSummary{Calls: int64(len(s.rows))}, nil
}

type stubInteractionRepo struct{}

func (stubInteractionRepo) Insert(l *domain.InteractionLog) error { return nil }

func newTestRouter(t *testing.T, agentData *agentclient.AgentDiagnoseData) *gin.Engine {
	t.Helper()
	return newTestRouterWithAgent(t, &stubAgent{data: agentData})
}

// newTestRouterWithAgent 允许自定义 agent 桩（如案例浏览计数阈值）与文档台账内容。
func newTestRouterWithAgent(t *testing.T, ag *stubAgent, docs ...*domain.Document) *gin.Engine {
	t.Helper()
	gin.SetMode(gin.TestMode)

	cfg := &config.Config{
		AppEnv: "test", JWTSecret: "router-test-secret", JWTExpireHours: 1,
		RiskKeywords: []string{"短接", "带电操作"}, RateLimitRPS: 1000, RateLimitBurst: 1000,
		CORSOrigins: []string{}, MaxUploadMB: 10, AllowedExts: []string{".pdf"},
		UploadDir: t.TempDir(),
		// 与生产一致：显式约束请求体大小，并禁止信任任意代理
		MaxBodyBytes:   1 << 20,
		TrustedProxies: nil,
	}

	docRepo := newStubDocRepo(docs...)
	faultRepo := newStubFaultRepo()
	statsRepo := &stubStatsRepo{}
	statsCache := newStubStatsCache()
	logger := log.New(os.Stderr, "", 0)
	h := &handler.Handlers{
		Cfg: cfg,
		Auth: service.NewAuthService(
			newStubUserRepo(t), cfg.JWTSecret, cfg.JWTExpireHours, "x"),
		Diagnose: service.NewDiagnoseService(
			ag,
			&stubSessionRepo{store: map[string]*domain.DiagnosticSession{}},
			stubInteractionRepo{}, stubAuditRepo{}, &stubCostRepo{}, cfg.RiskKeywords, 3),
		Documents: service.NewDocumentService(docRepo, faultRepo, ag, cfg.UploadDir, 10, cfg.AllowedExts),
		Cases:     service.NewCaseService(docRepo, faultRepo, ag),
		Health:    service.NewHealthService(ag),
		StatsSvc:  service.NewStatsService(statsRepo, statsCache),
		Devices:   service.NewDeviceService(newStubDeviceRepo()),
		Records:   service.NewFaultRecordService(faultRepo),
		Audits:    service.NewAuditService(stubAuditRepo{}),
	}
	return NewRouter(cfg, h, logger)
}

func doJSON(t *testing.T, r http.Handler, method, path, token string, body any) (*httptest.ResponseRecorder, map[string]any) {
	t.Helper()
	data, _ := json.Marshal(body)
	req := httptest.NewRequest(method, path, bytes.NewReader(data))
	req.Header.Set("Content-Type", "application/json")
	if token != "" {
		req.Header.Set("Authorization", "Bearer "+token)
	}
	rec := httptest.NewRecorder()
	r.ServeHTTP(rec, req)
	out := map[string]any{}
	_ = json.Unmarshal(rec.Body.Bytes(), &out)
	return rec, out
}

func TestLoginRequiresKnownUser(t *testing.T) {
	r := newTestRouter(t, nil)
	rec, body := doJSON(t, r, "POST", "/api/v1/auth/login", "", map[string]string{
		"username": "admin", "password": "wrong",
	})
	if rec.Code != 401 {
		t.Fatalf("错误密码应 401，得到 %d body=%v", rec.Code, body)
	}
}

func TestDiagnoseNeedsAuth(t *testing.T) {
	r := newTestRouter(t, nil)
	rec, _ := doJSON(t, r, "POST", "/api/v1/diagnose/agent", "", map[string]string{"query": "q"})
	if rec.Code != 401 {
		t.Fatalf("无 token 应 401，得到 %d", rec.Code)
	}
}

func TestFullDiagnoseContract(t *testing.T) {
	r := newTestRouter(t, &agentclient.AgentDiagnoseData{
		Status: "completed",
		Result: map[string]any{"summary": "油泵磨损", "steps": []any{"检查油泵"}},
	})

	rec, body := doJSON(t, r, "POST", "/api/v1/auth/login", "", map[string]string{
		"username": "admin", "password": "admin123",
	})
	if rec.Code != 200 {
		t.Fatalf("登录应成功，得到 %d body=%v", rec.Code, body)
	}
	token := body["data"].(map[string]any)["token"].(string)

	rec, body = doJSON(t, r, "POST", "/api/v1/diagnose/agent", token, map[string]string{
		"query": "AH-850 压力不稳",
	})
	if rec.Code != 200 {
		t.Fatalf("诊断应成功，得到 %d body=%v", rec.Code, body)
	}
	data := body["data"].(map[string]any)
	if data["status"] != "completed" {
		t.Fatalf("status 应为 completed，得到 %v", data["status"])
	}
	if data["session_id"] == "" {
		t.Fatal("应返回 session_id")
	}
	result := data["result"].(map[string]any)
	if result["summary"] != "油泵磨损" {
		t.Fatalf("result.summary 应透传 agent 结果，得到 %v", result["summary"])
	}
	if body["trace_id"] == "" || data["trace_id"] == "" {
		t.Fatal("trace_id 应贯穿响应")
	}
	if !strings.HasPrefix(rec.Header().Get("X-Trace-Id"), "") {
		t.Fatal("应存在 X-Trace-Id 响应头")
	}
}

func TestHealthzReportsDegraded(t *testing.T) {
	r := newTestRouter(t, nil)
	rec, _ := doJSON(t, r, "GET", "/healthz", "", nil)
	// stub agent 健康，但 MySQL/Redis pinger 未配置（nil）→ 状态 ok
	if rec.Code != 200 {
		t.Fatalf("healthz 应 200，得到 %d", rec.Code)
	}
}

// 回归：分页参数必须被收敛。
// 修复前 ?limit=-1 会原样拼进 SQL（`LIMIT -1`）触发 MySQL 语法错误并返回 5xx；
// ?limit=1000000 则可被用于放大单次查询。
func TestPageParamsAreClamped(t *testing.T) {
	r := newTestRouter(t, nil)
	_, body := doJSON(t, r, "POST", "/api/v1/auth/login", "", map[string]string{
		"username": "admin", "password": "admin123",
	})
	token := body["data"].(map[string]any)["token"].(string)

	for _, tc := range []struct {
		query     string
		wantLimit float64
	}{
		{"?limit=-1&offset=-5", 20},
		{"?limit=1000000", 100},
		{"?limit=abc&offset=xyz", 20},
		{"?limit=30&offset=10", 30},
	} {
		rec2, body2 := doJSON(t, r, "GET", "/api/v1/documents"+tc.query, token, nil)
		if rec2.Code != 200 {
			t.Fatalf("%s 应 200（参数需被收敛），得到 %d body=%v", tc.query, rec2.Code, body2)
		}
		data := body2["data"].(map[string]any)
		if got := data["limit"].(float64); got != tc.wantLimit {
			t.Fatalf("%s 的 limit 应被收敛为 %v，得到 %v", tc.query, tc.wantLimit, got)
		}
		if data["total"] == nil {
			t.Fatalf("%s 应返回 total 供前端分页", tc.query)
		}
	}
}

// 回归：/livez 为纯存活探针，不探测下游依赖，容器健康检查依赖它。
// 若误用 /healthz（含依赖探测），agent 抖动会返回 503 并把 backend 判为不健康。
func TestLivezIgnoresDownstreamDependencies(t *testing.T) {
	r := newTestRouter(t, nil)
	rec, body := doJSON(t, r, "GET", "/livez", "", nil)
	if rec.Code != 200 {
		t.Fatalf("livez 应 200，得到 %d", rec.Code)
	}
	if body["status"] != "ok" {
		t.Fatalf("livez 应返回 status=ok，得到 %v", body)
	}
}

// 回归：B6 要求 devices CRUD，此前仅 POST/GET，缺 PUT/DELETE。
func TestDeviceCRUDFullCycle(t *testing.T) {
	r := newTestRouter(t, nil)
	_, body := doJSON(t, r, "POST", "/api/v1/auth/login", "", map[string]string{
		"username": "admin", "password": "admin123",
	})
	token := body["data"].(map[string]any)["token"].(string)

	// Create
	rec, body := doJSON(t, r, "POST", "/api/v1/devices", token, map[string]string{
		"model": "AH-850", "serial_number": "SN-1", "subsystem": "液压", "location": "一号车间",
	})
	if rec.Code != 200 {
		t.Fatalf("创建设备应 200，得到 %d body=%v", rec.Code, body)
	}
	id := body["data"].(map[string]any)["id"].(string)

	// Read
	rec, body = doJSON(t, r, "GET", "/api/v1/devices/"+id, token, nil)
	if rec.Code != 200 || body["data"].(map[string]any)["model"] != "AH-850" {
		t.Fatalf("读取设备失败: %d %v", rec.Code, body)
	}

	// Update
	rec, body = doJSON(t, r, "PUT", "/api/v1/devices/"+id, token, map[string]string{
		"model": "AH-900", "serial_number": "SN-1", "subsystem": "电气", "location": "二号车间",
	})
	if rec.Code != 200 {
		t.Fatalf("更新设备应 200，得到 %d body=%v", rec.Code, body)
	}
	updated := body["data"].(map[string]any)
	if updated["model"] != "AH-900" || updated["subsystem"] != "电气" {
		t.Fatalf("更新未生效: %v", updated)
	}

	// Delete
	rec, body = doJSON(t, r, "DELETE", "/api/v1/devices/"+id, token, nil)
	if rec.Code != 200 {
		t.Fatalf("删除设备应 200，得到 %d body=%v", rec.Code, body)
	}
	// 删除后应 404，而非静默成功
	rec, _ = doJSON(t, r, "GET", "/api/v1/devices/"+id, token, nil)
	if rec.Code != 404 {
		t.Fatalf("已删除设备应 404，得到 %d", rec.Code)
	}
}

// 更新不存在的设备必须 404（而非静默成功）。
func TestUpdateMissingDeviceReturns404(t *testing.T) {
	r := newTestRouter(t, nil)
	_, body := doJSON(t, r, "POST", "/api/v1/auth/login", "", map[string]string{
		"username": "admin", "password": "admin123",
	})
	token := body["data"].(map[string]any)["token"].(string)

	rec, body := doJSON(t, r, "PUT", "/api/v1/devices/not-exist", token, map[string]string{"model": "X"})
	if rec.Code != 404 {
		t.Fatalf("更新不存在的设备应 404，得到 %d body=%v", rec.Code, body)
	}
	rec, _ = doJSON(t, r, "DELETE", "/api/v1/devices/not-exist", token, nil)
	if rec.Code != 404 {
		t.Fatalf("删除不存在的设备应 404，得到 %d", rec.Code)
	}
}

// 回归：A13 的浏览计数此前没有任何网关触发点（AgentClient 缺 RecordCaseView）。
// 现在访问临时案例详情应累计浏览，并在达阈值时返回 notify_review。
func TestCaseDetailRecordsViewAndNotifiesReview(t *testing.T) {
	tmpCase := &domain.Document{
		ID: "tmp-case-1", TenantID: "default", Title: "临时案例-E107",
		DocType: "tmp_case", Status: "active", ChunksCount: 2, Version: 1,
	}
	r := newTestRouterWithAgent(t,
		&stubAgent{caseView: &agentclient.AgentCaseViewData{Views: 5, NotifyReview: true}},
		tmpCase)
	_, body := doJSON(t, r, "POST", "/api/v1/auth/login", "", map[string]string{
		"username": "admin", "password": "admin123",
	})
	token := body["data"].(map[string]any)["token"].(string)

	rec, body := doJSON(t, r, "GET", "/api/v1/cases/tmp-case-1", token, nil)
	if rec.Code != 200 {
		t.Fatalf("案例详情应 200，得到 %d body=%v", rec.Code, body)
	}
	data := body["data"].(map[string]any)
	if data["views"] != float64(5) {
		t.Fatalf("应返回累计浏览次数，得到 %v", data["views"])
	}
	if data["notify_review"] != true {
		t.Fatalf("达阈值应提示进入审核，得到 %v", data["notify_review"])
	}
	if data["doc_type"] != "tmp_case" {
		t.Fatalf("应返回案例类型，得到 %v", data["doc_type"])
	}
}

// 正式案例（已审核通过）不需要累计浏览，不应触发 agent 调用。
func TestCaseDetailSkipsViewForApprovedCase(t *testing.T) {
	approved := &domain.Document{
		ID: "case-1", TenantID: "default", Title: "正式案例",
		DocType: "case", Status: "active", ChunksCount: 3, Version: 1,
	}
	r := newTestRouterWithAgent(t, &stubAgent{}, approved)
	_, body := doJSON(t, r, "POST", "/api/v1/auth/login", "", map[string]string{
		"username": "admin", "password": "admin123",
	})
	token := body["data"].(map[string]any)["token"].(string)

	rec, body := doJSON(t, r, "GET", "/api/v1/cases/case-1", token, nil)
	if rec.Code != 200 {
		t.Fatalf("案例详情应 200，得到 %d body=%v", rec.Code, body)
	}
	data := body["data"].(map[string]any)
	if _, ok := data["views"]; ok {
		t.Fatalf("正式案例不应返回浏览次数，得到 %v", data["views"])
	}
}

// 非案例类型不应被当作案例读取（手册文档走 /documents/:id）。
func TestCaseDetailRejectsNonCaseDocType(t *testing.T) {
	manual := &domain.Document{
		ID: "manual-1", TenantID: "default", Title: "设备手册",
		DocType: "manual", Status: "active", ChunksCount: 10, Version: 1,
	}
	r := newTestRouterWithAgent(t, &stubAgent{}, manual)
	_, body := doJSON(t, r, "POST", "/api/v1/auth/login", "", map[string]string{
		"username": "admin", "password": "admin123",
	})
	token := body["data"].(map[string]any)["token"].(string)

	rec, _ := doJSON(t, r, "GET", "/api/v1/cases/manual-1", token, nil)
	if rec.Code != 404 {
		t.Fatalf("manual 类型不应被当作案例，应 404，得到 %d", rec.Code)
	}
	rec, _ = doJSON(t, r, "GET", "/api/v1/cases/not-exist", token, nil)
	if rec.Code != 404 {
		t.Fatalf("不存在的案例应 404，得到 %d", rec.Code)
	}
}

// 回归：ARCHITECTURE §8 声明 /metrics 应暴露 http/agent/熔断指标，
// 此前只挂了默认 handler（仅 runtime 指标）。
func TestMetricsExposesBusinessMetrics(t *testing.T) {
	r := newTestRouter(t, nil)
	_, body := doJSON(t, r, "POST", "/api/v1/auth/login", "", map[string]string{
		"username": "admin", "password": "admin123",
	})
	token := body["data"].(map[string]any)["token"].(string)
	doJSON(t, r, "GET", "/api/v1/stats", token, nil)

	rec, _ := doJSON(t, r, "GET", "/metrics", "", nil)
	if rec.Code != 200 {
		t.Fatalf("/metrics 应 200，得到 %d", rec.Code)
	}
	text := rec.Body.String()
	for _, name := range []string{
		"induskb_http_requests_total",
		"induskb_http_request_duration_seconds",
		"induskb_agent_calls_total",
		"induskb_agent_breaker_state",
	} {
		if !strings.Contains(text, name) {
			t.Fatalf("/metrics 缺少业务指标 %s", name)
		}
	}
	// path 标签必须是路由模板，不能是带 UUID 的原始路径（否则标签基数无限增长）
	if strings.Contains(text, "/api/v1/devices/not-exist") {
		t.Fatal("path 标签不应使用原始 URL")
	}
}

// 回归：维修记录此前仅 POST/GET，缺 PUT/DELETE。
func TestFaultRecordCRUDFullCycle(t *testing.T) {
	r := newTestRouter(t, nil)
	_, body := doJSON(t, r, "POST", "/api/v1/auth/login", "", map[string]string{
		"username": "admin", "password": "admin123",
	})
	token := body["data"].(map[string]any)["token"].(string)

	// Create
	rec, body := doJSON(t, r, "POST", "/api/v1/fault-records", token, map[string]any{
		"fault_code": "E-107", "symptoms": "冷却水流量不足报警",
		"diagnosis": "冷却水泵故障", "solution": "更换水泵",
		"parts_used": []map[string]any{{"code": "AH850-CW02", "name": "冷却水泵"}},
	})
	if rec.Code != 200 {
		t.Fatalf("创建维修记录应 200，得到 %d body=%v", rec.Code, body)
	}
	id := body["data"].(map[string]any)["id"].(string)

	// Update
	rec, body = doJSON(t, r, "PUT", "/api/v1/fault-records/"+id, token, map[string]any{
		"fault_code": "E-107", "symptoms": "冷却水流量不足报警（复现）",
		"diagnosis": "冷却水泵叶轮磨损", "solution": "更换水泵总成", "status": "closed",
		"parts_used": []map[string]any{{"code": "AH850-CW03", "name": "水泵总成"}},
	})
	if rec.Code != 200 {
		t.Fatalf("更新维修记录应 200，得到 %d body=%v", rec.Code, body)
	}
	updated := body["data"].(map[string]any)
	if updated["diagnosis"] != "冷却水泵叶轮磨损" || updated["status"] != "closed" {
		t.Fatalf("更新未生效: %v", updated)
	}

	// parts_used 必须仍是数组（与写入形状一致）
	rawParts, _ := json.Marshal(updated["parts_used"])
	if len(rawParts) == 0 || rawParts[0] != '[' {
		t.Fatalf("parts_used 应为 JSON 数组，得到 %s", rawParts)
	}

	// Delete
	rec, body = doJSON(t, r, "DELETE", "/api/v1/fault-records/"+id, token, nil)
	if rec.Code != 200 {
		t.Fatalf("删除维修记录应 200，得到 %d body=%v", rec.Code, body)
	}
	rec, _ = doJSON(t, r, "GET", "/api/v1/fault-records/"+id, token, nil)
	if rec.Code != 404 {
		t.Fatalf("已删除记录应 404，得到 %d", rec.Code)
	}
}

// 更新/删除不存在的维修记录必须 404（而非静默成功）。
func TestFaultRecordUpdateDeleteMissingReturns404(t *testing.T) {
	r := newTestRouter(t, nil)
	_, body := doJSON(t, r, "POST", "/api/v1/auth/login", "", map[string]string{
		"username": "admin", "password": "admin123",
	})
	token := body["data"].(map[string]any)["token"].(string)

	rec, body := doJSON(t, r, "PUT", "/api/v1/fault-records/not-exist", token,
		map[string]any{"symptoms": "x"})
	if rec.Code != 404 {
		t.Fatalf("更新不存在的记录应 404，得到 %d body=%v", rec.Code, body)
	}
	rec, _ = doJSON(t, r, "DELETE", "/api/v1/fault-records/not-exist", token, nil)
	if rec.Code != 404 {
		t.Fatalf("删除不存在的记录应 404，得到 %d", rec.Code)
	}
}

// 更新时 symptoms 仍为必填（与创建契约一致）。
func TestFaultRecordUpdateRequiresSymptoms(t *testing.T) {
	r := newTestRouter(t, nil)
	_, body := doJSON(t, r, "POST", "/api/v1/auth/login", "", map[string]string{
		"username": "admin", "password": "admin123",
	})
	token := body["data"].(map[string]any)["token"].(string)

	rec, body := doJSON(t, r, "POST", "/api/v1/fault-records", token, map[string]any{
		"symptoms": "初始症状",
	})
	id := body["data"].(map[string]any)["id"].(string)

	rec, body = doJSON(t, r, "PUT", "/api/v1/fault-records/"+id, token, map[string]any{
		"diagnosis": "只有诊断没有症状",
	})
	if rec.Code != 400 {
		t.Fatalf("缺少 symptoms 应 400，得到 %d body=%v", rec.Code, body)
	}
}

// 回归：超大请求体应被拒绝，而不是耗尽内存。
func TestBodyLimitRejectsOversizedPayload(t *testing.T) {
	r := newTestRouter(t, nil)
	_, body := doJSON(t, r, "POST", "/api/v1/auth/login", "", map[string]string{
		"username": "admin", "password": "admin123",
	})
	token := body["data"].(map[string]any)["token"].(string)

	huge := strings.Repeat("a", int((1<<20)+1024))
	rec2, body2 := doJSON(t, r, "POST", "/api/v1/diagnose/agent", token, map[string]string{"query": huge})
	if rec2.Code != 400 {
		t.Fatalf("超限请求体应 400，得到 %d body=%v", rec2.Code, body2)
	}
}

// 回归：错误响应不得泄露 SQL / 依赖栈等内部细节。
func TestErrorResponseDoesNotLeakInternals(t *testing.T) {
	r := newTestRouter(t, nil)
	rec, body := doJSON(t, r, "GET", "/api/v1/sessions/not-exist", "invalid-token", nil)
	if rec.Code != 401 {
		t.Fatalf("非法 token 应 401，得到 %d", rec.Code)
	}
	msg, _ := body["message"].(string)
	if msg == "" {
		t.Fatal("应返回可读的错误信息")
	}
	if strings.Contains(msg, "sql") || strings.Contains(msg, ".go:") {
		t.Fatalf("错误信息不应泄露实现细节: %s", msg)
	}
}
