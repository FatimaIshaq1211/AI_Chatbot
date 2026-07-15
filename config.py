import os
from dotenv import load_dotenv

load_dotenv()

# Disable ChromaDB anonymous telemetry (avoids noisy warnings, no functional impact)
os.environ.setdefault("ANONYMIZED_TELEMETRY", "False")

# ---- Paths ----
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")
DB_PATH = os.path.join(DATA_DIR, "chatbot.db")
CHROMA_DIR = os.path.join(DATA_DIR, "chroma_db")
KB_UPLOAD_DIR = os.path.join(DATA_DIR, "knowledge_base")

os.makedirs(DATA_DIR, exist_ok=True)
os.makedirs(CHROMA_DIR, exist_ok=True)
os.makedirs(KB_UPLOAD_DIR, exist_ok=True)

# ---- LLM Provider ----
LLM_PROVIDER = os.getenv("LLM_PROVIDER", "gemini").lower()

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-1.5-flash")

OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini")

# ---- Embeddings ----
# Local, free, no API key required (sentence-transformers)
EMBEDDING_MODEL_NAME = "all-MiniLM-L6-v2"

# ---- App ----
COMPANY_NAME = os.getenv("COMPANY_NAME", "Axorvian")

DEFAULT_ADMIN_USERNAME = os.getenv("DEFAULT_ADMIN_USERNAME", "admin")
DEFAULT_ADMIN_PASSWORD = os.getenv("DEFAULT_ADMIN_PASSWORD", "Admin@123")
DEFAULT_ADMIN_EMAIL = os.getenv("DEFAULT_ADMIN_EMAIL", "admin@axorvian.com")

# ---- RAG settings ----
CHUNK_SIZE = 500
CHUNK_OVERLAP = 80
TOP_K_RESULTS = 4
COLLECTION_NAME = "company_knowledge_base"

# ---- Conversation memory ----
MAX_HISTORY_TURNS = 6  # number of past turns fed back into the LLM as context
