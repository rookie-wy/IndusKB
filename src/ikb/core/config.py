from pydantic_settings import BaseSettings
from typing import List

class Settings(BaseSettings):
    APP_ENV: str = "development"
    DEBUG: bool = True
    SECRET_KEY: str = "change-me"
    DATABASE_URL: str = "mysql+pymysql://root:password@localhost:3306/industrial_kb?charset=utf8mb4"
    REDIS_URL: str = "redis://localhost:6379/0"
    CHROMA_HOST: str = "localhost"
    CHROMA_PORT: int = 8001
    OPENAI_API_KEY: str = "your-apikey"
    DEEPSEEK_API_KEY: str = "your-apikey"
    LITELLM_MODEL: str = "deepseek/deepseek-chat"
    LLM_BACKUP_MODELS: List[str] = ["deepseek/deepseek-chat"]
    EMBEDDING_DEVICE: str = "cpu"
    RERANKER_DEVICE: str = "cpu"
    MAX_UPLOAD_SIZE: int = 10 * 1024 * 1024
    LANGFUSE_PUBLIC_KEY: str = ""
    LANGFUSE_SECRET_KEY: str = ""
    LANGFUSE_HOST: str = "https://cloud.langfuse.com"
    JWT_SECRET_KEY: str = "change-me"
    JWT_ALGORITHM: str = "HS256"
    JWT_ACCESS_TOKEN_EXPIRE_MINUTES: int = 60

    class Config:
        env_file = ".env"

settings = Settings()