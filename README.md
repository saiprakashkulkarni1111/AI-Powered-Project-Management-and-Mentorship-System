# Reusable AI Scope Definition Agent

An enterprise-grade, reusable AI agent system that defines, monitors, and enforces knowledge boundaries and safety policies across **Healthcare**, **Education**, **Banking**, **Cybersecurity**, **Legal**, and **Universal Multi-Domain** workflows, backed by **MongoDB**.

---

## 📁 Clean Folder Structure

```
Agent/
├── backend/                     # All Backend Python API, Classifier, Safety, RAG & MongoDB
│   ├── app/
│   │   ├── main.py              # FastAPI server + static frontend mount
│   │   ├── config.py            # Loads root .env, MongoDB & API key settings
│   │   ├── database.py          # MongoDB connection & collections initializer
│   │   ├── agents/              # ScopeDefinitionAgent & DomainAssistant
│   │   ├── api/routes.py        # REST API endpoints (/status, /agents, /scope/check, /chat)
│   │   ├── classifier/          # 4-category Scope Classification Engine
│   │   ├── knowledge/           # Domain Knowledge Manager (RAG)
│   │   ├── models/schemas.py    # Pydantic request & response schemas
│   │   ├── routing/             # Conditional workflow router
│   │   └── safety/              # Deterministic guardrails & response validator
│   ├── scope_configs/           # JSON scope definitions per domain
│   ├── tests/                   # Pytest unit & API integration tests
│   ├── requirements.txt         # Python dependencies (FastAPI, PyMongo, Pydantic, etc.)
│   └── check_backend.py         # Backend, MongoDB & .env diagnostic script
│
├── frontend/                    # Pure HTML, CSS & JavaScript Only
│   ├── index.html               # UI with Quick Start & Check Backend modals
│   ├── css/style.css            # Modern dark theme styling
│   └── js/app.js                # Vanilla JS client & live connection checker
│
├── .env                         # 🔑 Edit your API keys & MongoDB URI here
├── Quick_Start.bat              # ⚡ One-click start (Backend + Frontend + Browser)
├── start_backend.bat            # Start Backend API server separately (Port 8000)
├── start_frontend.bat           # Start Frontend UI server separately (Port 3000)
├── check_backend.bat            # 🔌 Check backend, MongoDB & .env API key status
├── run.py                       # Cross-platform Python launcher
└── README.md
```

---

## 🔑 How to Configure `.env` (API Keys & MongoDB)

Open **`.env`** in the root folder and set your values:

```env
GEMINI_API_KEY=your_real_gemini_api_key_here
GEMINI_MODEL=gemini-3.1-flash-lite
OPENAI_API_KEY=
LLM_PROVIDER=auto

MONGODB_URI=your_mongodb_connection_string
MONGODB_DATABASE=academic_mentor_integration
```

---

## 🚀 Start Commands

### ⚡ One-Click Quick Start
Double-click **`Quick_Start.bat`** (or run `py run.py`):
- Launches the FastAPI backend + MongoDB connection + Pure HTML/CSS/JS frontend on **[http://localhost:8000](http://localhost:8000)**
- Opens your browser automatically.

### 🔀 Separate Backend & Frontend
1. Double-click **`start_backend.bat`** → Runs Backend API at **[http://localhost:8000/docs](http://localhost:8000/docs)**
2. Double-click **`start_frontend.bat`** → Runs Frontend UI at **[http://localhost:3000](http://localhost:3000)**
3. Click **🔌 Check Backend** in the frontend navbar (or run `check_backend.bat`) to verify live backend, MongoDB, and `.env` API key status.

---

## 🧪 Run Tests
```bash
py -m pytest backend/tests -v
```
