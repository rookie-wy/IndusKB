package service

import (
	"context"
	"strings"
	"testing"

	"github.com/induskb/backend/internal/domain"
	agentclient "github.com/induskb/backend/internal/infra/agentclient"
	"github.com/induskb/backend/pkg/errs"
)

// ---------------------------------------------------------------------------
// Fakes
// ---------------------------------------------------------------------------

type fakeAgent struct {
	data *agentclient.AgentDiagnoseData
	err  error
}

func (f *fakeAgent) Diagnose(ctx context.Context, req agentclient.AgentDiagnoseRequest) (*agentclient.AgentDiagnoseData, error) {
	if f.err != nil {
		return nil, f.err
	}
	return f.data, nil
}

func (f *fakeAgent) IngestDocument(ctx context.Context, req agentclient.AgentIngestRequest) (int, error) {
	return 3, nil
}

func (f *fakeAgent) QuickShare(ctx context.Context, req agentclient.AgentQuickShareRequest) (int, error) {
	return 2, nil
}

func (f *fakeAgent) Health(ctx context.Context) error { return nil }

type fakeSessions struct {
	sessions map[string]*domain.DiagnosticSession
	pending  map[string]*domain.RiskPending
}

func newFakeSessions() *fakeSessions {
	return &fakeSessions{sessions: map[string]*domain.DiagnosticSession{}, pending: map[string]*domain.RiskPending{}}
}

func (f *fakeSessions) Save(ctx context.Context, s *domain.DiagnosticSession) error {
	f.sessions[s.TenantID+":"+s.SessionID] = s
	return nil
}

func (f *fakeSessions) Get(ctx context.Context, tenantID, sessionID string) (*domain.DiagnosticSession, error) {
	if s, ok := f.sessions[tenantID+":"+sessionID]; ok {
		return s, nil
	}
	return nil, errs.NotFound("not found")
}

func (f *fakeSessions) SaveRiskPending(ctx context.Context, p *domain.RiskPending) error {
	f.pending[p.TenantID+":"+p.SessionID] = p
	return nil
}

func (f *fakeSessions) GetRiskPending(ctx context.Context, tenantID, sessionID string) (*domain.RiskPending, error) {
	if p, ok := f.pending[tenantID+":"+sessionID]; ok {
		return p, nil
	}
	return nil, errs.NotFound("not found")
}

func (f *fakeSessions) DeleteRiskPending(ctx context.Context, tenantID, sessionID string) error {
	delete(f.pending, tenantID+":"+sessionID)
	return nil
}

type fakeInteractions struct{ count int }

func (f *fakeInteractions) Insert(l *domain.InteractionLog) error { f.count++; return nil }

type fakeAudits struct{ items []*domain.HighRiskAudit }

func (f *fakeAudits) Insert(a *domain.HighRiskAudit) error { f.items = append(f.items, a); return nil }

func (f *fakeAudits) List(tenantID string, limit, offset int) ([]*domain.HighRiskAudit, error) {
	return f.items, nil
}

func newTestDiagnoseService(agent agentclient.AgentClient) (*DiagnoseService, *fakeSessions, *fakeAudits) {
	sessions := newFakeSessions()
	audits := &fakeAudits{}
	svc := NewDiagnoseService(agent, sessions, &fakeInteractions{}, audits,
		[]string{"短接", "带电操作"}, 3)
	return svc, sessions, audits
}

// ---------------------------------------------------------------------------
// 用例
// ---------------------------------------------------------------------------

func TestScanRiskKeywords(t *testing.T) {
	risk := scanRiskKeywords(map[string]any{"summary": "可短接端子应急"}, []string{"短接"})
	if risk["is_high_risk"] != true {
		t.Fatalf("应识别高风险，得到 %v", risk)
	}
	clean := scanRiskKeywords(map[string]any{"summary": "正常更换滤网"}, []string{"短接"})
	if clean["is_high_risk"] != false {
		t.Fatalf("不应误报，得到 %v", clean)
	}
}

func TestStartCompletesAndLogs(t *testing.T) {
	agent := &fakeAgent{data: &agentclient.AgentDiagnoseData{
		Status: "completed",
		Result: map[string]any{"summary": "油泵磨损", "steps": []any{"检查油泵"}},
	}}
	svc, sessions, _ := newTestDiagnoseService(agent)

	out, err := svc.Start(context.Background(), DiagnoseInput{
		Query: "AH-850 压力不稳", TenantID: "t1", UserID: "u1", TraceID: "tr1",
	})
	if err != nil {
		t.Fatalf("Start 失败: %v", err)
	}
	if out.Status != "completed" {
		t.Fatalf("status 应为 completed，得到 %s", out.Status)
	}
	if out.SessionID == "" {
		t.Fatal("应生成 session_id")
	}
	if _, ok := sessions.sessions["t1:"+out.SessionID]; !ok {
		t.Fatal("会话应已保存")
	}
}

func TestStartHighRiskRequiresConfirm(t *testing.T) {
	agent := &fakeAgent{data: &agentclient.AgentDiagnoseData{
		Status: "completed",
		Result: map[string]any{"summary": "可带电操作测试", "summary_detail": "注意安全"},
	}}
	svc, sessions, _ := newTestDiagnoseService(agent)

	out, err := svc.Start(context.Background(), DiagnoseInput{
		Query: "q", TenantID: "t1", UserID: "u1", TraceID: "tr1",
	})
	if err != nil {
		t.Fatalf("Start 失败: %v", err)
	}
	if out.Status != "need_risk_confirm" {
		t.Fatalf("应拦截为 need_risk_confirm，得到 %s", out.Status)
	}
	pending, ok := sessions.pending["t1:"+out.SessionID]
	if !ok {
		t.Fatal("高风险结果应暂存")
	}
	if pending.Result["summary"] != "可带电操作测试" {
		t.Fatal("暂存应包含完整结果（修复 v2.2 暂存丢失 bug）")
	}

	// 确认：写审计 → 删暂存 → 返回完整结果
	result, err := svc.ConfirmHighRisk(context.Background(), "t1", "u1", out.SessionID, "已了解风险", "tr1")
	if err != nil {
		t.Fatalf("ConfirmHighRisk 失败: %v", err)
	}
	if result["summary"] != "可带电操作测试" {
		t.Fatal("确认后应返回完整诊断")
	}
	if _, exists := sessions.pending["t1:"+out.SessionID]; exists {
		t.Fatal("确认后应删除暂存")
	}
}

func TestContinueMergesAnswerAndRespectsRounds(t *testing.T) {
	agent := &fakeAgent{data: &agentclient.AgentDiagnoseData{
		Status: "need_clarification", Result: map[string]any{}, Question: "液压表读数？",
	}}
	svc, sessions, _ := newTestDiagnoseService(agent)

	out, _ := svc.Start(context.Background(), DiagnoseInput{Query: "压力不稳", TenantID: "t1", TraceID: "tr"})
	if out.Status != "need_clarification" {
		t.Fatalf("首轮应为 need_clarification，得到 %s", out.Status)
	}

	agent.data = &agentclient.AgentDiagnoseData{
		Status: "completed", Result: map[string]any{"summary": "溢流阀卡滞"},
	}
	out2, err := svc.Continue(context.Background(), "t1", "u1", out.SessionID, "约55bar", "tr")
	if err != nil {
		t.Fatalf("Continue 失败: %v", err)
	}
	if out2.Status != "completed" {
		t.Fatalf("续问后应完成，得到 %s", out2.Status)
	}
	session, _ := sessions.Get(context.Background(), "t1", out.SessionID)
	if session.Round != 1 {
		t.Fatalf("轮次应为 1，得到 %d", session.Round)
	}
	if !strings.Contains(session.Query, "补充信息：约55bar") {
		t.Fatalf("应合并回答到查询，得到 %q", session.Query)
	}
}

func TestContinueRejectsWhenSessionNotClarifying(t *testing.T) {
	agent := &fakeAgent{data: &agentclient.AgentDiagnoseData{
		Status: "completed", Result: map[string]any{"summary": "ok"},
	}}
	svc, _, _ := newTestDiagnoseService(agent)
	out, _ := svc.Start(context.Background(), DiagnoseInput{Query: "q", TenantID: "t1", TraceID: "tr"})
	if _, err := svc.Continue(context.Background(), "t1", "u1", out.SessionID, "x", "tr"); err == nil {
		t.Fatal("completed 会话不应允许续问")
	}
}
