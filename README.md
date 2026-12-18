# Multimodal RAG – Intelligent Document Understanding and Question Answering

A local, privacy-first Retrieval-Augmented Generation (RAG) system for PDFs, images and text.
It extracts text, tables, OCR text and visual insights, chunks and embeds them, stores them in
ChromaDB, and answers questions with Groq (default) or Gemini using only retrieved evidence and clickable citations.

## Features

- Registration and login with JWT.
- Upload PDF, image and text files (drag-and-drop, progress bar).
- Multimodal extraction: PyMuPDF text, pdfplumber tables, Tesseract OCR, AI vision (Groq or Gemini) for images/charts/diagrams.
- Optional Docling enrichment.
- Hybrid retrieval: ChromaDB semantic search + BM25 keyword search fused with Reciprocal Rank Fusion.
- Modes: QA, summarize, explain image, analyze table, interpret chart, compare documents.
- Citations with page numbers and source verification. Safe fallback when evidence is missing.
- Chat history and multi-document scoping.
- React SaaS dashboard with document preview and evidence panel.

## Data location

All runtime data lives under one folder: `DATA_DIR` (default `./data`).

- `DATA_DIR/uploads`: uploaded files
- `DATA_DIR/chroma_db`: ChromaDB vector database
- `DATA_DIR/extracted`: extracted text and page previews
- `DATA_DIR/app.db`: SQLite database

On Render, set `DATA_DIR=/var/data` and attach a persistent disk at `/var/data`.

## Architecture

```
Browser (React/Vite)
   |
   | HTTP /api
   v
FastAPI backend
   |- Auth (JWT + bcrypt)
   |- Documents: upload -> extract -> chunk -> embed -> ChromaDB + SQLite
   |- Chat: scope -> retrieve (hybrid) -> AI answer (Groq/Gemini) -> citations
   |- System status
   |
   |- SQLite (users, documents, pages, chunks, chats, messages)
   |- ChromaDB (multimodal_documents, cosine)
   |- Local files (uploads/, previews/, images/, extracted/, chroma_db/)
```

Retrieval pipeline:

1. Embed the question with the local embedding model.
2. Semantic search in ChromaDB scoped to the user and selected documents.
3. BM25 keyword search over SQLite chunks.
4. Weighted Reciprocal Rank Fusion.
5. Modality-aware selection (tables/charts/images get boosts by mode).
6. Threshold check; fallback if no candidate passes.
7. The AI provider generates an answer only from the selected evidence; citation labels are verified.

## Folder structure

```
.
├── .env.example
├── .env                 (create from .env.example)
├── README.md
├── backend/
│   ├── app/
│   │   ├── api/         (auth, documents, chat, system routes)
│   │   ├── services/    (extraction, ocr, vision, gemini, llm, chunking, embeddings, vector_store, retrieval, document_service, auth_service, chat_service)
│   │   ├── config.py
│   │   ├── database.py
│   │   ├── dependencies.py
│   │   ├── main.py
│   │   ├── models.py
│   │   ├── security.py
│   │   └── serializers.py
│   ├── tests/
│   ├── requirements.txt
│   └── requirements-docling.txt
└── frontend/
    ├── src/
    │   ├── components/
    │   ├── lib/
    │   ├── App.jsx, api.js, styles.css, ...
    ├── package.json
    └── vite.config.js
```

## Requirements

- Python 3.11+
- Node.js 18+ (tested with Node 26)
- Windows, macOS or Linux

Optional:

- Tesseract OCR binary (for scanned pages). Without it, OCR is skipped.
- Docling (optional enrichment): `pip install -r backend/requirements-docling.txt`
- Groq API key (default) or Gemini API key (for AI answers and vision). Without it, upload/index/retrieval still work; answers return a clear 503.

## Setup on Windows

1. Copy the environment file:

   ```
   copy .env.example .env
   ```

   Edit `.env` and set at least `JWT_SECRET` (use a long random string). Set `GROQ_API_KEY` (default) or `GEMINI_API_KEY` (with `LLM_PROVIDER=gemini`) if you want AI answers.

2. Create a virtual environment and install backend dependencies:

   ```
   cd backend
   python -m venv .venv
   .venv\Scripts\activate
   pip install -r requirements.txt
   ```

3. Install frontend dependencies and build:

   ```
   cd ..\frontend
   npm install
   npm run build
   ```

4. Run the backend (serves the built frontend too):

   ```
   cd ..\backend
   python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
   ```

   Open http://127.0.0.1:8000

For frontend development with hot reload:

```
cd frontend
npm run dev
```

The Vite dev server runs on http://127.0.0.1:5173 and proxies `/api` to the backend.

## Tesseract OCR (optional)

Install the Tesseract binary and set `TESSERACT_CMD` in `.env` if it is not on PATH.
On Windows the default install path `C:\Program Files\Tesseract-OCR\tesseract.exe` is checked automatically.

## Docling (optional)

```
cd backend
pip install -r requirements-docling.txt
```

Then set `ENABLE_DOCLING=true` in `.env`.

## AI provider (Groq by default)

The provider is chosen with `LLM_PROVIDER=groq` (default) or `LLM_PROVIDER=gemini` in `.env`.

- **Groq:** get a key from https://console.groq.com/keys and set `GROQ_API_KEY`. Default text model is `openai/gpt-oss-120b` and the default vision model is `qwen/qwen3.8-27b` (set `GROQ_MODEL` and `GROQ_VISION_MODEL` to change them).
- **Gemini:** get a key from https://aistudio.google.com/apikey and set `GEMINI_API_KEY` with `LLM_PROVIDER=gemini`.

Without the active provider's key, the app still uploads and indexes documents, but answer generation returns 503.

## Embeddings

The system uses `all-MiniLM-L6-v2` (384 dimensions). It first tries a locally cached
Sentence Transformers model; if none is cached it uses a cached ONNX MiniLM model (Chroma's cache
by default); otherwise it downloads Sentence Transformers. Set `EMBEDDING_BACKEND` to
`sentence_transformers` or `onnx` to force one. Set `ONNX_MODEL_DIR` to override the ONNX cache path.

## API endpoints (prefix `/api`)

- `GET /health`
- `GET /system/status`
- `POST /auth/register`, `POST /auth/login`, `GET /auth/me`, `DELETE /auth/me`
- `GET /auth/google/login` (returns Google OAuth URL)
- `GET /auth/google/callback?code=...` (exchanges code for session)
- `GET /documents`, `GET /documents/{id}`, `DELETE /documents/{id}`
- `POST /documents/upload` (multipart)
- `GET /documents/{id}/preview?page=1`
- `POST /documents/{id}/summary`
- `GET /chats`, `POST /chats`, `GET /chats/{id}`, `PATCH /chats/{id}`, `DELETE /chats/{id}`
- `POST /chats/{id}/messages`

## Database design

SQLite tables: `users`, `documents`, `pages`, `chunks`, `chats`, `messages`.
ChromaDB collection `multimodal_documents` (cosine space) stores chunk embeddings with metadata
(`user_id`, `document_id`, `page_number`, `chunk_type`).

## Security

- Passwords hashed with bcrypt.
- JWT bearer tokens with configurable expiry.
- API keys only in backend environment, never in frontend code.
- User-scoped data access in all queries.

## Google sign-in (optional)

To enable "Continue with Google" on the sign-in page:

1. Go to https://console.cloud.google.com/apis/credentials and create an OAuth 2.0 Client ID (Web application type).
2. Add the authorised redirect URI: `http://localhost:5173/auth/google/callback` (for local development).
3. Copy the Client ID and Client Secret into `.env`:
   ```
   GOOGLE_CLIENT_ID=your-client-id.apps.googleusercontent.com
   GOOGLE_CLIENT_SECRET=your-client-secret
   ```
4. Restart the backend. The "Continue with Google" button on the auth page will become active.

When Google sign-in is enabled, existing users can still sign in with email and password. New users who sign in with Google get an account created automatically (without a password).

## Tests

Backend:

```
cd backend
python -m pytest -q
```

32 tests cover chunking, retrieval (BM25/RRF/tokenization), security and auth validation.

Frontend:

```
cd frontend
npm run build
```

## Limitations and verification status

- AI provider calls (Groq or Gemini) were not tested live (no API key available). Answer generation returns a clear 503 without a key.
- Tesseract binary is not installed on the development machine; OCR code degrades cleanly and reports availability.
- Docling is not installed or tested.
- The UI was loaded in a browser and rendered without console errors. A full interactive walkthrough was not performed.
- Embeddings run through a cached ONNX MiniLM fallback because a Sentence Transformers model was not cached; dimension is 384.
- Live smoke test passed: register, login, upload a 2-page PDF, ready status, 2 chunks, preview image, system status, chat creation, retrieval (chunks found), delete. Answer generation could not be verified without a Gemini key.
- No git repository was initialized; this is a plain folder.