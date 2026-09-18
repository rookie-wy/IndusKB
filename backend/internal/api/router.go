// Package api —— router.go：路由装配与中间件编排。
package api

import (
	"log"
	"net/http"

	"github.com/gin-gonic/gin"
	"github.com/prometheus/client_golang/prometheus/promhttp"

	"github.com/induskb/backend/internal/api/middleware"
	"github.com/induskb/backend/internal/config"
	"github.com/induskb/backend/internal/domain"
	"github.com/induskb/backend/internal/handler"
	"github.com/induskb/backend/internal/infra/metrics"
)

func NewRouter(cfg *config.Config, h *handler.Handlers, accessLog *log.Logger) *gin.Engine {
	gin.SetMode(gin.ReleaseMode)
	if cfg.AppEnv != "production" {
		gin.SetMode(gin.DebugMode)
	}
	router := gin.New()
	router.MaxMultipartMemory = 8 << 20

	// 只信任显式配置的反向代理，否则 gin 会采信客户端伪造的 X-Forwarded-For，
	// 使按 IP 的限流可被单机绕过（部署在 nginx 之后时由 PROXY_TRUSTED_CIDRS 指定）。
	if err := router.SetTrustedProxies(cfg.TrustedProxies); err != nil {
		log.Printf("设置可信代理失败，回退为不信任任何代理: %v", err)
		_ = router.SetTrustedProxies(nil)
	}

	router.Use(middleware.Recover(accessLog))
	router.Use(middleware.Trace())
	router.Use(middleware.Metrics())
	router.Use(middleware.AccessLog(accessLog))
	router.Use(middleware.BodyLimit(cfg.MaxBodyBytes))
	router.Use(middleware.RateLimit(cfg.RateLimitRPS, cfg.RateLimitBurst))

	// CORS 白名单
	allowed := map[string]bool{}
	for _, o := range cfg.CORSOrigins {
		allowed[o] = true
	}
	router.Use(func(c *gin.Context) {
		origin := c.GetHeader("Origin")
		if origin != "" && allowed[origin] {
			c.Header("Access-Control-Allow-Origin", origin)
			c.Header("Access-Control-Allow-Credentials", "true")
			c.Header("Access-Control-Allow-Headers", "Authorization, Content-Type, X-Trace-Id")
			c.Header("Access-Control-Allow-Methods", "GET, POST, PUT, DELETE, OPTIONS")
		}
		if c.Request.Method == http.MethodOptions {
			c.AbortWithStatus(204)
			return
		}
		c.Next()
	})

	// ---- 公开路由 ----
	router.GET("/livez", h.Livez)     // 存活：容器健康检查用
	router.GET("/healthz", h.Healthz) // 就绪：含 MySQL/Redis/Agent 依赖探测
	// 使用独立 Registry：包含业务指标（http/agent/熔断）+ Go runtime/进程指标
	router.GET("/metrics", gin.WrapH(promhttp.HandlerFor(metrics.Registry, promhttp.HandlerOpts{})))

	v1 := router.Group("/api/v1")
	{
		v1.POST("/auth/login", h.Login)

		authed := v1.Group("", middleware.Auth(cfg))
		{
			authed.POST("/diagnose", h.DiagnoseSingle)
			authed.POST("/diagnose/agent", h.DiagnoseAgent)
			authed.POST("/diagnose/agent/continue", h.DiagnoseAgentContinue)
			authed.POST("/high-risk/confirm", h.ConfirmHighRisk)
			authed.GET("/sessions/:id", h.GetSession)
			authed.GET("/stats", h.Stats)

			authed.POST("/documents/upload", h.UploadDocument)
			authed.GET("/documents", h.ListDocuments)
			authed.GET("/documents/:id", h.GetDocument)

			authed.POST("/cases/quick-share", h.QuickShare)
			authed.GET("/cases", h.ListCases)
			authed.GET("/cases/:id", h.GetCase)

			authed.POST("/devices", h.CreateDevice)
			authed.GET("/devices", h.ListDevices)
			authed.GET("/devices/:id", h.GetDevice)
			authed.PUT("/devices/:id", h.UpdateDevice)
			authed.DELETE("/devices/:id", h.DeleteDevice)

			authed.POST("/fault-records", h.CreateFaultRecord)
			authed.GET("/fault-records", h.ListFaultRecords)
			authed.GET("/fault-records/:id", h.GetFaultRecord)
			authed.PUT("/fault-records/:id", h.UpdateFaultRecord)
			authed.DELETE("/fault-records/:id", h.DeleteFaultRecord)

			// 仅管理员
			authed.GET("/high-risk/audit", middleware.RequireRole(domain.RoleAdmin), h.ListAudit)
		}
	}

	return router
}
