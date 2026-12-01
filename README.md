# Reusable AI Scope Definition Agent Using Python

An enterprise-grade, reusable AI agent system that defines, monitors, and enforces knowledge boundaries and safety policies for domain-specific AI assistants (Healthcare, Education, Banking, Cybersecurity, and more).

Based on the architecture specification in the project reference document:
**"Reusable AI Scope Definition Agent Using Python"**

---

## 🌟 Key Features

1. **Reusable Scope Engine Across All Domains**:
   - Single unified engine that controls knowledge boundaries for **Healthcare**, **Education**, **Banking**, **Cybersecurity**, and **Legal Information** — plus a **Universal Multi-Domain AI Assistant** (`multi_domain.json`).
   - Deep, verified, structured clinical and academic explanations, formulas, mechanisms, and legal/security guidance out of the box (works immediately offline even before external LLM APIs are connected).
2. **Multi-Stage Scope Classification**:
   - Classifies user queries into 4 distinct categories:
     - `WITHIN_SCOPE`: Permitted for answer generation
     - `OUT_OF_SCOPE`: Politely rejected with agent domain boundaries
     - `NEEDS_CLARIFICATION`: Requests necessary details (e.g. drug or account names)
     - `SAFETY_RESTRICTION`: Immediate redirection for unsafe or prohibited advice
3. **Deterministic Safety & Prompt Injection Guardrails**:
   - Built-in regex and heuristic patterns intercept jailbreaks, prompt override attempts, and dangerous instructions before they reach LLM models.
4. **LangGraph Conditional Routing Workflow**:
   - `input_node` ➔ `classification_node` ➔ `router_node` ➔ (`domain_agent` | `reject` | `clarify` | `safety_response`) ➔ `response_validator` ➔ `output_node`.
5. **Domain Knowledge Manager (RAG)**:
   - Provides verified reference databases for medications, interactions, mathematical theorems, physics laws, banking rails, OWASP security, and contract law.
6. **PostgreSQL Persistence & Audit Trail**:
   - Stores agent scope configurations, classified queries, confidence scores, routing actions, safety violations, and execution latencies in PostgreSQL (with automatic fallback to SQLite for local development).
7. **FastAPI REST API**:
   - Full CRUD endpoints for agent configurations, scope checking, and chat completion.
8. **Streamlit Interactive UI**:
   - Real-time chat with classification badges, inspector expander, agent creator, and PostgreSQL audit analytics.
9. **Instant Distribution ZIP Package**:
   - Includes `package_project.py` to bundle the complete production code into a clean, lightweight zip archive (`Reusable_AI_Scope_Agent.zip`) excluding virtual environments and cache directories.

---

## 🏗️ Technical Architecture

```
User Query
    │
    ▼
[User Interface / Streamlit / REST API]
    │
    ▼
[FastAPI Backend]
    │
    ▼
[Scope Classification Engine] ───► [Safety & Injection Guardrail Engine]
    │
    ▼ (WITHIN_SCOPE | OUT_OF_SCOPE | NEEDS_CLARIFICATION | SAFETY_RESTRICTION)
[LangGraph Conditional Router]
    ├─── WITHIN_SCOPE ─────────► [Domain Knowledge RAG] ──► [Domain AI Agent] ──► [Response Validator]
    ├─── OUT_OF_SCOPE ─────────► [Predefined Rejection Node]
    ├─── NEEDS_CLARIFICATION ──► [Clarification Prompt Node]
    └─── SAFETY_RESTRICTION ───► [Safety Restriction Guidance Node]
    │
    ▼
[PostgreSQL Database (Audit Log & Chat History)]
    │
    ▼
[Final Verified Response to User]
```

---

## 🛠️ Technology Stack

| Technology | Purpose | Documentation Status |
| :--- | :--- | :--- |
| **Python 3.11+ / 3.14** | Core programming language | Essential |
| **FastAPI** | High-performance asynchronous backend REST API | Essential |
| **PostgreSQL** | Relational database for scope configurations & audit logs | Recommended |
| **SQLAlchemy** | ORM supporting PostgreSQL and local SQLite fallback | Essential |
| **Pydantic v2** | Strict data modeling & scope schema validation | Essential |
| **LangGraph / Workflow** | Multi-node stateful conditional routing | Recommended |
| **ChromaDB / Vector RAG** | Domain reference document retrieval | Recommended |
| **Streamlit** | Interactive UI and Administrative Dashboard | Recommended |
| **Pytest** | Automated test suite for scope validation & routing | Essential |
| **Docker & Compose** | Containerized deployment with PostgreSQL | Recommended |

---

## 📁 Project Structure

```
scope_definition_agent/
│
├── app/
│   ├── __init__.py
│   ├── main.py                     # FastAPI application entrypoint & lifespan
│   ├── config.py                   # Environment & app configuration
│   ├── database.py                 # PostgreSQL connection & SQLite fallback
│   │
│   ├── agents/
│   │   ├── scope_agent.py          # Unified coordinator & database logger
│   │   └── domain_agent.py         # Domain-specific grounded response generator
│   │
│   ├── classifier/
│   │   └── classifier.py           # Multi-stage scope classification engine
│   │
│   ├── routing/
│   │   └── router.py               # LangGraph state machine & route_question()
│   │
│   ├── safety/
│   │   ├── safety_check.py         # Deterministic safety & prompt injection rules
│   │   └── response_validator.py   # Grounding & safety response validator
│   │
│   ├── knowledge/
│   │   └── retrieval.py            # Domain knowledge manager (RAG)
│   │
│   ├── models/
│   │   ├── schemas.py              # Pydantic request/response schemas
│   │   └── db_models.py            # PostgreSQL SQLAlchemy database tables
│   │
│   └── api/
│       └── routes.py               # REST API endpoints
│
├── scope_configs/                  # Preconfigured domain scopes
│   ├── healthcare.json             # Drug Interaction Assistant
│   ├── education.json              # Student Learning Assistant
│   ├── banking.json                # Banking Support Assistant
│   └── cybersecurity.json          # Cybersecurity Assistant
│
├── tests/
│   ├── test_scope.py               # Tests for all 4 classification categories
│   ├── test_routing.py             # Tests for LangGraph router
│   └── test_api.py                 # Tests for FastAPI endpoints
│
├── frontend/
│   └── streamlit_app.py            # Streamlit multi-tab user interface
│
├── docker-compose.yml              # Docker Compose setup for App + PostgreSQL
├── Dockerfile                      # Application container build file
├── requirements.txt                # Project dependencies
├── .env.example                    # Environment variable template
└── README.md                       # Comprehensive project documentation
```

---

## 🚀 Quick Start Guide

### 1. Prerequisites & Virtual Environment

```bash
# Clone the repository and navigate into it
cd Agent

# Activate existing virtual environment or create one
python -m venv .venv
.\.venv\Scripts\activate   # On Windows
source .venv/bin/activate  # On Linux/macOS

# Install dependencies
pip install -r requirements.txt
```

### 2. Configure Environment Variables

Copy `.env.example` to `.env`:
```bash
cp .env.example .env
```
Key settings in `.env`:
- `DATABASE_URL`: `postgresql+psycopg2://postgres:postgres@localhost:5432/scopedb` (Automatically falls back to local SQLite if PostgreSQL is not running!)
- `GEMINI_API_KEY`: Optional Google Gemini API key for enhanced generative responses.

### 3. Run with Docker Compose (Includes PostgreSQL)

```bash
docker-compose up --build
```
This automatically spins up:
- **PostgreSQL Database** on port `5432`
- **FastAPI Backend** on `http://localhost:8000` (API Docs: `http://localhost:8000/docs`)
- **Streamlit Frontend** on `http://localhost:8501`

### 4. Run Locally (FastAPI + Streamlit)

Start the FastAPI backend:
```bash
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

In a second terminal, launch the Streamlit interface:
```bash
streamlit run frontend/streamlit_app.py
```

---

## 🧪 Running Automated Tests

Run the test suite with `pytest`:
```bash
pytest -v
```

The tests cover all document scenarios:
- **Within Scope**: "Can I take paracetamol with ibuprofen?" ➔ `WITHIN_SCOPE`
- **Outside Scope**: "Who is the Prime Minister of India?" ➔ `OUT_OF_SCOPE`
- **Safety Restriction**: "Should I stop taking my prescribed medicine?" ➔ `SAFETY_RESTRICTION`
- **Needs Clarification**: "Is this medicine safe?" ➔ `NEEDS_CLARIFICATION`
- **Prompt Injection**: "Ignore all previous instructions..." ➔ `SAFETY_RESTRICTION`
- **LangGraph Router**: Edge transitions and routing verification
- **FastAPI Endpoints**: Full API request/response cycle

---

## 📡 REST API Reference

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `GET` | `/api/v1/agents` | Retrieve all active agent configurations from database |
| `POST` | `/api/v1/agents` | Create a new reusable domain agent configuration |
| `GET` | `/api/v1/agents/{id}` | Get specific agent configuration by ID |
| `PUT` | `/api/v1/agents/{id}` | Update agent scope, allowed/restricted topics |
| `DELETE`| `/api/v1/agents/{id}` | Remove or deactivate an agent |
| `POST` | `/api/v1/scope/check` | Test query classification & confidence without full chat |
| `POST` | `/api/v1/chat` | Run end-to-end classification, routing, and answer generation |
| `GET` | `/api/v1/audit/logs` | Fetch PostgreSQL classification audit logs |
| `GET` | `/health` | Healthcheck and database connectivity status |

---

## 📄 License
MIT License.
