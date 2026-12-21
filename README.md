# 🎓 LearnLens AI — Video RAG Learning Assistant

LearnLens AI is an intelligent, multimodal video learning assistant designed to transform educational lectures into interactive learning experiences.

Users can upload lecture videos or import YouTube educational videos, extract transcripts and visual slide frames, generate structured exam-ready study notes, take interactive quizzes, and ask questions with precise timestamp-grounded answers.

The application is designed for high performance and low local resource consumption, making it suitable for laptops with **8 GB RAM**.

For architecture, processing flow, data model, API, configuration, and deployment notes, see the [Technical Documentation](./TECHNICAL_DOCUMENTATION.md).

---

## ✨ Key Features

### 1. Multimodal Video Ingestion & Processing
- Upload videos in MP4, MOV, WEBM, and M4V formats.
- Import educational videos directly from YouTube.
- Extract audio from videos using FFmpeg.
- Automatically sample video frames at regular intervals.
- Generate transcripts using speech-to-text processing.
- Extract slide text using Tesseract OCR.

### 2. Timestamp-Grounded Multimodal RAG
- Retrieve relevant information from lecture transcripts.
- Process contextual transcript chunks with timestamps.
- Generate normalized embeddings locally with Sentence Transformers.
- AI-powered question answering using retrieved lecture context.
- Provide relevant timestamps for answers.
- Navigate directly to the corresponding video position.
- Use visual frames as supporting evidence when available.

### 3. Persistent Chat History & Multi-User Isolation
- Save conversations and messages in SQLite.
- Restore previous chat sessions.
- Maintain chat history after page navigation and browser reloads.
- Keep videos, conversations, and study notes isolated between user accounts.

### 4. Automated Study Tools

**Study Notes Generator**
- Generate concise, structured college notes from lecture transcripts and useful slide evidence.
- Filter talking-head, empty, blurry, transition, irrelevant, and near-duplicate frames while retaining educational visuals.
- Organize notes around relevant concepts, definitions, formulas, examples, code, diagrams, key points, and summaries.
- Split long lectures into ordered requests using an 8,000 TPM default budget and tokenizer-based estimates; tune with `STUDY_NOTES_TPM_LIMIT`, `STUDY_NOTES_TPM_SAFETY_MARGIN`, `STUDY_NOTES_MAX_INPUT_TOKENS`, and `STUDY_NOTES_OUTPUT_TOKEN_RESERVE`.
- Download complete notes as paginated PDF or editable Word (.docx), including tables, code, and relevant slide images.

**Interactive Quiz Generator**
- Generate multiple-choice questions.
- Support conceptual, definition-based, and application-based questions.
- Provide instant scoring.
- Display correct answers and explanations.

**Conversation History**
- Save previous question-and-answer sessions.
- Review previous discussions.
- Access relevant timestamps from chat history.

### 5. Modern Responsive User Interface
- Modern dark navy and purple interface.
- Responsive design for desktop, tablet, and mobile.
- Interactive video player.
- Transcript browsing.
- Visual frame gallery.
- Navigation between Dashboard, AI Assistant, Study Notes, Quiz, History, and Settings.

---

## ⚡ 8 GB RAM Optimization

LearnLens AI is designed to reduce local hardware requirements through the following approaches:

1. **Local Embedding Processing:** Uses a cached Sentence Transformers model for embeddings and Groq for language generation.
2. **SQLite Database:** Uses an embedded SQLite database with WAL mode to avoid a separate database server.
3. **FFmpeg Processing:** Uses lightweight command-line subprocesses for video and audio processing.
4. **React and Vite:** Uses a modern frontend development environment designed for efficient local execution.

Actual memory usage depends on video size, processing workload, browser usage, and system configuration.

---

## 🛠️ Technology Stack

| Component | Technology |
|---|---|
| Frontend | React.js |
| Build Tool | Vite |
| Styling | Tailwind CSS |
| Backend | Python, FastAPI |
| Database | SQLite |
| ORM | SQLAlchemy |
| AI Model | Groq |
| Embeddings | Sentence Transformers (`all-MiniLM-L6-v2`) |
| Video Processing | FFmpeg |
| Speech Processing | Speech-to-Text |
| OCR | Tesseract OCR |
| Authentication | JWT |
| API Communication | REST API |

---

## 📁 Project Structure

```text
learning-assistent/
│
├── backend/
│   ├── app/
│   │   ├── api/
│   │   │   ├── deps.py
│   │   │   ├── ownership.py
│   │   │   ├── endpoints.py  # compatibility exports
│   │   │   └── routers/
│   │   │       ├── auth.py
│   │   │       ├── videos.py
│   │   │   ├── helpers.py
│   │   │       ├── youtube.py
│   │   │       ├── transcripts.py
│   │   │       ├── quizzes.py
│   │   │       ├── notes.py
│   │   │       ├── chat.py
│   │   │       ├── exports.py
│   │   │       ├── health.py
│   │   │       └── router.py
│   │   │
│   │   ├── core/
│   │   │   ├── config.py
│   │   │   └── security.py
│   │   │
│   │   ├── db/
│   │   │   ├── base.py
│   │   │   ├── seed.py
│   │   │   └── session.py
│   │   │
│   │   ├── models/
│   │   │   └── models.py
│   │   │
│   │   ├── schemas/
│   │   │   └── schemas.py
│   │   │
│   │   ├── services/
│   │   │   ├── ai_service.py
│   │   │   ├── ocr_service.py
│   │   │   ├── rag_service.py
│   │   │   ├── video_processor.py
│   │   │   └── youtube_service.py
│   │   │
│   │   ├── utils/
│   │   │   └── ffmpeg.py
│   │   │
│   │   └── main.py
│   │
│   ├── data/
│   │   ├── uploads/
│   │   ├── frames/
│   │   └── app.db
│   │
│   ├── requirements.txt
│   └── .env.example
│
├── frontend/
│   ├── src/
│   │   ├── components/
│   │   ├── contexts/
│   │   ├── pages/
│   │   ├── services/
│   │   ├── utils/
│   │   ├── App.jsx
│   │   ├── main.jsx
│   │   └── index.css
│   │
│   ├── index.html
│   ├── package.json
│   ├── vite.config.js
│   ├── tailwind.config.js
│   └── postcss.config.js
│
├── .gitignore
└── README.md
```

---

## 🛠️ Prerequisites

Install the following software before running the application:

1. Python 3.10 or higher.
2. Node.js 18 or higher.
3. npm.
4. FFmpeg and FFprobe.
5. Tesseract OCR.
6. Groq API key for language generation.

### Install FFmpeg on Windows

Open PowerShell:

```powershell
winget install Gyan.FFmpeg
```

Verify installation:

```powershell
ffmpeg -version
ffprobe -version
```

### Install Tesseract OCR

Download the Windows installer:

https://github.com/UB-Mannheim/tesseract/wiki

Verify installation:

```powershell
tesseract --version
```

### Get a Groq API Key

1. Visit https://console.groq.com/keys
2. Create an API key.
3. Store the key securely in your backend environment file.

---

## 🚀 Installation and Setup

### Step 1: Clone the Repository

```bash
git clone https://github.com/YaminiParasuraman/learningAssistent.git
```

Navigate to the project:

```bash
cd learningAssistent
```

### Step 2: Backend Setup

Navigate to the backend:

```bash
cd backend
```

Create a virtual environment:

```bash
python -m venv venv
```

Activate the environment on Windows PowerShell:

```powershell
.\venv\Scripts\Activate.ps1
```

Install dependencies:

```bash
pip install -r requirements.txt
```

Create the environment file:

```powershell
Copy-Item .env.example .env
```

Open `backend/.env` and configure your Groq API key.

Example:

```env
GROQ_API_KEY=your_groq_api_key
```

After setup, start the backend from the repository root (the folder containing `backend/`):

```powershell
.\backend\venv\Scripts\python.exe .\backend\dev_server.py
```

On Windows, use this project launcher instead of invoking Uvicorn's `--reload`
directly. It waits for the application health endpoint before restarting a
worker, avoiding interruption while Python is still importing the new worker.
cd
Backend API:

http://127.0.0.1:8000

Swagger API Documentation:

http://127.0.0.1:8000/docs

### Step 3: Frontend Setup

Open another terminal.

Navigate to the frontend:

```bash
cd frontend
```

Install dependencies:

```bash
npm install
```

Start the frontend:

```bash
npm run dev
```

Open the application:

http://localhost:5173

---

## 🧪 Testing

### Backend Testing

If the corresponding test files are present:

```bash
cd backend
python tests/run_24_scenarios.py
python tests/test_auth_suite.py
```

### Frontend Testing

Navigate to the frontend:

```bash
cd frontend
```

Run the production build:

```bash
npm run build
```

A successful build generates the production files in the `dist` directory.

---

## 🔒 Security and Privacy

- Passwords are securely hashed using PBKDF2-HMAC-SHA256 with individual salts, as implemented in the authentication system.
- JWT tokens are used for authenticated API access.
- User-specific video and frame storage is maintained.
- Database ownership checks protect user-specific resources.
- API keys are stored in environment variables.
- Private videos, database files, and user information should not be committed to a public repository.

---

## 🎯 Project Objective

The main objective of LearnLens AI is to make video-based learning more interactive, efficient, and accessible.

By combining Artificial Intelligence, Retrieval-Augmented Generation, multimodal video processing, and automated study tools, LearnLens AI transforms recorded lectures into searchable and interactive learning resources.

Students can understand concepts, ask questions, generate notes, practice quizzes, and revise lecture content more effectively.

---

## 👩‍💻 Project Information

**Project Name:** LearnLens AI

**Project Type:** AI-Powered Video Learning Assistant

**Repository:** https://github.com/YaminiParasuraman/learningAssistent

**Primary Technologies:** React, FastAPI, Python, SQLite, Groq, Sentence Transformers, FFmpeg

---

⭐ If you find this project useful, consider giving the repository a star on GitHub.


---

## Tools & Technologies Used

### Frontend
- **React 18** (`react`, `react-dom`) — Component-based UI
- **Vite 5** (`vite`, `@vitejs/plugin-react`) — Fast dev server and production bundler
- **Tailwind CSS 3** (`tailwindcss`, `postcss`, `autoprefixer`) — Utility-first styling with class-based Dark/Light theme support
- **Lucide React** (`lucide-react`) — Icon library

### Backend
- **FastAPI** (`fastapi`) — REST API framework
- **Uvicorn** (`uvicorn[standard]`) — ASGI web server
- **SQLAlchemy 2** (`sqlalchemy`) — ORM and database layer
- **Pydantic & Pydantic Settings** (`pydantic`, `pydantic-settings`) — Request/response validation and configuration
- **Python Multipart** (`python-multipart`) — File upload handling
- **Authentication & Security** (`passlib[bcrypt]`, `python-jose[cryptography]`) — Password hashing and JWT authentication

### AI, RAG, Speech & Media Processing
- **Groq SDK** (`groq`) — Cloud LLM inference for RAG answers, study notes, and quiz generation
- **Sentence Transformers** (`sentence-transformers`) — Local vector embeddings for semantic similarity search
- **Faster Whisper** (`faster-whisper`) — Local speech-to-text transcription
- **Tesserocr & Pillow** (`tesserocr`, `Pillow`) — OCR text extraction from lecture video frames
- **FFmpeg** (`imageio-ffmpeg`) — Video duration probing, audio extraction, and frame capture
- **YouTube Integration** (`youtube-transcript-api`, `yt-dlp`) — YouTube transcript and metadata extraction
- **Tiktoken** (`tiktoken`) — Token counting/chunking utilities
- **Document Export** (`reportlab`, `python-docx`) — PDF and DOCX export support

### Database
- **SQLite** (`app.db`) — The application's only supported relational database

### Testing & HTTP
- **HTTPX** (`httpx`) — HTTP client for API testing
