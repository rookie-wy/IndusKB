// Package config 集中加载配置：全部来自环境变量（支持 .env 由部署方注入），拒绝危险默认值上线。
package config

import (
	"fmt"
	"os"
	"strconv"
	"strings"
)

type Config struct {
	AppEnv   string
	LogLevel string
	Port     string

	MySQLDSN string
	RedisURL string

	JWTSecret       string
	JWTExpireHours  int
	InternalToken   string
	AgentBaseURL    string
	AgentTimeoutSec int

	UploadDir   string
	MaxUploadMB int
	AllowedExts []string

	RiskKeywords []string

	CORSOrigins []string

	RateLimitRPS   float64
	RateLimitBurst int

	// StatsCacheSec 看板统计缓存 TTL（秒）；0 表示关闭缓存直接查询。
	StatsCacheSec int

	// TrustedProxies 可信反向代理网段（决定 c.ClientIP() 是否采信 X-Forwarded-For）。
	// 留空则只信任私有网段；显式设为 ["none"] 表示不信任任何代理。
	TrustedProxies []string
	MaxBodyBytes   int64

	AdminDefaultPassword string
	MigrationsDir        string
}

func getEnv(key, def string) string {
	if v := os.Getenv(key); v != "" {
		return v
	}
	return def
}

func getEnvInt(key string, def int) int {
	if v := os.Getenv(key); v != "" {
		if n, err := strconv.Atoi(v); err == nil {
			return n
		}
	}
	return def
}

func getEnvFloat(key string, def float64) float64 {
	if v := os.Getenv(key); v != "" {
		if f, err := strconv.ParseFloat(v, 64); err == nil {
			return f
		}
	}
	return def
}

func getEnvList(key string, def []string) []string {
	v := os.Getenv(key)
	if v == "" {
		return def
	}
	parts := strings.Split(v, ",")
	out := make([]string, 0, len(parts))
	for _, p := range parts {
		if s := strings.TrimSpace(p); s != "" {
			out = append(out, s)
		}
	}
	return out
}

// Load 读取配置并做最低限度的校验。
func Load() (*Config, error) {
	cfg := &Config{
		AppEnv:               getEnv("APP_ENV", "development"),
		LogLevel:             getEnv("LOG_LEVEL", "info"),
		Port:                 getEnv("PORT", "8000"),
		MySQLDSN:             getEnv("MYSQL_DSN", "root:password@tcp(localhost:3306)/industrial_kb?parseTime=true&multiStatements=true&charset=utf8mb4"),
		RedisURL:             getEnv("REDIS_URL", "redis://localhost:6379/0"),
		JWTSecret:            os.Getenv("JWT_SECRET"),
		JWTExpireHours:       getEnvInt("JWT_EXPIRE_HOURS", 8),
		InternalToken:        os.Getenv("INTERNAL_TOKEN"),
		AgentBaseURL:         getEnv("AGENT_BASE_URL", "http://localhost:8100"),
		AgentTimeoutSec:      getEnvInt("AGENT_TIMEOUT_SEC", 120),
		UploadDir:            getEnv("UPLOAD_DIR", "./data/uploads"),
		MaxUploadMB:          getEnvInt("MAX_UPLOAD_MB", 50),
		AllowedExts:          getEnvList("ALLOWED_UPLOAD_EXTS", []string{".pdf", ".png", ".jpg", ".jpeg", ".docx", ".xlsx", ".txt", ".md"}),
		RiskKeywords:         getEnvList("HIGH_RISK_KEYWORDS", []string{"短接", "旁路", "带电操作", "拆卸安全装置", "屏蔽报警"}),
		CORSOrigins:          getEnvList("CORS_ORIGINS", []string{"http://localhost:5173", "http://localhost:3000"}),
		RateLimitRPS:         getEnvFloat("RATE_LIMIT_RPS", 20),
		RateLimitBurst:       getEnvInt("RATE_LIMIT_BURST", 40),
		StatsCacheSec:        getEnvInt("STATS_CACHE_SEC", 30),
		TrustedProxies:       loadTrustedProxies(),
		MaxBodyBytes:         int64(getEnvInt("MAX_BODY_KB", 1024)) << 10,
		AdminDefaultPassword: os.Getenv("ADMIN_DEFAULT_PASSWORD"),
		MigrationsDir:        getEnv("MIGRATIONS_DIR", "./migrations"),
	}

	if cfg.JWTSecret == "" || cfg.JWTSecret == "change-me" {
		if cfg.AppEnv == "production" {
			return nil, fmt.Errorf("JWT_SECRET 必须在 production 环境显式配置，且不得使用默认值")
		}
		cfg.JWTSecret = "dev-insecure-secret"
	}
	if cfg.InternalToken == "" && cfg.AppEnv == "production" {
		return nil, fmt.Errorf("INTERNAL_TOKEN 必须在 production 环境显式配置（网关↔agent 内部调用鉴权）")
	}
	// 默认管理员口令属于最高危默认凭据（admin/admin123），
	// production 必须显式注入强口令，否则拒绝启动——与 JWT_SECRET 同等要求。
	if cfg.AdminDefaultPassword == "" {
		if cfg.AppEnv == "production" {
			return nil, fmt.Errorf("ADMIN_DEFAULT_PASSWORD 必须在 production 环境显式配置（禁止内置默认口令 admin123）")
		}
		cfg.AdminDefaultPassword = "admin123" // 仅本地开发
	}
	return cfg, nil
}

// loadTrustedProxies 解析 PROXY_TRUSTED_CIDRS：
//   - 未配置 → 默认信任私有网段（docker/内网 nginx 场景），仍可防御 XFF 伪造；
//   - 配置 "none" → 不信任任何代理（ClientIP 取直连对端）；
//   - 否则按逗号分隔的 CIDR/IP 列表。
func loadTrustedProxies() []string {
	v := strings.TrimSpace(os.Getenv("PROXY_TRUSTED_CIDRS"))
	if v == "" {
		return []string{"10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "127.0.0.1/32", "::1/128"}
	}
	if strings.EqualFold(v, "none") {
		return nil
	}
	return getEnvList("PROXY_TRUSTED_CIDRS", nil)
}

func (c *Config) IsProduction() bool { return c.AppEnv == "production" }
