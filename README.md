# 💬 Axorvian AI Customer Support Chatbot

A production-ready, RAG-powered (Retrieval-Augmented Generation) AI customer support
chatbot.

It includes user authentication, a conversational chat UI, a company knowledge base
backed by a vector database, an admin panel, conversation history, feedback
collection, chat export, and several bonus features (PDF/URL ingestion and
real-time streaming responses).

---

## 1. Features


- 🔐 User login & sign-up (bcrypt-hashed passwords, SQLite)
- 💬 Clean, interactive chat interface (Streamlit `st.chat_message`)
- 📚 Company-specific knowledge base with context-aware answers
- 🧠 Context-aware, multi-turn conversation memory
- ❓ Searchable FAQ section
- 🗂️ Conversation history tracking, browsing, and auto-titling
- 💡 Suggested questions to guide new users
- 👍👎 Like/Dislike feedback per bot response
- 🛠️ Admin panel: add/edit/delete KB entries, upload documents, view logs
- ⬇️ Export chat history (.txt / .json)

### AI / RAG Architecture
- Retrieval-Augmented Generation pipeline (LangChain text splitter + custom chain)
- Local embeddings via `sentence-transformers` (`all-MiniLM-L6-v2`) — **free, no API key needed**
- Vector similarity search via **ChromaDB** (persistent, cosine similarity)
- LLM generation via **Gemini** or **OpenAI** (switchable in `.env`)
- Prompt engineering tuned for a professional customer-support tone
- Conversation-history-aware prompting (last N turns fed back to the LLM)

### Bonus features implemented
- 📄 PDF knowledge-base ingestion (admin can upload PDFs)
- 🌐 Website URL ingestion (scrape + index any webpage)
- ⚡ Real-time streaming responses (token-by-token, like ChatGPT)

---

## 2. Tech Stack

| Layer | Technology |
|---|---|
| Language | Python 3.10+ |
| Web UI | Streamlit (multi-page app) |
| LLM | Google Gemini API *or* OpenAI API |
| RAG orchestration | LangChain (`RecursiveCharacterTextSplitter`) |
| Vector DB | ChromaDB (persistent, local) |
| Embeddings | sentence-transformers  |
| Storage | SQLite (users, conversations, messages, feedback, KB entries) |
| Charts (admin panel) | Plotly |

---

## 3. Project Structure

axorvian_chatbot/
├── app.py                        
├── auth.py                      
├── config.py                     
├── database.py                  
├── rag_engine.py                 
├── seed_data.py                  
├── requirements.txt
├── .env.example                  
├── .gitignore
├── pages/
│   ├── 1_Chat.py               
│   ├── 2_FAQ.py                
│   └── 3_Admin_Panel.py        
└── data/
    ├── chatbot.db               
    └── chroma_db/                


---

## 4. Prerequisites

- An API key for LLM provider:
  - Google Gemini 
- ~2 GB free disk space (the local embedding model + dependencies)
- Internet connection (needed to download the embedding model the first time,
  and to call the LLM API)

---

## 5. Step-by-Step Installation & Setup



### Step 1 — Create a virtual environment (recommended)

**Windows:**
```bash
python -m venv venv
venv\Scripts\activate
```

You should now see `(venv)` at the start of your terminal prompt.

### Step 2 — Install dependencies

```bash
pip install -r requirements.txt
```

This installs Streamlit, LangChain, ChromaDB, sentence-transformers, the
Gemini/OpenAI SDKs, and everything else needed. It may take a few minutes the
first time (sentence-transformers pulls in PyTorch).

### Step 3 — Configure environment variables


copy .env.example .env

### Step 4 — Run the application


streamlit run app.py


Your browser should automatically open `http://localhost:8501`. If not, open
it manually.

### Step 5 — Log in

- **Admin account** (auto-created on first run):
  - Username: `admin`
  - Password: `Admin@123`
  *(shown in the app's login screen too — change it in production!)*
- Or click **Sign Up** to create a normal user account.

### Step 6 — Try it out

1. As **admin**, go to the sidebar → **🛠️ Admin Panel** → add a few knowledge
   base entries, or upload a PDF / index a URL.
2. Go to **💬 Chat** and ask a related question — watch the answer stream in,
   grounded in your knowledge base.
3. Like/dislike responses, check **❓ FAQ**, and try **⬇️ Export Chat History**.
4. Back in the **Admin Panel**, check **📊 Usage & Performance** to see feedback
   charts and conversation logs.

---

## 6. How the RAG Pipeline Works

```
 User question
      │
      ▼
 1. Embed the question (sentence-transformers, local)
      │
      ▼
 2. Similarity search in ChromaDB → top-k relevant KB chunks
      │
      ▼
 3. Build prompt = system instructions + retrieved context
                   + last N conversation turns + question
      │
      ▼
 4. Send to LLM (Gemini or OpenAI) → stream tokens back to the UI
      │
      ▼
 5. Store the answer + sources + allow like/dislike feedback
```

Knowledge is ingested from three sources, all chunked with LangChain's
`RecursiveCharacterTextSplitter` (500 chars, 80 overlap) before being embedded
and stored in ChromaDB:
- Manual entries typed by an admin
- Uploaded PDF documents
- Scraped website URLs

---

## 7. Troubleshooting

| Problem | Fix |
|---|---|
| `ModuleNotFoundError` | Make sure your virtual environment is activated, then re-run `pip install -r requirements.txt` |
| Chat says "⚠️ API key not set" | Double-check `.env` has the correct key and you restarted `streamlit run app.py` after editing it |
| First run is slow | The sentence-transformers embedding model (~90 MB) downloads once and is cached afterward |
| Port already in use | Run `streamlit run app.py --server.port 8502` |
| PDF/URL ingestion fails | Ensure the PDF has selectable text (not a scanned image) and the URL is publicly reachable |

---