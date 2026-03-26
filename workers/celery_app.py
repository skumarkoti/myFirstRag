"""
Celery worker — async PDF ingestion pipeline.
Handles large PDFs (1000+ pages) without blocking the API.

Start worker:
    celery -A workers.celery_app worker --loglevel=info --concurrency=4
"""

import time

from celery import Celery
from celery.utils.log import get_task_logger

from app.core.config import settings
from app.monitoring.metrics import (
    ACTIVE_INGEST_JOBS,
    PDF_INGEST_TOTAL,
)

logger = get_task_logger(__name__)

celery_app = Celery(
    "rag_worker",
    broker=settings.REDIS_URL,
    backend=settings.CELERY_RESULT_BACKEND,
)

celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    result_expires=3600,            # Results kept for 1 hour
    task_track_started=True,
    worker_prefetch_multiplier=1,   # Fair scheduling for large tasks
    task_acks_late=True,            # Re-queue on worker crash
    task_reject_on_worker_lost=True,
    # Rate limit: max 5 concurrent ingest jobs per worker
    task_annotations={
        "workers.celery_app.ingest_pdf_task": {
            "rate_limit": f"{settings.MAX_CONCURRENT_INGEST}/m"
        }
    },
)


@celery_app.task(
    bind=True,
    name="workers.celery_app.ingest_pdf_task",
    max_retries=3,
    default_retry_delay=30,
    soft_time_limit=600,    # 10 min soft limit
    time_limit=660,         # 11 min hard limit
)
def ingest_pdf_task(self, file_path: str, job_id: str) -> dict:
    """
    Celery task: ingest a PDF file into the vector store.

    Retries up to 3 times on transient errors.
    Progress is tracked via Celery's state API.
    """
    ACTIVE_INGEST_JOBS.inc()
    try:
        logger.info(f"[{job_id}] Starting PDF ingestion: {file_path}")
        self.update_state(
            state="STARTED",
            meta={"job_id": job_id, "file": file_path, "progress": "loading"},
        )

        # Import here to avoid circular import at module load
        from app.core.pdf_processor import ingest_pdf

        result = ingest_pdf(file_path, job_id)

        PDF_INGEST_TOTAL.labels(status="success").inc()
        logger.info(f"[{job_id}] Ingestion complete: {result}")
        return result

    except Exception as exc:
        PDF_INGEST_TOTAL.labels(status="error").inc()
        logger.error(f"[{job_id}] Ingestion failed: {exc}")
        try:
            raise self.retry(exc=exc)
        except self.MaxRetriesExceededError:
            logger.error(f"[{job_id}] Max retries exceeded")
            raise
    finally:
        ACTIVE_INGEST_JOBS.dec()
