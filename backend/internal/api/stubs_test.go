package api

import (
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

type stubStatsRepo struct{}

func (stubStatsRepo) Counts(tenantID string) (map[string]int64, error) {
	return map[string]int64{"documents": 0}, nil
}

type stubDeviceRepo struct{}

func (stubDeviceRepo) Insert(d *domain.Device) error { return nil }

func (stubDeviceRepo) FindByID(id, tenantID string) (*domain.Device, error) {
	return nil, errs.NotFound("device not found")
}

func (stubDeviceRepo) List(tenantID string, limit, offset int) ([]*domain.Device, error) {
	return nil, nil
}

type stubFaultRepo struct{}

func (stubFaultRepo) Insert(f *domain.FaultRecord) error { return nil }

func (stubFaultRepo) FindByID(id, tenantID string) (*domain.FaultRecord, error) {
	return nil, errs.NotFound("fault record not found")
}

func (stubFaultRepo) List(tenantID string, limit, offset int) ([]*domain.FaultRecord, error) {
	return nil, nil
}

func (stubFaultRepo) MarkQuickShared(id, tenantID string) error { return nil }
