# Aetheris OS Demo Script

## Before the demo

1. Configure `backend/.env` from `backend/.env.example` with MongoDB, JWT, administrator registration, and Gemini settings.
2. Start Flask from `backend` with `.\.venv\Scripts\python.exe app.py`.
3. Start Vite from the repository root with `npm run dev`.
4. Confirm `http://127.0.0.1:5000/api/v1/health` reports a connected database and open `http://localhost:3000`.
5. Have separate demo identities ready: a student, an administrator registration code, and a faculty account provisioned by the administrator. Never display API keys or passwords during screen sharing.

## Student workflow

1. Register/sign in through the Student portal.
2. Open **AI Project Blueprint** and enter a project title, domain, duration, team size, skills, and problem statement. A sample idea can be used to populate the form.
3. Generate the blueprint. Review feasibility, scope, technology recommendations, week-wise milestones, and the risks' severity, probability, warning signs, mitigation steps, and fallback plans.
4. Mark a milestone complete and check the same saved state in the Kanban and Timeline views.
5. Submit a weekly check-in with completed tasks, blockers, delay days, and a message. Review the mentor response and action items. When a plan adjustment is requested, confirm completed weeks remain unchanged and the revision is appended.
6. Generate a synopsis, methodology, or progress report. Preview the Markdown, copy it, download the `.md` file, and confirm it appears in the Document Library.

## Mentor workflow

1. Sign in to the Faculty/Mentor portal using an administrator-provisioned faculty account.
2. Review project totals, feasibility, delayed/high-risk counts, domain distribution, and each project's latest check-in summary.
3. Filter the health grid by high-risk or delayed projects and open a project to inspect its saved timeline, check-ins, and documents.
4. Set a milestone to **adjusted** in the project view. Confirm the remaining plan is regenerated and completed work is preserved.
5. Open the AI drawer's Risk Telemetry or Ask AI tab to inspect project-linked information and submit a mentorship question.

## Administrator workflow

1. Register/sign in to the Admin portal using the institution registration code configured on the server.
2. Review institution users, project counts, feasibility, delayed/high-risk counts, and domain distribution in Platform Analytics.
3. Provision a faculty user with a name, email, faculty ID, and temporary password; use a separate session to verify faculty sign-in.
4. Inspect the audit view for project creation, check-ins, plan revisions, and document generation.

## Error-state checks

- Submit a protected API request without a token and verify the UI returns to sign-in or presents the server error rather than showing success.
- Stop MongoDB or configure an unavailable database in a disposable local environment; verify the health endpoint reports an error and workspace loading shows a visible message.
- Use an invalid request value and verify the API returns a validation message without persisting a partial record.
- If Gemini is unavailable or rate-limited, verify the API surfaces a clear failure and does not save an incomplete blueprint, check-in response, or document.

## Demo wrap-up

Show that the same saved project data drives Student progress, Mentor oversight, and Admin metrics. Avoid presenting mock-only UI elements as live backend data.
