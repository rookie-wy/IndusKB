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

func (f *fakeAgent) RecordCaseView(ctx context.Context, req agentclient.AgentCaseViewRequest) (*agentclient.AgentCaseViewData, error) {
	return &agentclient.AgentCaseViewData{Views: 1}, nil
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

func (f *fakeAudits) Count(tenantID string) (int, error) { return len(f.items), nil }

// fakeCosts LLM 用量记录桩：用于断言用量确实被落库。
type fakeCosts struct{ items []*domain.CostRecord }

func (f *fakeCosts) Insert(c *domain.CostRecord) error { f.items = append(f.items, c); return nil }

func (f *fakeCosts) SumByTenant(tenantID string) (*domain.CostSummary, error) {
	return &domain.CostSummary{Calls: int64(len(f.items))}, nil
}

// 回归：风险命中词必须排序输出。
// 修复前直接遍历 map，同一份结果每次生成的 keywords 顺序与 description 文案都不同，
// 导致审计记录不可复现、前端展示抖动。
func TestScanRiskKeywordsIsDeterministic(t *testing.T) {
	result := map[string]any{
		"summary": "建议先短接端子后带电操作，必要时旁路保护",
		"steps":   []any{"带电操作前确认", "短接测试"},
	}
	keywords := []string{"短接", "旁路", "带电操作", "拆卸安全装置", "屏蔽报警"}

	first := scanRiskKeywords(result, keywords)
	if first["is_high_risk"] != true {
		t.Fatalf("应命中高风险，得到 %v", first)
	}
	want := []string{"带电操作", "旁路", "短接"} // sort.Strings 按码点升序的稳定顺序
	got, _ := first["keywords"].([]string)
	if len(got) != len(want) {
		t.Fatalf("命中词数量不符：%v", got)
	}
	for i := range want {
		if got[i] != want[i] {
			t.Fatalf("命中词应稳定排序，得到 %v", got)
		}
	}

	for i := 0; i < 20; i++ {
		again := scanRiskKeywords(result, keywords)
		againList, _ := again["keywords"].([]string)
		for j := range got {
			if againList[j] != got[j] {
				t.Fatalf("第 %d 次调用顺序漂移：%v", i, againList)
			}
		}
		if again["description"] != first["description"] {
			t.Fatalf("description 应可复现：%v vs %v", again["description"], first["description"])
		}
	}
}

// 未命中时应返回稳定结构（而非 nil），前端与 Go 网关都依赖固定形状。
func TestScanRiskKeywordsNoHitShape(t *testing.T) {
	out := scanRiskKeywords(map[string]any{"summary": "常规保养"}, []string{"短接"})
	if out["is_high_risk"] != false || out["risk_level"] != "none" {
		t.Fatalf("未命中结构不正确: %v", out)
	}
	if _, ok := out["keywords"].([]string); !ok {
		t.Fatalf("keywords 应为 []string: %T", out["keywords"])
	}
}

func newTestDiagnoseService(agent agentclient.AgentClient) (*DiagnoseService, *fakeSessions, *fakeAudits) {
	sessions := newFakeSessions()
	audits := &fakeAudits{}
	svc := NewDiagnoseService(agent, sessions, &fakeInteractions{}, audits, &fakeCosts{},
		[]string{"短接", "带电操作"}, 3)
	return svc, sessions, audits
}

// newTestDiagnoseServiceWithCosts 额外返回用量记录桩，用于断言 cost_records 落库。
func newTestDiagnoseServiceWithCosts(agent agentclient.AgentClient) (*DiagnoseService, *fakeCosts) {
	svc := NewDiagnoseService(agent, newFakeSessions(), &fakeInteractions{}, &fakeAudits{},
		&fakeCosts{}, []string{"短接", "带电操作"}, 3)
	return svc, svc.costs.(*fakeCosts)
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

// 回归：cost_records 此前无任何写入路径。
// 现在 agent 采集的 LLM 用量必须被网关落库（agent 不直连业务库）。
func TestStartRecordsLLMUsage(t *testing.T) {
	agent := &fakeAgent{data: &agentclient.AgentDiagnoseData{
		Status: "completed",
		Result: map[string]any{"summary": "结论"},
		Usage: agentclient.AgentUsage{
			Model: "deepseek/deepseek-chat", Calls: 4,
			TokensPrompt: 3200, TokensCompletion: 640, Cost: 0.0123,
		},
	}}
	svc, costs := newTestDiagnoseServiceWithCosts(agent)

	if _, err := svc.Start(context.Background(), DiagnoseInput{
		Query: "AH-850 压力不稳", TenantID: "t1", UserID: "u1", TraceID: "tr-usage",
	}); err != nil {
		t.Fatalf("Start 失败: %v", err)
	}

	if len(costs.items) != 1 {
		t.Fatalf("应写入 1 条用量记录，得到 %d", len(costs.items))
	}
	rec := costs.items[0]
	if rec.TenantID != "t1" || rec.TraceID != "tr-usage" {
		t.Fatalf("用量记录应归属正确租户与 trace: %+v", rec)
	}
	if rec.ModelName != "deepseek/deepseek-chat" || rec.TokensPrompt != 3200 ||
		rec.TokensCompletion != 640 || rec.Cost != 0.0123 {
		t.Fatalf("用量字段不正确: %+v", rec)
	}
}

// 未产生 LLM 调用（如提前失败）时不应写入空用量记录。
func TestStartSkipsUsageWhenNoLLMCalls(t *testing.T) {
	agent := &fakeAgent{data: &agentclient.AgentDiagnoseData{
		Status: "completed",
		Result: map[string]any{"summary": "结论"},
		Usage:  agentclient.AgentUsage{Calls: 0},
	}}
	svc, costs := newTestDiagnoseServiceWithCosts(agent)

	if _, err := svc.Start(context.Background(), DiagnoseInput{
		Query: "q", TenantID: "t1", UserID: "u1",
	}); err != nil {
		t.Fatalf("Start 失败: %v", err)
	}
	if len(costs.items) != 0 {
		t.Fatalf("无 LLM 调用时不应写用量记录，得到 %d 条", len(costs.items))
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
