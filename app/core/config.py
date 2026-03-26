"""Central configuration — all values come from environment variables."""

from typing import List
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # ── App ───────────────────────────────────────────────────────────────────
    APP_VERSION: str = "1.0.0"
    ENV: str = "production"                  # development | staging | production
    ALLOWED_ORIGINS: List[str] = ["*"]

    # ── LLM / Embeddings ──────────────────────────────────────────────────────
    GROQ_API_KEY: str = "your-groq-api-key"
    LLM_MODEL: str = "llama-3.1-8b-instant"
    EMBED_MODEL: str = "BAAI/bge-small-en-v1.5"

    # ── Vector Store (ChromaDB) ───────────────────────────────────────────────
    CHROMA_DIR: str = "/data/chroma_db"
    CHROMA_COLLECTION: str = "pdf_collection"

    # ── PDF Storage ───────────────────────────────────────────────────────────
    PDF_UPLOAD_DIR: str = "/data/pdfs"
    MAX_PDF_SIZE_MB: int = 200               # per file
    CHUNK_SIZE: int = 1024                   # tokens per chunk
    CHUNK_OVERLAP: int = 128

    # ── Redis / Celery ────────────────────────────────────────────────────────
    REDIS_URL: str = "redis://redis:6379/0"
    CELERY_RESULT_BACKEND: str = "redis://redis:6379/1"

    # ── Query ─────────────────────────────────────────────────────────────────
    SIMILARITY_TOP_K: int = 5
    QUERY_TIMEOUT_SECONDS: int = 30

    # ── Concurrency ───────────────────────────────────────────────────────────
    # uvicorn --workers is set via Dockerfile CMD
    # These control internal async semaphores
    MAX_CONCURRENT_QUERIES: int = 50
    MAX_CONCURRENT_INGEST: int = 5


settings = Settings()
