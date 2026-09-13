package service

import (
	"context"
	"strings"
	"testing"

	"golang.org/x/crypto/bcrypt"

	"github.com/induskb/backend/internal/domain"
	"github.com/induskb/backend/pkg/errs"
)

type fakeUserRepo struct {
	users map[string]*domain.User
}

func newFakeUserRepo(users ...*domain.User) *fakeUserRepo {
	m := map[string]*domain.User{}
	for _, u := range users {
		m[u.Username] = u
	}
	return &fakeUserRepo{users: m}
}

func (f *fakeUserRepo) Count() (int, error) { return len(f.users), nil }

func (f *fakeUserRepo) FindByUsername(username string) (*domain.User, error) {
	if u, ok := f.users[username]; ok {
		return u, nil
	}
	return nil, errs.NotFound("user not found")
}

func (f *fakeUserRepo) Insert(u *domain.User) error { f.users[u.Username] = u; return nil }

func hashPassword(t *testing.T, raw string) string {
	t.Helper()
	hash, err := bcrypt.GenerateFromPassword([]byte(raw), bcrypt.MinCost)
	if err != nil {
		t.Fatal(err)
	}
	return string(hash)
}

func TestLoginSuccessIssuesValidJWT(t *testing.T) {
	repo := newFakeUserRepo(&domain.User{
		ID: "u-1", TenantID: "tenant-a", Username: "alice",
		PasswordHash: hashPassword(t, "secret123"), Role: domain.RoleEngineer, Status: "active",
	})
	svc := NewAuthService(repo, "test-secret-key", 8, "x")

	result, err := svc.Login(context.Background(), "alice", "secret123")
	if err != nil {
		t.Fatalf("登录失败: %v", err)
	}
	if result.Token == "" {
		t.Fatal("应签发 token")
	}

	claims, err := ParseToken("test-secret-key", result.Token)
	if err != nil {
		t.Fatalf("token 校验失败: %v", err)
	}
	if claims.UserID != "u-1" || claims.TenantID != "tenant-a" || claims.Role != domain.RoleEngineer {
		t.Fatalf("claims 不正确: %+v", claims)
	}
}

func TestLoginRejectsWrongPassword(t *testing.T) {
	repo := newFakeUserRepo(&domain.User{
		ID: "u-1", TenantID: "t", Username: "alice",
		PasswordHash: hashPassword(t, "secret123"), Role: domain.RoleEngineer, Status: "active",
	})
	svc := NewAuthService(repo, "test-secret-key", 8, "x")

	_, err := svc.Login(context.Background(), "alice", "wrong")
	if err == nil {
		t.Fatal("错误密码应拒绝")
	}
	if !strings.Contains(err.Error(), "用户名或密码错误") {
		t.Fatalf("错误信息应避免用户名枚举，得到: %v", err)
	}
}

func TestSeedAdminOnlyWhenEmpty(t *testing.T) {
	repo := newFakeUserRepo()
	svc := NewAuthService(repo, "test-secret-key", 8, "admin123")
	if err := svc.SeedAdmin(context.Background()); err != nil {
		t.Fatalf("SeedAdmin 失败: %v", err)
	}
	if _, ok := repo.users["admin"]; !ok {
		t.Fatal("应创建 admin 用户")
	}
	// 再次 seed 不应覆盖
	repo.users["admin"].ID = "custom-id"
	if err := svc.SeedAdmin(context.Background()); err != nil {
		t.Fatalf("SeedAdmin 失败: %v", err)
	}
	if repo.users["admin"].ID != "custom-id" {
		t.Fatal("已有用户时不应重复创建")
	}
}
