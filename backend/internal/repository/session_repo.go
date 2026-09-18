// Package repository —— session_repo.go：诊断会话与高风险暂存的 Redis 存取。
package repository

import (
	"context"
	"encoding/json"
	"time"

	"github.com/redis/go-redis/v9"

	"github.com/induskb/backend/internal/domain"
	"github.com/induskb/backend/pkg/errs"
)

const (
	sessionTTL     = 24 * time.Hour
	riskPendingTTL = 10 * time.Minute
)

func sessionKey(tenantID, sessionID string) string {
	return "session:" + tenantID + ":" + sessionID
}

func riskPendingKey(tenantID, sessionID string) string {
	return "risk:pending:" + tenantID + ":" + sessionID
}

type SessionRepo struct{ rdb redis.UniversalClient }

func NewSessionRepo(rdb redis.UniversalClient) *SessionRepo { return &SessionRepo{rdb: rdb} }

func (r *SessionRepo) Save(ctx context.Context, s *domain.DiagnosticSession) error {
	s.UpdatedAt = time.Now().UTC()
	data, err := json.Marshal(s)
	if err != nil {
		return errs.Internal("序列化会话失败", err)
	}
	if err := r.rdb.Set(ctx, sessionKey(s.TenantID, s.SessionID), data, sessionTTL).Err(); err != nil {
		return errs.Infra("保存会话失败", err)
	}
	return nil
}

func (r *SessionRepo) Get(ctx context.Context, tenantID, sessionID string) (*domain.DiagnosticSession, error) {
	key := sessionKey(tenantID, sessionID)
	data, err := r.rdb.Get(ctx, key).Bytes()
	if err == redis.Nil {
		return nil, errs.NotFound("会话不存在或已过期")
	}
	if err != nil {
		return nil, errs.Infra("读取会话失败", err)
	}
	var s domain.DiagnosticSession
	if err := json.Unmarshal(data, &s); err != nil {
		return nil, errs.Internal("解析会话失败", err)
	}
	// 读时续期：会话按「最后活跃时间」计算 TTL。
	// 否则 24h 前创建、期间持续追问的会话会在第 24 小时被硬性清除，丢掉上下轮次。
	if err := r.rdb.Expire(ctx, key, sessionTTL).Err(); err != nil {
		return nil, errs.Infra("续期会话失败", err)
	}
	return &s, nil
}

func (r *SessionRepo) SaveRiskPending(ctx context.Context, p *domain.RiskPending) error {
	data, err := json.Marshal(p)
	if err != nil {
		return errs.Internal("序列化风险暂存失败", err)
	}
	if err := r.rdb.Set(ctx, riskPendingKey(p.TenantID, p.SessionID), data, riskPendingTTL).Err(); err != nil {
		return errs.Infra("保存风险暂存失败", err)
	}
	return nil
}

func (r *SessionRepo) GetRiskPending(ctx context.Context, tenantID, sessionID string) (*domain.RiskPending, error) {
	data, err := r.rdb.Get(ctx, riskPendingKey(tenantID, sessionID)).Bytes()
	if err == redis.Nil {
		return nil, errs.NotFound("暂存会话不存在或已过期")
	}
	if err != nil {
		return nil, errs.Infra("读取风险暂存失败", err)
	}
	var p domain.RiskPending
	if err := json.Unmarshal(data, &p); err != nil {
		return nil, errs.Internal("解析风险暂存失败", err)
	}
	return &p, nil
}

func (r *SessionRepo) DeleteRiskPending(ctx context.Context, tenantID, sessionID string) error {
	if err := r.rdb.Del(ctx, riskPendingKey(tenantID, sessionID)).Err(); err != nil {
		return errs.Infra("删除风险暂存失败", err)
	}
	return nil
}
