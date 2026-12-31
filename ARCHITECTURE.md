# Aetheris OS Architecture

## System overview

Aetheris OS is a React single-page application backed by a Flask JSON API. Flask authenticates users with signed access tokens and persists institutional data in MongoDB. Gemini provides structured agent output for project planning, risk review, mentorship, documentation, and skill assessment.

```text
React UI
  Student / Mentor / Admin dashboards
       |
       | src/services/api.js (Bearer token, JSON, API errors)
       v
Flask API (/api/v1)
  auth | projects | dashboard | skill assessment
       |
       +---- MongoDB (users, projects, check-ins, documents, results, audit events)
       |
       +---- google-genai client
               Pydantic output schema -> Gemini model -> validated JSON
```

## Frontend

- `src/main.jsx` mounts `App` and global styles from `src/index.css`.
- `src/App.jsx` selects the role dashboard inside `AppProvider`.
- `src/context/AppContext.jsx` hydrates the authenticated user and project state; it coordinates project selection, milestones, check-ins, documents, and dashboard summaries.
- `src/services/api.js` is the shared API adapter. It adds the stored Bearer token, parses API responses, and reports transport and server errors to the caller.
- `StudentDashboard.jsx` derives Kanban tasks and timeline milestones from the active saved plan. Mentor and Admin dashboards consume the authenticated `/dashboard/summary` response.
- The visual system is defined in `src/index.css`: the `#06070B` canvas, frosted glass components, cyan/teal/green/orange/pink/blue accents, Plus Jakarta Sans, and JetBrains Mono.

## Backend and persistence

- `backend/app.py` initializes Flask, MongoDB indexes, CORS, authentication endpoints, and application error handlers.
- `backend/routes/project_agents.py` implements project bootstrap, detail/list, milestone updates, check-ins, document generation, and dashboard summaries.
- `backend/routes/skill_assessment.py` implements authenticated question generation and scoring.
- `backend/services/agents/models.py` defines strict Pydantic response models. Extra fields and coercive values are rejected before the API persists agent results.
- `backend/services/agents/gemini_client.py` configures the Gemini client, timeouts, transient retries, model fallbacks, and clean runtime errors.

MongoDB collections used by the application include `users`, `projects`, `project_checkins`, `project_documents`, `audit_events`, `skill_assessments`, and `skill_assessment_results`. Student list and dashboard queries are restricted to the signed-in student's projects; faculty and administrators can view the institution-wide summary. Project access is checked at the route boundary.

## Agent pipeline

### Project bootstrap

`POST /api/v1/projects/bootstrap` validates the request and passes the project context to `pipeline_orchestrator.generate_project_plan`:

1. Feasibility assessment
2. Scope definition
3. Technology recommendation
4. Week-wise milestone planning
5. Risk assessment and mitigation

Each model response is requested as JSON against a Pydantic JSON schema, parsed, and validated before saving the resulting plan in MongoDB. The pipeline enforces the requested week count.

### Check-in and replanning

`POST /api/v1/projects/<id>/checkin` saves completed tasks, blockers, delay, and the student's message with a mentor assessment. If `requires_plan_adjustment` is true, the planner receives the saved plan and check-in context. Completed milestones are copied from the saved plan without changing their contents; remaining weeks use the new plan. The revision is appended to `plan_revisions`.

`PATCH /api/v1/projects/<id>/milestones/<week>` persists the milestone status. Changing a milestone to `adjusted` invokes replanning with the current plan and adjusted week; completed weeks remain unchanged.

### Documentation

`POST /api/v1/projects/<id>/documents` accepts `synopsis`, `methodology`, or `progress_report`. The documentation agent receives saved project state and up to ten recent check-ins. It returns `title`, `summary`, and Markdown content, which the route stores with the project.

### Voice transcription

Browser speech recognition remains the default and does not use the Aetheris API. If a user explicitly enables the Gemini voice fallback, the browser records audio until the user stops recording and uploads it to `POST /api/v1/voice/transcribe`. The authenticated route limits the upload, sends it to Gemini for transcription, and does not persist the audio.

## API routes

All routes use the `/api/v1` prefix. Protected routes require `Authorization: Bearer <access_token>`.

| Method | Route | Authentication / behavior |
|---|---|---|
| `GET` | `/health` | Public MongoDB health check |
| `POST` | `/auth/register` | Public student or institution administrator registration |
| `POST` | `/auth/login` | Public password or eligible administrator OTP sign-in |
| `POST` | `/auth/otp/request` | Public administrator OTP request |
| `GET` | `/auth/me` | Authenticated current user |
| `PATCH` | `/auth/profile` | Authenticated profile update |
| `POST` | `/auth/logout` | Authenticated token revocation |
| `POST` | `/admin/faculty` | Administrator-only faculty provisioning |
| `GET` | `/projects/seed-samples` | Authenticated sample project ideas |
| `POST` | `/projects/bootstrap` | Authenticated agent-driven plan creation |
| `GET` | `/projects` | Authenticated, role-scoped project list |
| `GET` | `/projects/<id>` | Authenticated project, check-ins, and documents |
| `PATCH` | `/projects/<id>/milestones/<week>` | Update a milestone; `adjusted` triggers replanning |
| `POST` | `/projects/<id>/checkin` | Save mentor check-in and optionally revise plan |
| `POST` | `/projects/<id>/documents` | Generate and persist a project document |
| `POST` | `/voice/transcribe` | Authenticated, opt-in audio transcription; recordings are not stored |
| `GET` | `/dashboard/summary` | Role-scoped metrics, projects, domain counts, risks, check-ins, documents, and audit activity |
| `POST` | `/skill-assessment/generate` | Generate authenticated assessment questions |
| `POST` | `/skill-assessment/submit` | Score and persist an assessment result |

## Configuration and local run

Copy `backend/.env.example` to `backend/.env`, then configure a MongoDB URI, a private JWT secret of at least 32 characters, the administrator registration code, and a Gemini API key. `GEMINI_MODEL` is configurable; the client has verified fallback model IDs for transient provider failures. Do not commit `.env` or put credentials in frontend code.

From the repository root:

```powershell
npm run dev
```

Vite is configured for `http://localhost:3000`. In another terminal:

```powershell
Set-Location backend
.\.venv\Scripts\python.exe app.py
```

The API listens on `http://127.0.0.1:5000`; check `http://127.0.0.1:5000/api/v1/health`. Backend tests run with `.\.venv\Scripts\python.exe -m pytest -q` from `backend`. The frontend production build is checked with `npm run build` from the repository root.
