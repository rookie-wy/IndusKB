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
)

func NewRouter(cfg *config.Config, h *handler.Handlers, accessLog *log.Logger) *gin.Engine {
	gin.SetMode(gin.ReleaseMode)
	if cfg.AppEnv != "production" {
		gin.SetMode(gin.DebugMode)
	}
	router := gin.New()
	router.MaxMultipartMemory = 8 << 20

	router.Use(middleware.Recover())
	router.Use(middleware.Trace())
	router.Use(middleware.AccessLog(accessLog))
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
	router.GET("/healthz", h.Healthz)
	router.GET("/metrics", gin.WrapH(promhttp.Handler()))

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

			authed.POST("/devices", h.CreateDevice)
			authed.GET("/devices", h.ListDevices)
			authed.GET("/devices/:id", h.GetDevice)

			authed.POST("/fault-records", h.CreateFaultRecord)
			authed.GET("/fault-records", h.ListFaultRecords)
			authed.GET("/fault-records/:id", h.GetFaultRecord)

			// 仅管理员
			authed.GET("/high-risk/audit", middleware.RequireRole(domain.RoleAdmin), h.ListAudit)
		}
	}

	return router
}
