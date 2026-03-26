"""Liveness, readiness, and deep-health endpoints for Kubernetes probes."""

import redis

from fastapi import APIRouter
from fastapi.responses import JSONResponse

from app.core.config import settings
from app.core.vector_store import get_chroma_client
from app.models.schemas import HealthResponse

router = APIRouter()


@router.get("/live")
async def liveness():
    """Kubernetes liveness probe — is the process alive?"""
    return {"status": "ok"}


@router.get("/ready")
async def readiness():
    """Kubernetes readiness probe — is the app ready to serve traffic?"""
    checks = {}

    # Vector store check
    try:
        client = get_chroma_client()
        client.heartbeat()
        checks["vector_store"] = "connected"
    except Exception as exc:
        checks["vector_store"] = f"error: {exc}"

    # Redis check
    try:
        r = redis.from_url(settings.REDIS_URL, socket_connect_timeout=2)
        r.ping()
        checks["redis"] = "connected"
    except Exception as exc:
        checks["redis"] = f"error: {exc}"

    all_ok = all("connected" in v for v in checks.values())
    status_code = 200 if all_ok else 503

    return JSONResponse(
        content=HealthResponse(
            status="ok" if all_ok else "degraded",
            version=settings.APP_VERSION,
            **checks,
        ).model_dump(),
        status_code=status_code,
    )


@router.get("")
async def health_summary():
    """Quick health summary — same as /ready but always 200."""
    return {"status": "ok", "version": settings.APP_VERSION}
