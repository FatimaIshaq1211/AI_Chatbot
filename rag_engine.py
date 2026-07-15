import os
import json
import chromadb
from chromadb.utils import embedding_functions
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_openai import OpenAIEmbeddings
from langchain_google_genai import GoogleGenerativeAIEmbeddings
from langchain_community.vectorstores import Chroma
from langchain_community.document_loaders import TextLoader, PyPDFLoader, WebBaseLoader
from langchain.schema import Document

import config

# ---------------------------------------------------------------------------
# Embedding function (local sentence-transformers model — no API key required)
# ---------------------------------------------------------------------------
_embedding_fn = embedding_functions.SentenceTransformerEmbeddingFunction(
    model_name=config.EMBEDDING_MODEL_NAME
)

_chroma_client = chromadb.PersistentClient(path=config.CHROMA_DIR)

_collection = _chroma_client.get_or_create_collection(
    name=config.COLLECTION_NAME,
    embedding_function=_embedding_fn,
    metadata={"hnsw:space": "cosine"},
)

_splitter = RecursiveCharacterTextSplitter(
    chunk_size=config.CHUNK_SIZE,
    chunk_overlap=config.CHUNK_OVERLAP,
)


# ---------------------------------------------------------------------------
# Ingestion
# ---------------------------------------------------------------------------

def _chunk_id(prefix, idx):
    return f"{prefix}_{idx}"


def upsert_kb_entry(entry_id, title, content, category):
    """(Re)index a manual KB entry: delete old chunks, then add fresh ones."""
    prefix = f"entry-{entry_id}"
    delete_by_prefix(prefix)

    full_text = f"{title}\n{content}"
    chunks = _splitter.split_text(full_text)
    if not chunks:
        return 0

    ids = [_chunk_id(prefix, i) for i in range(len(chunks))]
    metadatas = [{
        "source": "manual", "title": title, "category": category,
        "entry_id": entry_id,
    } for _ in chunks]

    _collection.add(documents=chunks, ids=ids, metadatas=metadatas)
    return len(chunks)


def delete_by_prefix(prefix):
    """Delete all chunks whose id starts with prefix (Chroma has no native
    prefix delete, so we fetch ids and filter)."""
    try:
        existing = _collection.get()
        ids_to_delete = [i for i in existing["ids"] if i.startswith(prefix)]
        if ids_to_delete:
            _collection.delete(ids=ids_to_delete)
    except Exception:
        pass


def index_pdf(file_path, doc_label, doc_id):
    """Extract text from a PDF, chunk it, and index into Chroma."""
    from pypdf import PdfReader

    reader = PdfReader(file_path)
    full_text = ""
    for page in reader.pages:
        full_text += (page.extract_text() or "") + "\n"

    chunks = _splitter.split_text(full_text)
    if not chunks:
        return 0

    prefix = f"pdf-{doc_id}"
    ids = [_chunk_id(prefix, i) for i in range(len(chunks))]
    metadatas = [{
        "source": "pdf", "title": doc_label, "category": "Document", "doc_id": doc_id,
    } for _ in chunks]

    _collection.add(documents=chunks, ids=ids, metadatas=metadatas)
    return len(chunks)


def index_url(url, doc_label, doc_id):
    """Scrape a webpage's visible text, chunk it, and index into Chroma."""
    import requests
    from bs4 import BeautifulSoup

    resp = requests.get(url, timeout=15, headers={"User-Agent": "Mozilla/5.0"})
    resp.raise_for_status()
    soup = BeautifulSoup(resp.text, "html.parser")

    for tag in soup(["script", "style", "nav", "footer", "header"]):
        tag.decompose()

    text = " ".join(soup.get_text(separator=" ").split())
    chunks = _splitter.split_text(text)
    if not chunks:
        return 0

    prefix = f"url-{doc_id}"
    ids = [_chunk_id(prefix, i) for i in range(len(chunks))]
    metadatas = [{
        "source": "url", "title": doc_label, "category": "Website", "doc_id": doc_id, "url": url,
    } for _ in chunks]

    _collection.add(documents=chunks, ids=ids, metadatas=metadatas)
    return len(chunks)


# ---------------------------------------------------------------------------
# Retrieval
# ---------------------------------------------------------------------------

def retrieve(query, top_k=None):
    top_k = top_k or config.TOP_K_RESULTS
    if _collection.count() == 0:
        return []

    results = _collection.query(query_texts=[query], n_results=min(top_k, _collection.count()))
    hits = []
    docs = results.get("documents", [[]])[0]
    metas = results.get("metadatas", [[]])[0]
    dists = results.get("distances", [[]])[0]
    for doc, meta, dist in zip(docs, metas, dists):
        hits.append({"text": doc, "metadata": meta, "distance": dist})
    return hits


# ---------------------------------------------------------------------------
# Prompt engineering
# ---------------------------------------------------------------------------

SYSTEM_PROMPT_TEMPLATE = """You are the official AI customer support assistant for {company_name}.

Tone and style:
- Be professional, warm, concise, and helpful — like a top-tier support agent.
- Prefer short paragraphs or bullet points over long walls of text.
- Never invent information. Only use the "Knowledge Base Context" below and the
  conversation history to answer.
- If the knowledge base does not contain the answer, politely say you don't have
  that information yet and suggest the user contact human support or rephrase
  the question. Do NOT make up policies, prices, or facts.
- Stay strictly on customer-support topics for {company_name}.

Knowledge Base Context:
{context}
"""


def build_context_block(hits):
    if not hits:
        return "(no relevant knowledge base entries found)"
    blocks = []
    for h in hits:
        title = h["metadata"].get("title", "Untitled")
        blocks.append(f"[Source: {title}]\n{h['text']}")
    return "\n\n---\n\n".join(blocks)


def build_messages(query, history, hits):
    """Builds the message list sent to the LLM: system + trimmed history + user query."""
    context_block = build_context_block(hits)
    system_msg = SYSTEM_PROMPT_TEMPLATE.format(
        company_name=config.COMPANY_NAME, context=context_block
    )

    messages = [{"role": "system", "content": system_msg}]

    trimmed = history[-(config.MAX_HISTORY_TURNS * 2):] if history else []
    for turn in trimmed:
        role = "user" if turn["role"] == "user" else "assistant"
        messages.append({"role": role, "content": turn["content"]})

    messages.append({"role": "user", "content": query})
    return messages


# ---------------------------------------------------------------------------
# LLM Generation (Gemini or OpenAI) with streaming support
# ---------------------------------------------------------------------------

def _generate_gemini_stream(messages):
    import google.generativeai as genai

    genai.configure(api_key=config.GEMINI_API_KEY)
    model = genai.GenerativeModel(
        config.GEMINI_MODEL,
        system_instruction=messages[0]["content"],
    )

    # Gemini uses "model" instead of "assistant" for roles
    gemini_history = []
    for m in messages[1:-1]:
        role = "model" if m["role"] == "assistant" else "user"
        gemini_history.append({"role": role, "parts": [m["content"]]})

    chat = model.start_chat(history=gemini_history)
    response = chat.send_message(messages[-1]["content"], stream=True)
    for chunk in response:
        if chunk.text:
            yield chunk.text


def _generate_openai_stream(messages):
    from openai import OpenAI

    client = OpenAI(api_key=config.OPENAI_API_KEY)
    stream = client.chat.completions.create(
        model=config.OPENAI_MODEL,
        messages=messages,
        stream=True,
        temperature=0.3,
    )
    for chunk in stream:
        delta = chunk.choices[0].delta.content
        if delta:
            yield delta


def generate_answer_stream(query, history, hits):
    """Yields text chunks as they are generated (for real-time streaming UI)."""
    messages = build_messages(query, history, hits)

    if config.LLM_PROVIDER == "openai":
        if not config.OPENAI_API_KEY:
            yield "⚠️ OPENAI_API_KEY is not set. Please add it to your .env file."
            return
        yield from _generate_openai_stream(messages)
    else:
        if not config.GEMINI_API_KEY:
            yield "⚠️ GEMINI_API_KEY is not set. Please add it to your .env file."
            return
        yield from _generate_gemini_stream(messages)


def generate_answer(query, history, hits):
    """Non-streaming convenience wrapper — returns the full answer string."""
    return "".join(list(generate_answer_stream(query, history, hits)))


# ---------------------------------------------------------------------------
# Suggested questions (derived from KB titles)
# ---------------------------------------------------------------------------

def get_suggested_questions(limit=5):
    try:
        existing = _collection.get()
        titles = []
        seen = set()
        for meta in existing.get("metadatas", []):
            t = meta.get("title")
            if t and t not in seen:
                seen.add(t)
                titles.append(t)
        return titles[:limit]
    except Exception:
        return []


def kb_chunk_count():
    return _collection.count()
