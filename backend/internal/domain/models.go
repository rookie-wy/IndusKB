// Package domain 领域实体（与 MySQL 表一一对应）与上下文键。
package domain

import "time"

const (
	ContextKeyUserID   = "user_id"
	ContextKeyTenantID = "tenant_id"
	ContextKeyRole     = "role"
	ContextKeyTraceID  = "trace_id"
)

const (
	RoleAdmin    = "admin"
	RoleExpert   = "expert"
	RoleEngineer = "engineer"
)

type User struct {
	ID           string
	TenantID     string
	Username     string
	PasswordHash string
	Role         string
	Status       string
	CreatedAt    time.Time
}

type Device struct {
	ID           string
	TenantID     string
	Model        string
	SerialNumber string
	Subsystem    string
	Location     string
	CreatedAt    time.Time
}

type Document struct {
	ID          string
	TenantID    string
	Title       string
	FileURL     string
	DocType     string // manual / case / tmp_case
	Status      string // processing / active / failed
	ChunksCount int
	Version     int
	ContentHash string
	CreatedAt   time.Time
}

type FaultRecord struct {
	ID            string
	TenantID      string
	DeviceID      *string
	FaultCode     string
	Symptoms      string
	Diagnosis     string
	Solution      string
	PartsUsed     string // JSON 字符串
	EngineerID    string
	Status        string
	IsQuickShared bool
	CreatedAt     time.Time
}

type HighRiskAudit struct {
	ID                 string
	TenantID           string
	UserID             string
	SessionID          string
	TraceID            string
	RiskDescription    string
	OriginalSuggestion string
	UserComment        string
	CreatedAt          time.Time
}

type InteractionLog struct {
	ID        string
	TenantID  string
	SessionID string
	UserID    string
	Query     string
	Response  string // JSON 字符串
	TraceID   string
	Feedback  string
	CreatedAt time.Time
}

type KnowledgeTriplet struct {
	ID          string
	TenantID    string
	Symptom     string
	RootCause   string
	Solution    string
	Confidence  float64
	SourceDocID *string
	Status      string
	CreatedAt   time.Time
}

type CostRecord struct {
	ID               string
	TenantID         string
	TraceID          string
	ModelName        string
	TokensPrompt     int
	TokensCompletion int
	Cost             float64
	CreatedAt        time.Time
}

// CostSummary 租户累计用量汇总（看板/成本核算）。
type CostSummary struct {
	Calls            int64   `json:"calls"`
	TokensPrompt     int64   `json:"tokens_prompt"`
	TokensCompletion int64   `json:"tokens_completion"`
	Cost             float64 `json:"cost"`
}

// DiagnosticSession 网关维护的诊断会话（存 Redis，TTL 24h）。
type DiagnosticSession struct {
	SessionID string        `json:"session_id"`
	TenantID  string        `json:"tenant_id"`
	UserID    string        `json:"user_id"`
	Query     string        `json:"query"`   // 合并补充信息后的当前查询
	History   []SessionTurn `json:"history"` // 追问轮次记录
	Round     int           `json:"round"`   // 已追问轮次
	Status    string        `json:"status"`  // running / need_clarification / need_risk_confirm / completed
	DeviceID  string        `json:"device_id,omitempty"`
	Language  string        `json:"language"`
	UpdatedAt time.Time     `json:"updated_at"`
}

type SessionTurn struct {
	Question string `json:"question"`
	Answer   string `json:"answer"`
}

// RiskPending 高风险结果暂存（确认前保存在 Redis，TTL 600s）。
type RiskPending struct {
	SessionID string         `json:"session_id"`
	TenantID  string         `json:"tenant_id"`
	UserID    string         `json:"user_id"`
	Result    map[string]any `json:"result"`
	Risk      map[string]any `json:"risk"`
	TraceID   string         `json:"trace_id"`
}
