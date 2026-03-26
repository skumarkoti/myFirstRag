"""ChromaDB vector store — singleton pattern, thread-safe."""

import threading

import chromadb
from llama_index.vector_stores.chroma import ChromaVectorStore
from llama_index.core import StorageContext

from app.core.config import settings
from app.monitoring.logging_config import get_logger
from app.monitoring.metrics import VECTOR_STORE_DOCUMENTS

logger = get_logger(__name__)
_lock = threading.Lock()
_chroma_client = None
_vector_store = None


def get_chroma_client() -> chromadb.PersistentClient:
    global _chroma_client
    if _chroma_client is None:
        with _lock:
            if _chroma_client is None:
                logger.info("chroma_init", path=settings.CHROMA_DIR)
                _chroma_client = chromadb.PersistentClient(path=settings.CHROMA_DIR)
    return _chroma_client


def get_vector_store() -> ChromaVectorStore:
    global _vector_store
    if _vector_store is None:
        with _lock:
            if _vector_store is None:
                client = get_chroma_client()
                collection = client.get_or_create_collection(
                    settings.CHROMA_COLLECTION
                )
                _vector_store = ChromaVectorStore(chroma_collection=collection)
                _refresh_doc_count(collection)
    return _vector_store


def get_storage_context() -> StorageContext:
    return StorageContext.from_defaults(vector_store=get_vector_store())


def _refresh_doc_count(collection) -> None:
    try:
        count = collection.count()
        VECTOR_STORE_DOCUMENTS.set(count)
        logger.info("vector_store_doc_count", count=count)
    except Exception:
        pass
