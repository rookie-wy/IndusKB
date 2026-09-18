// Package service —— diagnose_service.go：诊断编排核心。
// 会话状态（轮次/合并 query）存 Redis，agent 无状态调用；对 agent 返回结果做
// 网关级高风险强制扫描（双保险），命中则暂存并要求二次确认（修复 v2.2 暂存丢失 bug）。
package service

import (
	"context"
	"encoding/json"
	"log"
	"sort"
	"strings"

	"github.com/google/uuid"

	"github.com/induskb/backend/internal/domain"
	agentclient "github.com/induskb/backend/internal/infra/agentclient"
	"github.com/induskb/backend/pkg/errs"
)

type DiagnoseService struct {
	agent        agentclient.AgentClient
	sessions     SessionRepoInterface
	interactions InteractionLogRepoInterface
	audits       AuditRepoInterface
	costs        CostRepoInterface
	keywords     []string
	maxRounds    int
}

func NewDiagnoseService(agent agentclient.AgentClient, sessions SessionRepoInterface,
	interactions InteractionLogRepoInterface, audits AuditRepoInterface,
	costs CostRepoInterface, keywords []string, maxRounds int) *DiagnoseService {
	return &DiagnoseService{agent: agent, sessions: sessions, interactions: interactions,
		audits: audits, costs: costs, keywords: keywords, maxRounds: maxRounds}
}

type DiagnoseInput struct {
	Query     string
	Language  string
	DeviceID  string
	UserID    string
	TenantID  string
	TraceID   string
	SessionID string // 空则新建
}

type DiagnoseOutput struct {
	SessionID string
	Status    string // completed / need_clarification / need_risk_confirm / error
	Result    map[string]any
	Question  string
}

// Start 发起（或续问后重新执行）诊断。query 已是合并后的完整描述。
func (s *DiagnoseService) Start(ctx context.Context, in DiagnoseInput) (*DiagnoseOutput, error) {
	if strings.TrimSpace(in.Query) == "" {
		return nil, errs.Business("query 不能为空")
	}
	sessionID := in.SessionID
	if sessionID == "" {
		sessionID = uuid.NewString()
	}
	session := &domain.DiagnosticSession{
		SessionID: sessionID,
		TenantID:  in.TenantID,
		UserID:    in.UserID,
		Query:     in.Query,
		Status:    "running",
		DeviceID:  in.DeviceID,
		Language:  in.Language,
	}
	if err := s.sessions.Save(ctx, session); err != nil {
		return nil, err
	}

	data, err := s.agent.Diagnose(agentclient.WithTraceID(ctx, in.TraceID), agentclient.AgentDiagnoseRequest{
		Query:                  in.Query,
		Language:               in.Language,
		DeviceID:               in.DeviceID,
		TenantID:               in.TenantID,
		UserID:                 in.UserID,
		SessionID:              sessionID,
		TraceID:                in.TraceID,
		Mode:                   "agent",
		ClarificationRound:     session.Round,
		MaxClarificationRounds: s.maxRounds,
	})
	if err != nil {
		return nil, err
	}
	return s.handleAgentResult(ctx, session, data, in.TraceID)
}

// Continue 在 need_clarification 会话上追加回答，重新执行诊断。
func (s *DiagnoseService) Continue(ctx context.Context, tenantID, userID, sessionID, answer, traceID string) (*DiagnoseOutput, error) {
	if strings.TrimSpace(answer) == "" {
		return nil, errs.Business("answer 不能为空")
	}
	session, err := s.sessions.Get(ctx, tenantID, sessionID)
	if err != nil {
		return nil, err
	}
	if session.Status != "need_clarification" {
		return nil, errs.Businessf("会话当前状态不支持续问（status=%s）", session.Status)
	}
	if session.Round >= s.maxRounds {
		return nil, errs.Businessf("已达到最大追问轮次（%d）", s.maxRounds)
	}
	lastQuestion := ""
	if len(session.History) > 0 {
		lastQuestion = session.History[len(session.History)-1].Question
	}
	session.History = append(session.History, domain.SessionTurn{Question: lastQuestion, Answer: answer})
	session.Round++
	session.Query = session.Query + "。补充信息：" + answer
	session.Status = "running"
	if err := s.sessions.Save(ctx, session); err != nil {
		return nil, err
	}

	data, err := s.agent.Diagnose(agentclient.WithTraceID(ctx, traceID), agentclient.AgentDiagnoseRequest{
		Query:                  session.Query,
		Language:               session.Language,
		DeviceID:               session.DeviceID,
		TenantID:               tenantID,
		UserID:                 userID,
		SessionID:              sessionID,
		TraceID:                traceID,
		Mode:                   "agent",
		ClarificationRound:     session.Round,
		MaxClarificationRounds: s.maxRounds,
	})
	if err != nil {
		return nil, err
	}
	return s.handleAgentResult(ctx, session, data, traceID)
}

// handleAgentResult 统一处理 agent 返回：会话状态落库、网关级风险强制拦截、交互日志、用量记录。
func (s *DiagnoseService) handleAgentResult(ctx context.Context, session *domain.DiagnosticSession,
	data *agentclient.AgentDiagnoseData, traceID string) (*DiagnoseOutput, error) {

	// 用量记录：无论诊断最终是否 completed（含追问、风险暂存、error 路径）都落库，
	// 因为 token 已经在 agent 侧真实消耗。失败只记日志，不阻断诊断主流程。
	s.recordUsage(session, data, traceID)

	result := data.Result
	if result == nil {
		result = map[string]any{}
	}

	switch data.Status {
	case "need_clarification":
		session.Status = "need_clarification"
		if err := s.sessions.Save(ctx, session); err != nil {
			return nil, err
		}
		return &DiagnoseOutput{SessionID: session.SessionID, Status: data.Status,
			Result: result, Question: data.Question}, nil

	case "error":
		return nil, errs.LLM("诊断执行失败", nil)

	default: // completed
		// 网关级高风险强制扫描（与 agent 内部扫描双保险，词库可独立配置）
		risk := scanRiskKeywords(result, s.keywords)
		if risk["is_high_risk"] == true {
			session.Status = "need_risk_confirm"
			if err := s.sessions.Save(ctx, session); err != nil {
				return nil, err
			}
			if err := s.sessions.SaveRiskPending(ctx, &domain.RiskPending{
				SessionID: session.SessionID,
				TenantID:  session.TenantID,
				UserID:    session.UserID,
				Result:    result,
				Risk:      risk,
				TraceID:   traceID,
			}); err != nil {
				return nil, err
			}
			desc, _ := risk["description"].(string)
			return &DiagnoseOutput{SessionID: session.SessionID, Status: "need_risk_confirm",
				Result: map[string]any{"risk_keywords": risk["keywords"]}, Question: desc}, nil
		}
		session.Status = "completed"
		if err := s.sessions.Save(ctx, session); err != nil {
			return nil, err
		}
		s.logInteraction(ctx, session, result, traceID)
		return &DiagnoseOutput{SessionID: session.SessionID, Status: "completed", Result: result}, nil
	}
}

// recordUsage 把 agent 侧采集的 LLM 用量写入 cost_records（只追加）。
// ARCHITECTURE §2 规定 agent 不直连业务库，因此用量由 agent 采集、随响应返回、在此落库。
func (s *DiagnoseService) recordUsage(session *domain.DiagnosticSession,
	data *agentclient.AgentDiagnoseData, traceID string) {
	if s.costs == nil || data == nil || data.Usage.Calls <= 0 {
		return
	}
	if err := s.costs.Insert(&domain.CostRecord{
		ID:               uuid.NewString(),
		TenantID:         session.TenantID,
		TraceID:          traceID,
		ModelName:        data.Usage.Model,
		TokensPrompt:     data.Usage.TokensPrompt,
		TokensCompletion: data.Usage.TokensCompletion,
		Cost:             data.Usage.Cost,
	}); err != nil {
		log.Printf("写入 LLM 用量记录失败 session=%s: %v", session.SessionID, err)
	}
}

func (s *DiagnoseService) logInteraction(ctx context.Context, session *domain.DiagnosticSession,
	result map[string]any, traceID string) {
	respJSON, _ := json.Marshal(result)
	_ = s.interactions.Insert(&domain.InteractionLog{
		ID:        uuid.NewString(),
		TenantID:  session.TenantID,
		SessionID: session.SessionID,
		UserID:    session.UserID,
		Query:     session.Query,
		Response:  string(respJSON),
		TraceID:   traceID,
	})
}

// ConfirmHighRisk 确认高风险操作：写审计（含原始建议全文）→ 删暂存 → 返回完整结果。
func (s *DiagnoseService) ConfirmHighRisk(ctx context.Context, tenantID, userID, sessionID, comment, traceID string) (map[string]any, error) {
	pending, err := s.sessions.GetRiskPending(ctx, tenantID, sessionID)
	if err != nil {
		return nil, err
	}
	desc, _ := pending.Risk["description"].(string)
	suggestion := ""
	if summary, ok := pending.Result["summary"].(string); ok && summary != "" {
		suggestion = summary
	} else {
		raw, _ := json.Marshal(pending.Result)
		suggestion = string(raw)
	}
	if len(suggestion) > 2000 {
		suggestion = suggestion[:2000]
	}
	if err := s.audits.Insert(&domain.HighRiskAudit{
		ID:                 uuid.NewString(),
		TenantID:           tenantID,
		UserID:             userID,
		SessionID:          sessionID,
		TraceID:            pending.TraceID,
		RiskDescription:    desc,
		OriginalSuggestion: suggestion,
		UserComment:        comment,
	}); err != nil {
		return nil, err
	}
	if err := s.sessions.DeleteRiskPending(ctx, tenantID, sessionID); err != nil {
		return nil, err
	}
	return pending.Result, nil
}

// GetSession 查询诊断会话（不含敏感内容）。
func (s *DiagnoseService) GetSession(ctx context.Context, tenantID, sessionID string) (*domain.DiagnosticSession, error) {
	return s.sessions.Get(ctx, tenantID, sessionID)
}

// scanRiskKeywords 对最终结果做关键词子串扫描（与 agent/services/safety 同语义）。
// 命中词需排序后再拼接：map 迭代顺序随机，否则同一结果生成的 risk.description
// 在每次调用间都会变化，审计记录与前端展示不可复现。
func scanRiskKeywords(result map[string]any, keywords []string) map[string]any {
	raw, _ := json.Marshal(result)
	text := string(raw)
	hits := map[string]bool{}
	for _, kw := range keywords {
		if kw != "" && strings.Contains(text, kw) {
			hits[kw] = true
		}
	}
	if len(hits) == 0 {
		return map[string]any{"is_high_risk": false, "keywords": []string{}, "risk_level": "none"}
	}
	list := make([]string, 0, len(hits))
	for kw := range hits {
		list = append(list, kw)
	}
	sort.Strings(list)
	return map[string]any{
		"is_high_risk": true,
		"keywords":     list,
		"risk_level":   "high",
		"description": "诊断建议中包含高风险操作：" + strings.Join(list, "、") +
			"。请确认您已了解相关风险并采取必要安全措施。",
	}
}
