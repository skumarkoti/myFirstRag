"""
RAG query engine — async-safe, semaphore-limited, fully instrumented.
Supports 20-50 concurrent users via asyncio semaphore + uvicorn workers.
"""

import asyncio
import time

from llama_index.core import VectorStoreIndex, Settings
from llama_index.llms.groq import Groq
from llama_index.embeddings.huggingface import HuggingFaceEmbedding

from app.core.config import settings
from app.core.vector_store import get_storage_context, get_vector_store
from app.monitoring.logging_config import get_logger
from app.monitoring.metrics import (
    QUERY_DURATION,
    QUERY_REQUESTS_TOTAL,
    VECTOR_SEARCH_DURATION,
)

logger = get_logger(__name__)

# ── LLM + Embedding setup (done once at module load) ─────────────────────────
Settings.llm = Groq(model=settings.LLM_MODEL, api_key=settings.GROQ_API_KEY)
Settings.embed_model = HuggingFaceEmbedding(model_name=settings.EMBED_MODEL)

# Limit simultaneous LLM calls — prevents rate-limit hammering
_query_semaphore = asyncio.Semaphore(settings.MAX_CONCURRENT_QUERIES)


def _build_query_engine():
    """Build query engine from the persisted vector store."""
    storage_context = get_storage_context()
    index = VectorStoreIndex.from_vector_store(
        vector_store=get_vector_store(),
        storage_context=storage_context,
    )
    return index.as_query_engine(
        similarity_top_k=settings.SIMILARITY_TOP_K,
        streaming=False,
    )


async def query_rag(question: str) -> dict:
    """
    Execute a RAG query asynchronously.
    Returns: {answer, sources, duration_ms}
    """
    async with _query_semaphore:
        start = time.perf_counter()
        try:
            # Vector search is CPU-bound — run in thread pool
            t_search = time.perf_counter()
            loop = asyncio.get_event_loop()
            engine = await loop.run_in_executor(None, _build_query_engine)
            response = await asyncio.wait_for(
                loop.run_in_executor(None, engine.query, question),
                timeout=settings.QUERY_TIMEOUT_SECONDS,
            )
            search_dur = time.perf_counter() - t_search
            VECTOR_SEARCH_DURATION.observe(search_dur)

            duration = time.perf_counter() - start
            QUERY_DURATION.observe(duration)
            QUERY_REQUESTS_TOTAL.labels(status="success").inc()

            sources = []
            for node in response.source_nodes:
                m = node.node.metadata
                sources.append(
                    {
                        "file_name": m.get("file_name", "N/A"),
                        "page_label": m.get("page_label", "N/A"),
                        "score": round(node.score, 4) if node.score else None,
                        "excerpt": node.node.text[:200],
                    }
                )

            logger.info(
                "rag_query_success",
                question_len=len(question),
                sources=len(sources),
                duration_ms=round(duration * 1000, 2),
            )
            return {
                "answer": str(response),
                "sources": sources,
                "duration_ms": round(duration * 1000, 2),
            }

        except asyncio.TimeoutError:
            QUERY_REQUESTS_TOTAL.labels(status="timeout").inc()
            logger.warning("rag_query_timeout", question_len=len(question))
            raise

        except Exception as exc:
            QUERY_REQUESTS_TOTAL.labels(status="error").inc()
            logger.error("rag_query_error", error=str(exc))
            raise
