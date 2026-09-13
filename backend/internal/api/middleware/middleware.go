// Package middleware —— gin 中间件：trace 透传、JWT 鉴权/RBAC/租户上下文、限流、访问日志、panic 恢复。
package middleware

import (
	"log"
	"net/http"
	"strings"
	"sync"
	"time"

	"github.com/gin-gonic/gin"
	"github.com/google/uuid"
	"golang.org/x/time/rate"

	"github.com/induskb/backend/internal/config"
	"github.com/induskb/backend/internal/domain"
	"github.com/induskb/backend/internal/service"
	"github.com/induskb/backend/pkg/errs"
	"github.com/induskb/backend/pkg/response"
)

// Trace 保证每个请求都有 trace_id：优先透传 X-Trace-Id，否则生成；写入 gin 上下文与响应头。
func Trace() gin.HandlerFunc {
	return func(c *gin.Context) {
		traceID := c.GetHeader("X-Trace-Id")
		if traceID == "" {
			traceID = strings.ReplaceAll(uuid.NewString(), "-", "")
		}
		c.Set(domain.ContextKeyTraceID, traceID)
		c.Header("X-Trace-Id", traceID)
		c.Next()
	}
}

// Auth 校验 Bearer JWT 并注入 user_id/tenant_id/role。
func Auth(cfg *config.Config) gin.HandlerFunc {
	return func(c *gin.Context) {
		header := c.GetHeader("Authorization")
		if !strings.HasPrefix(header, "Bearer ") {
			response.Fail(c, errs.Unauthorized("缺少 Bearer token"))
			c.Abort()
			return
		}
		claims, err := service.ParseToken(cfg.JWTSecret, strings.TrimPrefix(header, "Bearer "))
		if err != nil {
			response.Fail(c, errs.Unauthorized("token 无效或已过期"))
			c.Abort()
			return
		}
		c.Set(domain.ContextKeyUserID, claims.UserID)
		c.Set(domain.ContextKeyTenantID, claims.TenantID)
		c.Set(domain.ContextKeyRole, claims.Role)
		c.Next()
	}
}

// RequireRole RBAC：任一角色命中即放行。
func RequireRole(roles ...string) gin.HandlerFunc {
	return func(c *gin.Context) {
		role := c.GetString(domain.ContextKeyRole)
		for _, r := range roles {
			if role == r {
				c.Next()
				return
			}
		}
		response.Fail(c, errs.Forbidden("当前角色无权访问该资源"))
		c.Abort()
	}
}

// RateLimit 按 IP 的令牌桶限流（过期条目惰性清理）。
type ipLimiter struct {
	mu       sync.Mutex
	limiters map[string]*limiterEntry
	rps      float64
	burst    int
}

type limiterEntry struct {
	limiter  *rate.Limiter
	lastSeen time.Time
}

func newIPLimiter(rps float64, burst int) *ipLimiter {
	l := &ipLimiter{limiters: map[string]*limiterEntry{}, rps: rps, burst: burst}
	go func() {
		for range time.Tick(5 * time.Minute) {
			l.mu.Lock()
			for ip, entry := range l.limiters {
				if time.Since(entry.lastSeen) > 10*time.Minute {
					delete(l.limiters, ip)
				}
			}
			l.mu.Unlock()
		}
	}()
	return l
}

func (l *ipLimiter) allow(ip string) bool {
	l.mu.Lock()
	defer l.mu.Unlock()
	entry, ok := l.limiters[ip]
	if !ok {
		entry = &limiterEntry{limiter: rate.NewLimiter(rate.Limit(l.rps), l.burst)}
		l.limiters[ip] = entry
	}
	entry.lastSeen = time.Now()
	return entry.limiter.Allow()
}

// RateLimit 中间件入口。
func RateLimit(rps float64, burst int) gin.HandlerFunc {
	limiter := newIPLimiter(rps, burst)
	return func(c *gin.Context) {
		if !limiter.allow(c.ClientIP()) {
			response.Fail(c, errs.RateLimited("请求过于频繁，请稍后重试"))
			c.Abort()
			return
		}
		c.Next()
	}
}

// AccessLog 结构化访问日志。
func AccessLog(logger *log.Logger) gin.HandlerFunc {
	return func(c *gin.Context) {
		start := time.Now()
		c.Next()
		logger.Printf("%s | %d | %s %s | %s | tenant=%s user=%s trace=%s",
			c.ClientIP(), c.Writer.Status(), c.Request.Method, c.Request.URL.Path,
			time.Since(start).Round(time.Millisecond),
			c.GetString(domain.ContextKeyTenantID),
			c.GetString(domain.ContextKeyUserID),
			c.GetString(domain.ContextKeyTraceID),
		)
	}
}

// Recover panic 恢复，返回统一信封。
func Recover() gin.HandlerFunc {
	return func(c *gin.Context) {
		defer func() {
			if rec := recover(); rec != nil {
				response.Fail(c, errs.Internal("服务器内部错误", nil))
				c.AbortWithStatus(http.StatusInternalServerError)
			}
		}()
		c.Next()
	}
}
