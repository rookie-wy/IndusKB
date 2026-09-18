// IndusKB 后端网关入口：装配 config → infra → repo → service → handler → router。
package main

import (
	"context"
	"errors"
	"log"
	"net/http"
	"os"
	"os/signal"
	"syscall"
	"time"

	"github.com/induskb/backend/internal/api"
	"github.com/induskb/backend/internal/config"
	"github.com/induskb/backend/internal/handler"
	"github.com/induskb/backend/internal/infra"
	agentclient "github.com/induskb/backend/internal/infra/agentclient"
	"github.com/induskb/backend/internal/repository"
	"github.com/induskb/backend/internal/service"
)

func main() {
	logger := log.New(os.Stdout, "", log.LstdFlags|log.Lmicroseconds)

	cfg, err := config.Load()
	if err != nil {
		logger.Fatalf("配置加载失败: %v", err)
	}

	// ---- 基础设施 ----
	sqlDB, err := infra.OpenMySQL(cfg.MySQLDSN)
	if err != nil {
		logger.Fatalf("MySQL 初始化失败: %v", err)
	}
	defer sqlDB.Close()

	if err := infra.RunMigrations(sqlDB, cfg.MigrationsDir); err != nil {
		logger.Fatalf("数据库迁移失败: %v", err)
	}
	logger.Printf("数据库迁移完成")

	rdb, err := infra.OpenRedis(cfg.RedisURL)
	if err != nil {
		logger.Fatalf("Redis 初始化失败: %v", err)
	}
	defer rdb.Close()

	// ---- 仓储 ----
	db := repository.NewDB(sqlDB)
	userRepo := repository.NewUserRepo(db)
	documentRepo := repository.NewDocumentRepo(db)
	faultRepo := repository.NewFaultRecordRepo(db)
	auditRepo := repository.NewHighRiskAuditRepo(db)
	interactionRepo := repository.NewInteractionLogRepo(db)
	sessionRepo := repository.NewSessionRepo(rdb)
	statsRepo := repository.NewStatsRepo(db)
	deviceRepo := repository.NewDeviceRepo(db)
	costRepo := repository.NewCostRecordRepo(db)

	// ---- 服务 ----
	agent := agentclient.NewAgentClient(cfg.AgentBaseURL, cfg.InternalToken,
		time.Duration(cfg.AgentTimeoutSec)*time.Second)

	authService := service.NewAuthService(userRepo, cfg.JWTSecret, cfg.JWTExpireHours, cfg.AdminDefaultPassword)
	if err := authService.SeedAdmin(context.Background()); err != nil {
		logger.Fatalf("种子管理员创建失败: %v", err)
	} else {
		logger.Printf("管理员账号就绪（首次启动将创建 admin）")
	}

	diagnoseService := service.NewDiagnoseService(agent, sessionRepo, interactionRepo, auditRepo,
		costRepo, cfg.RiskKeywords, 3)
	documentService := service.NewDocumentService(documentRepo, faultRepo, agent,
		cfg.UploadDir, cfg.MaxUploadMB, cfg.AllowedExts)
	caseService := service.NewCaseService(documentRepo, faultRepo, agent)
	deviceService := service.NewDeviceService(deviceRepo)
	recordService := service.NewFaultRecordService(faultRepo)
	statsService := service.NewStatsService(statsRepo,
		repository.NewStatsCache(rdb, time.Duration(cfg.StatsCacheSec)*time.Second))
	healthService := service.NewHealthService(agent)
	auditService := service.NewAuditService(auditRepo)

	mysqlPinger := func(ctx context.Context) error { return sqlDB.PingContext(ctx) }
	redisPinger := func(ctx context.Context) error { return rdb.Ping(ctx).Err() }

	handlers := &handler.Handlers{
		Cfg: cfg, Auth: authService, Diagnose: diagnoseService,
		Documents: documentService, Cases: caseService,
		Health: healthService, StatsSvc: statsService,
		Devices: deviceService, Records: recordService, Audits: auditService,
		MySQLPinger: mysqlPinger, RedisPinger: redisPinger,
	}

	router := api.NewRouter(cfg, handlers, logger)

	// ---- HTTP 服务与优雅停机 ----
	srv := &http.Server{
		Addr:              ":" + cfg.Port,
		Handler:           router,
		ReadHeaderTimeout: 10 * time.Second,
		ReadTimeout:       60 * time.Second,
		WriteTimeout:      0, // 诊断耗时长，不设写超时（由 agent 调用超时兜底）
		IdleTimeout:       120 * time.Second,
	}

	go func() {
		logger.Printf("IndusKB backend 监听 :%s（env=%s）", cfg.Port, cfg.AppEnv)
		if err := srv.ListenAndServe(); err != nil && !errors.Is(err, http.ErrServerClosed) {
			logger.Fatalf("HTTP 服务异常退出: %v", err)
		}
	}()

	quit := make(chan os.Signal, 1)
	signal.Notify(quit, syscall.SIGINT, syscall.SIGTERM)
	<-quit
	logger.Printf("收到退出信号，开始优雅停机...")

	ctx, cancel := context.WithTimeout(context.Background(), 15*time.Second)
	defer cancel()
	if err := srv.Shutdown(ctx); err != nil {
		logger.Printf("优雅停机失败: %v", err)
	}
	logger.Printf("已退出")
}
