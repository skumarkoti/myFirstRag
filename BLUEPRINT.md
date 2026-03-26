# Production RAG Application Blueprint

## Cloud Recommendation: **AWS (Best Choice)**

| Cloud | Score | Reason |
|-------|-------|--------|
| **AWS** | ⭐⭐⭐⭐⭐ | Best-in-class EKS, S3, ElastiCache, managed Prometheus, mature ecosystem |
| GCP | ⭐⭐⭐⭐ | GKE is excellent, Vertex AI integration, good for ML-heavy workloads |
| Azure | ⭐⭐⭐ | AKS works, but higher complexity for this stack |

### Why AWS?
- **EKS** — Managed Kubernetes, auto-scales API pods via HPA
- **EFS** — ReadWriteMany NFS volumes (shared between API + Worker pods)
- **ElastiCache Redis** — Managed Redis for Celery (no ops overhead)
- **S3** — Cheap, reliable PDF archival storage
- **Amazon Managed Prometheus + Grafana** — Drop-in replacements, no self-hosting
- **ALB Ingress Controller** — Native load balancer with SSL termination

### Estimated AWS Cost (20-50 users)
| Component | Instance | $/month |
|-----------|----------|---------|
| EKS Control Plane | Managed | ~$75 |
| API pods (2-4x) | t3.large | ~$120 |
| Worker pods (1-2x) | m5.xlarge | ~$140 |
| ElastiCache Redis | cache.t3.micro | ~$15 |
| EFS (50GB) | Standard | ~$15 |
| ALB | - | ~$20 |
| **Total** | | **~$385/month** |

---

## Architecture Overview

```
                        ┌─────────────────────────────────────────┐
                        │            AWS / GCP / Azure             │
                        │                                          │
Users (20-50) ──HTTPS──►│  ALB / Ingress                          │
                        │       │                                  │
                        │  ┌────▼──────────────────────────────┐  │
                        │  │   RAG API (FastAPI + uvicorn)      │  │
                        │  │   HPA: 2 → 10 pods                 │  │
                        │  │   4 workers per pod                │  │
                        │  │   Async semaphore (50 concurrent)  │  │
                        │  └────┬──────────────┬────────────────┘  │
                        │       │              │                    │
                        │  ┌────▼────┐   ┌────▼──────────────────┐ │
                        │  │ ChromaDB│   │  Celery Workers (1-5) │ │
                        │  │  (EFS)  │   │  PDF ingestion async  │ │
                        │  └─────────┘   └────────────────────────┘ │
                        │                         │                  │
                        │                   ┌─────▼──────┐          │
                        │                   │   Redis     │          │
                        │                   │ (broker +   │          │
                        │                   │  results)   │          │
                        │                   └─────────────┘          │
                        │                                             │
                        │  ┌─────────────┐   ┌──────────────────┐   │
                        │  │  Prometheus  │──►│     Grafana       │   │
                        │  │  (metrics)  │   │  (dashboards)    │   │
                        │  └─────────────┘   └──────────────────┘   │
                        └─────────────────────────────────────────────┘
```

---

## Capacity: How It Handles 20-50 Concurrent Users

| Layer | Config | Capacity |
|-------|--------|----------|
| uvicorn workers | 4 per pod | 4 async event loops |
| asyncio semaphore | `MAX_CONCURRENT_QUERIES=50` | 50 in-flight queries |
| HPA min pods | 2 | 8 workers baseline |
| HPA max pods | 10 | 40 workers under load |
| Celery workers | 4 per pod, 1-5 pods | 20 concurrent ingests |

---

## PDF Scale: How It Handles 1000+ Pages

| Concern | Solution |
|---------|----------|
| Memory | Celery worker gets 8GB RAM limit |
| Chunking | `SentenceSplitter(chunk_size=1024, overlap=128)` |
| Non-blocking | PDF ingestion is fully async via Celery |
| Storage | EFS / ReadWriteMany PVC (scales to TBs) |
| Progress tracking | Poll `/api/v1/ingest/status/{job_id}` |

---

## Key Files

```
myFirstRag/
├── app/
│   ├── main.py                    ← FastAPI + Prometheus middleware
│   ├── api/routes/
│   │   ├── query.py               ← POST /api/v1/query
│   │   ├── ingest.py              ← POST /api/v1/ingest/upload
│   │   └── health.py              ← GET  /health/live|ready
│   ├── core/
│   │   ├── config.py              ← All settings via env vars
│   │   ├── rag_engine.py          ← Async RAG with semaphore
│   │   ├── pdf_processor.py       ← 1000+ page PDF pipeline
│   │   └── vector_store.py        ← ChromaDB singleton
│   └── monitoring/
│       ├── metrics.py             ← All Prometheus metrics
│       └── logging_config.py      ← Structured JSON logging
├── workers/
│   └── celery_app.py              ← Async PDF ingestion tasks
├── monitoring/
│   ├── prometheus.yml             ← Scrape config
│   ├── alerts.yml                 ← Alert rules
│   └── grafana/                   ← Auto-provisioned dashboard
├── k8s/
│   ├── deployment.yaml            ← API + Worker + Redis
│   ├── hpa.yaml                   ← Auto-scaling (2→10 pods)
│   ├── pvc.yaml                   ← ChromaDB + PDF volumes
│   ├── service.yaml               ← Services + ALB Ingress
│   └── configmap.yaml             ← Non-secret config
├── Dockerfile                     ← API image (multi-stage)
├── Dockerfile.worker              ← Celery worker image
└── docker-compose.yml             ← Local dev (all services)
```

---

## Quick Start (Local)

```bash
# 1. Copy and fill env
cp .env.example .env
# Set GROQ_API_KEY=your-key

# 2. Start all services
docker compose up --build

# 3. Upload a PDF
curl -X POST http://localhost:8000/api/v1/ingest/upload \
     -F "file=@your_document.pdf"
# Returns: {"job_id": "abc-123", "status": "queued"}

# 4. Poll status
curl http://localhost:8000/api/v1/ingest/status/abc-123

# 5. Query
curl -X POST http://localhost:8000/api/v1/query \
     -H "Content-Type: application/json" \
     -d '{"question": "What is the refund policy?"}'

# 6. View dashboards
#   Grafana:    http://localhost:3000  (admin/admin123)
#   Prometheus: http://localhost:9090
#   Flower:     http://localhost:5555
#   Metrics:    http://localhost:8000/metrics
```

---

## Kubernetes Deploy (AWS EKS)

```bash
# Create cluster (eksctl)
eksctl create cluster --name rag-cluster --region us-east-1 \
  --nodegroup-name workers --node-type m5.xlarge --nodes 3

# Build + push images
docker build -t your-ecr/rag-api:latest -f Dockerfile .
docker build -t your-ecr/rag-worker:latest -f Dockerfile.worker .
docker push your-ecr/rag-api:latest
docker push your-ecr/rag-worker:latest

# Update image refs in k8s/deployment.yaml, then:
kubectl apply -f k8s/namespace.yaml
kubectl apply -f k8s/configmap.yaml
kubectl apply -f k8s/secret.yaml        # Fill in real GROQ_API_KEY first
kubectl apply -f k8s/pvc.yaml
kubectl apply -f k8s/deployment.yaml
kubectl apply -f k8s/service.yaml
kubectl apply -f k8s/hpa.yaml

# Verify
kubectl get pods -n rag-app
kubectl get hpa -n rag-app
```

---

## Prometheus Metrics Exposed

| Metric | Type | Description |
|--------|------|-------------|
| `rag_http_requests_total` | Counter | HTTP requests by method/endpoint/status |
| `rag_http_request_duration_seconds` | Histogram | HTTP latency |
| `rag_active_connections` | Gauge | Live connections |
| `rag_query_requests_total` | Counter | RAG queries by status |
| `rag_query_duration_seconds` | Histogram | End-to-end query latency |
| `rag_vector_search_duration_seconds` | Histogram | ChromaDB search latency |
| `rag_pdf_ingest_total` | Counter | Ingestion jobs by status |
| `rag_pdf_pages_processed_total` | Counter | Total pages indexed |
| `rag_active_ingest_jobs` | Gauge | Running ingestion jobs |
| `rag_vector_store_documents_total` | Gauge | Docs in ChromaDB |
