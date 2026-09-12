"""常量与默认词库（词库可通过 HIGH_RISK_KEYWORDS 环境变量覆盖）。"""

VECTOR_COLLECTION = "knowledge_chunks"
VECTOR_SPACE = "cosine"
VECTOR_DIM = 1024  # BGE-M3 dense 向量维度

METADATA_FIELDS = ["tenant_id", "document_id", "chunk_type", "language", "page_number", "weight"]

CHUNK_SIZE = 512
CHUNK_OVERLAP = 64
CHUNK_SEPARATORS = ["\n\n", "\n", "。", ".", " ", ""]

RRF_K = 60

DEFAULT_RISK_KEYWORDS = ["短接", "旁路", "带电操作", "拆卸安全装置", "屏蔽报警"]

# Redis key 模板（Go 与 agent 共用的命名约定）
RISK_PENDING_PREFIX = "risk:pending:"
QUICK_SHARE_VIEWS_PREFIX = "quick_share:views:"
QUICK_SHARE_VIEW_TTL = 86400        # 24h
QUICK_SHARE_REVIEW_THRESHOLD = 5    # 24h 内被查看 ≥5 次触发审核通知
