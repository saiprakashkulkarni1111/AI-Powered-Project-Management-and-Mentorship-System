# Aetheris OS Project Report

## Abstract

Aetheris OS is an academic project-management and mentorship application for student project teams, faculty mentors, and institutional administrators. It combines saved project plans and milestone tracking with AI-assisted risk analysis, check-ins, and Markdown documentation.

## Problem and objectives

Academic teams need a practical way to convert a project idea into a feasible plan, track progress, raise blockers, and share status with mentors. The system aims to:

- Generate a structured plan with feasibility, scope, technology, weekly milestones, and risks.
- Persist plans and progress in MongoDB rather than relying on browser-only state.
- Provide a check-in workflow that can recommend concrete actions and revise the remaining plan.
- Give faculty and administrators role-appropriate live project monitoring.
- Generate project documentation from the saved plan and recent check-ins.

## Implementation

The frontend uses React, Vite, and a shared context/API adapter. Flask exposes authenticated REST endpoints and enforces role and project ownership checks. MongoDB stores users, projects, check-ins, generated documents, assessments, results, and audit events. Gemini agents return JSON constrained by strict Pydantic schemas; the shared client handles request timeouts, transient retries, and configured fallback models.

The existing Frosted Obsidian interface remains in `src/index.css`; the implementation uses its glass panels and inputs, dark canvas, established accent colors, typography, and Lucide icons.

## Main user workflows

### Student

Register or sign in, create a project blueprint, update milestone status, submit completed work and blockers in a weekly check-in, review the mentor response and any plan revision, and generate/copy/download project Markdown.

### Faculty / Mentor

Review the project health grid, domain distribution, progress and high-risk/delayed signals, latest mentor summaries, and milestones. Setting a milestone to adjusted requests a replan while retaining completed milestone data.

### Administrator

Register using the institution's server-configured code, inspect live project analytics and audit activity, and provision faculty access.

## Reliability and test approach

Backend route tests use pytest and mongomock, so registration, authorization, project persistence, milestone updates, check-in replanning, generated document persistence, dashboard summaries, and skill assessments can be checked without a live database or model call. Agent tests mock the provider to verify model configuration, schema handling, retries/errors, and wrapper wiring. Frontend validation uses the Vite production build; live API health and selected Gemini provider requests can be probed separately when configured.

AI output depends on provider availability, API quotas, model access, and the correctness of supplied project context. A successful build and backend test suite do not replace a production security review, accessibility review, or browser-based acceptance testing with institution-specific accounts.

## Conclusion

The application connects academic project planning to persisted progress and mentor feedback. Strict structured outputs, route-level authorization, saved dashboard summaries, and regression tests provide a foundation for further usability and deployment work.
