"""Pydantic request/response schemas."""

from typing import List, Optional
from pydantic import BaseModel, Field


# ── Query ─────────────────────────────────────────────────────────────────────
class QueryRequest(BaseModel):
    question: str = Field(..., min_length=3, max_length=2000, example="What is the refund policy?")
    top_k: Optional[int] = Field(None, ge=1, le=20, description="Override default similarity_top_k")


class SourceNode(BaseModel):
    file_name: str
    page_label: str
    score: Optional[float]
    excerpt: str


class QueryResponse(BaseModel):
    answer: str
    sources: List[SourceNode]
    duration_ms: float


# ── Ingestion ─────────────────────────────────────────────────────────────────
class IngestJobResponse(BaseModel):
    job_id: str
    file_name: str
    status: str       # queued | processing | done | error
    message: str


class IngestStatusResponse(BaseModel):
    job_id: str
    status: str
    result: Optional[dict] = None
    error: Optional[str] = None


# ── Health ────────────────────────────────────────────────────────────────────
class HealthResponse(BaseModel):
    status: str        # ok | degraded
    version: str
    vector_store: str  # connected | error
    redis: str         # connected | error
