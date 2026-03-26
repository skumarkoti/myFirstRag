"""
PDF processing pipeline — handles 1000+ page PDFs via chunked streaming.
Called by Celery workers for async ingestion.
"""

import os
import time
from pathlib import Path

from llama_index.core import VectorStoreIndex, SimpleDirectoryReader, Settings
from llama_index.core.node_parser import SentenceSplitter

from app.core.config import settings
from app.core.vector_store import get_storage_context, get_chroma_client
from app.monitoring.logging_config import get_logger
from app.monitoring.metrics import (
    PDF_PAGES_PROCESSED,
    PDF_INGEST_DURATION,
    VECTOR_STORE_DOCUMENTS,
)

logger = get_logger(__name__)


def ingest_pdf(file_path: str, job_id: str) -> dict:
    """
    Ingest a single PDF file into ChromaDB.
    Designed to run inside a Celery worker.

    Returns: {pages, chunks, duration_ms}
    """
    path = Path(file_path)
    if not path.exists():
        raise FileNotFoundError(f"PDF not found: {file_path}")

    file_size_mb = path.stat().st_size / (1024 * 1024)
    logger.info(
        "pdf_ingest_start",
        job_id=job_id,
        file=path.name,
        size_mb=round(file_size_mb, 2),
    )

    start = time.perf_counter()

    # ── Load document ─────────────────────────────────────────────────────────
    documents = SimpleDirectoryReader(
        input_files=[str(path)],
        required_exts=[".pdf"],
        file_metadata=lambda p: {
            "file_name": os.path.basename(p),
            "file_path": p,
            "job_id": job_id,
            "file_size_mb": round(file_size_mb, 2),
        },
    ).load_data()

    # Track page count
    pages = len(set(d.metadata.get("page_label", "0") for d in documents))
    PDF_PAGES_PROCESSED.inc(pages)

    # ── Chunking — sentence-aware, respects token limits ─────────────────────
    splitter = SentenceSplitter(
        chunk_size=settings.CHUNK_SIZE,
        chunk_overlap=settings.CHUNK_OVERLAP,
    )
    nodes = splitter.get_nodes_from_documents(documents, show_progress=False)

    # ── Index into ChromaDB ───────────────────────────────────────────────────
    storage_context = get_storage_context()
    VectorStoreIndex(
        nodes=nodes,
        storage_context=storage_context,
        show_progress=False,
    )

    # Update document count metric
    try:
        client = get_chroma_client()
        col = client.get_or_create_collection(settings.CHROMA_COLLECTION)
        VECTOR_STORE_DOCUMENTS.set(col.count())
    except Exception:
        pass

    duration = time.perf_counter() - start
    PDF_INGEST_DURATION.observe(duration)

    logger.info(
        "pdf_ingest_complete",
        job_id=job_id,
        file=path.name,
        pages=pages,
        chunks=len(nodes),
        duration_ms=round(duration * 1000, 2),
    )

    return {
        "file": path.name,
        "pages": pages,
        "chunks": len(nodes),
        "duration_ms": round(duration * 1000, 2),
    }
