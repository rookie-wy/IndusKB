"""集中配置：全部来自环境变量 / .env，禁止在代码中硬编码密钥或主机地址。"""
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # --- 应用 ---
    app_env: str = "development"  # development / staging / production
    log_level: str = "INFO"
    service_name: str = "induskb-agent"

    # --- 内部调用鉴权（Go 网关 → agent）---
    internal_token: str = ""  # production 必填；development 为空则不校验

    # --- 存储 ---
    chroma_host: str = "localhost"
    chroma_port: int = 8001
    redis_url: str = "redis://localhost:6379/0"
    data_dir: Path = Path("./data")  # 上传文件、本地索引等运行时数据根目录

    # --- LLM ---
    llm_model: str = "deepseek/deepseek-chat"
    llm_backup_models: str = ""  # 逗号分隔备用模型
    openai_api_key: str = ""
    deepseek_api_key: str = ""
    llm_temperature: float = 0.1
    llm_max_tokens: int = 1000
    llm_timeout_seconds: float = 60.0
    breaker_fail_max: int = 5
    breaker_reset_timeout: int = 60

    # --- 模型（本地推理）---
    embedding_model_path: str = "BAAI/bge-m3"
    embedding_device: str = "cpu"
    fallback_embedding_model: str = "all-MiniLM-L6-v2"
    reranker_model_path: str = "BAAI/bge-reranker-v2-m3"
    reranker_device: str = "cpu"
    hf_local_files_only: bool = False

    # --- 检索参数（继承 v2.2 语义）---
    rag_top_k: int = 30
    rerank_top_n: int = 10
    rerank_threshold: float = 0.4
    context_max_chars: int = 3000
    clarify_score_threshold: float = 0.6
    max_clarify_rounds: int = 3
    sparse_index_ttl_seconds: int = 600

    # --- 高风险词库（逗号分隔可覆盖默认词库）---
    high_risk_keywords: str = "短接,旁路,带电操作,拆卸安全装置,屏蔽报警"

    # --- 上传限制 ---
    max_upload_mb: int = 50

    @property
    def upload_dir(self) -> Path:
        return self.data_dir / "uploads"

    @property
    def backup_model_list(self) -> list[str]:
        return [m.strip() for m in self.llm_backup_models.split(",") if m.strip()]

    @property
    def risk_keywords(self) -> list[str]:
        return [k.strip() for k in self.high_risk_keywords.split(",") if k.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()


def reset_settings_cache() -> None:
    """测试用：修改环境变量后重建 Settings。"""
    get_settings.cache_clear()
