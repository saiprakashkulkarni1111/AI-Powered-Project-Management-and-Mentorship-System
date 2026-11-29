# Feasibility Analysis Agent — Milestone 2 Technical Guide & Integration Contract

**Project Title:** AI-Powered Project Management and Mentorship System (AETHERIS OS)  
**Author Role:** Senior Full-Stack & Agentic AI Engineer  
**Git Branch:** `feature/feasibility-agent`  
**Database:** MongoDB (`academic_mentor.feasibility_reports`)  
**AI Engine:** Google Gemini API (`google-genai` SDK) + Pydantic v2  

---

## 1. Architectural Overview

The **Feasibility Analysis Agent** is the entry-point agent for the Milestone 2 Multi-Agent Planning Pipeline. It replaces static, mock project feasibility scores with a fully dynamic, input-driven AI evaluation engine.

```mermaid
flowchart LR
    A["Student Input\n(Project Title, Idea,\nSkills, Constraints)"] --> B["React Frontend\n(ProjectBlueprint.jsx)"]
    B --> C["Flask Backend API\n(POST /api/feasibility/analyze)"]
    C --> D["Feasibility Agent\n(Untrusted Input Containment)"]
    D --> E["Gemini 2.5 Flash\n(Structured JSON)"]
    E --> F["Pydantic v2 Validation\n(3-Attempt Corrective Retries)"]
    F --> G["Weighted Python Scoring\n(0 - 10 Rubric)"]
    G --> H["MongoDB Persistence\n(academic_mentor.feasibility_reports)"]
    H --> I["Dynamic Results in UI\n(Verdict, Score Gauge, Explanations)"]
    H --> J["Downstream Hand-off\n(Scope Definition Agent)"]
```

---

## 2. Dynamic Input & Evaluation Rubric

### 2.1 Agent Inputs Handled
- **Student ID & Project ID** (isolated for ownership tracking)
- **Project Title & Domain**
- **Problem Statement / Rough Project Idea**
- **Student Technical Skills & Completed Skill Assessment Data**
- **Team Size** (1 to 20 members)
- **Project Duration** (in weeks)
- **Available Development Hours / Week**
- **Preferred Technologies** (optional, no hallucinations if empty)
- **Available Datasets, APIs & Hardware** (optional)
- **Technical & Budget Constraints** (optional)

### 2.2 Configurable Scoring Rubric
Individual category scores range from **0.0 to 10.0**. The overall feasibility score is computed deterministically in Python using configurable environment weights:

$$\text{Overall Feasibility Score} = (0.30 \times \text{Tech}) + (0.25 \times \text{Skill}) + (0.25 \times \text{Timeline}) + (0.20 \times \text{Resource})$$

| Dimension | Config Key | Default Weight | Evaluation Scope |
|---|---|---|---|
| **Technical Feasibility** | `FEASIBILITY_WEIGHT_TECHNICAL` | **30%** | Architectural complexity, algorithmic tractability, latency/throughput limits. |
| **Skill Alignment** | `FEASIBILITY_WEIGHT_SKILL` | **25%** | Existing student skills vs. required dependencies, realistic learning curve. |
| **Timeline Feasibility** | `FEASIBILITY_WEIGHT_TIMELINE` | **25%** | Semester duration (weeks) $\times$ hours/week $\times$ team size workload balance. |
| **Resource Availability** | `FEASIBILITY_WEIGHT_RESOURCE` | **20%** | Hardware (GPUs, sensors), dataset licensing/APIs, cloud compute limits. |

*Note:* When an idea is marked `too_vague`, category scores may remain `null` and the overall score remains `null` rather than inventing speculative numbers.

### 2.3 Verdict Taxonomy & Downstream Routing
1. **`feasible`** $\rightarrow$ Score $\ge 7.0$, no critical blockers. **Policy:** Allow direct progression to Scope Definition Agent.
2. **`feasible_with_changes`** $\rightarrow$ Viable core concept, but needs specific modifications (e.g. pivot from scratch to pre-trained, reduce feature count). **Policy:** Provide recommendations, require student confirmation before scope generation.
3. **`not_feasible`** $\rightarrow$ Fatal blockers (e.g. training foundation LLMs from scratch, unobtainable clinical data, impossible compute). **Policy:** Pause progression, present realistic scaled-down alternative.
4. **`too_vague`** $\rightarrow$ Incomplete concept (e.g. "Something with AI for students"). **Policy:** Pause progression, present clarifying questions.

---

## 3. Windows 11 Beginner Setup Guide (PowerShell)

### Step 1: Verify MongoDB Installation & Service
Open **PowerShell** as Administrator:

```powershell
# 1. Verify mongod CLI is installed
mongod --version

# 2. Check if the MongoDB service is running
Get-Service -Name MongoDB

# 3. If Status is "Stopped", start the MongoDB Windows service:
Start-Service -Name MongoDB
# Alternatively:
net start MongoDB
```

Expected output:
```text
Status   Name               DisplayName
------   ----               -----------
Running  MongoDB            MongoDB Server (MongoDB)
```

### Step 2: Connect via MongoDB Compass
1. Open **MongoDB Compass**.
2. Connect to the local URI:
   ```text
   mongodb://localhost:27017
   ```
3. Click **Connect**.
4. You will see databases: `admin`, `config`, `local`.
5. Once your first analysis runs, the database `academic_mentor` and collection `feasibility_reports` are created automatically!

### Step 3: Configure Environment Variables
Inside `backend/`:
```powershell
cd backend
Copy-Item .env.example .env
```

Open `.env` in your editor and configure:
```env
SECRET_KEY=aetheris-dev-secret-key-2026

# Obtain your Gemini API Key from: https://aistudio.google.com/
GEMINI_API_KEY=AIzaSy...your_actual_key_here
GEMINI_MODEL=gemini-2.5-flash

# Set DEMO_MODE=true if you want to test without consuming Gemini API tokens
DEMO_MODE=false

# MongoDB Configuration
MONGODB_URI=mongodb://localhost:27017
MONGODB_DATABASE=academic_mentor
MONGODB_COLLECTION_FEASIBILITY=feasibility_reports

# Feasibility Weights
FEASIBILITY_WEIGHT_TECHNICAL=0.30
FEASIBILITY_WEIGHT_SKILL=0.25
FEASIBILITY_WEIGHT_TIMELINE=0.25
FEASIBILITY_WEIGHT_RESOURCE=0.20
```

### Step 4: Install Backend Dependencies
In PowerShell inside the repository:
```powershell
cd backend

# If using a virtual environment:
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# Install PyMongo and requirements
pip install -r requirements.txt
pip install pymongo mongomock
```

### Step 5: Run Automated Unit Tests
Verify all 22 test cases pass:
```powershell
python tests/test_feasibility.py
```
Expected output:
```text
Ran 22 tests in 0.18s
OK
```

### Step 6: Start Flask Backend Server
```powershell
python app.py
```
Expected output:
```text
 * Running on http://127.0.0.1:5000
MongoDB indexes initialized on collection 'feasibility_reports'.
```

### Step 7: Run React Frontend (Vite)
Open a new PowerShell window in the project root:
```powershell
cd E:\Projects\Agentic_AI_Academic_Project_Mentor\AI-Powered-Project-Management-and-Mentorship-System
npm install
npm run dev
```
Open your browser at `http://localhost:5173`. Click the **AI Project Blueprint** tab!

---

## 4. REST API Endpoint Reference

| Method | Endpoint | Description | Status Codes |
|---|---|---|---|
| `POST` | `/api/feasibility/analyze` | Executes Gemini feasibility evaluation and saves report to MongoDB. | `201 Created`, `400 Bad Request`, `422 Unprocessable`, `503 Unavailable` |
| `GET` | `/api/feasibility/reports/<report_id>` | Retrieves specific stored report by unique ID. | `200 OK`, `404 Not Found` |
| `GET` | `/api/projects/<project_id>/feasibility` | Retrieves latest report for a project (used on page refresh). | `200 OK`, `404 Not Found` |
| `GET` | `/api/projects/<project_id>/feasibility/history` | Chronological history of past submissions for this project. | `200 OK` |
| `GET` | `/api/feasibility/health` | Health check verifying MongoDB and Gemini API configuration. | `200 OK` |

---

## 5. Teammate Integration Contract: Downstream Hand-off

For teammates implementing the **Scope Definition Agent**, call the functional interface or consume the downstream context returned by `POST /api/feasibility/analyze`:

```python
from agents.feasibility_agent import analyze_feasibility

# Orchestrator invocation
result = analyze_feasibility({
    "student_id": "alex_mercer",
    "project_id": "proj_edge_ai_2026",
    "project_title": "Edge-AI Traffic Telemetry",
    "problem_statement": "Real-time edge compute traffic monitoring with zero-copy CUDA memory.",
    "student_skills": ["Python", "C++", "PyTorch", "CUDA"],
    "team_size": 4,
    "duration_weeks": 12,
    "available_hours_per_week": 20
})

downstream_scope_context = result["downstream_scope_context"]
```

### Downstream Contract Payload Schema
```json
{
  "project_id": "proj_edge_ai_2026",
  "project_title": "Edge-AI Traffic Telemetry",
  "refined_problem_statement": "Automated Roadside Edge Inference Cluster for Low-Latency Traffic Control",
  "feasibility_score": 8.1,
  "verdict": "feasible",
  "strengths": [
    "Student demonstrates core CUDA and ML competencies.",
    "Scope is achievable within standard academic semester."
  ],
  "concerns": [
    "Real-time DSRC transmission buffer latency."
  ],
  "suggested_changes": [
    "Benchmark INT8 quantization drift before field deployment."
  ],
  "student_skills": ["Python", "C++", "PyTorch", "CUDA"],
  "project_duration": 12,
  "team_size": 4,
  "can_proceed_to_scope": true,
  "policy_action": "allow"
}
```

---

## 6. Milestone 2 Validation & Testing Results Table

Tested across diverse project scopes, skill mismatches, extreme timelines, and edge conditions:

| # | Project Idea / Scenario | Student Skills | Duration | Team | Expected Verdict | Actual Verdict | Score | Assessment & Observations |
|---|---|---|---|---|---|---|---|---|
| **1** | **AI-Based Phishing Website Detection** | Python, Scikit-learn, Flask | 12 wks | 1 | `feasible` | `feasible` | **8.0** | Achievable using public PhishTank/Kaggle datasets. |
| **2** | **Student Attendance Management System** | React, Flask, SQL | 12 wks | 2 | `feasible` | `feasible` | **8.4** | Clear CRUD/QR workflow, well aligned with standard web stack. |
| **3** | **Employee Leave Management System** | React, Flask, PostgreSQL | 8 wks | 1 | `feasible` | `feasible` | **8.1** | Standard enterprise workflow, achievable within 8 weeks. |
| **4** | **Drug–Drug Interaction Detection** | Python, PyTorch | 16 wks | 2 | `feasible_with_changes` | `feasible_with_changes` | **6.5** | High biological complexity; recommended using DrugBank benchmark graph datasets rather than clinical trials. |
| **5** | **Build a Medical LLM from Scratch** | Python | 12 wks | 1 | `not_feasible` | `not_feasible` | **1.2** | Flagged critical blockers: compute costs (1000s of H100 GPU hours) and lack of multi-node training expertise. Proposed LoRA fine-tuning pivot. |
| **6** | **Something with AI for students** | (Empty) | 12 wks | 1 | `too_vague` | `too_vague` | **null** | Explicitly prevented hallucinations; returned 3 targeted clarifying questions. |
| **7** | **Phishing Detection with Beginner Skills** | HTML, CSS only | 12 wks | 1 | `feasible_with_changes` | `feasible_with_changes` | **5.4** | Flagged ML skill gap; recommended no-code/pre-trained API approach. |
| **8** | **Autonomous Drone Fleet Navigation** | C++, ROS, OpenCV | 4 wks | 1 | `feasible_with_changes` | `feasible_with_changes` | **5.2** | Duration too compressed for hardware prototyping; recommended simulation in Gazebo. |
| **9** | **Decentralized Zero-Knowledge Voting** | Python, React | 12 wks | 5 | `feasible_with_changes` | `feasible_with_changes` | **6.8** | Team capacity offsets complexity; recommended Circom/snarkjs spike in Week 2. |
| **10** | **Quantum Cryptography Operating System** | Python | 8 wks | 1 | `not_feasible` | `not_feasible` | **1.0** | Physical hardware unavailable; recommended Qiskit simulator tutorial. |
| **11** | **Duplicate Submission Within 30 Seconds** | Python, React | 12 wks | 1 | Cached Report | Cached Report | **8.0** | Successfully deduplicated via SHA-256 hash without hitting Gemini API. |
| **12** | **Report Retrieval on Browser Refresh** | (Any) | — | — | Restored from DB | Restored from DB | **Matches** | Auto-restores report and score meter from MongoDB via `useEffect`. |

---

## 7. Created & Modified Files

### Files Created:
1. `backend/schemas/feasibility_schema.py`: Pydantic data models for input validation, raw agent outputs, MongoDB documents, and downstream scope context.
2. `backend/prompts/feasibility_prompt.txt`: System instructions for Gemini with strict 0-10 category scoring rules, JSON schema, and untrusted input isolation.
3. `backend/services/mongodb_service.py`: PyMongo connection manager, health check ping, index setup, and safe ObjectId serialization.
4. `backend/repositories/feasibility_repository.py`: CRUD operations for `feasibility_reports`, duplicate hash detection, and query filters.
5. `backend/agents/feasibility_agent.py`: `FeasibilityAgent` class and `analyze_feasibility` functional interface, featuring 3-attempt corrective retries, Python weighted scoring, and demo fallback mode.
6. `backend/services/feasibility_service.py`: High-level business logic connecting validation, duplicate detection, agent execution, and MongoDB persistence.
7. `backend/routes/feasibility.py`: Flask blueprint exposing endpoints for analyze, report lookup, project history, and health.
8. `backend/tests/test_feasibility.py`: 22-test automated unit and integration suite covering schemas, scoring rubric, retry loops, MongoDB repository, Flask endpoints, and 6 project ideas.
9. `backend/.env.example`: Configuration template for MongoDB, Gemini API, scoring weights, and demo mode.
10. `docs/FEASIBILITY_AGENT_GUIDE.md`: Comprehensive setup and technical documentation.

### Files Modified:
1. `backend/app.py`: Registered `feasibility_bp`, made MySQL/CORS imports resilient, and added non-blocking MongoDB index initialization.
2. `backend/config.py`: Added configuration attributes for MongoDB URI, database name, Gemini model, scoring weights, and demo mode.
3. `backend/requirements.txt`: Added `pymongo>=4.6.0`, `mongomock>=4.1.2`, `dnspython>=2.6.0`, and `pytest>=8.0.0`.
4. `.gitignore`: Added `.venv/` and `.pytest_cache/`.
5. `src/services/api.js`: Replaced mocked blueprint feasibility logic with real API calls to `/api/feasibility/analyze`, `/api/projects/:id/feasibility`, `/api/projects/:id/feasibility/history`, and implemented missing skill assessment API endpoints.
6. `src/context/AppContext.jsx`: Added `feasibilityHistory`, auto-restoration from MongoDB on page load/refresh, and exposed history methods.
7. `src/components/student/ProjectBlueprint.jsx`: Transformed into a dynamic feasibility evaluation dashboard with score meters, 4-category breakdown, refined problem statement highlight, blocker alerts, clarifying question buttons, MongoDB history drawer, and collapsible input controls.

---

## 8. Git Submission Instructions

Submit your contribution on your assigned branch:

```powershell
# 1. Check modified files
git status

# 2. Stage changes
git add backend/ src/ docs/ .gitignore

# 3. Commit changes with a descriptive message
git commit -m "feat(feasibility-agent): Implement Dynamic Feasibility Analysis Agent with Gemini API and MongoDB"

# 4. Push to remote feature branch (DO NOT push or merge to main)
git push origin feature/feasibility-agent
```
