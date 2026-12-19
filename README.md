# Multimodal RAG – Intelligent Document Understanding and Question Answering

A local, privacy-first Retrieval-Augmented Generation (RAG) system for PDFs, images and text.
It extracts text, tables, OCR text and visual insights, chunks and embeds them, stores them in
ChromaDB, and answers questions with Groq (default) or Gemini using only retrieved evidence and clickable citations.

## Features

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

On Render, the Docker image sets `DATA_DIR=/var/data`, but the container filesystem is wiped on every
redeploy and restart. To keep uploads and chats, attach a Render persistent disk at `/var/data`:

1. Open the service in the Render Dashboard.
2. Go to **Disk** and click **Add Disk**.
3. Set **Mount path** to `/var/data`, size `1 GB` (or more), and save.
4. Redeploy the service.

Render persistent disks need a paid instance type (Starter or higher) and cost $0.25 per GB per month.
The repo also has a `render.yaml` Blueprint that defines the same disk for Blueprint-managed services.

Check `GET /api/system/status`: `data_dir` shows the folder in use and `persistent_storage` is `true`
only when `DATA_DIR` is a separate mount (the disk is attached).

## Deploy on an Oracle Cloud Always Free VM

Render Free has no disk, so uploads are lost on restart. An Oracle Cloud Always Free VM has its own
permanent disk. The repo has a `docker-compose.yml` that mounts a host folder at `/var/data`
(`DATA_DIR`), so uploads, SQLite and ChromaDB survive restarts, rebuilds and reboots.

1. **Create the VM** in the Oracle Cloud console: Compute → Instances → Create instance.
   - Image: Ubuntu 22.04 or 24.04.
   - Shape: `VM.Standard.E2.1.Micro` (Always Free, 1 GB RAM).
   - Add your SSH public key and create the instance. Note the public IP address.
2. **Open port 80** in the Oracle network: VCN → Security Lists → Default Security List →
   Add Ingress Rule: source `0.0.0.0/0`, protocol TCP, destination port `80`.
3. **Connect** with SSH and allow port 80 in the VM firewall. Also add a 2 GB swap file,
   because the free micro shape has only 1 GB RAM:
   ```
   ssh ubuntu@<PUBLIC_IP>
   sudo iptables -I INPUT -p tcp --dport 80 -j ACCEPT
   sudo DEBIAN_FRONTEND=noninteractive apt-get install -y iptables-persistent
   sudo netfilter-persistent save
   sudo fallocate -l 2G /swapfile && sudo chmod 600 /swapfile && sudo mkswap /swapfile && sudo swapon /swapfile
   echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab
   ```
4. **Install Docker** and log in again so the group change applies:
   ```
   curl -fsSL https://get.docker.com | sudo sh
   sudo usermod -aG docker $USER
   exit
   ```
5. **Get the code and set env vars**:
   ```
   ssh ubuntu@<PUBLIC_IP>
   git clone https://github.com/vishwabalamurugan24/multimodal-rag.git
   cd multimodal-rag
   cp .env.example .env
   nano .env
   ```
   Set at least `GROQ_API_KEY`. Also useful: `GROQ_MODEL`, `GROQ_VISION_MODEL`,
   `LLM_PROVIDER` / `GEMINI_API_KEY` (for Gemini), and `ALLOWED_ORIGINS` (only needed if the
   frontend runs on another domain). `DATA_DIR=/var/data` and `PORT=10000` are set in
   `docker-compose.yml`; do not change them.
6. **Start the stack**. The first build installs Python packages and takes several minutes:
   ```
   sudo mkdir -p /home/ubuntu/foliomind-data
   docker compose up -d --build
   ```
   To keep the data in another folder, set `DATA_HOST_PATH=/some/path` in `.env` or in the
   shell before `docker compose up`.
7. **Check**: open `http://<PUBLIC_IP>/` and `http://<PUBLIC_IP>/api/system/status`.
   `data_dir` must be `/var/data` and `persistent_storage` must be `true`.
   Upload a file, then run `docker compose restart` and confirm the file is still listed.
8. **Update the app** without losing data:
   ```
   git pull
   docker compose up -d --build
   ```
   **Backup**: `tar czf foliomind-data.tgz /home/ubuntu/foliomind-data` (copy it off the VM).

If the browser is slow on first use, the VM is downloading the embedding model; later starts
reuse the copy inside the container.

## Deploy on Railway (free tier)

Railway can build the same Docker image and keeps a volume across redeploys.

1. Go to https://railway.com and create a project from this GitHub repo.
2. Railway detects the `Dockerfile` and builds the image. Add a Volume to the service:
   - Mount path: `/var/data`
   - Size: `0.5 GB` on the free plan (more on paid plans)
3. Set these Variables in the service:
   - `DATA_DIR=/var/data`
   - `GROQ_API_KEY` (and `GROQ_MODEL`, `GROQ_VISION_MODEL` if you changed them)
   - `LLM_PROVIDER` / `GEMINI_API_KEY` if you use Gemini
   - `ALLOWED_ORIGINS` if the frontend runs on another domain (for example Vercel)
   Railway sets `PORT` itself; do not change it.
4. Deploy. Open `https://<your-service>.up.railway.app/api/system/status`.
   `data_dir` must be `/var/data` and `persistent_storage` must be `true`.
5. Upload a test file, then redeploy from the Railway dashboard and confirm the file is still listed.

Notes:
- The free plan gives about $5 of usage per month and the service sleeps after 5 to 10 minutes without traffic.
- The free volume is 0.5 GB. Upgrade the plan for more space.
- The first build takes several minutes.

## Architecture

```
Browser (React/Vite)
   |
   | HTTP /api
   v
FastAPI backend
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
│   │   ├── api/         (documents, chat, system routes)
│   │   ├── services/    (extraction, ocr, vision, gemini, llm, chunking, embeddings, vector_store, retrieval, document_service, chat_service)
│   │   ├── config.py
│   │   ├── database.py
│   │   ├── dependencies.py
│   │   ├── main.py
│   │   ├── models.py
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

   Edit `.env` and set `GROQ_API_KEY` (default) or `GEMINI_API_KEY` (with `LLM_PROVIDER=gemini`) if you want AI answers.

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

- API keys only in backend environment, never in frontend code.
- The site is open without login. All data belongs to one anonymous local user.

## Tests

Backend:

```
cd backend
python -m pytest -q
```

Backend tests cover chunking, retrieval (BM25/RRF/tokenization), chat schemas and chat service.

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
- Live smoke test passed: upload a 2-page PDF, ready status, 2 chunks, preview image, system status, chat creation, retrieval (chunks found), delete. Answer generation could not be verified without a Gemini key.
- No git repository was initialized; this is a plain folder.