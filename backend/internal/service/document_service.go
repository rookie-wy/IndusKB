// Package service —— document_service.go：文档上传（校验/查重/落盘/台账/向量化编排）与案例快速分享。
package service

import (
	"context"
	"crypto/sha256"
	"encoding/hex"
	"io"
	"log"
	"os"
	"path/filepath"
	"strings"

	"github.com/google/uuid"

	"github.com/induskb/backend/internal/domain"
	agentclient "github.com/induskb/backend/internal/infra/agentclient"
	"github.com/induskb/backend/internal/repository"
	"github.com/induskb/backend/pkg/errs"
)

type DocumentService struct {
	docRepo   DocumentRepoInterface
	faultRepo FaultRecordRepoInterface
	agent     agentclient.AgentClient
	uploadDir string
	maxBytes  int64
	allowed   map[string]bool
}

func NewDocumentService(docRepo DocumentRepoInterface, faultRepo FaultRecordRepoInterface,
	agent agentclient.AgentClient, uploadDir string, maxUploadMB int, allowedExts []string) *DocumentService {
	allowed := map[string]bool{}
	for _, ext := range allowedExts {
		allowed[strings.ToLower(ext)] = true
	}
	return &DocumentService{
		docRepo: docRepo, faultRepo: faultRepo, agent: agent,
		uploadDir: uploadDir, maxBytes: int64(maxUploadMB) << 20, allowed: allowed,
	}
}

type UploadResult struct {
	DocumentID  string `json:"document_id"`
	Title       string `json:"title"`
	ChunksCount int    `json:"chunks_count"`
	Status      string `json:"status"` // success / duplicate
}

// Upload 处理文档：扩展名/大小校验 → SHA256 查重 → 落盘 → 台账(processing) → agent 解析向量化 → 状态回写。
func (s *DocumentService) Upload(ctx context.Context, tenantID, filename, title string,
	open func() (io.ReadCloser, error), traceID string) (*UploadResult, error) {

	ext := strings.ToLower(filepath.Ext(filename))
	if !s.allowed[ext] {
		return nil, errs.Businessf("不支持的文件类型 %s（允许：%v）", ext, s.allowedExtsList())
	}
	if title == "" {
		title = strings.TrimSuffix(filepath.Base(filename), filepath.Ext(filename))
	}

	reader, err := open()
	if err != nil {
		return nil, errs.Internal("读取上传文件失败", err)
	}
	defer reader.Close()

	// 先落盘到临时路径，边写边算哈希与大小
	if err := os.MkdirAll(s.uploadDir, 0o755); err != nil {
		return nil, errs.Internal("创建上传目录失败", err)
	}
	tmpFile, err := os.CreateTemp(s.uploadDir, "upload-*"+ext)
	if err != nil {
		return nil, errs.Internal("创建临时文件失败", err)
	}
	tmpPath := tmpFile.Name()
	defer os.Remove(tmpPath)

	hasher := sha256.New()
	size, err := io.Copy(io.MultiWriter(tmpFile, hasher), io.LimitReader(reader, s.maxBytes+1))
	if err != nil {
		tmpFile.Close()
		return nil, errs.Internal("保存上传文件失败", err)
	}
	tmpFile.Close()
	if size > s.maxBytes {
		return nil, errs.Businessf("文件超过大小上限 %dMB", s.maxBytes>>20)
	}
	if size == 0 {
		return nil, errs.Business("上传文件为空")
	}
	contentHash := hex.EncodeToString(hasher.Sum(nil))

	// 查重（租户内）。注意：若命中的是上次解析失败（status=failed）的文档，
	// 不能直接返回 duplicate —— 否则同一文件永远无法重传。此时复用该文档 ID 重新入库。
	reuseID := ""
	if existing, err := s.docRepo.FindByHash(tenantID, contentHash); err == nil && existing != nil {
		if existing.Status != "failed" {
			return &UploadResult{DocumentID: existing.ID, Title: existing.Title,
				ChunksCount: existing.ChunksCount, Status: "duplicate"}, nil
		}
		reuseID = existing.ID
		if title == "" {
			title = existing.Title
		}
	}

	documentID := reuseID
	if documentID == "" {
		documentID = uuid.NewString()
	}
	// 归位文件：{uploadDir}/{tenant}/{documentID}{ext}
	finalDir := filepath.Join(s.uploadDir, tenantID)
	if err := os.MkdirAll(finalDir, 0o755); err != nil {
		return nil, errs.Internal("创建租户目录失败", err)
	}
	finalPath := filepath.Join(finalDir, documentID+ext)
	if err := os.Rename(tmpPath, finalPath); err != nil {
		return nil, errs.Internal("保存文件失败", err)
	}

	if reuseID != "" {
		// 复用原记录的 ID/哈希（uk_documents_hash 唯一约束），仅把状态拉回 processing 重新解析
		if err := s.docRepo.UpdateStatus(documentID, tenantID, "processing", 0); err != nil {
			return nil, err
		}
	} else if err := s.docRepo.Insert(&domain.Document{
		ID: documentID, TenantID: tenantID, Title: title,
		FileURL: finalPath, DocType: "manual", Status: "processing",
		Version: 1, ContentHash: contentHash,
	}); err != nil {
		return nil, err
	}

	chunks, err := s.agent.IngestDocument(agentclient.WithTraceID(ctx, traceID), agentclient.AgentIngestRequest{
		TenantID: tenantID, DocumentID: documentID, Title: title, FilePath: finalPath,
	})
	if err != nil {
		_ = s.docRepo.UpdateStatus(documentID, tenantID, "failed", 0)
		return nil, err
	}
	if err := s.docRepo.UpdateStatus(documentID, tenantID, "active", chunks); err != nil {
		return nil, err
	}
	return &UploadResult{DocumentID: documentID, Title: title, ChunksCount: chunks, Status: "success"}, nil
}

// List 分页返回文档台账；同时返回总数供前端分页控件使用。
func (s *DocumentService) List(ctx context.Context, tenantID string, limit, offset int) ([]*domain.Document, int, error) {
	limit, offset = clampPage(limit, offset)
	types := []string{"manual"}
	list, err := s.docRepo.ListByTypes(tenantID, types, limit, offset)
	if err != nil {
		return nil, 0, err
	}
	total, err := s.docRepo.CountByTypes(tenantID, types)
	if err != nil {
		return nil, 0, err
	}
	return list, total, nil
}

func (s *DocumentService) Get(ctx context.Context, tenantID, id string) (*domain.Document, error) {
	doc, err := s.docRepo.FindByID(id, tenantID)
	if err != nil {
		if repository.IsNoRows(err) {
			return nil, errs.NotFound("文档不存在")
		}
		return nil, err
	}
	return doc, nil
}

func (s *DocumentService) allowedExtsList() []string {
	out := make([]string, 0, len(s.allowed))
	for k := range s.allowed {
		out = append(out, k)
	}
	return out
}

// ---------------------------------------------------------------------------
// 案例快速分享
// ---------------------------------------------------------------------------

type CaseService struct {
	docRepo   DocumentRepoInterface
	faultRepo FaultRecordRepoInterface
	agent     agentclient.AgentClient
}

func NewCaseService(docRepo DocumentRepoInterface, faultRepo FaultRecordRepoInterface,
	agent agentclient.AgentClient) *CaseService {
	return &CaseService{docRepo: docRepo, faultRepo: faultRepo, agent: agent}
}

type QuickShareInput struct {
	FaultRecordID string
	Summary       string
	TenantID      string
	TraceID       string
}

type QuickShareResult struct {
	CaseID      string `json:"case_id"`
	Status      string `json:"status"`
	ChunksCount int    `json:"chunks_count"`
}

// QuickShare 校验维修记录 → 生成临时案例台账 → agent 向量化（tmp_case 权重0.5）→ 标记记录。
func (s *CaseService) QuickShare(ctx context.Context, in QuickShareInput) (*QuickShareResult, error) {
	if strings.TrimSpace(in.Summary) == "" {
		return nil, errs.Business("summary 不能为空")
	}
	record, err := s.faultRepo.FindByID(in.FaultRecordID, in.TenantID)
	if err != nil {
		if repository.IsNoRows(err) {
			return nil, errs.NotFound("维修记录不存在")
		}
		return nil, err
	}

	caseID := uuid.NewString()
	faultCode := record.FaultCode
	title := "临时案例-" + mapDefault(faultCode, "无代码")
	if err := s.docRepo.Insert(&domain.Document{
		ID: caseID, TenantID: in.TenantID, Title: title,
		DocType: "tmp_case", Status: "active", Version: 1, ContentHash: caseID,
	}); err != nil {
		return nil, err
	}

	chunks, err := s.agent.QuickShare(agentclient.WithTraceID(ctx, in.TraceID), agentclient.AgentQuickShareRequest{
		TenantID: in.TenantID, CaseID: caseID,
		FaultRecord: map[string]any{
			"id": record.ID, "fault_code": record.FaultCode, "symptoms": record.Symptoms,
			"diagnosis": record.Diagnosis, "solution": record.Solution,
		},
		Summary: in.Summary,
	})
	if err != nil {
		_ = s.docRepo.UpdateStatus(caseID, in.TenantID, "failed", 0)
		return nil, err
	}
	if err := s.faultRepo.MarkQuickShared(record.ID, in.TenantID); err != nil {
		return nil, err
	}
	return &QuickShareResult{CaseID: caseID, Status: "published", ChunksCount: chunks}, nil
}

// GetCaseResult 案例详情 + 审核提示。
type GetCaseResult struct {
	Document     *domain.Document
	Views        int
	NotifyReview bool
}

// GetCase 返回案例详情，并为**临时案例**记录一次浏览。
//
// A13「快速分享 → 24h 内被查看 ≥5 次自动进入审核流程」的触发点就在这里：
// 只有 tmp_case 需要累计浏览（正式 case 已通过审核）。
// 浏览计数失败不应阻断详情展示，故降级为 0 并仅记录日志。
func (s *CaseService) GetCase(ctx context.Context, tenantID, caseID string) (*GetCaseResult, error) {
	doc, err := s.docRepo.FindByID(caseID, tenantID)
	if err != nil {
		if repository.IsNoRows(err) {
			return nil, errs.NotFound("案例不存在")
		}
		return nil, err
	}
	if doc.DocType != "case" && doc.DocType != "tmp_case" {
		return nil, errs.NotFound("案例不存在")
	}

	out := &GetCaseResult{Document: doc}
	if doc.DocType != "tmp_case" {
		return out, nil
	}
	view, err := s.agent.RecordCaseView(ctx, agentclient.AgentCaseViewRequest{CaseID: caseID})
	if err != nil {
		log.Printf("案例浏览计数失败（不影响详情返回）case=%s: %v", caseID, err)
		return out, nil
	}
	out.Views = view.Views
	out.NotifyReview = view.NotifyReview
	return out, nil
}

func (s *CaseService) List(ctx context.Context, tenantID string, limit, offset int) ([]*domain.Document, int, error) {
	limit, offset = clampPage(limit, offset)
	types := []string{"case", "tmp_case"}
	list, err := s.docRepo.ListByTypes(tenantID, types, limit, offset)
	if err != nil {
		return nil, 0, err
	}
	total, err := s.docRepo.CountByTypes(tenantID, types)
	if err != nil {
		return nil, 0, err
	}
	return list, total, nil
}

// clampPage 收敛分页参数（服务层兜底，防止绕过 handler 校验的调用方）。
func clampPage(limit, offset int) (int, int) {
	if limit <= 0 || limit > 100 {
		limit = 20
	}
	if offset < 0 {
		offset = 0
	}
	return limit, offset
}

func mapDefault(v, def string) string {
	if v == "" {
		return def
	}
	return v
}
