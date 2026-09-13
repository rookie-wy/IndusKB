// Package handler —— resources.go：文档、案例、设备、维修记录、统计、健康的处理器。
package handler

import (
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
	list, err := h.Documents.List(c.Request.Context(), h.tenantID(c), limit, offset)
	if err != nil {
		response.Fail(c, err2app(err))
		return
	}
	response.OK(c, gin.H{"items": documentsToItems(list), "limit": limit, "offset": offset})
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
	list, err := h.Cases.List(c.Request.Context(), h.tenantID(c), limit, offset)
	if err != nil {
		response.Fail(c, err2app(err))
		return
	}
	response.OK(c, gin.H{"items": documentsToItems(list), "limit": limit, "offset": offset})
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
	list, err := h.Devices.List(c.Request.Context(), h.tenantID(c), limit, offset)
	if err != nil {
		response.Fail(c, err2app(err))
		return
	}
	items := make([]gin.H, 0, len(list))
	for _, d := range list {
		items = append(items, deviceToItem(d))
	}
	response.OK(c, gin.H{"items": items, "limit": limit, "offset": offset})
}

func (h *Handlers) GetDevice(c *gin.Context) {
	device, err := h.Devices.Get(c.Request.Context(), h.tenantID(c), c.Param("id"))
	if err != nil {
		response.Fail(c, err2app(err))
		return
	}
	response.OK(c, deviceToItem(device))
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
	list, err := h.Records.List(c.Request.Context(), h.tenantID(c), limit, offset)
	if err != nil {
		response.Fail(c, err2app(err))
		return
	}
	items := make([]gin.H, 0, len(list))
	for _, f := range list {
		items = append(items, faultRecordToItem(f))
	}
	response.OK(c, gin.H{"items": items, "limit": limit, "offset": offset})
}

func (h *Handlers) GetFaultRecord(c *gin.Context) {
	record, err := h.Records.Get(c.Request.Context(), h.tenantID(c), c.Param("id"))
	if err != nil {
		response.Fail(c, err2app(err))
		return
	}
	response.OK(c, faultRecordToItem(record))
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

// jsonRaw 返回原始 JSON（已由 DB 保证合法），否则返回原字符串。
func jsonRaw(s string) any {
	return gin.H{"raw": s}
}
