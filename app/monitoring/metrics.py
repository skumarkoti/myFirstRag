"""Prometheus metrics definitions — all application-level counters, histograms, gauges."""

from prometheus_client import Counter, Gauge, Histogram

# ── HTTP ──────────────────────────────────────────────────────────────────────
HTTP_REQUESTS_TOTAL = Counter(
    "rag_http_requests_total",
    "Total HTTP requests",
    ["method", "endpoint", "status"],
)

HTTP_REQUEST_DURATION = Histogram(
    "rag_http_request_duration_seconds",
    "HTTP request latency",
    ["method", "endpoint"],
    buckets=[0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0, 30.0],
)

ACTIVE_CONNECTIONS = Gauge(
    "rag_active_connections",
    "Number of active HTTP connections",
)

# ── RAG Query ─────────────────────────────────────────────────────────────────
QUERY_REQUESTS_TOTAL = Counter(
    "rag_query_requests_total",
    "Total RAG query requests",
    ["status"],           # success | error | timeout
)

QUERY_DURATION = Histogram(
    "rag_query_duration_seconds",
    "End-to-end RAG query latency",
    buckets=[0.1, 0.5, 1.0, 2.5, 5.0, 10.0, 30.0],
)

LLM_TOKENS_USED = Counter(
    "rag_llm_tokens_total",
    "Total LLM tokens consumed",
    ["type"],             # prompt | completion
)

VECTOR_SEARCH_DURATION = Histogram(
    "rag_vector_search_duration_seconds",
    "ChromaDB similarity search latency",
    buckets=[0.01, 0.05, 0.1, 0.25, 0.5, 1.0],
)

# ── PDF Ingestion ─────────────────────────────────────────────────────────────
PDF_INGEST_TOTAL = Counter(
    "rag_pdf_ingest_total",
    "Total PDF ingestion jobs",
    ["status"],           # queued | success | error
)

PDF_PAGES_PROCESSED = Counter(
    "rag_pdf_pages_processed_total",
    "Total PDF pages processed",
)

PDF_INGEST_DURATION = Histogram(
    "rag_pdf_ingest_duration_seconds",
    "PDF ingestion pipeline latency",
    buckets=[1, 5, 10, 30, 60, 120, 300, 600],
)

ACTIVE_INGEST_JOBS = Gauge(
    "rag_active_ingest_jobs",
    "Currently running PDF ingestion jobs",
)

# ── Vector Store ──────────────────────────────────────────────────────────────
VECTOR_STORE_DOCUMENTS = Gauge(
    "rag_vector_store_documents_total",
    "Total documents in the vector store",
)
