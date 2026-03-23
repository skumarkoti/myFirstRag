import os
from llama_index.core import VectorStoreIndex, SimpleDirectoryReader, Settings
from llama_index.llms.groq import Groq
from llama_index.embeddings.huggingface import HuggingFaceEmbedding

# --- Configuration ---
GROQ_API_KEY = os.environ.get("GROQ_API_KEY", "your-groq-api-key-here")
PDF_DIR = "./pdfs"          # folder containing your PDF file(s)
EMBED_MODEL = "BAAI/bge-small-en-v1.5"
LLM_MODEL = "llama-3.1-8b-instant"

# --- Setup LLM and Embeddings ---
Settings.llm = Groq(model=LLM_MODEL, api_key=GROQ_API_KEY)
Settings.embed_model = HuggingFaceEmbedding(model_name=EMBED_MODEL)

# --- Load PDF(s) ---
print(f"Loading PDFs from '{PDF_DIR}' ...")
documents = SimpleDirectoryReader(PDF_DIR, required_exts=[".pdf"]).load_data()
print(f"Loaded {len(documents)} document chunk(s).")

# --- Build Index ---
print("Building vector index ...")
index = VectorStoreIndex.from_documents(documents)

# --- Query Engine ---
query_engine = index.as_query_engine()

# --- Interactive Search Loop ---
print("\nPDF search ready. Type 'quit' to exit.\n")
while True:
    question = input("Ask a question about the PDF: ").strip()
    if question.lower() in ("quit", "exit", "q"):
        print("Bye!")
        break
    if not question:
        continue
    response = query_engine.query(question)
    print(f"\nAnswer: {response}\n")
