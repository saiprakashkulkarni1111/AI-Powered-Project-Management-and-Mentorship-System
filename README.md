# AI Powered Project Management and Mentorship System (Aetheris OS)

<div align="center">

![Version](https://img.shields.io/badge/version-2.4-cyan?style=for-the-badge)
![React](https://img.shields.io/badge/React-18.3-61DAFB?style=for-the-badge&logo=react&logoColor=black)
![Vite](https://img.shields.io/badge/Vite-5.4-646CFF?style=for-the-badge&logo=vite&logoColor=white)
![TailwindCSS](https://img.shields.io/badge/Tailwind-3.4-38BDF8?style=for-the-badge&logo=tailwindcss&logoColor=white)
![Flask](https://img.shields.io/badge/Flask-3.x-000000?style=for-the-badge&logo=flask&logoColor=white)
![MongoDB](https://img.shields.io/badge/MongoDB-PyMongo-47A248?style=for-the-badge&logo=mongodb&logoColor=white)
![Gemini](https://img.shields.io/badge/Google_GenAI-Gemini-FF6B00?style=for-the-badge&logo=googlegemini&logoColor=white)
![License](https://img.shields.io/badge/license-MIT-10B981?style=for-the-badge)

**A full-stack academic SaaS platform for managing capstone projects, multi-agent AI mentorship, faculty oversight, and institutional governance — built with Tactile Frosted Obsidian glassmorphic design.**

[Report Bug](https://github.com/saiprakashkulkarni1111/AI-Powered-Project-Management-and-Mentorship-System/issues) · [Request Feature](https://github.com/saiprakashkulkarni1111/AI-Powered-Project-Management-and-Mentorship-System/issues)

</div>

---

## 📋 Table of Contents

- [About The Project](#-about-the-project)
- [Design System](#-design-system)
- [Features](#-features)
- [Tech Stack](#-tech-stack)
- [Project Structure](#-project-structure)
- [Getting Started](#-getting-started)
- [Deployment (Vercel)](#-deployment-vercel)
- [Technical Documentation](#-technical-documentation)
- [Role-Based Workspaces](#-role-based-workspaces)
- [AI Multi-Agent Pipeline & Voice](#-ai-multi-agent-pipeline--voice)
- [Performance Optimizations](#-performance-optimizations)
- [Keyboard Shortcuts](#-keyboard-shortcuts)
- [API Reference](#-api-reference)
- [Testing](#-testing)
- [Roadmap](#-roadmap)
- [Contributing](#-contributing)
- [License](#-license)

---

## 🛰️ About The Project

**Aetheris OS** (*AI Powered Project Management and Mentorship System*) is a role-aware full-stack web application built for academic institutions managing capstone and research projects. It provides dedicated workspaces for **Students**, **Faculty / Mentors**, and **Administrators**, backed by a **Flask 3 REST API**, **MongoDB**, and a **structured Gemini multi-agent pipeline** validated with Pydantic.

Key capabilities:
- **Multi-agent project planning** — turns a rough idea into feasibility analysis, scope, tech stack, week-by-week milestones, and risk assessments
- **Real-time project execution** — multi-project switcher, optimistic Kanban & milestone updates, timeline view, and document management
- **On-demand documentation & PDF export** — generates synopsis, methodology, and progress reports with Copy, `.md`, and formatted A4 **PDF** download
- **Voice-enabled AI mentorship** — seamless backend Gemini audio transcription + browser speech synthesis replies
- **Full student profiles & faculty oversight** — structured Academic, Location, Additional Info, and Resume Visibility profile schema with live per-project and aggregate AI token usage tracking
- **Institutional governance** — admin faculty provisioning, project registry, live analytics, and audit trail

---

## 🎨 Design System

### Visual Aesthetic: *Tactile Frosted Obsidian*

The interface layers frosted-glass panels (`glass-panel`, `glass-panel-interactive`, `glass-modal`, `glass-input`) over a deep space gradient canvas with subtle noise texture and fine grid lines.

#### Background & Surface Tokens

| Token / Class | Value | Usage |
|---|---|---|
| `--bg-dark` | `#06070B` | Root background |
| `.glass-panel` | `rgba(24, 18, 36, 0.58)` · `blur(20px) saturate(140%)` | Primary cards and panels |
| `.glass-modal` | `rgba(18, 13, 28, 0.94)` · `blur(28px)` | Elevated modals & drawers (rendered via portal for full-screen blur) |
| `.glass-input` | `rgba(14, 10, 24, 0.7)` · `blur(12px)` | Inputs, selects, and textareas |

#### Color Palette

| Role | Color | Hex | Usage |
|---|---|---|---|
| **Primary Accent** | Glacier Cyan | `#00F2FE` | Active nav, CTAs, avatar rings, links |
| **AI & Tokens Accent** | Solar Orange | `#FF6B00` | AI controls, token counters, Copilot drawer |
| **On-Track** | Teal | `#14B8A6` | Status badges, live sync indicator, interest pills |
| **Feasibility / Success** | Emerald | `#10B981` | Progress ring, approved states |
| **Critical / P0 / Private** | Neon Pink | `#FF007F` | Critical badges, delete actions, private resume notice |
| **P2 / Links** | Electric Blue | `#3B82F6` | Medium-priority badges, LinkedIn links |
| **Secondary Text** | Slate | `#94A3B8` | Descriptions, labels, metadata |
| **Primary Text** | Off-White | `#F1F5F9` | Headings, card titles |

#### Typography

| Font | Usage |
|---|---|
| **Plus Jakarta Sans / Inter** | Headings, UI hierarchy, body copy |
| **JetBrains Mono** (`font-mono-tabular`) | USNs, token counts, percentages, dates, audit timestamps |

---

## ✨ Features

### 🧑‍🎓 Student Onboarding & Workspace
- **Structured Registration & Edit Profile (4 Sections)**
  - **Academic Details**: Degree Program (`program`), USN / Registration Number (`role_number` / `usn`), College Name (`college_name`), Department / Branch (`department`), Semester (`1–8` / `Postgraduate`)
  - **Location**: Street Address (`address`), Country (`country`), State (`state`), City (`city`)
  - **Additional Info**: Editable pill tags for `skills` and `interests`, `linkedin_url`, plus optional `github_url`, `portfolio_url`, `phone`, `bio`, and `avatar_accent`
  - **Documents**: `resume_visibility` (`public` | `faculty_only` | `private`) and `resume_url` with a **View Resume** button
  - `email`, `college_name`, and `usn`/`role_number` remain read-only after creation
- **AI Project Blueprint** — runs 5 structured agents (Feasibility, Scope, Tech Stack, Milestones, Risk) with sample starter ideas and per-project AI token tracking
- **On-Demand Documentation Studio** — generates `synopsis`, `methodology`, and `progress_report` Markdown docs stored in MongoDB with **Copy to Clipboard**, **Download .md**, and **Download PDF** (formatted A4 PDF via `jsPDF`, lazy-loaded)
- **Conversational Mentor & Weekly Check-ins** — tracks completed tasks, blockers, delay days, and automatically triggers remaining-week replanning when needed (preserving completed weeks)
- **Kanban Board & Milestone Timeline** — derived from saved project milestones with optimistic UI updates and task creation
- **Document Library** — view, copy, download, and inspect generated project documents
- **AI Skill Assessment** — Gemini-generated 10-question MCQs per selected skill (up to 5 skills), graded and persisted server-side
- **Project Deletion** — portal-rendered confirmation modal that cascades check-ins, documents, and token usage logs and writes an audit event

### 👩‍🏫 Faculty / Mentor Workspace
- **Multi-Team Health Grid** — live project cards displaying health/feasibility score, progress %, risk flags, latest AI mentor check-in summary, student **USN**, **Department / Semester**, and per-project **AI Tokens Used**
- **Student Detail Modal** (`StudentDetailModal.jsx`) — live-synced view showing:
  - Total combined AI tokens used across all student projects (`Input / Output / Total / Calls`)
  - Full 4-section student profile (`Academic Details`, `Location`, `Additional Info` with skill/interest pills and links, `Documents` respecting `private` resume visibility)
  - **Projects & AI Token Usage** table with per-project status, progress %, feasibility %, latest check-in, and exact token breakdown
- **Milestone Approval Center** — review, approve, or request adjustments on student milestones
- **Document Annotation Modal** — split-screen document inspection and inline feedback UI

### 🔐 Admin Workspace
- **Live Institution Metrics** — total users, projects, average feasibility, delayed projects, high-risk projects, and institution-wide AI tokens used
- **Project Registry** — oversee and delete any project across the institution
- **Provision Faculty Account** — create faculty credentials (`POST /api/v1/admin/faculty`); faculty self-registration is disabled
- **Platform Analytics** — domain allocation and milestone compliance breakdowns from live MongoDB data
- **Audit Logs Viewer** — searchable, severity-filterable monospace audit stream with JSON export
- **RBAC Permission Matrix** — role × permission matrix UI (backend matrix endpoint pending)

### 🌐 Authentication & Global UX
- **Portal-Based JWT Auth** — separate **Student**, **Faculty / Mentor**, and **Administrator** login portals with hashed passwords, revocable JWTs (`jti`), and optional **Admin Email OTP** sign-in
- **Smart Login Errors** — distinguishes missing accounts (`ACCOUNT_NOT_FOUND` → shows a **Create New Account** card pre-filling email on self-register portals) from invalid passwords (`INVALID_CREDENTIALS` → `"Invalid email or password."`)
- **Command Palette** (`Ctrl+K` / `Cmd+K`) — quick navigation across tasks, documents, and AI tools
- **AI Copilot Drawer** — live tasks, roadmap view, risk telemetry, Ask AI check-in, voice controls, and real-time token usage footer
- **Live Sync Indicator** — background sync with `Live sync` / `Reconnecting` status badge

---

## 🛠️ Tech Stack

### Frontend (`frontend/`)
| Category | Technology |
|---|---|
| **UI Framework** | React 18.3 (Functional Components + Hooks + Context) |
| **Build Tool** | Vite 5.4 |
| **Styling** | Tailwind CSS 3.4 + PostCSS + Autoprefixer |
| **Animation** | Framer Motion 11 |
| **Icons** | Lucide React |
| **PDF Generation** | jsPDF (dynamically imported for formatted A4 Markdown-to-PDF export) |
| **Utilities** | clsx, tailwind-merge |

### Backend (`backend/`)
| Category | Technology |
|---|---|
| **API Framework** | Flask 3.x + Flask-CORS |
| **Database** | MongoDB via PyMongo + certifi |
| **Authentication** | PyJWT (HS256 + `jti` revocation) + Werkzeug password hashing + SMTP OTP |
| **AI & Validation** | Google GenAI SDK (`google-genai`) + Pydantic v2 strict schemas (`extra="forbid"`) |
| **Config & Testing** | python-dotenv, pytest, mongomock |

---

## 📁 Project Structure

```text
infosysProject/
├── LICENSE                                  # MIT License
├── vercel.json                              # Multi-service Vercel config (frontend + backend)
├── README.md
├── ARCHITECTURE.md
├── PROJECT_REPORT.md
├── DEMO_SCRIPT.md
│
├── backend/
│   ├── .env.example                         # Environment variable template
│   ├── app.py                               # Flask app, JWT auth, auth cache, DB indexes, CORS
│   ├── requirements.txt                     # Runtime dependencies
│   ├── requirements-dev.txt                 # Dev/test dependencies (pytest, mongomock)
│   ├── routes/
│   │   ├── project_agents.py                # Projects, check-ins, docs, voice, dashboard, faculty student API
│   │   └── skill_assessment.py              # Skill assessment generation & grading
│   ├── services/
│   │   └── agents/
│   │       ├── gemini_client.py             # Shared Gemini client, retries, fallback models, audio transcription
│   │       ├── models.py                    # Strict Pydantic output schemas for all agents
│   │       ├── pipeline_orchestrator.py     # Multi-agent plan orchestration & completed-week preservation
│   │       ├── usage_tracker.py             # Batched atomic MongoDB token usage tracking
│   │       ├── feasibility_scope_agent.py   # Feasibility & scope agents
│   │       ├── tech_stack_agent.py          # Technology stack recommender
│   │       ├── milestone_planner_agent.py   # Week-wise milestone planner & replanner
│   │       ├── risk_assessment_agent.py     # Risk & mitigation analyzer
│   │       ├── mentor_checkin_agent.py      # Conversational mentor check-in agent
│   │       ├── documentation_agent.py       # Synopsis, methodology & progress report generator
│   │       └── skill_assessment_agent.py    # MCQ question generator
│   └── tests/
│       ├── test_auth.py
│       ├── test_gemini_client.py
│       ├── test_pipeline.py
│       ├── test_project_agents.py
│       ├── test_skill_assessment.py
│       └── test_usage_tracker.py
│
└── frontend/
    ├── index.html                           # Vite entry HTML
    ├── package.json
    ├── vite.config.js                       # Port 3000 dev server config
    ├── tailwind.config.js
    ├── postcss.config.js
    └── src/
        ├── main.jsx
        ├── App.jsx
        ├── index.css                        # Tactile Frosted Obsidian design system tokens
        ├── context/
        │   └── AppContext.jsx               # State, caching, optimistic UI, live sync
        ├── services/
        │   └── api.js                       # REST API adapter
        ├── hooks/
        │   └── useVoiceConversation.js      # MediaRecorder → Gemini backend transcription + TTS
        ├── utils/
        │   └── downloadPdf.js               # Lazy-loaded Markdown → formatted A4 PDF exporter
        ├── data/
        │   └── mockData.js                  # Legacy reference dataset
        └── components/
            ├── common/                      # AmbientBackground, Badge, CommandPalette, EditProfileModal,
            │                                # NotificationPopover, ProfilePopover, ProjectDeleteModal,
            │                                # StudentProfileFields, TopNavigation
            ├── auth/                        # LoginPage, AuthModal (legacy)
            ├── ai/                          # AiDrawer
            ├── student/                     # StudentDashboard, ProjectBlueprint, KanbanBoard,
            │                                # TaskCard, TimelineView, DocumentManager,
            │                                # CreateTaskModal, SkillAssessment
            ├── mentor/                      # MentorDashboard, StudentDetailModal,
            │                                # MilestoneApprovalCenter, DocumentAnnotationModal
            └── admin/                       # AdminDashboard, RBACMatrix, SystemAnalytics, AuditLogsViewer
```

---

## 🚀 Getting Started

### Prerequisites
- **Node.js** ≥ 18.x & **npm** ≥ 9.x
- **Python** ≥ 3.10
- **MongoDB** (local or MongoDB Atlas URI)
- **Google Gemini API key**

### 1. Clone the repository

```bash
git clone https://github.com/saiprakashkulkarni1111/AI-Powered-Project-Management-and-Mentorship-System.git
cd AI-Powered-Project-Management-and-Mentorship-System
```

### 2. Configure and start the Backend (`backend/`)

```powershell
Copy-Item backend\.env.example backend\.env
```

Update `backend\.env` with your values:
- `MONGODB_URI` — MongoDB connection string
- `MONGODB_DATABASE` — database name (default: `aetheris`)
- `JWT_SECRET` — random secret at least **32 characters** long
- `JWT_ACCESS_TTL_MINUTES` — token lifetime in minutes (e.g., `60`)
- `ADMIN_REGISTRATION_CODE` — private code required for admin registration
- `CORS_ORIGINS` — comma-separated allowed frontend origins (includes `http://localhost:3000` and `http://127.0.0.1:3000`)
- `GEMINI_API_KEY` — Google Gemini API key
- `GEMINI_MODEL` — model name (default in code: `gemini-3.5-flash-lite`)
- `SMTP_*` — optional, only needed for administrator email OTP sign-in

Then install dependencies and start Flask:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend\requirements-dev.txt
.\.venv\Scripts\python.exe backend\app.py
```

The API runs at **http://127.0.0.1:5000/api/v1**. Check connectivity at **http://127.0.0.1:5000/api/v1/health**.

### 3. Install and start the Frontend (`frontend/`)

In a second terminal:

```bash
npm --prefix frontend install
npm --prefix frontend run dev
```

The app runs at **[http://localhost:3000](http://localhost:3000)**. Set `VITE_API_URL` to point to a custom API base URL (defaults to `http://127.0.0.1:5000/api/v1` in dev and `/api/v1` in production).

### Build for Production

```bash
npm --prefix frontend run build     # Outputs to frontend/dist/
npm --prefix frontend run preview   # Preview production build
```

---

## ▲ Deployment (Vercel)

`vercel.json` configures two services automatically:
- **`app`** (`root: "frontend"`, framework `vite`) — serves the SPA
- **`backend`** (`root: "backend"`, framework `flask`) — serves all `/api/*` routes

Configure the backend environment variables (`MONGODB_URI`, `MONGODB_DATABASE`, `JWT_SECRET`, `JWT_ACCESS_TTL_MINUTES`, `ADMIN_REGISTRATION_CODE`, `CORS_ORIGINS`, `GEMINI_API_KEY`, `GEMINI_MODEL`, and optional `SMTP_*`) in your Vercel project settings.

---

## 📚 Technical Documentation

- [Architecture and API notes](./ARCHITECTURE.md)
- [Project report](./PROJECT_REPORT.md)
- [Student, Mentor, and Admin demo script](./DEMO_SCRIPT.md)

---

## 👥 Role-Based Workspaces

Accounts are authenticated against MongoDB per portal (users cannot sign into a different role's portal).

| Role | Account Creation | Key Capabilities |
|---|---|---|
| **Student** | Self-registration in Student portal | Extended 4-section profile, AI blueprint generation, Kanban & timeline, check-ins, docs + PDF export, skill assessments |
| **Faculty / Mentor** | Provisioned by Admin (`POST /api/v1/admin/faculty`) | Multi-team health grid, Student Detail Modal (profile + resume privacy + token usage), milestone approval center, document inspection |
| **Administrator** | Registration with server-configured `ADMIN_REGISTRATION_CODE` | Live institution metrics, project registry, faculty provisioning, analytics, audit logs |

---

## 🤖 AI Multi-Agent Pipeline & Voice

All AI calls go through `backend/services/agents/gemini_client.py` with:
- Strict Pydantic JSON schema validation (`extra="forbid", strict=True`)
- Automatic retries (3 attempts) and fallback models (`gemini-3.5-flash-lite` → `gemini-3-flash-preview`)
- Real-time token tracking (`prompt_tokens`, `output_tokens`, `total_tokens`, `calls_count`, `last_model`, `last_updated_at`) persisted atomically per project in MongoDB

### Voice Input & Replies
- When `MediaRecorder` is supported, mic input in both **AI Copilot Drawer** and **Weekly Check-in** automatically records and transcribes audio via the backend `POST /api/v1/voice/transcribe` Gemini endpoint (no client-side fallback toggle needed), falling back to browser `SpeechRecognition` only if `MediaRecorder` is unavailable.
- Audio recordings are capped at 60 seconds / 4 MB and are not persisted on the server.
- Token usage from transcription is automatically attributed to the active project.
- Replies support browser speech synthesis with voice selection, playback rate, and Auto-Speak toggle.

---

## ⚡ Performance Optimizations

- **No N+1 MongoDB queries**: `list_projects`, `faculty_student_details`, and `dashboard_summary` use single batched `$in` queries (`_load_latest_checkins`, `_load_checkins_snapshot`).
- **Safe index management**: Compound indexes on `projects`, `project_checkins`, `project_documents`, `audit_events`, `users`, and `token_usage_logs` with `_ensure_index()` handling existing Atlas index name conflicts gracefully (`code 85/86`).
- **Batched token writes**: `record_token_usage_entries()` uses a single `find_one_and_update` + `insert_many` instead of looping per agent.
- **CORS preflight caching**: `max_age=86400` eliminates duplicate `OPTIONS` requests before API calls.
- **Per-app 15s TTL auth cache**: Cuts repeated `revoked_tokens` / `users` lookups per request while invalidating immediately on logout and profile updates.
- **Frontend request deduplication & optimistic UI**: Removes redundant `GET /projects` and `GET /auth/me` calls, parallelizes initial hydration and workspace refresh, applies optimistic updates on milestone/Kanban actions, caches switched project details (stale-while-revalidate), runs post-mutation syncs in the background, and polls every 20 seconds.

---

## ⌨️ Keyboard Shortcuts

| Shortcut | Action |
|---|---|
| `Ctrl + K` / `Cmd + K` | Open Command Palette |
| `Escape` | Close Command Palette / modals |
| `↑` / `↓` | Navigate Command Palette results |
| `Enter` | Execute highlighted Command Palette action |

---

## 🔌 API Reference

Base URL: `/api/v1` (dev: `http://127.0.0.1:5000/api/v1`). Protected routes expect `Authorization: Bearer <access_token>`.

| Method | Endpoint | Access | Purpose |
|---|---|---|---|
| `GET` | `/health` | Public | Check MongoDB connectivity |
| `POST` | `/auth/register` | Public | Register Student or Administrator (with `ADMIN_REGISTRATION_CODE`) |
| `POST` | `/auth/login` | Public | Authenticate by email/USN/ID + password or admin OTP (returns `ACCOUNT_NOT_FOUND` / `INVALID_CREDENTIALS` codes) |
| `POST` | `/auth/otp/request` | Public | Request 6-digit email OTP for Administrator sign-in |
| `GET` | `/auth/me` | Auth | Fetch current user & extended profile |
| `PATCH` | `/auth/profile` | Auth | Update allowed role-specific profile fields (`email`, `college_name`, `usn` read-only) |
| `POST` | `/auth/logout` | Auth | Revoke current JWT (`jti`) |
| `POST` | `/admin/faculty` | Admin | Provision a faculty account |
| `GET` | `/projects/seed-samples` | Auth | Sample starter project ideas |
| `POST` | `/projects/bootstrap` | Auth | Run 5-agent planning pipeline and persist project |
| `GET` | `/projects` | Auth | List projects (scoped for students; includes owner profile for faculty/admin) |
| `GET` | `/projects/<project_id>` | Auth | Project details, check-ins, and generated documents |
| `DELETE` | `/projects/<project_id>` | Owner / Admin | Delete project and cascade check-ins, docs, and token logs |
| `GET` | `/projects/<project_id>/token-usage` | Auth | Total and per-agent token breakdown |
| `PATCH` | `/projects/<project_id>/milestones/<week>` | Auth | Update milestone status/deliverables (`adjusted` triggers AI replanning) |
| `POST` | `/projects/<project_id>/checkin` | Auth | Submit weekly check-in, receive mentor reply & optional replan |
| `POST` | `/projects/<project_id>/documents` | Auth | Generate and save `synopsis`, `methodology`, or `progress_report` |
| `POST` | `/voice/transcribe` | Auth | Transcribe audio via Gemini and optionally log token usage to `project_id` |
| `GET` | `/dashboard/summary` | Auth | Role-scoped metrics, projects, risks, domains, docs, activity (+ `students` summary for faculty/admin) |
| `GET` | `/faculty/students/<student_id>` | Faculty / Admin | Full student profile (respecting `private` resume visibility), projects, and aggregate token totals |
| `POST` | `/skill-assessment/generate` | Auth | Generate 10 MCQs per skill (1–5 skills) |
| `POST` | `/skill-assessment/submit` | Auth | Grade and persist skill assessment results |

---

## 🧪 Testing

Run the backend test suite (71 tests using `pytest` + `mongomock`):

```powershell
$env:MONGODB_URI=''; $env:JWT_SECRET='test'; Push-Location backend; ..\.venv\Scripts\python.exe -m pytest tests -v; Pop-Location
```

Verify the frontend production build:

```bash
npm --prefix frontend run build
```

---

## 🗺️ Roadmap

- [x] Flask 3 REST API backend & MongoDB persistence
- [x] Structured Google Gemini multi-agent pipeline with Pydantic validation
- [x] Multi-project workspace & per-project / per-student AI token tracking
- [x] Formatted A4 PDF export for generated project documentation
- [x] Backend Gemini audio transcription & TTS mentor replies
- [x] Extended Student onboarding/profile schema & Faculty Student Detail oversight
- [x] Backend & frontend performance optimizations (batched queries, indexes, caching, optimistic UI)
- [ ] Live WebSocket notifications
- [ ] Drag-and-drop Kanban (`@dnd-kit`)
- [ ] Backend persistence for RBAC Permission Matrix & Document Annotations
- [ ] GitHub / GitLab commit activity feed integration
- [ ] Dark / Light mode toggle
- [ ] Internationalization (i18n)

---

## 🤝 Contributing

```bash
# 1. Fork the repository
# 2. Create your feature branch
git checkout -b feature/your-feature-name

# 3. Commit your changes (conventional commits)
git commit -m "feat: describe your change"

# 4. Push to your branch
git push origin feature/your-feature-name

# 5. Open a Pull Request against main
```

Follow the existing component structure and **Tactile Frosted Obsidian** design tokens. Use **Solar Orange (`#FF6B00`)** consistently for AI-powered features and token metrics.

---

## 📄 License

Distributed under the **MIT License**. See [LICENSE](./LICENSE) for details.

---

## 👨‍💻 Author

| Name | Role |
|---|---|
| **Saiprakash Kulkarni** | Lead Developer & Designer |

---

## 🙏 Acknowledgements

- [Linear](https://linear.app) — interaction design inspiration
- [Raycast](https://raycast.com) — Command Palette UX pattern
- [Tailwind CSS](https://tailwindcss.com) — utility-first styling
- [Framer Motion](https://www.framer.com/motion/) — animation primitives
- [Lucide Icons](https://lucide.dev) — crisp icon set
- [jsPDF](https://github.com/parallax/jsPDF) — client-side PDF generation
- [Vite](https://vitejs.dev) — fast build tooling

---

<div align="center">

Made with ❤️ for academic excellence

**Aetheris OS — AI Powered Project Management and Mentorship System** · v2.4 · MIT License

</div>
