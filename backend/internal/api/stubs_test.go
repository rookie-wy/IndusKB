package api

import (
	"context"
	"sync"
	"testing"

	"golang.org/x/crypto/bcrypt"

	"github.com/induskb/backend/internal/domain"
	"github.com/induskb/backend/pkg/errs"
)

// ---- 测试专用仓储 stub（实现 service 层接口）----

type stubUserRepo struct{ users map[string]*domain.User }

func newStubUserRepo(t *testing.T) *stubUserRepo {
	t.Helper()
	hash, err := bcrypt.GenerateFromPassword([]byte("admin123"), bcrypt.MinCost)
	if err != nil {
		t.Fatal(err)
	}
	return &stubUserRepo{users: map[string]*domain.User{
		"admin": {ID: "u-admin", TenantID: "default", Username: "admin",
			PasswordHash: string(hash), Role: domain.RoleAdmin, Status: "active"},
	}}
}

func (s *stubUserRepo) Count() (int, error) { return len(s.users), nil }

func (s *stubUserRepo) FindByUsername(username string) (*domain.User, error) {
	if u, ok := s.users[username]; ok {
		return u, nil
	}
	return nil, errs.NotFound("user not found")
}

func (s *stubUserRepo) Insert(u *domain.User) error { s.users[u.Username] = u; return nil }

// stubStatsRepo 统计仓储桩：记录回源次数，用于断言缓存是否生效。
type stubStatsRepo struct {
	mu    sync.Mutex
	calls int
}

func (s *stubStatsRepo) Counts(tenantID string) (map[string]int64, error) {
	s.mu.Lock()
	defer s.mu.Unlock()
	s.calls++
	return map[string]int64{"documents": int64(s.calls), "tenant_len": int64(len(tenantID))}, nil
}

func (s *stubStatsRepo) callCount() int {
	s.mu.Lock()
	defer s.mu.Unlock()
	return s.calls
}

// stubStatsCache 内存统计缓存，按租户隔离。
type stubStatsCache struct {
	mu      sync.Mutex
	store   map[string]map[string]int64
	gets    int
	sets    int
	failGet bool
}

func newStubStatsCache() *stubStatsCache {
	return &stubStatsCache{store: map[string]map[string]int64{}}
}

func (c *stubStatsCache) Get(ctx context.Context, tenantID string) (map[string]int64, bool) {
	c.mu.Lock()
	defer c.mu.Unlock()
	c.gets++
	if c.failGet {
		return nil, false
	}
	v, ok := c.store[tenantID]
	return v, ok
}

func (c *stubStatsCache) Set(ctx context.Context, tenantID string, counts map[string]int64) {
	c.mu.Lock()
	defer c.mu.Unlock()
	c.sets++
	c.store[tenantID] = counts
}

func (c *stubStatsCache) Invalidate(ctx context.Context, tenantID string) error {
	c.mu.Lock()
	defer c.mu.Unlock()
	delete(c.store, tenantID)
	return nil
}

// stubDeviceRepo 内存设备仓储：支持 CRUD 全链路断言（设备模块回归测试需要真实行为）。
type stubDeviceRepo struct {
	mu      sync.Mutex
	devices map[string]*domain.Device
}

func newStubDeviceRepo() *stubDeviceRepo {
	return &stubDeviceRepo{devices: map[string]*domain.Device{}}
}

func (s *stubDeviceRepo) Insert(d *domain.Device) error {
	s.mu.Lock()
	defer s.mu.Unlock()
	cp := *d
	s.devices[d.ID] = &cp
	return nil
}

func (s *stubDeviceRepo) FindByID(id, tenantID string) (*domain.Device, error) {
	s.mu.Lock()
	defer s.mu.Unlock()
	d, ok := s.devices[id]
	if !ok || d.TenantID != tenantID {
		return nil, errs.NotFound("device not found")
	}
	cp := *d
	return &cp, nil
}

func (s *stubDeviceRepo) List(tenantID string, limit, offset int) ([]*domain.Device, error) {
	s.mu.Lock()
	defer s.mu.Unlock()
	out := make([]*domain.Device, 0, len(s.devices))
	for _, d := range s.devices {
		if d.TenantID == tenantID {
			cp := *d
			out = append(out, &cp)
		}
	}
	return out, nil
}

func (s *stubDeviceRepo) Count(tenantID string) (int, error) {
	s.mu.Lock()
	defer s.mu.Unlock()
	n := 0
	for _, d := range s.devices {
		if d.TenantID == tenantID {
			n++
		}
	}
	return n, nil
}

func (s *stubDeviceRepo) Update(d *domain.Device) (int64, error) {
	s.mu.Lock()
	defer s.mu.Unlock()
	cur, ok := s.devices[d.ID]
	if !ok || cur.TenantID != d.TenantID {
		return 0, nil
	}
	cp := *d
	s.devices[d.ID] = &cp
	return 1, nil
}

func (s *stubDeviceRepo) Delete(id, tenantID string) (int64, error) {
	s.mu.Lock()
	defer s.mu.Unlock()
	cur, ok := s.devices[id]
	if !ok || cur.TenantID != tenantID {
		return 0, nil
	}
	delete(s.devices, id)
	return 1, nil
}

// stubFaultRepo 内存维修记录仓储（支持更新/删除回归测试）。
type stubFaultRepo struct {
	mu      sync.Mutex
	records map[string]*domain.FaultRecord
}

func newStubFaultRepo(records ...*domain.FaultRecord) *stubFaultRepo {
	m := map[string]*domain.FaultRecord{}
	for _, r := range records {
		m[r.ID] = r
	}
	return &stubFaultRepo{records: m}
}

func (s *stubFaultRepo) Insert(f *domain.FaultRecord) error {
	s.mu.Lock()
	defer s.mu.Unlock()
	cp := *f
	s.records[f.ID] = &cp
	return nil
}

func (s *stubFaultRepo) FindByID(id, tenantID string) (*domain.FaultRecord, error) {
	s.mu.Lock()
	defer s.mu.Unlock()
	f, ok := s.records[id]
	if !ok || f.TenantID != tenantID {
		return nil, errs.NotFound("fault record not found")
	}
	cp := *f
	return &cp, nil
}

func (s *stubFaultRepo) List(tenantID string, limit, offset int) ([]*domain.FaultRecord, error) {
	s.mu.Lock()
	defer s.mu.Unlock()
	out := make([]*domain.FaultRecord, 0, len(s.records))
	for _, f := range s.records {
		if f.TenantID == tenantID {
			cp := *f
			out = append(out, &cp)
		}
	}
	return out, nil
}

func (s *stubFaultRepo) Count(tenantID string) (int, error) {
	list, err := s.List(tenantID, 0, 0)
	return len(list), err
}

func (s *stubFaultRepo) Update(f *domain.FaultRecord) (int64, error) {
	s.mu.Lock()
	defer s.mu.Unlock()
	cur, ok := s.records[f.ID]
	if !ok || cur.TenantID != f.TenantID {
		return 0, nil
	}
	// 保留不参与更新的字段（创建人 / 分享状态）
	cp := *f
	cp.EngineerID = cur.EngineerID
	cp.IsQuickShared = cur.IsQuickShared
	s.records[f.ID] = &cp
	return 1, nil
}

func (s *stubFaultRepo) Delete(id, tenantID string) (int64, error) {
	s.mu.Lock()
	defer s.mu.Unlock()
	cur, ok := s.records[id]
	if !ok || cur.TenantID != tenantID {
		return 0, nil
	}
	delete(s.records, id)
	return 1, nil
}

func (s *stubFaultRepo) MarkQuickShared(id, tenantID string) error {
	s.mu.Lock()
	defer s.mu.Unlock()
	if f, ok := s.records[id]; ok && f.TenantID == tenantID {
		f.IsQuickShared = true
	}
	return nil
}

// stubDocRepo 文档台账桩：列表/详情接口的分页与案例浏览回归测试需要真实可控的仓储。
type stubDocRepo struct {
	mu   sync.Mutex
	docs map[string]*domain.Document
}

func newStubDocRepo(docs ...*domain.Document) *stubDocRepo {
	m := map[string]*domain.Document{}
	for _, d := range docs {
		m[d.ID] = d
	}
	return &stubDocRepo{docs: m}
}

func (s *stubDocRepo) Insert(d *domain.Document) error {
	s.mu.Lock()
	defer s.mu.Unlock()
	cp := *d
	s.docs[d.ID] = &cp
	return nil
}

func (s *stubDocRepo) UpdateStatus(id, tenantID, status string, chunks int) error {
	s.mu.Lock()
	defer s.mu.Unlock()
	if d, ok := s.docs[id]; ok && d.TenantID == tenantID {
		d.Status = status
		d.ChunksCount = chunks
	}
	return nil
}

func (s *stubDocRepo) FindByHash(tenantID, hash string) (*domain.Document, error) {
	s.mu.Lock()
	defer s.mu.Unlock()
	for _, d := range s.docs {
		if d.TenantID == tenantID && d.ContentHash == hash {
			cp := *d
			return &cp, nil
		}
	}
	return nil, errs.NotFound("document not found")
}

func (s *stubDocRepo) FindByID(id, tenantID string) (*domain.Document, error) {
	s.mu.Lock()
	defer s.mu.Unlock()
	d, ok := s.docs[id]
	if !ok || d.TenantID != tenantID {
		return nil, errs.NotFound("document not found")
	}
	cp := *d
	return &cp, nil
}

func (s *stubDocRepo) ListByTypes(tenantID string, types []string, limit, offset int) ([]*domain.Document, error) {
	s.mu.Lock()
	defer s.mu.Unlock()
	want := map[string]bool{}
	for _, t := range types {
		want[t] = true
	}
	out := make([]*domain.Document, 0, len(s.docs))
	for _, d := range s.docs {
		if d.TenantID == tenantID && (len(want) == 0 || want[d.DocType]) {
			cp := *d
			out = append(out, &cp)
		}
	}
	return out, nil
}

func (s *stubDocRepo) CountByTypes(tenantID string, types []string) (int, error) {
	list, err := s.ListByTypes(tenantID, types, 0, 0)
	return len(list), err
}
