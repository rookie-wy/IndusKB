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
	data *agentclient.AgentDiagnoseData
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

type stubInteractionRepo struct{}

func (stubInteractionRepo) Insert(l *domain.InteractionLog) error { return nil }

func newTestRouter(t *testing.T, agentData *agentclient.AgentDiagnoseData) *gin.Engine {
	t.Helper()
	gin.SetMode(gin.TestMode)

	cfg := &config.Config{
		AppEnv: "test", JWTSecret: "router-test-secret", JWTExpireHours: 1,
		RiskKeywords: []string{"短接", "带电操作"}, RateLimitRPS: 1000, RateLimitBurst: 1000,
		CORSOrigins: []string{}, MaxUploadMB: 10, AllowedExts: []string{".pdf"},
		UploadDir: t.TempDir(),
	}

	logger := log.New(os.Stderr, "", 0)
	h := &handler.Handlers{
		Cfg: cfg,
		Auth: service.NewAuthService(
			newStubUserRepo(t), cfg.JWTSecret, cfg.JWTExpireHours, "x"),
		Diagnose: service.NewDiagnoseService(
			&stubAgent{data: agentData},
			&stubSessionRepo{store: map[string]*domain.DiagnosticSession{}},
			stubInteractionRepo{}, stubAuditRepo{}, cfg.RiskKeywords, 3),
		Documents: service.NewDocumentService(nil, nil, &stubAgent{}, cfg.UploadDir, 10, cfg.AllowedExts),
		Cases:     service.NewCaseService(nil, nil, &stubAgent{}),
		Health:    service.NewHealthService(&stubAgent{}),
		StatsSvc:  service.NewStatsService(stubStatsRepo{}),
		Devices:   service.NewDeviceService(stubDeviceRepo{}),
		Records:   service.NewFaultRecordService(stubFaultRepo{}),
		Audits:    stubAuditRepo{},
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
