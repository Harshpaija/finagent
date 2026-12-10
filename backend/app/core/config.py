from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=("../.env", ".env"), env_file_encoding="utf-8", extra="ignore"
    )

    APP_NAME: str = "FinAgent"
    DATABASE_URL: str = "sqlite:///./finagent.db"

    QDRANT_URL: str = "http://localhost:6333"
    QDRANT_API_KEY: str | None = None
    QDRANT_COLLECTION: str = "finagent_chunks"

    LLM_PROVIDER: str = "ollama"  # openai | gemini | ollama
    LLM_MODEL: str = "llama3.1"
    OPENAI_API_KEY: str | None = None
    GEMINI_API_KEY: str | None = None
    OLLAMA_BASE_URL: str = "http://localhost:11434"
    LLM_TIMEOUT_SECONDS: float = 120.0

    EMBEDDING_PROVIDER: str = "huggingface"  # huggingface | openai
    EMBEDDING_MODEL: str = "BAAI/bge-small-en-v1.5"
    EMBEDDING_DIM: int = 384
    RERANKER_MODEL: str = "cross-encoder/ms-marco-MiniLM-L-6-v2"

    LANGFUSE_PUBLIC_KEY: str | None = None
    LANGFUSE_SECRET_KEY: str | None = None
    LANGFUSE_HOST: str = "http://localhost:3001"
    LANGFUSE_LOG_CONTENT: bool = False

    JWT_SECRET: str = "change-me-in-production"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 12

    CORS_ORIGINS: str = "http://localhost:3000"
    MAX_UPLOAD_MB: int = 50
    UPLOAD_DIR: str = "./uploads"
    RATE_LIMIT_PER_MINUTE: int = 120

    MAX_ITERATIONS: int = 3
    HYBRID_ALPHA: float = 0.6
    HYBRID_BETA: float = 0.4
    RETRIEVAL_TOP_K: int = 100
    RERANK_TOP_N: int = 8
    HISTORY_SUMMARY_THRESHOLD: int = 12

    TAVILY_API_KEY: str | None = None

    @property
    def cors_origins_list(self) -> list[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
