"""PDF ingestion endpoints — upload triggers async Celery task."""

import os
import uuid
from pathlib import Path

from fastapi import APIRouter, File, HTTPException, UploadFile

from app.core.config import settings
from app.models.schemas import IngestJobResponse, IngestStatusResponse
from app.monitoring.logging_config import get_logger
from app.monitoring.metrics import PDF_INGEST_TOTAL

router = APIRouter()
logger = get_logger(__name__)


@router.post("/upload", response_model=IngestJobResponse)
async def upload_pdf(file: UploadFile = File(...)):
    """
    Upload a PDF and queue it for background ingestion.

    - Validates file type and size
    - Saves to shared /data/pdfs volume
    - Dispatches Celery task (returns job_id immediately)
    """
    if not file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF files are accepted")

    # Read into memory to check size (streaming for large files)
    content = await file.read()
    size_mb = len(content) / (1024 * 1024)
    if size_mb > settings.MAX_PDF_SIZE_MB:
        raise HTTPException(
            status_code=413,
            detail=f"File exceeds {settings.MAX_PDF_SIZE_MB} MB limit ({size_mb:.1f} MB)",
        )

    job_id = str(uuid.uuid4())
    dest = Path(settings.PDF_UPLOAD_DIR) / f"{job_id}_{file.filename}"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(content)

    logger.info(
        "pdf_upload_received",
        job_id=job_id,
        file=file.filename,
        size_mb=round(size_mb, 2),
    )

    # Dispatch to Celery
    try:
        from workers.celery_app import ingest_pdf_task  # lazy import

        ingest_pdf_task.apply_async(
            args=[str(dest), job_id],
            task_id=job_id,
        )
        PDF_INGEST_TOTAL.labels(status="queued").inc()
    except Exception as exc:
        logger.error("celery_dispatch_error", error=str(exc))
        # Fallback: run synchronously (development mode)
        from app.core.pdf_processor import ingest_pdf
        ingest_pdf(str(dest), job_id)
        PDF_INGEST_TOTAL.labels(status="queued").inc()

    return IngestJobResponse(
        job_id=job_id,
        file_name=file.filename,
        status="queued",
        message="PDF queued for ingestion. Poll /status/{job_id} for progress.",
    )


@router.get("/status/{job_id}", response_model=IngestStatusResponse)
async def ingest_status(job_id: str):
    """Poll Celery task status for a given job_id."""
    try:
        from workers.celery_app import celery_app

        result = celery_app.AsyncResult(job_id)
        state_map = {
            "PENDING": "queued",
            "STARTED": "processing",
            "SUCCESS": "done",
            "FAILURE": "error",
            "RETRY": "processing",
        }
        return IngestStatusResponse(
            job_id=job_id,
            status=state_map.get(result.state, result.state.lower()),
            result=result.result if result.state == "SUCCESS" else None,
            error=str(result.result) if result.state == "FAILURE" else None,
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))
