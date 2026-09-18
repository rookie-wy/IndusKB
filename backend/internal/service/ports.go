// Package service —— ports.go：仓储层接口（便于 service 单测 mock）。
package service

import (
	"context"

	"github.com/induskb/backend/internal/domain"
)

type UserRepoInterface interface {
	Count() (int, error)
	FindByUsername(username string) (*domain.User, error)
	Insert(u *domain.User) error
}

type SessionRepoInterface interface {
	Save(ctx context.Context, s *domain.DiagnosticSession) error
	Get(ctx context.Context, tenantID, sessionID string) (*domain.DiagnosticSession, error)
	SaveRiskPending(ctx context.Context, p *domain.RiskPending) error
	GetRiskPending(ctx context.Context, tenantID, sessionID string) (*domain.RiskPending, error)
	DeleteRiskPending(ctx context.Context, tenantID, sessionID string) error
}

type DocumentRepoInterface interface {
	Insert(d *domain.Document) error
	UpdateStatus(id, tenantID, status string, chunks int) error
	FindByHash(tenantID, hash string) (*domain.Document, error)
	FindByID(id, tenantID string) (*domain.Document, error)
	ListByTypes(tenantID string, types []string, limit, offset int) ([]*domain.Document, error)
	CountByTypes(tenantID string, types []string) (int, error)
}

type FaultRecordRepoInterface interface {
	Insert(f *domain.FaultRecord) error
	FindByID(id, tenantID string) (*domain.FaultRecord, error)
	List(tenantID string, limit, offset int) ([]*domain.FaultRecord, error)
	Count(tenantID string) (int, error)
	Update(f *domain.FaultRecord) (int64, error)
	Delete(id, tenantID string) (int64, error)
	MarkQuickShared(id, tenantID string) error
}

type AuditRepoInterface interface {
	Insert(a *domain.HighRiskAudit) error
	List(tenantID string, limit, offset int) ([]*domain.HighRiskAudit, error)
	Count(tenantID string) (int, error)
}

type InteractionLogRepoInterface interface {
	Insert(l *domain.InteractionLog) error
}

// CostRepoInterface LLM 用量记录（只追加）。
type CostRepoInterface interface {
	Insert(c *domain.CostRecord) error
	SumByTenant(tenantID string) (*domain.CostSummary, error)
}

type StatsRepoInterface interface {
	Counts(tenantID string) (map[string]int64, error)
}

// StatsCacheInterface 看板统计缓存（短 TTL；实现须保证跨租户隔离）。
type StatsCacheInterface interface {
	Get(ctx context.Context, tenantID string) (map[string]int64, bool)
	Set(ctx context.Context, tenantID string, counts map[string]int64)
	Invalidate(ctx context.Context, tenantID string) error
}

type DeviceRepoInterface interface {
	Insert(d *domain.Device) error
	FindByID(id, tenantID string) (*domain.Device, error)
	List(tenantID string, limit, offset int) ([]*domain.Device, error)
	Count(tenantID string) (int, error)
	Update(d *domain.Device) (int64, error)
	Delete(id, tenantID string) (int64, error)
}
