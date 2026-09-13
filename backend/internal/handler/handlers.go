// Package handler —— HTTP 处理器：仅做参数绑定与响应封装，业务在 service。
package handler

import (
	"context"
	"strconv"
	"time"

	"github.com/gin-gonic/gin"

	"github.com/induskb/backend/internal/config"
	"github.com/induskb/backend/internal/domain"
	"github.com/induskb/backend/internal/service"
	"github.com/induskb/backend/pkg/errs"
	"github.com/induskb/backend/pkg/response"
)

type Handlers struct {
	Cfg         *config.Config
	Auth        *service.AuthService
	Diagnose    *service.DiagnoseService
	Documents   *service.DocumentService
	Cases       *service.CaseService
	Health      *service.HealthService
	StatsSvc   *service.StatsService
	Devices     *service.DeviceService
	Records     *service.FaultRecordService
	Audits      service.AuditRepoInterface
	MySQLPinger func(ctx context.Context) error
	RedisPinger func(ctx context.Context) error
}

func (h *Handlers) tenantID(c *gin.Context) string { return c.GetString(domain.ContextKeyTenantID) }

func (h *Handlers) userID(c *gin.Context) string { return c.GetString(domain.ContextKeyUserID) }

func (h *Handlers) traceID(c *gin.Context) string { return c.GetString(domain.ContextKeyTraceID) }

func pageParams(c *gin.Context) (int, int) {
	limit, _ := strconv.Atoi(c.DefaultQuery("limit", "20"))
	offset, _ := strconv.Atoi(c.DefaultQuery("offset", "0"))
	return limit, offset
}

// ---------------------------------------------------------------------------
// 认证
// ---------------------------------------------------------------------------

type loginRequest struct {
	Username string `json:"username" binding:"required"`
	Password string `json:"password" binding:"required"`
}

func (h *Handlers) Login(c *gin.Context) {
	var req loginRequest
	if err := c.ShouldBindJSON(&req); err != nil {
		response.Fail(c, err2app(err))
		return
	}
	result, err := h.Auth.Login(c.Request.Context(), req.Username, req.Password)
	if err != nil {
		response.Fail(c, err2app(err))
		return
	}
	response.OK(c, result)
}

// ---------------------------------------------------------------------------
// 诊断
// ---------------------------------------------------------------------------

type diagnoseRequest struct {
	Query    string `json:"query" binding:"required"`
	DeviceID string `json:"device_id"`
	Language string `json:"language"`
}

func (h *Handlers) DiagnoseAgent(c *gin.Context) {
	var req diagnoseRequest
	if err := c.ShouldBindJSON(&req); err != nil {
		response.Fail(c, err2app(err))
		return
	}
	if req.Language == "" {
		req.Language = "zh"
	}
	out, err := h.Diagnose.Start(c.Request.Context(), service.DiagnoseInput{
		Query: req.Query, Language: req.Language, DeviceID: req.DeviceID,
		UserID: h.userID(c), TenantID: h.tenantID(c), TraceID: h.traceID(c),
	})
	if err != nil {
		response.Fail(c, err2app(err))
		return
	}
	response.OK(c, gin.H{
		"session_id": out.SessionID,
		"status":     out.Status,
		"question":   out.Question,
		"result":     out.Result,
		"trace_id":   h.traceID(c),
	})
}

type continueRequest struct {
	SessionID string `json:"session_id" binding:"required"`
	Answer    string `json:"answer" binding:"required"`
}

func (h *Handlers) DiagnoseAgentContinue(c *gin.Context) {
	var req continueRequest
	if err := c.ShouldBindJSON(&req); err != nil {
		response.Fail(c, err2app(err))
		return
	}
	out, err := h.Diagnose.Continue(c.Request.Context(), h.tenantID(c), h.userID(c),
		req.SessionID, req.Answer, h.traceID(c))
	if err != nil {
		response.Fail(c, err2app(err))
		return
	}
	response.OK(c, gin.H{
		"session_id": out.SessionID,
		"status":     out.Status,
		"question":   out.Question,
		"result":     out.Result,
		"trace_id":   h.traceID(c),
	})
}

// DiagnoseSingle 保留 v2.2 /diagnose 契约（单次诊断 = agent 模式 single，无追问轮次）。
func (h *Handlers) DiagnoseSingle(c *gin.Context) {
	var req diagnoseRequest
	if err := c.ShouldBindJSON(&req); err != nil {
		response.Fail(c, err2app(err))
		return
	}
	if req.Language == "" {
		req.Language = "zh"
	}
	out, err := h.Diagnose.Start(c.Request.Context(), service.DiagnoseInput{
		Query: req.Query, Language: req.Language, DeviceID: req.DeviceID,
		UserID: h.userID(c), TenantID: h.tenantID(c), TraceID: h.traceID(c),
	})
	if err != nil {
		response.Fail(c, err2app(err))
		return
	}
	response.OK(c, gin.H{
		"session_id": out.SessionID,
		"status":     out.Status,
		"result":     out.Result,
		"trace_id":   h.traceID(c),
	})
}

// ---------------------------------------------------------------------------
// 高风险确认
// ---------------------------------------------------------------------------

type confirmRiskRequest struct {
	SessionID string `json:"session_id" binding:"required"`
	UserID    string `json:"user_id"`
	Comment   string `json:"comment"`
}

func (h *Handlers) ConfirmHighRisk(c *gin.Context) {
	var req confirmRiskRequest
	if err := c.ShouldBindJSON(&req); err != nil {
		response.Fail(c, err2app(err))
		return
	}
	userID := req.UserID
	if userID == "" {
		userID = h.userID(c)
	}
	result, err := h.Diagnose.ConfirmHighRisk(c.Request.Context(), h.tenantID(c), userID,
		req.SessionID, req.Comment, h.traceID(c))
	if err != nil {
		response.Fail(c, err2app(err))
		return
	}
	response.OK(c, gin.H{
		"session_id": req.SessionID,
		"status":     "completed",
		"result":     result,
		"trace_id":   h.traceID(c),
	})
}

func (h *Handlers) ListAudit(c *gin.Context) {
	limit, offset := pageParams(c)
	list, err := h.Audits.List(h.tenantID(c), limit, offset)
	if err != nil {
		response.Fail(c, err2app(err))
		return
	}
	items := make([]gin.H, 0, len(list))
	for _, a := range list {
		items = append(items, gin.H{
			"id": a.ID, "user_id": a.UserID, "session_id": a.SessionID,
			"risk_description": a.RiskDescription, "original_suggestion": a.OriginalSuggestion,
			"user_comment": a.UserComment, "trace_id": a.TraceID, "created_at": a.CreatedAt.Format(time.RFC3339),
		})
	}
	response.OK(c, gin.H{"items": items, "limit": limit, "offset": offset})
}

// ---------------------------------------------------------------------------
// 诊断会话查询
// ---------------------------------------------------------------------------

func (h *Handlers) GetSession(c *gin.Context) {
	session, err := h.Diagnose.GetSession(c.Request.Context(), h.tenantID(c), c.Param("id"))
	if err != nil {
		response.Fail(c, err2app(err))
		return
	}
	response.OK(c, session)
}

// err2app 将 error 归一化为 *errs.AppError。
func err2app(err error) *errs.AppError {
	if appErr, ok := err.(*errs.AppError); ok {
		return appErr
	}
	return errs.Internal(err.Error(), nil)
}
