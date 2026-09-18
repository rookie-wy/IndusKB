// Package repository —— stats_cache.go：看板统计的 Redis 短 TTL 缓存。
//
// 背景：/stats 需要 6 次 COUNT 查询，数据量增长后每次打开看板都会全表扫描。
// 缓存以 **tenant 为 key 组成部分**（跨租户复用缓存会导致数据越权，属安全红线），
// 并只做短 TTL 缓存、不落永久副本，保证看板最终一致。
package repository

import (
	"context"
	"encoding/json"
	"time"

	"github.com/redis/go-redis/v9"
)

func statsCacheKey(tenantID string) string {
	return "stats:" + tenantID
}

// StatsCache 统计结果缓存。Redis 不可用时所有方法都退化为「未命中 / 忽略写入」，
// 由调用方回源查询——缓存故障绝不能影响看板可用性。
type StatsCache struct {
	rdb redis.UniversalClient
	ttl time.Duration
}

func NewStatsCache(rdb redis.UniversalClient, ttl time.Duration) *StatsCache {
	return &StatsCache{rdb: rdb, ttl: ttl}
}

// Get 读取缓存；未命中或 Redis 异常时返回 ok=false。
func (c *StatsCache) Get(ctx context.Context, tenantID string) (map[string]int64, bool) {
	if c == nil || c.rdb == nil || c.ttl <= 0 {
		return nil, false
	}
	data, err := c.rdb.Get(ctx, statsCacheKey(tenantID)).Bytes()
	if err != nil {
		return nil, false
	}
	var out map[string]int64
	if err := json.Unmarshal(data, &out); err != nil {
		return nil, false
	}
	return out, true
}

// Set 写入缓存；失败仅忽略（下次请求回源）。
func (c *StatsCache) Set(ctx context.Context, tenantID string, counts map[string]int64) {
	if c == nil || c.rdb == nil || c.ttl <= 0 || counts == nil {
		return
	}
	data, err := json.Marshal(counts)
	if err != nil {
		return
	}
	_ = c.rdb.Set(ctx, statsCacheKey(tenantID), data, c.ttl).Err()
}

// Invalidate 主动失效（数据变更需要看板立即反映时调用）。
func (c *StatsCache) Invalidate(ctx context.Context, tenantID string) error {
	if c == nil || c.rdb == nil {
		return nil
	}
	return c.rdb.Del(ctx, statsCacheKey(tenantID)).Err()
}
