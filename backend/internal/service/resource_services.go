// Package service —— resource_services.go：设备、维修记录、统计、健康检查等轻量服务。
package service

import (
	"context"
	"encoding/json"
	"strings"
	"time"

	"github.com/google/uuid"

	"github.com/induskb/backend/internal/domain"
	"github.com/induskb/backend/internal/repository"
	"github.com/induskb/backend/pkg/errs"
)

// ---------------------------------------------------------------------------
// 设备
// ---------------------------------------------------------------------------

type DeviceService struct {
	devices DeviceRepoInterface
}

func NewDeviceService(devices DeviceRepoInterface) *DeviceService {
	return &DeviceService{devices: devices}
}

type DeviceInput struct {
	Model        string
	SerialNumber string
	Subsystem    string
	Location     string
}

func (s *DeviceService) Create(ctx context.Context, tenantID string, in DeviceInput) (*domain.Device, error) {
	if strings.TrimSpace(in.Model) == "" {
		return nil, errs.Business("设备型号不能为空")
	}
	device := &domain.Device{
		ID: uuid.NewString(), TenantID: tenantID, Model: in.Model,
		SerialNumber: in.SerialNumber, Subsystem: in.Subsystem, Location: in.Location,
	}
	if err := s.devices.Insert(device); err != nil {
		return nil, err
	}
	return device, nil
}

func (s *DeviceService) Get(ctx context.Context, tenantID, id string) (*domain.Device, error) {
	device, err := s.devices.FindByID(id, tenantID)
	if err != nil {
		if repository.IsNoRows(err) {
			return nil, errs.NotFound("设备不存在")
		}
		return nil, err
	}
	return device, nil
}

func (s *DeviceService) List(ctx context.Context, tenantID string, limit, offset int) ([]*domain.Device, error) {
	if limit <= 0 || limit > 100 {
		limit = 20
	}
	if offset < 0 {
		offset = 0
	}
	return s.devices.List(tenantID, limit, offset)
}

// ---------------------------------------------------------------------------
// 维修记录
// ---------------------------------------------------------------------------

type FaultRecordService struct {
	records FaultRecordRepoInterface
}

func NewFaultRecordService(records FaultRecordRepoInterface) *FaultRecordService {
	return &FaultRecordService{records: records}
}

type FaultRecordInput struct {
	DeviceID  string
	FaultCode string
	Symptoms  string
	Diagnosis string
	Solution  string
	PartsUsed []map[string]any
	Status    string
}

func (s *FaultRecordService) Create(ctx context.Context, tenantID, engineerID string, in FaultRecordInput) (*domain.FaultRecord, error) {
	if strings.TrimSpace(in.Symptoms) == "" {
		return nil, errs.Business("symptoms 不能为空")
	}
	var deviceIDPtr *string
	if in.DeviceID != "" {
		deviceIDPtr = &in.DeviceID
	}
	partsJSON := "[]"
	if len(in.PartsUsed) > 0 {
		if data, err := json.Marshal(in.PartsUsed); err == nil {
			partsJSON = string(data)
		}
	}
	status := mapDefault(in.Status, "open")
	record := &domain.FaultRecord{
		ID: uuid.NewString(), TenantID: tenantID, DeviceID: deviceIDPtr,
		FaultCode: in.FaultCode, Symptoms: in.Symptoms, Diagnosis: in.Diagnosis,
		Solution: in.Solution, PartsUsed: partsJSON, EngineerID: engineerID,
		Status: status,
	}
	if err := s.records.Insert(record); err != nil {
		return nil, err
	}
	return record, nil
}

func (s *FaultRecordService) Get(ctx context.Context, tenantID, id string) (*domain.FaultRecord, error) {
	record, err := s.records.FindByID(id, tenantID)
	if err != nil {
		if repository.IsNoRows(err) {
			return nil, errs.NotFound("维修记录不存在")
		}
		return nil, err
	}
	return record, nil
}

func (s *FaultRecordService) List(ctx context.Context, tenantID string, limit, offset int) ([]*domain.FaultRecord, error) {
	if limit <= 0 || limit > 100 {
		limit = 20
	}
	if offset < 0 {
		offset = 0
	}
	return s.records.List(tenantID, limit, offset)
}

// ---------------------------------------------------------------------------
// 统计
// ---------------------------------------------------------------------------

type StatsService struct {
	stats StatsRepoInterface
}

func NewStatsService(stats StatsRepoInterface) *StatsService { return &StatsService{stats: stats} }

func (s *StatsService) Summary(ctx context.Context, tenantID string) (map[string]int64, error) {
	return s.stats.Counts(tenantID)
}

// ---------------------------------------------------------------------------
// 健康检查
// ---------------------------------------------------------------------------

type HealthService struct {
	agent agentHealthChecker
}

type agentHealthChecker interface {
	Health(ctx context.Context) error
}

func NewHealthService(agent agentHealthChecker) *HealthService { return &HealthService{agent: agent} }

type HealthReport struct {
	Status   string         `json:"status"`
	Service  string         `json:"service"`
	Time     string         `json:"time"`
	Components map[string]string `json:"components"`
}

func (s *HealthService) Check(ctx context.Context, mysqlPinger, redisPinger func(ctx context.Context) error) HealthReport {
	report := HealthReport{
		Service: "induskb-backend",
		Time:    time.Now().UTC().Format(time.RFC3339),
		Status:  "ok",
		Components: map[string]string{
			"mysql": "ok", "redis": "ok", "agent": "ok",
		},
	}
	if mysqlPinger != nil {
		if err := mysqlPinger(ctx); err != nil {
			report.Components["mysql"] = "error: " + err.Error()
			report.Status = "degraded"
		}
	}
	if redisPinger != nil {
		if err := redisPinger(ctx); err != nil {
			report.Components["redis"] = "error: " + err.Error()
			report.Status = "degraded"
		}
	}
	if s.agent != nil {
		if err := s.agent.Health(ctx); err != nil {
			report.Components["agent"] = "error: " + err.Error()
			report.Status = "degraded"
		}
	}
	return report
}
