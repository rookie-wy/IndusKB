-- IndusKB v3.0 业务库结构（MySQL 8，幂等执行）
-- 相比 v2.2：全表统一 created_at、tenant_id 索引、users 增加认证字段、documents 增加 chunks_count、新增 diagnostic_sessions 由 Redis 承载（不入库）。

CREATE TABLE IF NOT EXISTS users (
    id CHAR(36) PRIMARY KEY,
    tenant_id VARCHAR(32) NOT NULL,
    username VARCHAR(64) NOT NULL,
    password_hash VARCHAR(128) NOT NULL,
    role VARCHAR(20) NOT NULL DEFAULT 'engineer' CHECK (role IN ('engineer','expert','admin')),
    status VARCHAR(20) NOT NULL DEFAULT 'active',
    created_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
    UNIQUE KEY uk_users_username (username),
    KEY idx_users_tenant (tenant_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS devices (
    id CHAR(36) PRIMARY KEY,
    tenant_id VARCHAR(32) NOT NULL,
    model VARCHAR(100) NOT NULL,
    serial_number VARCHAR(100) NOT NULL DEFAULT '',
    subsystem VARCHAR(100) NOT NULL DEFAULT '',
    location VARCHAR(255) NOT NULL DEFAULT '',
    created_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
    KEY idx_devices_tenant (tenant_id),
    KEY idx_devices_model (model)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS fault_records (
    id CHAR(36) PRIMARY KEY,
    tenant_id VARCHAR(32) NOT NULL,
    device_id CHAR(36) NULL,
    fault_code VARCHAR(50) NOT NULL DEFAULT '',
    symptoms TEXT NOT NULL,
    diagnosis TEXT NULL,
    solution TEXT NULL,
    parts_used JSON NULL,
    engineer_id VARCHAR(64) NOT NULL DEFAULT '',
    status VARCHAR(20) NOT NULL DEFAULT 'open',
    is_quick_shared TINYINT(1) NOT NULL DEFAULT 0,
    created_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
    KEY idx_fault_tenant (tenant_id),
    KEY idx_fault_device (device_id),
    KEY idx_fault_code (fault_code),
    CONSTRAINT fk_fault_device FOREIGN KEY (device_id) REFERENCES devices(id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS documents (
    id CHAR(36) PRIMARY KEY,
    tenant_id VARCHAR(32) NOT NULL,
    title VARCHAR(255) NOT NULL,
    file_url TEXT NULL,
    doc_type VARCHAR(20) NOT NULL DEFAULT 'manual' CHECK (doc_type IN ('manual','case','tmp_case')),
    status VARCHAR(20) NOT NULL DEFAULT 'processing' CHECK (status IN ('processing','active','failed')),
    chunks_count INT NOT NULL DEFAULT 0,
    version INT NOT NULL DEFAULT 1,
    content_hash VARCHAR(64) NOT NULL DEFAULT '',
    created_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
    KEY idx_documents_tenant (tenant_id),
    KEY idx_documents_type (tenant_id, doc_type),
    UNIQUE KEY uk_documents_hash (tenant_id, content_hash)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS knowledge_triplets (
    id CHAR(36) PRIMARY KEY,
    tenant_id VARCHAR(32) NOT NULL,
    symptom TEXT NOT NULL,
    root_cause TEXT NOT NULL,
    solution TEXT NOT NULL,
    confidence DOUBLE NOT NULL DEFAULT 0.5,
    source_doc_id CHAR(36) NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'pending_review',
    created_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
    KEY idx_triplets_tenant (tenant_id),
    CONSTRAINT fk_triplets_doc FOREIGN KEY (source_doc_id) REFERENCES documents(id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS high_risk_audit (
    id CHAR(36) PRIMARY KEY,
    tenant_id VARCHAR(32) NOT NULL,
    user_id VARCHAR(64) NOT NULL DEFAULT '',
    session_id VARCHAR(64) NOT NULL DEFAULT '',
    trace_id VARCHAR(64) NOT NULL DEFAULT '',
    risk_description TEXT NULL,
    original_suggestion TEXT NULL,
    user_comment TEXT NULL,
    created_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
    KEY idx_audit_tenant (tenant_id),
    KEY idx_audit_session (session_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS interaction_logs (
    id CHAR(36) PRIMARY KEY,
    tenant_id VARCHAR(32) NOT NULL,
    session_id VARCHAR(64) NOT NULL DEFAULT '',
    user_id VARCHAR(64) NOT NULL DEFAULT '',
    query TEXT NOT NULL,
    response JSON NULL,
    trace_id VARCHAR(64) NOT NULL DEFAULT '',
    feedback VARCHAR(10) NOT NULL DEFAULT '',
    created_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
    KEY idx_interactions_tenant (tenant_id),
    KEY idx_interactions_session (session_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS cost_records (
    id CHAR(36) PRIMARY KEY,
    tenant_id VARCHAR(32) NOT NULL,
    trace_id VARCHAR(64) NOT NULL DEFAULT '',
    model_name VARCHAR(50) NOT NULL DEFAULT '',
    tokens_prompt INT NOT NULL DEFAULT 0,
    tokens_completion INT NOT NULL DEFAULT 0,
    cost DOUBLE NOT NULL DEFAULT 0,
    created_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
    KEY idx_cost_tenant (tenant_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
