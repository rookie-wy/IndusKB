package service

import (
	"context"
	"sync"
	"sync/atomic"
	"testing"
)

// fakeStatsRepo 统计仓储桩：统计回源次数以断言缓存是否生效。
type fakeStatsRepo struct {
	calls atomic.Int64
}

func (f *fakeStatsRepo) Counts(tenantID string) (map[string]int64, error) {
	n := f.calls.Add(1)
	// 用回源次数充当"数据"，便于验证返回的是缓存值还是新值
	return map[string]int64{"documents": n, "tenantHash": int64(len(tenantID))}, nil
}

// fakeStatsCache 内存缓存，按租户隔离。
type fakeStatsCache struct {
	mu     sync.Mutex
	store  map[string]map[string]int64
	sets   int
	broken bool
}

func newFakeStatsCache() *fakeStatsCache {
	return &fakeStatsCache{store: map[string]map[string]int64{}}
}

func (c *fakeStatsCache) Get(ctx context.Context, tenantID string) (map[string]int64, bool) {
	c.mu.Lock()
	defer c.mu.Unlock()
	if c.broken {
		return nil, false
	}
	v, ok := c.store[tenantID]
	return v, ok
}

func (c *fakeStatsCache) Set(ctx context.Context, tenantID string, counts map[string]int64) {
	c.mu.Lock()
	defer c.mu.Unlock()
	if c.broken {
		return
	}
	c.sets++
	c.store[tenantID] = counts
}

func (c *fakeStatsCache) Invalidate(ctx context.Context, tenantID string) error {
	c.mu.Lock()
	defer c.mu.Unlock()
	delete(c.store, tenantID)
	return nil
}

func TestStatsSummaryUsesCacheOnSecondCall(t *testing.T) {
	repo := &fakeStatsRepo{}
	cache := newFakeStatsCache()
	svc := NewStatsService(repo, cache)

	first, err := svc.Summary(context.Background(), "t1")
	if err != nil {
		t.Fatalf("首次查询失败: %v", err)
	}
	if repo.calls.Load() != 1 {
		t.Fatalf("首次应回源 1 次，得到 %d", repo.calls.Load())
	}

	second, err := svc.Summary(context.Background(), "t1")
	if err != nil {
		t.Fatalf("二次查询失败: %v", err)
	}
	if repo.calls.Load() != 1 {
		t.Fatalf("命中缓存后不应再回源，回源次数 %d", repo.calls.Load())
	}
	if second["documents"] != first["documents"] {
		t.Fatalf("应返回缓存值，得到 %v vs %v", second, first)
	}
}

// 安全关键：缓存 key 必须包含租户，否则 A 租户看板会读到 B 租户数据。
func TestStatsSummaryIsolatedPerTenant(t *testing.T) {
	repo := &fakeStatsRepo{}
	cache := newFakeStatsCache()
	svc := NewStatsService(repo, cache)

	// 回源次数（documents 字段）用于区分两个租户各自拿到的值
	a, err := svc.Summary(context.Background(), "tenant-a")
	if err != nil {
		t.Fatalf("tenant-a 查询失败: %v", err)
	}
	b, err := svc.Summary(context.Background(), "tenant-b")
	if err != nil {
		t.Fatalf("tenant-b 查询失败: %v", err)
	}

	if repo.calls.Load() != 2 {
		t.Fatalf("不同租户应各自回源，得到 %d 次", repo.calls.Load())
	}
	if a["documents"] == b["documents"] {
		t.Fatalf("两个租户应各自回源得到不同结果: %v vs %v", a, b)
	}

	// 真正的隔离断言：回读 tenant-a 必须拿到它自己的缓存值，而不是 tenant-b 的
	again, err := svc.Summary(context.Background(), "tenant-a")
	if err != nil {
		t.Fatalf("tenant-a 二次查询失败: %v", err)
	}
	if again["documents"] != a["documents"] {
		t.Fatalf("tenant-a 读到了其他租户的缓存（串租户）: 期望 %v，得到 %v",
			a["documents"], again["documents"])
	}
	if again["documents"] == b["documents"] {
		t.Fatalf("tenant-a 读到 tenant-b 的值，缓存未按租户隔离: %v", again)
	}
	if repo.calls.Load() != 2 {
		t.Fatalf("命中各自缓存后不应再回源，得到 %d 次", repo.calls.Load())
	}
}

// 缓存故障必须降级为直查，不能影响看板可用性。
func TestStatsSummaryDegradesWhenCacheBroken(t *testing.T) {
	repo := &fakeStatsRepo{}
	cache := newFakeStatsCache()
	cache.broken = true
	svc := NewStatsService(repo, cache)

	for i := 1; i <= 3; i++ {
		if _, err := svc.Summary(context.Background(), "t1"); err != nil {
			t.Fatalf("缓存故障时仍应返回结果，得到错误: %v", err)
		}
	}
	if repo.calls.Load() != 3 {
		t.Fatalf("缓存不可用时每次都应回源，得到 %d", repo.calls.Load())
	}
}

func TestStatsInvalidateClearsCache(t *testing.T) {
	repo := &fakeStatsRepo{}
	cache := newFakeStatsCache()
	svc := NewStatsService(repo, cache)

	if _, err := svc.Summary(context.Background(), "t1"); err != nil {
		t.Fatal(err)
	}
	if err := svc.Invalidate(context.Background(), "t1"); err != nil {
		t.Fatalf("失效失败: %v", err)
	}
	if _, err := svc.Summary(context.Background(), "t1"); err != nil {
		t.Fatal(err)
	}
	if repo.calls.Load() != 2 {
		t.Fatalf("失效后应重新回源，得到 %d 次", repo.calls.Load())
	}
}

// cache 未配置（nil）时应退化为直查而不是 panic。
func TestStatsSummaryWithoutCache(t *testing.T) {
	repo := &fakeStatsRepo{}
	svc := NewStatsService(repo, nil)

	for i := 0; i < 2; i++ {
		if _, err := svc.Summary(context.Background(), "t1"); err != nil {
			t.Fatalf("无缓存时查询失败: %v", err)
		}
	}
	if repo.calls.Load() != 2 {
		t.Fatalf("无缓存时每次都应回源，得到 %d", repo.calls.Load())
	}
	if err := svc.Invalidate(context.Background(), "t1"); err != nil {
		t.Fatalf("无缓存时失效应为空操作，得到错误: %v", err)
	}
}

// 并发打开看板时不应击穿缓存（同一租户只回源一次）。
func TestStatsSummaryConcurrentNoStampede(t *testing.T) {
	repo := &fakeStatsRepo{}
	cache := newFakeStatsCache()
	svc := NewStatsService(repo, cache)

	const n = 32
	var wg sync.WaitGroup
	for i := 0; i < n; i++ {
		wg.Add(1)
		go func() {
			defer wg.Done()
			if _, err := svc.Summary(context.Background(), "t1"); err != nil {
				t.Errorf("并发查询失败: %v", err)
			}
		}()
	}
	wg.Wait()

	// 允许少量竞态导致的多余回源（首次并发可能在锁外同时 miss），
	// 但必须远小于并发数，否则说明锁没起作用。
	if got := repo.calls.Load(); got > 3 {
		t.Fatalf("并发回源次数过多（%d/%d），缓存击穿防护失效", got, n)
	}
}
