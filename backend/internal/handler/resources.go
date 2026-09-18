// Package handler —— resources.go：文档、案例、设备、维修记录、统计、健康的处理器。
package handler

import (
	"encoding/json"
	"io"
	"time"

	"github.com/gin-gonic/gin"

	"github.com/induskb/backend/internal/domain"
	"github.com/induskb/backend/internal/service"
	"github.com/induskb/backend/pkg/errs"
	"github.com/induskb/backend/pkg/response"
)

func errBusiness(message string) *errs.AppError { return errs.Business(message) }

// ---------------------------------------------------------------------------
// 文档
// ---------------------------------------------------------------------------

func (h *Handlers) UploadDocument(c *gin.Context) {
	fileHeader, err := c.FormFile("file")
	if err != nil {
		response.Fail(c, errBusiness("缺少 file 字段（multipart/form-data）"))
		return
	}
	title := c.PostForm("title")
	openFile := func() (io.ReadCloser, error) {
		return fileHeader.Open() // multipart.File 满足 io.ReadCloser
	}
	result, err := h.Documents.Upload(c.Request.Context(), h.tenantID(c), fileHeader.Filename, title,
		openFile, h.traceID(c))
	if err != nil {
		response.Fail(c, err2app(err))
		return
	}
	response.OK(c, result)
}

func (h *Handlers) ListDocuments(c *gin.Context) {
	limit, offset := pageParams(c)
	list, total, err := h.Documents.List(c.Request.Context(), h.tenantID(c), limit, offset)
	if err != nil {
		response.Fail(c, err2app(err))
		return
	}
	response.OK(c, gin.H{"items": documentsToItems(list), "limit": limit, "offset": offset, "total": total})
}

func (h *Handlers) GetDocument(c *gin.Context) {
	doc, err := h.Documents.Get(c.Request.Context(), h.tenantID(c), c.Param("id"))
	if err != nil {
		response.Fail(c, err2app(err))
		return
	}
	response.OK(c, documentToItem(doc))
}

// ---------------------------------------------------------------------------
// 案例
// ---------------------------------------------------------------------------

type quickShareRequest struct {
	FaultRecordID string `json:"fault_record_id" binding:"required"`
	Summary       string `json:"summary" binding:"required"`
}

func (h *Handlers) QuickShare(c *gin.Context) {
	var req quickShareRequest
	if err := c.ShouldBindJSON(&req); err != nil {
		response.Fail(c, errBusiness("fault_record_id 与 summary 必填"))
		return
	}
	result, err := h.Cases.QuickShare(c.Request.Context(), service.QuickShareInput{
		FaultRecordID: req.FaultRecordID, Summary: req.Summary,
		TenantID: h.tenantID(c), TraceID: h.traceID(c),
	})
	if err != nil {
		response.Fail(c, err2app(err))
		return
	}
	response.OK(c, result)
}

func (h *Handlers) ListCases(c *gin.Context) {
	limit, offset := pageParams(c)
	list, total, err := h.Cases.List(c.Request.Context(), h.tenantID(c), limit, offset)
	if err != nil {
		response.Fail(c, err2app(err))
		return
	}
	response.OK(c, gin.H{"items": documentsToItems(list), "limit": limit, "offset": offset, "total": total})
}

// GetCase 案例详情。访问临时案例时会累计浏览计数，
// 达到阈值（24h 内 ≥5 次）时返回 notify_review=true，前端据此提示进入审核流程。
func (h *Handlers) GetCase(c *gin.Context) {
	result, err := h.Cases.GetCase(c.Request.Context(), h.tenantID(c), c.Param("id"))
	if err != nil {
		response.Fail(c, err2app(err))
		return
	}
	item := documentToItem(result.Document)
	if result.Document.DocType == "tmp_case" {
		item["views"] = result.Views
		item["notify_review"] = result.NotifyReview
	}
	response.OK(c, item)
}

// ---------------------------------------------------------------------------
// 设备
// ---------------------------------------------------------------------------

type deviceRequest struct {
	Model        string `json:"model" binding:"required"`
	SerialNumber string `json:"serial_number"`
	Subsystem    string `json:"subsystem"`
	Location     string `json:"location"`
}

func (h *Handlers) CreateDevice(c *gin.Context) {
	var req deviceRequest
	if err := c.ShouldBindJSON(&req); err != nil {
		response.Fail(c, errBusiness("model 必填"))
		return
	}
	device, err := h.Devices.Create(c.Request.Context(), h.tenantID(c), service.DeviceInput{
		Model: req.Model, SerialNumber: req.SerialNumber,
		Subsystem: req.Subsystem, Location: req.Location,
	})
	if err != nil {
		response.Fail(c, err2app(err))
		return
	}
	response.OK(c, deviceToItem(device))
}

func (h *Handlers) ListDevices(c *gin.Context) {
	limit, offset := pageParams(c)
	list, total, err := h.Devices.List(c.Request.Context(), h.tenantID(c), limit, offset)
	if err != nil {
		response.Fail(c, err2app(err))
		return
	}
	items := make([]gin.H, 0, len(list))
	for _, d := range list {
		items = append(items, deviceToItem(d))
	}
	response.OK(c, gin.H{"items": items, "limit": limit, "offset": offset, "total": total})
}

func (h *Handlers) GetDevice(c *gin.Context) {
	device, err := h.Devices.Get(c.Request.Context(), h.tenantID(c), c.Param("id"))
	if err != nil {
		response.Fail(c, err2app(err))
		return
	}
	response.OK(c, deviceToItem(device))
}

// UpdateDevice 更新设备资料（B6 devices CRUD 的 U 部分）。
func (h *Handlers) UpdateDevice(c *gin.Context) {
	var req deviceRequest
	if err := c.ShouldBindJSON(&req); err != nil {
		response.Fail(c, errBusiness("model 必填"))
		return
	}
	device, err := h.Devices.Update(c.Request.Context(), h.tenantID(c), c.Param("id"),
		service.DeviceInput{
			Model: req.Model, SerialNumber: req.SerialNumber,
			Subsystem: req.Subsystem, Location: req.Location,
		})
	if err != nil {
		response.Fail(c, err2app(err))
		return
	}
	response.OK(c, deviceToItem(device))
}

// DeleteDevice 删除设备（历史维修记录通过外键 ON DELETE SET NULL 保留）。
func (h *Handlers) DeleteDevice(c *gin.Context) {
	if err := h.Devices.Delete(c.Request.Context(), h.tenantID(c), c.Param("id")); err != nil {
		response.Fail(c, err2app(err))
		return
	}
	response.OK(c, gin.H{"id": c.Param("id"), "deleted": true})
}

// ---------------------------------------------------------------------------
// 维修记录
// ---------------------------------------------------------------------------

type faultRecordRequest struct {
	DeviceID  string           `json:"device_id"`
	FaultCode string           `json:"fault_code"`
	Symptoms  string           `json:"symptoms" binding:"required"`
	Diagnosis string           `json:"diagnosis"`
	Solution  string           `json:"solution"`
	PartsUsed []map[string]any `json:"parts_used"`
	Status    string           `json:"status"`
}

func (h *Handlers) CreateFaultRecord(c *gin.Context) {
	var req faultRecordRequest
	if err := c.ShouldBindJSON(&req); err != nil {
		response.Fail(c, errBusiness("symptoms 必填"))
		return
	}
	record, err := h.Records.Create(c.Request.Context(), h.tenantID(c), h.userID(c),
		service.FaultRecordInput{
			DeviceID: req.DeviceID, FaultCode: req.FaultCode, Symptoms: req.Symptoms,
			Diagnosis: req.Diagnosis, Solution: req.Solution,
			PartsUsed: req.PartsUsed, Status: req.Status,
		})
	if err != nil {
		response.Fail(c, err2app(err))
		return
	}
	response.OK(c, faultRecordToItem(record))
}

func (h *Handlers) ListFaultRecords(c *gin.Context) {
	limit, offset := pageParams(c)
	list, total, err := h.Records.List(c.Request.Context(), h.tenantID(c), limit, offset)
	if err != nil {
		response.Fail(c, err2app(err))
		return
	}
	items := make([]gin.H, 0, len(list))
	for _, f := range list {
		items = append(items, faultRecordToItem(f))
	}
	response.OK(c, gin.H{"items": items, "limit": limit, "offset": offset, "total": total})
}

func (h *Handlers) GetFaultRecord(c *gin.Context) {
	record, err := h.Records.Get(c.Request.Context(), h.tenantID(c), c.Param("id"))
	if err != nil {
		response.Fail(c, err2app(err))
		return
	}
	response.OK(c, faultRecordToItem(record))
}

// UpdateFaultRecord 更新维修记录（创建人与分享状态不可通过本接口改写）。
func (h *Handlers) UpdateFaultRecord(c *gin.Context) {
	var req faultRecordRequest
	if err := c.ShouldBindJSON(&req); err != nil {
		response.Fail(c, errBusiness("symptoms 必填"))
		return
	}
	record, err := h.Records.Update(c.Request.Context(), h.tenantID(c), c.Param("id"),
		service.FaultRecordInput{
			DeviceID: req.DeviceID, FaultCode: req.FaultCode, Symptoms: req.Symptoms,
			Diagnosis: req.Diagnosis, Solution: req.Solution,
			PartsUsed: req.PartsUsed, Status: req.Status,
		})
	if err != nil {
		response.Fail(c, err2app(err))
		return
	}
	response.OK(c, faultRecordToItem(record))
}

// DeleteFaultRecord 删除维修记录（已生成的临时案例不会级联删除）。
func (h *Handlers) DeleteFaultRecord(c *gin.Context) {
	if err := h.Records.Delete(c.Request.Context(), h.tenantID(c), c.Param("id")); err != nil {
		response.Fail(c, err2app(err))
		return
	}
	response.OK(c, gin.H{"id": c.Param("id"), "deleted": true})
}

// ---------------------------------------------------------------------------
// 统计与健康
// ---------------------------------------------------------------------------

func (h *Handlers) Stats(c *gin.Context) {
	counts, err := h.StatsSvc.Summary(c.Request.Context(), h.tenantID(c))
	if err != nil {
		response.Fail(c, err2app(err))
		return
	}
	response.OK(c, counts)
}

// Livez 纯存活探针：只反映进程本身可服务，不探测下游依赖。
// 容器健康检查使用本端点，避免 agent/redis 短暂抖动把后端标记为不健康，
// 进而通过 depends_on 阻塞 frontend 启动或触发无谓重启。
// 依赖就绪情况请使用 /healthz（会返回 503 degraded）。
func (h *Handlers) Livez(c *gin.Context) {
	c.JSON(200, gin.H{"status": "ok", "service": "induskb-backend"})
}

func (h *Handlers) Healthz(c *gin.Context) {
	report := h.Health.Check(c.Request.Context(), h.MySQLPinger, h.RedisPinger)
	status := 200
	if report.Status != "ok" {
		status = 503
	}
	c.JSON(status, report)
}

// ---------------------------------------------------------------------------
// DTO 转换
// ---------------------------------------------------------------------------

func documentsToItems(docs []*domain.Document) []gin.H {
	items := make([]gin.H, 0, len(docs))
	for _, d := range docs {
		items = append(items, documentToItem(d))
	}
	return items
}

func documentToItem(d *domain.Document) gin.H {
	if d == nil {
		return nil
	}
	return gin.H{
		"id": d.ID, "title": d.Title, "doc_type": d.DocType, "status": d.Status,
		"chunks_count": d.ChunksCount, "version": d.Version,
		"created_at": d.CreatedAt.Format(time.RFC3339),
	}
}

func deviceToItem(d *domain.Device) gin.H {
	if d == nil {
		return nil
	}
	return gin.H{
		"id": d.ID, "model": d.Model, "serial_number": d.SerialNumber,
		"subsystem": d.Subsystem, "location": d.Location,
		"created_at": d.CreatedAt.Format(time.RFC3339),
	}
}

func faultRecordToItem(f *domain.FaultRecord) gin.H {
	if f == nil {
		return nil
	}
	return gin.H{
		"id": f.ID, "device_id": f.DeviceID, "fault_code": f.FaultCode,
		"symptoms": f.Symptoms, "diagnosis": f.Diagnosis, "solution": f.Solution,
		"parts_used": jsonRaw(f.PartsUsed), "engineer_id": f.EngineerID, "status": f.Status,
		"is_quick_shared": f.IsQuickShared, "created_at": f.CreatedAt.Format(time.RFC3339),
	}
}

// jsonRaw 将库中以 JSON 文本存储的列还原为 JSON 值。
// 修复：原先恒返回 {"raw": "<json 字符串>"}，与写入端（POST 提交数组）形状不一致，
// 迫使前端用 `{raw?: string} | string` 这种联合类型兜底，API 契约实际被破坏。
// 现在合法 JSON 原样内联（数组仍是数组），非法或空值退化为空数组。
func jsonRaw(s string) any {
	if s == "" {
		return []any{}
	}
	raw := json.RawMessage(s)
	if !json.Valid(raw) {
		return []any{}
	}
	return raw
}
