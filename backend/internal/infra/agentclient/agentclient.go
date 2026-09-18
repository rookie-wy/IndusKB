// Package infra —— agentclient.go：调用 Python Agent 内部 API。
// 带 gobreaker 熔断、网络错误退避重试、超时控制与 X-Internal-Token / X-Trace-Id 透传。
package infra

import (
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net/http"
	"strings"
	"time"

	"github.com/sony/gobreaker"

	"github.com/induskb/backend/internal/infra/metrics"
	"github.com/induskb/backend/pkg/errs"
)

const (
	agentEnvelopeCodeOK = 200
)

// AgentDiagnoseRequest 对应 agent /internal/diagnose 入参。
type AgentDiagnoseRequest struct {
	Query                  string `json:"query"`
	Language               string `json:"language"`
	DeviceID               string `json:"device_id,omitempty"`
	TenantID               string `json:"tenant_id"`
	UserID                 string `json:"user_id"`
	SessionID              string `json:"session_id"`
	TraceID                string `json:"trace_id"`
	Mode                   string `json:"mode"`
	ClarificationRound     int    `json:"clarification_round"`
	MaxClarificationRounds int    `json:"max_clarification_rounds,omitempty"`
}

// AgentDiagnoseData 对应 agent 返回的 data。
type AgentDiagnoseData struct {
	Status   string         `json:"status"`
	Result   map[string]any `json:"result"`
	Question string         `json:"question"`
	Risk     map[string]any `json:"risk"`
	Usage    AgentUsage     `json:"usage"`
}

type AgentIngestRequest struct {
	TenantID   string `json:"tenant_id"`
	DocumentID string `json:"document_id"`
	Title      string `json:"title"`
	FilePath   string `json:"file_path"`
}

type AgentQuickShareRequest struct {
	TenantID    string         `json:"tenant_id"`
	CaseID      string         `json:"case_id"`
	FaultRecord map[string]any `json:"fault_record"`
	Summary     string         `json:"summary"`
}

// AgentCaseViewRequest 对应 agent /internal/cases/view 入参。
type AgentCaseViewRequest struct {
	CaseID string `json:"case_id"`
}

// AgentCaseViewData 浏览计数结果。
type AgentCaseViewData struct {
	Views        int  `json:"views"`
	NotifyReview bool `json:"notify_review"`
}

// AgentUsage LLM 用量（agent 侧累计后随诊断响应返回，由网关写入 cost_records）。
type AgentUsage struct {
	Model            string  `json:"model"`
	Calls            int     `json:"calls"`
	TokensPrompt     int     `json:"tokens_prompt"`
	TokensCompletion int     `json:"tokens_completion"`
	Cost             float64 `json:"cost"`
}

// AgentClient 是 agent 服务的接口（便于测试 mock）。
type AgentClient interface {
	Diagnose(ctx context.Context, req AgentDiagnoseRequest) (*AgentDiagnoseData, error)
	IngestDocument(ctx context.Context, req AgentIngestRequest) (chunks int, err error)
	QuickShare(ctx context.Context, req AgentQuickShareRequest) (chunks int, err error)
	RecordCaseView(ctx context.Context, req AgentCaseViewRequest) (*AgentCaseViewData, error)
	Health(ctx context.Context) error
}

type AgentClientImpl struct {
	baseURL string
	token   string
	http    *http.Client
	breaker *gobreaker.CircuitBreaker
}

func NewAgentClient(baseURL, internalToken string, timeout time.Duration) *AgentClientImpl {
	client := &AgentClientImpl{
		baseURL: baseURL,
		token:   internalToken,
		http:    &http.Client{Timeout: timeout},
		breaker: gobreaker.NewCircuitBreaker(gobreaker.Settings{
			Name:        "agent",
			MaxRequests: 3,
			Interval:    30 * time.Second,
			Timeout:     30 * time.Second,
		}),
	}
	// 把熔断状态暴露给 /metrics（GaugeFunc 读时取值，无需后台轮询）
	metrics.BreakerStateValue = client.BreakerState
	return client
}

// BreakerState 返回熔断器状态数值：0=closed, 1=half-open, 2=open。
func (c *AgentClientImpl) BreakerState() float64 {
	switch c.breaker.State() {
	case gobreaker.StateHalfOpen:
		return 1
	case gobreaker.StateOpen:
		return 2
	default:
		return 0
	}
}

// envelope 是 agent 的统一响应信封。
type agentEnvelope struct {
	Code    int             `json:"code"`
	Message string          `json:"message"`
	Data    json.RawMessage `json:"data"`
	TraceID string          `json:"trace_id"`
}

func (c *AgentClientImpl) post(ctx context.Context, path string, body any, out any) error {
	started := time.Now()
	_, err := c.breaker.Execute(func() (any, error) {
		return nil, c.doWithRetry(ctx, http.MethodPost, path, body, out)
	})
	metrics.ObserveAgentCall(path, time.Since(started).Seconds(), err)
	if err != nil {
		// 保留 agent 返回的语义化错误码（如 50003 LLM / 40001 格式不支持）。
		// 原实现无条件包装成 50002（Infra），会把「LLM 无 Key」这类可诊断原因
		// 统一淹没为「依赖故障」，前端与冒烟断言都无法区分。
		var appErr *errs.AppError
		if errors.As(err, &appErr) && appErr.Code != 0 {
			return appErr
		}
		if errors.Is(err, gobreaker.ErrOpenState) || errors.Is(err, gobreaker.ErrTooManyRequests) {
			return errs.Infra("Agent 服务熔断中，请稍后重试", err)
		}
		return errs.Infra("Agent 服务调用失败", err)
	}
	return nil
}

func (c *AgentClientImpl) doWithRetry(ctx context.Context, method, path string, body any, out any) error {
	var lastErr error
	for attempt := 0; attempt < 2; attempt++ { // 仅对网络级错误重试一次
		if attempt > 0 {
			select {
			case <-ctx.Done():
				return ctx.Err()
			case <-time.After(500 * time.Millisecond):
			}
		}
		lastErr = c.doOnce(ctx, method, path, body, out)
		if lastErr == nil {
			return nil
		}
		var appErr *errs.AppError
		// 业务性失败（agent 返回 4xx/5xx JSON）不重试
		if asAppErr(lastErr, &appErr) {
			return appErr
		}
	}
	return lastErr
}

func asAppErr(err error, target **errs.AppError) bool {
	if e, ok := err.(*errs.AppError); ok {
		*target = e
		return true
	}
	return false
}

func (c *AgentClientImpl) doOnce(ctx context.Context, method, path string, body any, out any) error {
	var reader io.Reader
	if body != nil {
		data, err := json.Marshal(body)
		if err != nil {
			return errs.Internal("序列化请求失败", err)
		}
		reader = bytes.NewReader(data)
	}
	req, err := http.NewRequestWithContext(ctx, method, c.baseURL+path, reader)
	if err != nil {
		return err
	}
	req.Header.Set("Content-Type", "application/json")
	if c.token != "" {
		req.Header.Set("X-Internal-Token", c.token)
	}
	if traceID := traceIDFrom(ctx); traceID != "" {
		req.Header.Set("X-Trace-Id", traceID)
	}

	resp, err := c.http.Do(req)
	if err != nil {
		return err // 网络错误，可重试
	}
	defer resp.Body.Close()

	raw, err := io.ReadAll(io.LimitReader(resp.Body, 8<<20))
	if err != nil {
		return errs.Infra("读取 Agent 响应失败", err)
	}
	var env agentEnvelope
	if err := json.Unmarshal(raw, &env); err != nil {
		return errs.Infra(fmt.Sprintf("Agent 响应非 JSON（HTTP %d）", resp.StatusCode), err)
	}
	if env.Code != agentEnvelopeCodeOK || resp.StatusCode >= 400 {
		code := env.Code
		if code == 0 || code == agentEnvelopeCodeOK {
			// agent 未按信封返回（如 FastAPI 默认 {"detail": ...}）或 HTTP 层报错，
			// 此时不能沿用 200 当作错误码，否则上层拿不到可判定的失败信号。
			code = errs.CodeInfra
		}
		message := env.Message
		if message == "" {
			message = strings.TrimSpace(string(raw))
			if len(message) > 200 {
				message = message[:200]
			}
		}
		return &errs.AppError{
			Code:       code,
			HTTPStatus: http.StatusBadGateway,
			Message:    fmt.Sprintf("Agent 返回错误(HTTP %d): %s", resp.StatusCode, message),
		}
	}
	if out != nil && len(env.Data) > 0 {
		if err := json.Unmarshal(env.Data, out); err != nil {
			return errs.Internal("解析 Agent 数据失败", err)
		}
	}
	return nil
}

// ---- 上下文工具 ----

type ctxKey string

const traceCtxKey ctxKey = "trace_id"

// WithTraceID 将 trace_id 注入 context，供 Agent 调用透传全链路。
func WithTraceID(ctx context.Context, traceID string) context.Context {
	return context.WithValue(ctx, traceCtxKey, traceID)
}

func traceIDFrom(ctx context.Context) string {
	if v, ok := ctx.Value(traceCtxKey).(string); ok {
		return v
	}
	return ""
}

func (c *AgentClientImpl) Diagnose(ctx context.Context, req AgentDiagnoseRequest) (*AgentDiagnoseData, error) {
	var data AgentDiagnoseData
	if err := c.post(ctx, "/internal/diagnose", req, &data); err != nil {
		return nil, err
	}
	return &data, nil
}

type agentIngestData struct {
	DocumentID  string `json:"document_id"`
	ChunksCount int    `json:"chunks_count"`
	Status      string `json:"status"`
}

func (c *AgentClientImpl) IngestDocument(ctx context.Context, req AgentIngestRequest) (int, error) {
	var data agentIngestData
	if err := c.post(ctx, "/internal/documents/ingest", req, &data); err != nil {
		return 0, err
	}
	return data.ChunksCount, nil
}

type agentQuickShareData struct {
	CaseID      string `json:"case_id"`
	ChunksCount int    `json:"chunks_count"`
	Status      string `json:"status"`
}

func (c *AgentClientImpl) QuickShare(ctx context.Context, req AgentQuickShareRequest) (int, error) {
	var data agentQuickShareData
	if err := c.post(ctx, "/internal/cases/quick-share", req, &data); err != nil {
		return 0, err
	}
	return data.ChunksCount, nil
}

// RecordCaseView 记录一次案例浏览，返回累计次数与是否触发审核通知。
// 修复：此前 AgentClient 未暴露该能力，导致 A13「24h 内被查看 ≥5 次通知审核」
// 在网关侧完全没有触发点（冒烟脚本直接打 agent，掩盖了未接线的事实）。
func (c *AgentClientImpl) RecordCaseView(ctx context.Context, req AgentCaseViewRequest) (*AgentCaseViewData, error) {
	var data AgentCaseViewData
	if err := c.post(ctx, "/internal/cases/view", req, &data); err != nil {
		return nil, err
	}
	return &data, nil
}

func (c *AgentClientImpl) Health(ctx context.Context) error {
	return c.post(ctx, "/internal/health", nil, nil)
}
