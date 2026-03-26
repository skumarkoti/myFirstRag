"""Query endpoint — async RAG with timeout guard."""

import asyncio

from fastapi import APIRouter, HTTPException, Request

from app.core.rag_engine import query_rag
from app.core.config import settings
from app.models.schemas import QueryRequest, QueryResponse, SourceNode
from app.monitoring.logging_config import get_logger

router = APIRouter()
logger = get_logger(__name__)


@router.post("", response_model=QueryResponse)
async def query_documents(body: QueryRequest, request: Request):
    """
    Query the RAG index.

    - Backed by ChromaDB similarity search
    - LLM answer generation via Groq
    - Semaphore-limited to MAX_CONCURRENT_QUERIES
    """
    logger.info(
        "query_received",
        request_id=getattr(request.state, "request_id", ""),
        question_len=len(body.question),
    )
    try:
        result = await query_rag(body.question)
        return QueryResponse(
            answer=result["answer"],
            sources=[SourceNode(**s) for s in result["sources"]],
            duration_ms=result["duration_ms"],
        )
    except asyncio.TimeoutError:
        raise HTTPException(
            status_code=504,
            detail=f"Query timed out after {settings.QUERY_TIMEOUT_SECONDS}s",
        )
    except Exception as exc:
        logger.error("query_endpoint_error", error=str(exc))
        raise HTTPException(status_code=500, detail=str(exc))
