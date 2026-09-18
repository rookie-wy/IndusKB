// Package service —— resource_services.go：设备、维修记录、统计、健康检查等轻量服务。
package service

import (
	"context"
	"encoding/json"
	"strings"
	"sync"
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

// Update 更新设备资料；不存在时返回 404（而非静默成功）。
func (s *DeviceService) Update(ctx context.Context, tenantID, id string, in DeviceInput) (*domain.Device, error) {
	if strings.TrimSpace(in.Model) == "" {
		return nil, errs.Business("设备型号不能为空")
	}
	device := &domain.Device{
		ID: id, TenantID: tenantID, Model: in.Model,
		SerialNumber: in.SerialNumber, Subsystem: in.Subsystem, Location: in.Location,
	}
	affected, err := s.devices.Update(device)
	if err != nil {
		return nil, err
	}
	if affected == 0 {
		// 可能是不存在，也可能是提交内容与现值完全相同（MySQL 不计数无变化行），
		// 因此回查一次以区分，避免把「无变更」误报为 404。
		existing, findErr := s.devices.FindByID(id, tenantID)
		if findErr != nil {
			if repository.IsNoRows(findErr) {
				return nil, errs.NotFound("设备不存在")
			}
			return nil, findErr
		}
		return existing, nil
	}
	return device, nil
}

// Delete 删除设备。
func (s *DeviceService) Delete(ctx context.Context, tenantID, id string) error {
	affected, err := s.devices.Delete(id, tenantID)
	if err != nil {
		return err
	}
	if affected == 0 {
		return errs.NotFound("设备不存在")
	}
	return nil
}

// List 分页返回设备；同时返回总数供前端分页控件使用。
func (s *DeviceService) List(ctx context.Context, tenantID string, limit, offset int) ([]*domain.Device, int, error) {
	limit, offset = clampPage(limit, offset)
	list, err := s.devices.List(tenantID, limit, offset)
	if err != nil {
		return nil, 0, err
	}
	total, err := s.devices.Count(tenantID)
	if err != nil {
		return nil, 0, err
	}
	return list, total, nil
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
	record := &domain.FaultRecord{
		ID: uuid.NewString(), TenantID: tenantID, DeviceID: deviceIDPtr,
		FaultCode: in.FaultCode, Symptoms: in.Symptoms, Diagnosis: in.Diagnosis,
		Solution: in.Solution, PartsUsed: marshalParts(in.PartsUsed), EngineerID: engineerID,
		Status: mapDefault(in.Status, "open"),
	}
	if err := s.records.Insert(record); err != nil {
		return nil, err
	}
	return record, nil
}

// marshalParts 把备件列表序列化为 JSON 文本（列类型为 JSON，空值写入 "[]" 而非 NULL）。
func marshalParts(parts []map[string]any) string {
	if len(parts) == 0 {
		return "[]"
	}
	data, err := json.Marshal(parts)
	if err != nil {
		return "[]"
	}
	return string(data)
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

// Update 更新维修记录；不存在时返回 404（而非静默成功）。
// 语义与设备一致：RowsAffected=0 时回查以区分「不存在」与「提交内容未变化」。
// is_quick_shared / engineer_id 不参与更新：前者是分享状态、后者是创建人，均不应被编辑改写。
func (s *FaultRecordService) Update(ctx context.Context, tenantID, id string, in FaultRecordInput) (*domain.FaultRecord, error) {
	if strings.TrimSpace(in.Symptoms) == "" {
		return nil, errs.Business("symptoms 不能为空")
	}
	var deviceIDPtr *string
	if in.DeviceID != "" {
		deviceIDPtr = &in.DeviceID
	}
	record := &domain.FaultRecord{
		ID: id, TenantID: tenantID, DeviceID: deviceIDPtr,
		FaultCode: in.FaultCode, Symptoms: in.Symptoms, Diagnosis: in.Diagnosis,
		Solution: in.Solution, PartsUsed: marshalParts(in.PartsUsed),
		Status: mapDefault(in.Status, "open"),
	}
	affected, err := s.records.Update(record)
	if err != nil {
		return nil, err
	}
	if affected == 0 {
		existing, findErr := s.records.FindByID(id, tenantID)
		if findErr != nil {
			if repository.IsNoRows(findErr) {
				return nil, errs.NotFound("维修记录不存在")
			}
			return nil, findErr
		}
		// 内容未变化：返回库中现值（保留 engineer_id / is_quick_shared 等未参与更新的字段）
		return existing, nil
	}
	return s.records.FindByID(id, tenantID)
}

// Delete 删除维修记录。已快速分享生成的临时案例（tmp_case）不会级联删除，
// 因为它是独立的知识条目；如需一并清理应在知识库中单独处理。
func (s *FaultRecordService) Delete(ctx context.Context, tenantID, id string) error {
	affected, err := s.records.Delete(id, tenantID)
	if err != nil {
		return err
	}
	if affected == 0 {
		return errs.NotFound("维修记录不存在")
	}
	return nil
}

// List 分页返回维修记录；同时返回总数供前端分页控件使用。
func (s *FaultRecordService) List(ctx context.Context, tenantID string, limit, offset int) ([]*domain.FaultRecord, int, error) {
	limit, offset = clampPage(limit, offset)
	list, err := s.records.List(tenantID, limit, offset)
	if err != nil {
		return nil, 0, err
	}
	total, err := s.records.Count(tenantID)
	if err != nil {
		return nil, 0, err
	}
	return list, total, nil
}

// ---------------------------------------------------------------------------
// 高风险审计（分页查询，仅 admin）
// ---------------------------------------------------------------------------

type AuditService struct {
	audits AuditRepoInterface
}

func NewAuditService(audits AuditRepoInterface) *AuditService { return &AuditService{audits: audits} }

func (s *AuditService) List(ctx context.Context, tenantID string, limit, offset int) ([]*domain.HighRiskAudit, int, error) {
	limit, offset = clampPage(limit, offset)
	list, err := s.audits.List(tenantID, limit, offset)
	if err != nil {
		return nil, 0, err
	}
	total, err := s.audits.Count(tenantID)
	if err != nil {
		return nil, 0, err
	}
	return list, total, nil
}

// ---------------------------------------------------------------------------
// 统计（带短 TTL 缓存）
// ---------------------------------------------------------------------------

type StatsService struct {
	stats StatsRepoInterface
	cache StatsCacheInterface
	// loadLocks 按租户串行化回源，避免看板被并发打开时对同一租户重复发起 6 次 COUNT
	// （缓存击穿）。用互斥表而非 singleflight，是为了不引入额外依赖。
	loadLocks sync.Map // tenantID -> *sync.Mutex
}

func NewStatsService(stats StatsRepoInterface, cache StatsCacheInterface) *StatsService {
	return &StatsService{stats: stats, cache: cache}
}

func (s *StatsService) tenantLock(tenantID string) *sync.Mutex {
	actual, _ := s.loadLocks.LoadOrStore(tenantID, &sync.Mutex{})
	return actual.(*sync.Mutex)
}

// Summary 返回看板统计；命中缓存直接返回，未命中回源并写回缓存。
// cache 为 nil（测试或未配置）时退化为直查，不报错。
func (s *StatsService) Summary(ctx context.Context, tenantID string) (map[string]int64, error) {
	if s.cache == nil {
		return s.stats.Counts(tenantID)
	}
	if counts, ok := s.cache.Get(ctx, tenantID); ok {
		return counts, nil
	}

	lock := s.tenantLock(tenantID)
	lock.Lock()
	defer lock.Unlock()

	// 双重检查：等在锁上的请求很可能已被前一个请求填充了缓存
	if counts, ok := s.cache.Get(ctx, tenantID); ok {
		return counts, nil
	}

	counts, err := s.stats.Counts(tenantID)
	if err != nil {
		return nil, err
	}
	s.cache.Set(ctx, tenantID, counts)
	return counts, nil
}

// Invalidate 主动失效看板缓存（数据变更后需要立即反映时调用）。
func (s *StatsService) Invalidate(ctx context.Context, tenantID string) error {
	if s.cache == nil {
		return nil
	}
	return s.cache.Invalidate(ctx, tenantID)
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
	Status     string            `json:"status"`
	Service    string            `json:"service"`
	Time       string            `json:"time"`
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
