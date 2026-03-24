import os
import chromadb
from llama_index.core import VectorStoreIndex, SimpleDirectoryReader, Settings, StorageContext
from llama_index.core.schema import TextNode
from llama_index.llms.groq import Groq
from llama_index.embeddings.huggingface import HuggingFaceEmbedding
from llama_index.vector_stores.chroma import ChromaVectorStore

# --- Configuration ---
GROQ_API_KEY  = os.environ.get("GROQ_API_KEY", "your-groq-api-key-here")
PDF_DIR       = "./pdfs"          # folder containing your PDF file(s)
CHROMA_DIR    = "./chroma_db"     # persistent ChromaDB storage
COLLECTION    = "pdf_collection"
EMBED_MODEL   = "BAAI/bge-small-en-v1.5"
LLM_MODEL     = "llama-3.1-8b-instant"

# --- Setup LLM and Embeddings ---
Settings.llm         = Groq(model=LLM_MODEL, api_key=GROQ_API_KEY)
Settings.embed_model = HuggingFaceEmbedding(model_name=EMBED_MODEL)

# --- ChromaDB persistent client ---
chroma_client     = chromadb.PersistentClient(path=CHROMA_DIR)
chroma_collection = chroma_client.get_or_create_collection(COLLECTION)
vector_store      = ChromaVectorStore(chroma_collection=chroma_collection)
storage_context   = StorageContext.from_defaults(vector_store=vector_store)

# --- Load PDF(s) with metadata ---
print(f"Loading PDFs from '{PDF_DIR}' ...")
documents = SimpleDirectoryReader(
    PDF_DIR,
    required_exts=[".pdf"],
    file_metadata=lambda path: {          # extra metadata per file
        "file_name":      os.path.basename(path),
        "file_path":      path,
        "creation_date":  os.path.getctime(path),
        "last_modified":  os.path.getmtime(path),
        "file_size_kb":   round(os.path.getsize(path) / 1024, 2),
    },
).load_data()

# Attach approximate line-number to each chunk based on newline count
for doc in documents:
    lines = doc.text.split("\n")
    doc.metadata["line_count"] = len(lines)
    doc.metadata["first_line"] = (lines[0][:80] if lines else "")

print(f"Loaded {len(documents)} chunk(s) from PDF(s).")

# --- Build / reuse index in ChromaDB ---
print("Building vector index in ChromaDB ...")
index = VectorStoreIndex.from_documents(
    documents,
    storage_context=storage_context,
    show_progress=True,
)

# --- Query engine (return source nodes for metadata display) ---
query_engine = index.as_query_engine(similarity_top_k=3)

def print_metadata(response):
    """Print answer followed by source metadata."""
    print(f"\nAnswer:\n{response}\n")
    print("─" * 60)
    print("Sources:")
    for i, node in enumerate(response.source_nodes, 1):
        m = node.node.metadata
        print(
            f"  [{i}] File      : {m.get('file_name', 'N/A')}\n"
            f"      Page      : {m.get('page_label', 'N/A')}\n"
            f"      Lines     : {m.get('line_count', 'N/A')} lines in chunk\n"
            f"      First line: {m.get('first_line', '')}\n"
            f"      Created   : {m.get('creation_date', 'N/A')}\n"
            f"      Modified  : {m.get('last_modified', 'N/A')}\n"
            f"      Size      : {m.get('file_size_kb', 'N/A')} KB\n"
            f"      Score     : {node.score:.4f}\n"
        )
    print("─" * 60)

# --- Interactive Search Loop ---
print("\nPDF search ready (ChromaDB). Type 'quit' to exit.\n")
while True:
    question = input("Ask a question about the PDF: ").strip()
    if question.lower() in ("quit", "exit", "q"):
        print("Bye!")
        break
    if not question:
        continue
    response = query_engine.query(question)
    print_metadata(response)
