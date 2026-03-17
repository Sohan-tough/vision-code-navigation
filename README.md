# 🔭 Vision-Driven AI Code Navigation System

Point your phone camera at a running web app, tap a UI element, and instantly see
**where it lives in the source code** — with an LLM explanation.

---

## Architecture Overview

```
┌─────────────────────────────────────────────────────────────────────┐
│                        Mobile Browser                               │
│  ┌──────────────────┐    ┌──────────────────────────────────────┐  │
│  │   RepoSetup UI   │    │         CameraView                   │  │
│  │  GitHub URL /    │    │  <video> getUserMedia (rear cam)     │  │
│  │  ZIP upload      │    │  OcrOverlay (bounding boxes)         │  │
│  └────────┬─────────┘    │  Tap → normalised (x, y)            │  │
│           │              └──────────────┬───────────────────────┘  │
└───────────┼─────────────────────────────┼───────────────────────────┘
            │ POST /api/index/github       │ POST /api/vision/query
            ▼                             ▼
┌───────────────────────────────────────────────────────────────────┐
│                    FastAPI Backend  :8000                          │
│                                                                   │
│  ┌──────────────┐   ┌──────────────────┐   ┌──────────────────┐  │
│  │  Repo Agent  │   │  Vision Module   │   │   LLM Agent      │  │
│  │              │   │                  │   │                  │  │
│  │ Git clone /  │   │ OpenCV decode    │   │ GPT-4o /         │  │
│  │ ZIP extract  │   │ Pre-process      │   │ open-source LLM  │  │
│  │ Walk files   │   │ EasyOCR / Tess.  │   │ Structured JSON  │  │
│  │ Chunk code   │   │ Infer page title │   │ response         │  │
│  │ Embed chunks │   │ Build tap query  │   └──────────────────┘  │
│  │ FAISS index  │   └──────────────────┘                         │
│  └──────────────┘                                                 │
│         ▲                                                         │
│  FAISS flat index (cosine similarity)                             │
│  sentence-transformers/all-MiniLM-L6-v2                          │
└───────────────────────────────────────────────────────────────────┘
```

---

## Project Structure

```
vision-code-nav/
├── backend/
│   ├── agents/
│   │   ├── __init__.py
│   │   ├── repo_agent.py      # Clone → chunk → embed → FAISS
│   │   └── llm_agent.py       # LLM reasoning + structured output
│   ├── vision/
│   │   ├── __init__.py
│   │   └── ocr_engine.py      # OpenCV + EasyOCR/Tesseract + tap logic
│   ├── api/
│   │   └── main.py            # FastAPI endpoints
│   ├── config.py              # Pydantic settings (.env)
│   ├── run.py                 # Entry point (server + CLI index)
│   ├── requirements.txt
│   ├── Dockerfile
│   └── .env.example
│
├── frontend/
│   ├── public/
│   │   └── index.html
│   ├── src/
│   │   ├── components/
│   │   │   ├── RepoSetup.jsx  # Connect/upload repository
│   │   │   ├── CameraView.jsx # Live camera + tap pipeline
│   │   │   ├── OcrOverlay.jsx # SVG bounding-box overlay
│   │   │   └── ResultPanel.jsx# Slide-up code result drawer
│   │   ├── hooks/
│   │   │   └── useCamera.js   # getUserMedia lifecycle
│   │   ├── utils/
│   │   │   └── api.js         # Fetch wrappers for backend
│   │   ├── App.jsx
│   │   └── index.js
│   ├── package.json
│   └── Dockerfile
│
├── docker-compose.yml
└── README.md
```

---

## Quick Start (Local, No Docker)

### 1 — Backend

```bash
cd backend

# Create virtualenv
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt

# Configure environment
cp .env.example .env
# Edit .env — at minimum set OPENAI_API_KEY

# Start the API server
python run.py
# → http://localhost:8000
# → Swagger docs: http://localhost:8000/docs
```

### 2 — Frontend

```bash
cd frontend
npm install --legacy-peer-deps
npm start
# → http://localhost:3000
```

### 3 — Index a repository (optional CLI)

```bash
cd backend
# Index from GitHub
python run.py index https://github.com/facebook/react my-react-index

# Or via the web UI at http://localhost:3000
```

---

## Quick Start (Docker Compose)

```bash
# From repo root
cp backend/.env.example backend/.env
# Edit backend/.env — set OPENAI_API_KEY

docker-compose up --build
# Backend → http://localhost:8000
# Frontend → http://localhost:3000
```

---

## Mobile Access

The camera requires HTTPS on most Android / iOS browsers.

**Option A — ngrok (quickest)**
```bash
ngrok http 3000
# Use the https:// URL on your phone
```

**Option B — local network (same WiFi)**
```bash
# Find your machine's local IP
ipconfig getifaddr en0   # macOS
hostname -I              # Linux

# Then open http://<YOUR_IP>:3000 on your phone
# Note: camera may not work over plain HTTP on some phones
# Use ngrok or a self-signed cert for HTTPS
```

**Option C — mkcert (self-signed cert)**
```bash
brew install mkcert && mkcert -install
mkcert localhost 127.0.0.1 <YOUR_IP>
# Configure React dev server to use the generated cert
```

---

## API Reference

### Index Endpoints

| Method | Path | Description |
|--------|------|-------------|
| `POST` | `/api/index/github` | Clone + index a GitHub repo |
| `POST` | `/api/index/upload` | Upload + index a ZIP file |
| `GET` | `/api/index/list` | List all indexed repos |
| `DELETE` | `/api/index/{id}` | Remove an index |

**POST /api/index/github**
```json
{
  "github_url": "https://github.com/user/repo",
  "index_id": "my-project"
}
```

### Vision Endpoints

| Method | Path | Description |
|--------|------|-------------|
| `POST` | `/api/vision/analyse` | OCR a frame, return text regions |
| `POST` | `/api/vision/query` | Full pipeline → code location |

**POST /api/vision/query**
```json
{
  "image_base64": "data:image/jpeg;base64,...",
  "tap_x": 0.52,
  "tap_y": 0.73,
  "index_id": "my-project",
  "top_k": 8
}
```

**Response**
```json
{
  "query": "Submit button on Login page near username password fields",
  "page_title": "Login",
  "tapped_text": "Submit",
  "chunks_retrieved": 8,
  "result": {
    "file_path": "src/components/LoginForm.jsx",
    "start_line": 42,
    "end_line": 67,
    "language": "jsx",
    "snippet": "const handleSubmit = async (e) => { ... }",
    "explanation": "This is the submit handler for the login form. It calls the /api/auth/login endpoint with the username and password from form state, then stores the JWT token in localStorage on success.",
    "confidence": "high",
    "related_files": ["src/api/auth.js", "src/store/authSlice.js"]
  }
}
```

---

## Configuration

All backend settings live in `backend/.env`:

| Variable | Default | Description |
|----------|---------|-------------|
| `OPENAI_API_KEY` | *(required for LLM)* | Your OpenAI API key |
| `EMBEDDING_MODEL` | `all-MiniLM-L6-v2` | sentence-transformers model |
| `INDEX_DIR` | `./index_store` | Where FAISS indexes are stored |
| `OCR_BACKEND` | `easyocr` | `easyocr` or `tesseract` |
| `CHUNK_SIZE` | `300` | Tokens per code chunk |
| `TOP_K` | `8` | FAISS neighbours to retrieve |

### Using a different LLM

Edit `backend/agents/llm_agent.py` — the `explain_code()` function.
Swap the OpenAI client for any OpenAI-compatible API:

```python
# Ollama (local)
client = OpenAI(base_url="http://localhost:11434/v1", api_key="ollama")
model = "llama3:8b"

# Together AI
client = OpenAI(base_url="https://api.together.xyz/v1", api_key="...")
model = "mistralai/Mixtral-8x7B"

# Groq
client = OpenAI(base_url="https://api.groq.com/openai/v1", api_key="...")
model = "llama3-70b-8192"
```

---

## How the Pipeline Works (Step by Step)

```
Phone camera
    │
    │  JPEG frame (base64)
    ▼
[1] OCR Engine (EasyOCR)
    │  → list of TextRegions: { text, x, y, width, height, confidence }
    │
[2] Page title inference
    │  → "Login" (topmost high-confidence text)
    │
[3] Tap localisation
    │  tap at (0.52, 0.73) → nearest region = "Submit"
    │  nearby labels within radius 0.12 → ["username", "password"]
    │
[4] Query construction
    │  → "Submit on Login page near username password"
    │
[5] FAISS semantic search
    │  embed query with all-MiniLM-L6-v2
    │  cosine search → top-8 ChunkRecords
    │
[6] LLM reasoning (GPT-4o)
    │  system: code analyst prompt
    │  user: query + 8 code chunks
    │  → structured JSON
    │
[7] Response to mobile
       file_path, start_line, end_line, snippet, explanation, confidence
```

---

## Suggested Improvements

### Short-term
1. **File-tree sidebar** — show the repository structure in the result panel so users can navigate related files.
2. **Persistent session** — store the last 10 tap queries per repo so developers can review their session history.
3. **GPU support** — add `faiss-gpu` + CUDA image variant for large repos (>50k chunks).
4. **Tesseract fallback** — auto-fallback to Tesseract if EasyOCR fails or is too slow on CPU.
5. **Chunk deduplication** — hash-based deduplication before embedding to avoid near-duplicate chunks inflating results.

### Medium-term
6. **AST-aware chunking** — instead of line-based splitting, use `tree-sitter` to chunk at function/class boundaries for more semantically meaningful units.
7. **Multi-modal embedding** — embed a screenshot thumbnail alongside the code chunk to capture UI/code correspondence directly.
8. **Re-ranking** — add a cross-encoder re-ranker (e.g. `cross-encoder/ms-marco-MiniLM-L-6-v2`) on the top-20 FAISS results before sending to the LLM.
9. **Incremental indexing** — detect changed files via git diff and only re-embed the delta rather than re-indexing the whole repo.
10. **IDE plugin** — VS Code extension that receives the result and jumps directly to the file + line.

### Research-level
11. **Vision-language model** — replace the OCR + tap pipeline with a VLM (e.g. GPT-4o vision, LLaVA) that directly receives the screenshot and tap coordinates, removing the need for separate OCR.
12. **UI component graph** — build a graph of UI components and their relationships; use graph-RAG to retrieve multi-hop paths (button → form → API call → backend handler).
13. **Live diff monitoring** — watch the repo with `watchdog`, automatically update the FAISS index on file saves.
14. **Privacy mode** — run entirely offline with a local LLM (Ollama) + local embeddings so no code leaves the developer's machine.

---

## Troubleshooting

| Symptom | Fix |
|---------|-----|
| Camera shows black screen | Ensure HTTPS or localhost; check browser permissions |
| OCR returns no regions | Increase ambient light; tap "Scan OCR" with the UI clearly visible |
| `FileNotFoundError: No index found` | Index the repo first via the Setup screen or CLI |
| LLM returns stub response | Set `OPENAI_API_KEY` in `backend/.env` |
| Slow first request | EasyOCR downloads models on first use (~150 MB) — subsequent calls are fast |
| `pip install` fails on `faiss-cpu` | Use Python 3.9–3.11; faiss-cpu doesn't yet support 3.12 on all platforms |

---

## License

MIT
