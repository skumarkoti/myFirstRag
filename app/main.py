"""
Production RAG Application — FastAPI Entry Point
Handles 20-50 concurrent users | 1000+ page PDFs | Prometheus + Grafana + Logging
"""

import time
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from prometheus_client import make_asgi_app

from app.api.routes import health, ingest, query
from app.core.config import settings
from app.core.vector_store import get_vector_store
from app.monitoring.logging_config import get_logger, setup_logging
from app.monitoring.metrics import (
    HTTP_REQUEST_DURATION,
    HTTP_REQUESTS_TOTAL,
    ACTIVE_CONNECTIONS,
)

setup_logging()
logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup / shutdown lifecycle."""
    logger.info("rag_startup", version=settings.APP_VERSION, env=settings.ENV)
    # Warm up vector store connection
    get_vector_store()
    logger.info("vector_store_ready")
    yield
    logger.info("rag_shutdown")


app = FastAPI(
    title="Production RAG API",
    version=settings.APP_VERSION,
    description="RAG application — 20-50 users, 1000+ page PDFs, Prometheus metrics",
    lifespan=lifespan,
)

# ── CORS ──────────────────────────────────────────────────────────────────────
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ── Request tracing + Prometheus middleware ────────────────────────────────────
@app.middleware("http")
async def observability_middleware(request: Request, call_next):
    request_id = str(uuid.uuid4())
    request.state.request_id = request_id
    ACTIVE_CONNECTIONS.inc()
    start = time.perf_counter()
    try:
        response = await call_next(request)
        duration = time.perf_counter() - start
        HTTP_REQUESTS_TOTAL.labels(
            method=request.method,
            endpoint=request.url.path,
            status=response.status_code,
        ).inc()
        HTTP_REQUEST_DURATION.labels(
            method=request.method,
            endpoint=request.url.path,
        ).observe(duration)
        response.headers["X-Request-ID"] = request_id
        logger.info(
            "http_request",
            method=request.method,
            path=request.url.path,
            status=response.status_code,
            duration_ms=round(duration * 1000, 2),
            request_id=request_id,
        )
        return response
    except Exception as exc:
        duration = time.perf_counter() - start
        logger.error(
            "http_error",
            method=request.method,
            path=request.url.path,
            error=str(exc),
            duration_ms=round(duration * 1000, 2),
            request_id=request_id,
        )
        return JSONResponse(
            {"detail": "Internal server error", "request_id": request_id},
            status_code=500,
        )
    finally:
        ACTIVE_CONNECTIONS.dec()


# ── Routers ───────────────────────────────────────────────────────────────────
app.include_router(health.router, prefix="/health", tags=["Health"])
app.include_router(ingest.router, prefix="/api/v1/ingest", tags=["Ingestion"])
app.include_router(query.router, prefix="/api/v1/query", tags=["Query"])

# ── Prometheus metrics endpoint (/metrics) ────────────────────────────────────
metrics_app = make_asgi_app()
app.mount("/metrics", metrics_app)
