CREATE TABLE users (
    id CHAR(36) PRIMARY KEY,
    tenant_id VARCHAR(32) NOT NULL,
    username VARCHAR(100),
    password_hash VARCHAR(255),
    role VARCHAR(20) CHECK (role IN ('engineer','expert','admin')),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE devices (
    id CHAR(36) PRIMARY KEY,
    tenant_id VARCHAR(32) NOT NULL,
    model VARCHAR(100),
    serial_number VARCHAR(100),
    subsystem VARCHAR(100),
    location VARCHAR(255),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE fault_records (
    id CHAR(36) PRIMARY KEY,
    tenant_id VARCHAR(32) NOT NULL,
    device_id CHAR(36),
    fault_code VARCHAR(50),
    symptoms TEXT,
    diagnosis TEXT,
    solution TEXT,
    parts_used JSON,
    engineer_id VARCHAR(32),
    status VARCHAR(20),
    is_quick_shared BOOLEAN DEFAULT false,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (device_id) REFERENCES devices(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE documents (
    id CHAR(36) PRIMARY KEY,
    tenant_id VARCHAR(32) NOT NULL,
    title VARCHAR(255),
    file_url TEXT,
    doc_type VARCHAR(20) CHECK (doc_type IN ('manual','case','tmp_case')),
    status VARCHAR(20) DEFAULT 'active',
    version INTEGER DEFAULT 1,
    content_hash VARCHAR(64),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE knowledge_triplets (
    id CHAR(36) PRIMARY KEY,
    tenant_id VARCHAR(32) NOT NULL,
    symptom TEXT,
    root_cause TEXT,
    solution TEXT,
    confidence FLOAT,
    source_doc_id CHAR(36),
    status VARCHAR(20) DEFAULT 'pending_review',
    FOREIGN KEY (source_doc_id) REFERENCES documents(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE high_risk_audit (
    id CHAR(36) PRIMARY KEY,
    tenant_id VARCHAR(32) NOT NULL,
    user_id VARCHAR(32),
    session_id VARCHAR(64),
    trace_id VARCHAR(64),
    risk_description TEXT,
    original_suggestion TEXT,
    user_comment TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE interaction_logs (
    id CHAR(36) PRIMARY KEY,
    tenant_id VARCHAR(32) NOT NULL,
    session_id VARCHAR(64),
    user_id VARCHAR(32),
    query TEXT,
    response JSON,
    trace_id VARCHAR(64),
    feedback VARCHAR(10),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE cost_records (
    id CHAR(36) PRIMARY KEY,
    tenant_id VARCHAR(32) NOT NULL,
    trace_id VARCHAR(64),
    model_name VARCHAR(50),
    tokens_prompt INT,
    tokens_completion INT,
    cost FLOAT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;