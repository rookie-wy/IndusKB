// Package repository MySQL 访问层：显式列名 + 强制 tenant_id 过滤
// （修复 v2.2 的 SELECT * 位置耦合与多租户隔离失效）。
package repository

import (
	"database/sql"
	"errors"

	"github.com/induskb/backend/internal/domain"
	"github.com/induskb/backend/pkg/errs"
)

// DB 封装 *sql.DB。
type DB struct {
	SQL *sql.DB
}

func NewDB(sqlDB *sql.DB) *DB { return &DB{SQL: sqlDB} }

var ErrNoRows = sql.ErrNoRows

func IsNoRows(err error) bool { return errors.Is(err, sql.ErrNoRows) }

// ---------------------------------------------------------------------------
// UserRepo
// ---------------------------------------------------------------------------

type UserRepo struct{ db *DB }

func NewUserRepo(db *DB) *UserRepo { return &UserRepo{db: db} }

const userColumns = "`id`, `tenant_id`, `username`, `password_hash`, `role`, `status`, `created_at`"

func scanUser(row *sql.Row) (*domain.User, error) {
	var u domain.User
	err := row.Scan(&u.ID, &u.TenantID, &u.Username, &u.PasswordHash, &u.Role, &u.Status, &u.CreatedAt)
	if err != nil {
		return nil, err
	}
	return &u, nil
}

func (r *UserRepo) Count() (int, error) {
	var n int
	err := r.db.SQL.QueryRow("SELECT COUNT(*) FROM users").Scan(&n)
	return n, err
}

func (r *UserRepo) FindByUsername(username string) (*domain.User, error) {
	row := r.db.SQL.QueryRow(
		"SELECT "+userColumns+" FROM users WHERE username = ? AND status = 'active'", username)
	u, err := scanUser(row)
	if err != nil {
		// 保留 sql.ErrNoRows 语义（调用方据此返回 401），其余错误显式上抛为库错误
		if IsNoRows(err) {
			return nil, err
		}
		return nil, errs.DB("查询用户失败", err)
	}
	return u, nil
}

func (r *UserRepo) Insert(u *domain.User) error {
	_, err := r.db.SQL.Exec(
		"INSERT INTO users (`id`, `tenant_id`, `username`, `password_hash`, `role`, `status`) VALUES (?,?,?,?,?,?)",
		u.ID, u.TenantID, u.Username, u.PasswordHash, u.Role, u.Status)
	if err != nil {
		return errs.DB("写入用户失败", err)
	}
	return nil
}

// ---------------------------------------------------------------------------
// DocumentRepo
// ---------------------------------------------------------------------------

type DocumentRepo struct{ db *DB }

func NewDocumentRepo(db *DB) *DocumentRepo { return &DocumentRepo{db: db} }

const documentColumns = "`id`, `tenant_id`, `title`, `file_url`, `doc_type`, `status`, `chunks_count`, `version`, `content_hash`, `created_at`"

// scanDocument 读取文档行。
// file_url 在库中允许 NULL，直接扫描进 string 会报
// "converting NULL to string is unsupported" 并使整个查询失败，故统一用 NullString 兜底。
func scanDocument(row interface{ Scan(...any) error }) (*domain.Document, error) {
	var d domain.Document
	var fileURL sql.NullString
	err := row.Scan(&d.ID, &d.TenantID, &d.Title, &fileURL, &d.DocType, &d.Status, &d.ChunksCount, &d.Version, &d.ContentHash, &d.CreatedAt)
	if err != nil {
		return nil, err
	}
	d.FileURL = fileURL.String
	return &d, nil
}

func (r *DocumentRepo) Insert(d *domain.Document) error {
	_, err := r.db.SQL.Exec(
		"INSERT INTO documents (`id`,`tenant_id`,`title`,`file_url`,`doc_type`,`status`,`chunks_count`,`version`,`content_hash`) VALUES (?,?,?,?,?,?,?,?,?)",
		d.ID, d.TenantID, d.Title, d.FileURL, d.DocType, d.Status, d.ChunksCount, d.Version, d.ContentHash)
	if err != nil {
		return errs.DB("写入文档失败", err)
	}
	return nil
}

func (r *DocumentRepo) UpdateStatus(id, tenantID, status string, chunks int) error {
	_, err := r.db.SQL.Exec(
		"UPDATE documents SET `status`=?, `chunks_count`=? WHERE `id`=? AND `tenant_id`=?",
		status, chunks, id, tenantID)
	if err != nil {
		return errs.DB("更新文档状态失败", err)
	}
	return nil
}

func (r *DocumentRepo) FindByHash(tenantID, hash string) (*domain.Document, error) {
	row := r.db.SQL.QueryRow(
		"SELECT "+documentColumns+" FROM documents WHERE `tenant_id`=? AND `content_hash`=? LIMIT 1", tenantID, hash)
	d, err := scanDocument(row)
	if err != nil {
		return nil, err
	}
	return d, nil
}

func (r *DocumentRepo) FindByID(id, tenantID string) (*domain.Document, error) {
	row := r.db.SQL.QueryRow(
		"SELECT "+documentColumns+" FROM documents WHERE `id`=? AND `tenant_id`=?", id, tenantID)
	d, err := scanDocument(row)
	if err != nil {
		return nil, err
	}
	return d, nil
}

// ListByTypes 按 doc_type 集合分页列出（documents 与 cases 共用）。
func (r *DocumentRepo) ListByTypes(tenantID string, types []string, limit, offset int) ([]*domain.Document, error) {
	query := "SELECT " + documentColumns + " FROM documents WHERE `tenant_id`=?"
	args := []any{tenantID}
	if len(types) > 0 {
		placeholders := ""
		for i, t := range types {
			if i > 0 {
				placeholders += ","
			}
			placeholders += "?"
			args = append(args, t)
		}
		query += " AND `doc_type` IN (" + placeholders + ")"
	}
	query += " ORDER BY `created_at` DESC LIMIT ? OFFSET ?"
	args = append(args, limit, offset)

	rows, err := r.db.SQL.Query(query, args...)
	if err != nil {
		return nil, errs.DB("查询文档列表失败", err)
	}
	defer rows.Close()
	var list []*domain.Document
	for rows.Next() {
		d, err := scanDocument(rows)
		if err != nil {
			return nil, errs.DB("扫描文档行失败", err)
		}
		list = append(list, d)
	}
	return list, rows.Err()
}

// countByTypes 生成按 doc_type 集合过滤的 COUNT 语句（复用 ListByTypes 的过滤语义）。
func (r *DocumentRepo) countByTypes(tenantID string, types []string) (int, error) {
	query := "SELECT COUNT(*) FROM documents WHERE `tenant_id`=?"
	args := []any{tenantID}
	if len(types) > 0 {
		placeholders := ""
		for i, t := range types {
			if i > 0 {
				placeholders += ","
			}
			placeholders += "?"
			args = append(args, t)
		}
		query += " AND `doc_type` IN (" + placeholders + ")"
	}
	var n int
	if err := r.db.SQL.QueryRow(query, args...).Scan(&n); err != nil {
		return 0, errs.DB("统计文档数量失败", err)
	}
	return n, nil
}

// CountByTypes 返回租户下指定类型的文档总数（分页 total 用）。
func (r *DocumentRepo) CountByTypes(tenantID string, types []string) (int, error) {
	return r.countByTypes(tenantID, types)
}

// ---------------------------------------------------------------------------
// DeviceRepo
// ---------------------------------------------------------------------------

type DeviceRepo struct{ db *DB }

func NewDeviceRepo(db *DB) *DeviceRepo { return &DeviceRepo{db: db} }

const deviceColumns = "`id`, `tenant_id`, `model`, `serial_number`, `subsystem`, `location`, `created_at`"

func scanDevice(row interface{ Scan(...any) error }) (*domain.Device, error) {
	var d domain.Device
	err := row.Scan(&d.ID, &d.TenantID, &d.Model, &d.SerialNumber, &d.Subsystem, &d.Location, &d.CreatedAt)
	if err != nil {
		return nil, err
	}
	return &d, nil
}

func (r *DeviceRepo) Insert(d *domain.Device) error {
	_, err := r.db.SQL.Exec(
		"INSERT INTO devices (`id`,`tenant_id`,`model`,`serial_number`,`subsystem`,`location`) VALUES (?,?,?,?,?,?)",
		d.ID, d.TenantID, d.Model, d.SerialNumber, d.Subsystem, d.Location)
	if err != nil {
		return errs.DB("写入设备失败", err)
	}
	return nil
}

func (r *DeviceRepo) FindByID(id, tenantID string) (*domain.Device, error) {
	row := r.db.SQL.QueryRow(
		"SELECT "+deviceColumns+" FROM devices WHERE `id`=? AND `tenant_id`=?", id, tenantID)
	d, err := scanDevice(row)
	if err != nil {
		return nil, err
	}
	return d, nil
}

func (r *DeviceRepo) List(tenantID string, limit, offset int) ([]*domain.Device, error) {
	rows, err := r.db.SQL.Query(
		"SELECT "+deviceColumns+" FROM devices WHERE `tenant_id`=? ORDER BY `created_at` DESC LIMIT ? OFFSET ?",
		tenantID, limit, offset)
	if err != nil {
		return nil, errs.DB("查询设备列表失败", err)
	}
	defer rows.Close()
	var list []*domain.Device
	for rows.Next() {
		d, err := scanDevice(rows)
		if err != nil {
			return nil, errs.DB("扫描设备行失败", err)
		}
		list = append(list, d)
	}
	return list, rows.Err()
}

// Update 更新设备资料（tenant_id 强制条件，返回受影响行数以区分「不存在」与「无变更」）。
func (r *DeviceRepo) Update(d *domain.Device) (int64, error) {
	res, err := r.db.SQL.Exec(
		"UPDATE devices SET `model`=?, `serial_number`=?, `subsystem`=?, `location`=? WHERE `id`=? AND `tenant_id`=?",
		d.Model, d.SerialNumber, d.Subsystem, d.Location, d.ID, d.TenantID)
	if err != nil {
		return 0, errs.DB("更新设备失败", err)
	}
	n, err := res.RowsAffected()
	if err != nil {
		return 0, errs.DB("读取更新结果失败", err)
	}
	return n, nil
}

// Delete 删除设备。维修记录通过 ON DELETE SET NULL 保留（不级联删除历史）。
func (r *DeviceRepo) Delete(id, tenantID string) (int64, error) {
	res, err := r.db.SQL.Exec("DELETE FROM devices WHERE `id`=? AND `tenant_id`=?", id, tenantID)
	if err != nil {
		return 0, errs.DB("删除设备失败", err)
	}
	n, err := res.RowsAffected()
	if err != nil {
		return 0, errs.DB("读取删除结果失败", err)
	}
	return n, nil
}

// Count 返回租户下的设备总数（分页 total 用）。
func (r *DeviceRepo) Count(tenantID string) (int, error) {
	var n int
	if err := r.db.SQL.QueryRow("SELECT COUNT(*) FROM devices WHERE `tenant_id`=?", tenantID).Scan(&n); err != nil {
		return 0, errs.DB("统计设备数量失败", err)
	}
	return n, nil
}

// ---------------------------------------------------------------------------
// FaultRecordRepo
// ---------------------------------------------------------------------------

type FaultRecordRepo struct{ db *DB }

func NewFaultRecordRepo(db *DB) *FaultRecordRepo { return &FaultRecordRepo{db: db} }

const faultColumns = "`id`, `tenant_id`, `device_id`, `fault_code`, `symptoms`, `diagnosis`, `solution`, `parts_used`, `engineer_id`, `status`, `is_quick_shared`, `created_at`"

// scanFaultRecord 读取维修记录行。
// diagnosis / solution / parts_used 在库中允许 NULL，扫描进非空类型会直接报错，
// 导致列表/详情接口 500，故统一以 NullString 承接。
func scanFaultRecord(row interface{ Scan(...any) error }) (*domain.FaultRecord, error) {
	var f domain.FaultRecord
	var deviceID, diagnosis, solution, partsUsed sql.NullString
	err := row.Scan(&f.ID, &f.TenantID, &deviceID, &f.FaultCode, &f.Symptoms, &diagnosis,
		&solution, &partsUsed, &f.EngineerID, &f.Status, &f.IsQuickShared, &f.CreatedAt)
	if err != nil {
		return nil, err
	}
	if deviceID.Valid {
		v := deviceID.String
		f.DeviceID = &v
	}
	f.Diagnosis = diagnosis.String
	f.Solution = solution.String
	f.PartsUsed = partsUsed.String
	return &f, nil
}

func (r *FaultRecordRepo) Insert(f *domain.FaultRecord) error {
	_, err := r.db.SQL.Exec(
		"INSERT INTO fault_records (`id`,`tenant_id`,`device_id`,`fault_code`,`symptoms`,`diagnosis`,`solution`,`parts_used`,`engineer_id`,`status`,`is_quick_shared`) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
		f.ID, f.TenantID, f.DeviceID, f.FaultCode, f.Symptoms, f.Diagnosis, f.Solution, f.PartsUsed, f.EngineerID, f.Status, f.IsQuickShared)
	if err != nil {
		return errs.DB("写入维修记录失败", err)
	}
	return nil
}

func (r *FaultRecordRepo) FindByID(id, tenantID string) (*domain.FaultRecord, error) {
	row := r.db.SQL.QueryRow(
		"SELECT "+faultColumns+" FROM fault_records WHERE `id`=? AND `tenant_id`=?", id, tenantID)
	f, err := scanFaultRecord(row)
	if err != nil {
		return nil, err
	}
	return f, nil
}

func (r *FaultRecordRepo) List(tenantID string, limit, offset int) ([]*domain.FaultRecord, error) {
	rows, err := r.db.SQL.Query(
		"SELECT "+faultColumns+" FROM fault_records WHERE `tenant_id`=? ORDER BY `created_at` DESC LIMIT ? OFFSET ?",
		tenantID, limit, offset)
	if err != nil {
		return nil, errs.DB("查询维修记录失败", err)
	}
	defer rows.Close()
	var list []*domain.FaultRecord
	for rows.Next() {
		f, err := scanFaultRecord(rows)
		if err != nil {
			return nil, errs.DB("扫描维修记录行失败", err)
		}
		list = append(list, f)
	}
	return list, rows.Err()
}

// Update 更新维修记录内容（tenant_id 强制条件）。
func (r *FaultRecordRepo) Update(f *domain.FaultRecord) (int64, error) {
	res, err := r.db.SQL.Exec(
		"UPDATE fault_records SET `device_id`=?, `fault_code`=?, `symptoms`=?, `diagnosis`=?, "+
			"`solution`=?, `parts_used`=?, `status`=? WHERE `id`=? AND `tenant_id`=?",
		f.DeviceID, f.FaultCode, f.Symptoms, f.Diagnosis, f.Solution, f.PartsUsed,
		f.Status, f.ID, f.TenantID)
	if err != nil {
		return 0, errs.DB("更新维修记录失败", err)
	}
	n, err := res.RowsAffected()
	if err != nil {
		return 0, errs.DB("读取更新结果失败", err)
	}
	return n, nil
}

// Delete 删除维修记录。interaction_logs 等审计类数据不随之外键级联，保持独立。
func (r *FaultRecordRepo) Delete(id, tenantID string) (int64, error) {
	res, err := r.db.SQL.Exec("DELETE FROM fault_records WHERE `id`=? AND `tenant_id`=?", id, tenantID)
	if err != nil {
		return 0, errs.DB("删除维修记录失败", err)
	}
	n, err := res.RowsAffected()
	if err != nil {
		return 0, errs.DB("读取删除结果失败", err)
	}
	return n, nil
}

// Count 返回租户下的维修记录总数（分页 total 用）。
func (r *FaultRecordRepo) Count(tenantID string) (int, error) {
	var n int
	if err := r.db.SQL.QueryRow("SELECT COUNT(*) FROM fault_records WHERE `tenant_id`=?", tenantID).Scan(&n); err != nil {
		return 0, errs.DB("统计维修记录数量失败", err)
	}
	return n, nil
}

// MarkQuickShared 标记记录已快速分享。
func (r *FaultRecordRepo) MarkQuickShared(id, tenantID string) error {
	_, err := r.db.SQL.Exec(
		"UPDATE fault_records SET `is_quick_shared`=1 WHERE `id`=? AND `tenant_id`=?", id, tenantID)
	if err != nil {
		return errs.DB("更新快速分享标记失败", err)
	}
	return nil
}

// ---------------------------------------------------------------------------
// HighRiskAuditRepo（只追加）
// ---------------------------------------------------------------------------

type HighRiskAuditRepo struct{ db *DB }

func NewHighRiskAuditRepo(db *DB) *HighRiskAuditRepo { return &HighRiskAuditRepo{db: db} }

const auditColumns = "`id`, `tenant_id`, `user_id`, `session_id`, `trace_id`, `risk_description`, `original_suggestion`, `user_comment`, `created_at`"

func (r *HighRiskAuditRepo) Insert(a *domain.HighRiskAudit) error {
	_, err := r.db.SQL.Exec(
		"INSERT INTO high_risk_audit (`id`,`tenant_id`,`user_id`,`session_id`,`trace_id`,`risk_description`,`original_suggestion`,`user_comment`) VALUES (?,?,?,?,?,?,?,?)",
		a.ID, a.TenantID, a.UserID, a.SessionID, a.TraceID, a.RiskDescription, a.OriginalSuggestion, a.UserComment)
	if err != nil {
		return errs.DB("写入高风险审计失败", err)
	}
	return nil
}

func (r *HighRiskAuditRepo) List(tenantID string, limit, offset int) ([]*domain.HighRiskAudit, error) {
	rows, err := r.db.SQL.Query(
		"SELECT "+auditColumns+" FROM high_risk_audit WHERE `tenant_id`=? ORDER BY `created_at` DESC LIMIT ? OFFSET ?",
		tenantID, limit, offset)
	if err != nil {
		return nil, errs.DB("查询审计日志失败", err)
	}
	defer rows.Close()
	list := make([]*domain.HighRiskAudit, 0)
	for rows.Next() {
		var a domain.HighRiskAudit
		var desc, suggestion, comment sql.NullString // 三列均可为 NULL
		if err := rows.Scan(&a.ID, &a.TenantID, &a.UserID, &a.SessionID, &a.TraceID,
			&desc, &suggestion, &comment, &a.CreatedAt); err != nil {
			return nil, errs.DB("扫描审计行失败", err)
		}
		a.RiskDescription = desc.String
		a.OriginalSuggestion = suggestion.String
		a.UserComment = comment.String
		list = append(list, &a)
	}
	return list, rows.Err()
}

// Count 返回租户下的审计记录总数（分页 total 用）。
func (r *HighRiskAuditRepo) Count(tenantID string) (int, error) {
	var n int
	err := r.db.SQL.QueryRow("SELECT COUNT(*) FROM high_risk_audit WHERE `tenant_id`=?", tenantID).Scan(&n)
	if err != nil {
		return 0, errs.DB("统计审计日志失败", err)
	}
	return n, nil
}

// ---------------------------------------------------------------------------
// InteractionLogRepo
// ---------------------------------------------------------------------------

type InteractionLogRepo struct{ db *DB }

func NewInteractionLogRepo(db *DB) *InteractionLogRepo { return &InteractionLogRepo{db: db} }

func (r *InteractionLogRepo) Insert(l *domain.InteractionLog) error {
	_, err := r.db.SQL.Exec(
		"INSERT INTO interaction_logs (`id`,`tenant_id`,`session_id`,`user_id`,`query`,`response`,`trace_id`,`feedback`) VALUES (?,?,?,?,?,?,?,?)",
		l.ID, l.TenantID, l.SessionID, l.UserID, l.Query, l.Response, l.TraceID, l.Feedback)
	if err != nil {
		return errs.DB("写入交互日志失败", err)
	}
	return nil
}

// ---------------------------------------------------------------------------
// CostRecordRepo（LLM 用量与费用，只追加）
// ---------------------------------------------------------------------------

type CostRecordRepo struct{ db *DB }

func NewCostRecordRepo(db *DB) *CostRecordRepo { return &CostRecordRepo{db: db} }

func (r *CostRecordRepo) Insert(c *domain.CostRecord) error {
	_, err := r.db.SQL.Exec(
		"INSERT INTO cost_records (`id`,`tenant_id`,`trace_id`,`model_name`,`tokens_prompt`,`tokens_completion`,`cost`) VALUES (?,?,?,?,?,?,?)",
		c.ID, c.TenantID, c.TraceID, c.ModelName, c.TokensPrompt, c.TokensCompletion, c.Cost)
	if err != nil {
		return errs.DB("写入用量记录失败", err)
	}
	return nil
}

// SumByTenant 汇总租户的累计用量（看板/成本核算用）。
func (r *CostRecordRepo) SumByTenant(tenantID string) (*domain.CostSummary, error) {
	var out domain.CostSummary
	err := r.db.SQL.QueryRow(
		"SELECT COUNT(*), COALESCE(SUM(`tokens_prompt`),0), COALESCE(SUM(`tokens_completion`),0), COALESCE(SUM(`cost`),0) "+
			"FROM cost_records WHERE `tenant_id`=?", tenantID).
		Scan(&out.Calls, &out.TokensPrompt, &out.TokensCompletion, &out.Cost)
	if err != nil {
		return nil, errs.DB("汇总用量记录失败", err)
	}
	return &out, nil
}

// ---------------------------------------------------------------------------
// 统计
// ---------------------------------------------------------------------------

type StatsRepo struct{ db *DB }

func NewStatsRepo(db *DB) *StatsRepo { return &StatsRepo{db: db} }

func (r *StatsRepo) Counts(tenantID string) (map[string]int64, error) {
	out := map[string]int64{}
	queries := map[string]string{
		"documents":       "SELECT COUNT(*) FROM documents WHERE `tenant_id`=?",
		"cases":           "SELECT COUNT(*) FROM documents WHERE `tenant_id`=? AND `doc_type` IN ('case','tmp_case')",
		"devices":         "SELECT COUNT(*) FROM devices WHERE `tenant_id`=?",
		"fault_records":   "SELECT COUNT(*) FROM fault_records WHERE `tenant_id`=?",
		"high_risk_audit": "SELECT COUNT(*) FROM high_risk_audit WHERE `tenant_id`=?",
		"quick_shared":    "SELECT COUNT(*) FROM fault_records WHERE `tenant_id`=? AND `is_quick_shared`=1",
	}
	for key, q := range queries {
		var n int64
		if err := r.db.SQL.QueryRow(q, tenantID).Scan(&n); err != nil {
			return nil, errs.DB("统计查询失败: "+key, err)
		}
		out[key] = n
	}
	return out, nil
}
