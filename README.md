# Video RAG Learning Assistant

A lightweight, modular learning assistant that allows users to upload educational videos, extract structured knowledge transcripts, and ask questions with timestamp-grounded citations.

Engineered specifically for **8 GB RAM laptops** with minimal local overhead.

---

## ⚡ 8 GB RAM Optimization Principles

1. **Zero Local AI Model Weights**: Uses Cloud AI APIs (Google Gemini Cloud API) for embeddings and LLM responses. No Ollama, no PyTorch, no local weights loaded into RAM.
2. **File-based SQLite**: No background database servers (PostgreSQL, MySQL) consuming memory.
3. **Subprocess FFmpeg**: Audio extraction and duration probes execute via lightweight system CLI subprocesses instead of memory-heavy Python AV bindings.
4. **Vite + React**: Minimal development memory footprint (< 100MB RAM) compared to heavy frameworks.

---

## 📁 Project Structure & Folder Purpose

```text
learning-assistant/
├── backend/
│   ├── app/
│   │   ├── api/             # API routing layer
│   │   │   ├── deps.py      # Dependency injections (e.g. database sessions)
│   │   │   └── v1/          # Versioned API routes
│   │   │       ├── router.py# Aggregates v1 endpoints
│   │   │       ├── videos.py# Video upload and metadata endpoints
│   │   │       └── chat.py  # RAG queries & question-answering endpoints
│   │   ├── core/            # Configuration and settings (.env loader)
│   │   ├── db/              # SQLite connection, session factory, and declarative Base
│   │   ├── models/          # SQLAlchemy ORM models (Video, TranscriptChunk, ChatMessage)
│   │   ├── schemas/         # Pydantic schemas for request/response validation
│   │   ├── services/        # Business logic layer
│   │   │   ├── video_service.py # Ingestion & FFmpeg coordinator
│   │   │   ├── ai_service.py    # Cloud AI API client (Gemini)
│   │   │   └── rag_service.py   # Chunking, search & prompt synthesis
│   │   ├── utils/           # Utility functions (FFmpeg subprocess wrappers)
│   │   └── main.py          # FastAPI application entrypoint, CORS & startup
│   ├── data/                # Local data storage (gitignored)
│   │   ├── uploads/         # Uploaded video files
│   │   └── app.db           # SQLite database
│   ├── requirements.txt     # Minimal backend dependencies
│   └── .env.example         # Environment variables template
│
├── frontend/
│   ├── src/
│   │   ├── assets/          # Icons, logos, and static image assets
│   │   ├── components/      # Modular, reusable UI components
│   │   │   ├── common/      # Generic shared UI (Navbar, buttons, loaders)
│   │   │   ├── video/       # VideoPlayer with timestamp seeking
│   │   │   └── chat/        # RAG ChatBox, message bubbles, citation chips
│   │   ├── pages/           # View layouts
│   │   │   ├── HomePage.jsx      # Video upload & library dashboard
│   │   │   └── WorkspacePage.jsx # Synchronized Video Player + Chat workspace
│   │   ├── services/        # Frontend API client (Fetch wrappers)
│   │   ├── utils/           # Formatting utilities (timestamp formatting)
│   │   ├── App.jsx          # Root view controller
│   │   ├── main.jsx         # React application entrypoint
│   │   └── index.css        # Tailwind CSS imports
│   ├── index.html           # HTML5 entrypoint
│   ├── package.json         # Frontend dependencies and scripts
│   ├── vite.config.js       # Vite configuration with API reverse proxy
│   ├── tailwind.config.js   # Tailwind CSS configuration
│   └── postcss.config.js    # PostCSS plugins
│
├── .gitignore               # Global ignore rules
└── README.md                # Project documentation
```

---

## 🛠️ Prerequisites

1. **Python 3.10+**
2. **Node.js 18+ & npm**
3. **FFmpeg**: Ensure `ffmpeg` and `ffprobe` are installed and available in your system `PATH`:
   - **Windows**: Install via `winget install Gyan.FFmpeg` or download from [gyan.dev](https://www.gyan.dev/ffmpeg/builds/) and add its `bin` folder to your system environment variables.
   - Verify by running: `ffmpeg -version`

---

## 🚀 Getting Started

### 1. Backend Setup

```bash
cd backend

# Create and activate virtual environment
python -m venv venv

# Windows:
venv\Scripts\activate
# Linux/macOS:
# source venv/bin/activate

# Install minimal dependencies
pip install -r requirements.txt

# Configure environment variables
copy .env.example .env   # On Windows (or 'cp .env.example .env' on Linux/macOS)

# Start FastAPI server
uvicorn app.main:app --reload --port 8000
```

FastAPI will start at `http://127.0.0.1:8000`. You can test the interactive API docs at `http://127.0.0.1:8000/docs`.

### 2. Frontend Setup

In a new terminal:

```bash
cd frontend

# Install dependencies
npm install

# Start Vite development server
npm run dev
```

The frontend will start at `http://localhost:5173`.
Requests to `/api/*` are automatically proxied to the backend at `http://127.0.0.1:8000`.

