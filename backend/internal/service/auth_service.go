// Package service —— auth_service.go：登录鉴权、JWT 签发、管理员种子。
package service

import (
	"context"
	"time"

	"github.com/golang-jwt/jwt/v5"
	"github.com/google/uuid"
	"golang.org/x/crypto/bcrypt"

	"github.com/induskb/backend/internal/domain"
	"github.com/induskb/backend/internal/repository"
	"github.com/induskb/backend/pkg/errs"
)

type AuthService struct {
	userRepo    UserRepoInterface
	jwtSecret   []byte
	jwtExpire   time.Duration
	adminPasswd string
}

func NewAuthService(userRepo UserRepoInterface, jwtSecret string, expireHours int, adminPassword string) *AuthService {
	return &AuthService{
		userRepo:    userRepo,
		jwtSecret:   []byte(jwtSecret),
		jwtExpire:   time.Duration(expireHours) * time.Hour,
		adminPasswd: adminPassword,
	}
}

type Claims struct {
	UserID   string `json:"user_id"`
	TenantID string `json:"tenant_id"`
	Role     string `json:"role"`
	jwt.RegisteredClaims
}

type UserInfo struct {
	ID       string `json:"id"`
	TenantID string `json:"tenant_id"`
	Username string `json:"username"`
	Role     string `json:"role"`
}

type LoginResult struct {
	Token     string   `json:"token"`
	ExpiresIn int      `json:"expires_in"` // 秒
	User      UserInfo `json:"user"`
}

func (s *AuthService) Login(ctx context.Context, username, password string) (*LoginResult, error) {
	if username == "" || password == "" {
		return nil, errs.Business("用户名与密码不能为空")
	}
	user, err := s.userRepo.FindByUsername(username)
	if err != nil {
		// 仅"用户不存在"归为凭据错误；数据库/连接故障必须显式上报，
		// 否则 MySQL 宕机会伪装成 401，掩盖真实故障（与"禁止吞错"约定一致）。
		if repository.IsNoRows(err) {
			return nil, errs.Unauthorized("用户名或密码错误")
		}
		return nil, err
	}
	if err := bcrypt.CompareHashAndPassword([]byte(user.PasswordHash), []byte(password)); err != nil {
		return nil, errs.Unauthorized("用户名或密码错误")
	}
	now := time.Now().UTC()
	claims := Claims{
		UserID:   user.ID,
		TenantID: user.TenantID,
		Role:     user.Role,
		RegisteredClaims: jwt.RegisteredClaims{
			Subject:   user.ID,
			IssuedAt:  jwt.NewNumericDate(now),
			ExpiresAt: jwt.NewNumericDate(now.Add(s.jwtExpire)),
			Issuer:    "induskb-backend",
		},
	}
	token, err := jwt.NewWithClaims(jwt.SigningMethodHS256, claims).SignedString(s.jwtSecret)
	if err != nil {
		return nil, errs.Internal("签发 token 失败", err)
	}
	return &LoginResult{
		Token:     token,
		ExpiresIn: int(s.jwtExpire.Seconds()),
		User:      UserInfo{ID: user.ID, TenantID: user.TenantID, Username: user.Username, Role: user.Role},
	}, nil
}

// ParseToken 校验并解析 JWT（middleware 使用）。
func ParseToken(secret, tokenStr string) (*Claims, error) {
	claims := &Claims{}
	_, err := jwt.ParseWithClaims(tokenStr, claims, func(t *jwt.Token) (any, error) {
		if _, ok := t.Method.(*jwt.SigningMethodHMAC); !ok {
			return nil, errs.Unauthorized("非法签名算法")
		}
		return []byte(secret), nil
	})
	if err != nil {
		return nil, err
	}
	return claims, nil
}

// SeedAdmin 若用户表为空则创建默认管理员（启动时调用一次，production 应注入强密码）。
func (s *AuthService) SeedAdmin(ctx context.Context) error {
	count, err := s.userRepo.Count()
	if err != nil {
		return err
	}
	if count > 0 {
		return nil
	}
	hash, err := bcrypt.GenerateFromPassword([]byte(s.adminPasswd), bcrypt.DefaultCost)
	if err != nil {
		return err
	}
	return s.userRepo.Insert(&domain.User{
		ID:           uuid.NewString(),
		TenantID:     "default",
		Username:     "admin",
		PasswordHash: string(hash),
		Role:         domain.RoleAdmin,
		Status:       "active",
	})
}
