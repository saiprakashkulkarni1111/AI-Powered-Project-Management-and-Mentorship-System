/**
 * AETHERIS REST API Adapter Service
 * Interlaces React frontend with Python Flask REST API backend,
 * Gemini API Feasibility Analysis Agent, and MongoDB persistence.
 */

const API_BASE_URL = import.meta.env.VITE_API_URL || "";

const delay = (ms = 180) => new Promise((resolve) => setTimeout(resolve, ms));

/**
 * Robust fetch wrapper with JSON parsing, 45s AbortController timeout, and structured HTTP error propagation.
 */
async function request(endpoint, options = {}) {
  const cleanBase = API_BASE_URL ? API_BASE_URL.replace(/\/+$/, '') : '';
  const cleanPath = endpoint.startsWith('/') ? endpoint : `/${endpoint}`;
  const url = `${cleanBase}${cleanPath}`;

  const timeoutMs = options.timeout || 45000;
  const controller = new AbortController();
  const timeoutId = setTimeout(() => controller.abort(), timeoutMs);

  try {
    const response = await fetch(url, {
      headers: {
        'Content-Type': 'application/json',
        ...(options.headers || {})
      },
      credentials: 'include',
      signal: controller.signal,
      ...options
    });
    clearTimeout(timeoutId);

    const contentType = response.headers.get('content-type') || '';
    const isJson = contentType.toLowerCase().includes('application/json');
    let data = {};

    if (isJson) {
      data = await response.json().catch(() => ({}));
    } else {
      const textBody = await response.text().catch(() => '');
      if (response.ok) {
        throw new Error(
          import.meta.env.PROD
            ? 'Received an unexpected non-JSON response from the API. Verify that VITE_API_URL points to the deployed Flask backend.'
            : 'Received an unexpected non-JSON response from the backend proxy. Ensure Flask is running on port 5000.'
        );
      }
      data = { error: textBody && textBody.length < 200 ? textBody : `Backend returned non-JSON status ${response.status}` };
    }

    if (!response.ok) {
      const errorMsg = data.error || data.message || `Backend returned status ${response.status}`;
      const err = new Error(errorMsg);
      err.status = response.status;
      err.code = data.code || null;
      err.details = data.details || null;
      throw err;
    }

    return data;
  } catch (err) {
    clearTimeout(timeoutId);
    if (err.name === 'AbortError') {
      const seconds = Math.round(timeoutMs / 1000);
      throw new Error(`Request timed out after ${seconds}s. The analysis took longer than the allocated deadline. Please try again or refine the project description.`);
    }
    if (err.name === 'TypeError' && err.message.toLowerCase().includes('fetch')) {
      if (import.meta.env.PROD) {
        throw new Error(
          API_BASE_URL
            ? `Cannot reach backend API at ${API_BASE_URL}. Please verify the backend service status and CORS settings.`
            : 'Backend API URL (VITE_API_URL) is not configured for this production deployment.'
        );
      }
      throw new Error(`Cannot reach Flask backend at ${API_BASE_URL || 'localhost:5000'}. Ensure Flask is running on port 5000.`);
    }
    throw err;
  }
}

export const api = {
  // ============================================================
  // Authentication Endpoints (Real Session Auth)
  // ============================================================

  login: async ({ email, password }) => {
    return await request('/api/v1/auth/login', {
      method: 'POST',
      body: JSON.stringify({ email, password })
    });
  },

  register: async ({ name, email, password }) => {
    return await request('/api/v1/auth/register', {
      method: 'POST',
      body: JSON.stringify({ name, email, password })
    });
  },

  getCurrentUser: async () => {
    return await request('/api/v1/auth/me');
  },

  logout: async () => {
    return await request('/api/v1/auth/logout', {
      method: 'POST'
    });
  },

  // ============================================================
  // Project Endpoints (MongoDB Atlas Persistent Projects)
  // ============================================================

  getStudentProjects: async () => {
    return await request('/api/projects');
  },

  getProject: async (projectId) => {
    return await request(`/api/projects/${projectId}`);
  },

  saveProject: async (projectPayload) => {
    return await request('/api/projects', {
      method: 'POST',
      body: JSON.stringify(projectPayload)
    });
  },

  deleteProject: async (projectId) => {
    return await request(`/api/projects/${projectId}`, {
      method: 'DELETE'
    });
  },

  // Task endpoints
  createTask: async (taskPayload) => {
    await delay(220);
    return {
      status: 201,
      success: true,
      data: {
        ...taskPayload,
        id: `TASK-${Math.floor(100 + Math.random() * 900)}`,
        createdAt: new Date().toISOString()
      }
    };
  },

  updateTaskStatus: async (taskId, newStatus) => {
    await delay(120);
    return { status: 200, success: true, data: { id: taskId, status: newStatus } };
  },

  deleteTask: async (taskId) => {
    await delay(150);
    return { status: 200, success: true, data: { id: taskId } };
  },

  // Milestone actions
  approveMilestone: async (milestoneId, reviewerName, feedback) => {
    await delay(250);
    return {
      status: 200,
      success: true,
      data: {
        id: milestoneId,
        status: "approved",
        reviewedBy: reviewerName,
        approvedAt: new Date().toISOString(),
        grade: "96 / 100 (A)",
        feedback: feedback || "Verified and approved by faculty committee."
      }
    };
  },

  requestMilestoneRevision: async (milestoneId, notes) => {
    await delay(200);
    return {
      status: 200,
      success: true,
      data: {
        id: milestoneId,
        status: "revision_requested",
        feedback: notes
      }
    };
  },

  // Document annotations
  saveAnnotation: async (docId, annotation) => {
    await delay(180);
    return {
      status: 201,
      success: true,
      data: {
        ...annotation,
        id: `ann-${Date.now()}`,
        timestamp: new Date().toISOString()
      }
    };
  },

  // AI tools
  generateRoadmap: async (proposalText) => {
    await delay(800);
    return {
      status: 200,
      success: true,
      data: {
        sprintsGenerated: 4,
        confidence: 0.94,
        milestones: [
          "Phase 1: Sensor Hardware Ingestion & Calibration",
          "Phase 2: INT8 TensorRT Engine Compilation",
          "Phase 3: 5.9GHz V2X Mesh Transmission Pipeline",
          "Phase 4: Field Latency & Thesis Defense"
        ]
      }
    };
  },

  analyzeRiskTelemetry: async (projectId) => {
    await delay(600);
    return {
      status: 200,
      success: true,
      data: {
        telemetryScore: 88,
        bottlenecksIdentified: 1,
        recommendation: "Thermal headroom throttles at 82°C. Mitigate with active duty cycle."
      }
    };
  },

  // ============================================================
  // Feasibility Analysis Agent Endpoints (Milestone 2)
  // ============================================================

  /**
   * Submits student project inputs to Flask backend for dynamic Gemini analysis
   * and MongoDB storage.
   */
  analyzeFeasibility: async (payload) => {
    return await request('/api/feasibility/analyze', {
      method: 'POST',
      body: JSON.stringify(payload),
      timeout: 240000 // 240 seconds (4 minutes) for deep Gemini feasibility analysis
    });
  },

  /**
   * Retrieves a previously stored feasibility report by unique report_id.
   */
  getFeasibilityReport: async (reportId) => {
    return await request(`/api/feasibility/reports/${reportId}`);
  },

  /**
   * Retrieves the latest feasibility report for a project from MongoDB.
   */
  getProjectFeasibility: async (projectId) => {
    return await request(`/api/projects/${projectId}/feasibility`);
  },

  /**
   * Retrieves chronological history of feasibility reports for revision comparison.
   */
  getProjectFeasibilityHistory: async (projectId, limit = 10) => {
    return await request(`/api/projects/${projectId}/feasibility/history?limit=${limit}`);
  },

  /**
   * Retrieves the latest feasibility report across all projects for the authenticated student.
   * Primary method for state restoration across page reloads and re-logins.
   */
  getStudentLatestFeasibility: async () => {
    return await request('/api/student/feasibility/latest');
  },

  /**
   * Retrieves chronological history of feasibility reports for the authenticated student.
   */
  getStudentFeasibilityHistory: async (limit = 15) => {
    return await request(`/api/student/feasibility/history?limit=${limit}`);
  },

  /**
   * Checks health and connection status of MongoDB and Gemini configuration.
   */
  getFeasibilityHealth: async () => {
    return await request('/api/feasibility/health');
  },

  // ============================================================
  // Skill Assessment Endpoints (Integrated for teammate module)
  // ============================================================

  generateSkillQuestions: async (skills) => {
    return await request('/api/v1/skill-assessment/generate', {
      method: 'POST',
      body: JSON.stringify({ skills })
    });
  },

  submitSkillAssessment: async (assessmentId, answers) => {
    return await request('/api/v1/skill-assessment/submit', {
      method: 'POST',
      body: JSON.stringify({ assessment_id: assessmentId, answers })
    });
  },

  // ============================================================
  // Project Blueprint Pipeline Integration
  // ============================================================

  /**
   * Executes the multi-agent pipeline. Stage 1 (Feasibility Analysis Agent)
   * is fully dynamic, driven by Flask backend, Gemini API, and MongoDB.
   */
  generateProjectBlueprint: async ({
    idea,
    profile,
    projectId,
    projectTitle = "Academic Capstone Project",
    domain = "Applied AI / Software Engineering",
    teamSize = 1,
    durationWeeks = 12,
    availableHoursPerWeek = 15,
    preferredTechnologies = [],
    availableResources = [],
    constraints = [],
    academicLevel = "Undergraduate",
    budget = "Zero Budget / Free Tier Only",
    previousReportId = null,
    isReanalysis = false,
    clarificationAnswers = {},
    revisedProblemStatement = null
  }) => {
    // 1. Call real dynamic Feasibility Analysis Agent backend
    const effectiveProjectId = projectId || `proj_${Date.now()}`;
    const feasibilityResult = await api.analyzeFeasibility({
      student_id: profile?.id ? String(profile.id) : "student_unknown",
      project_id: effectiveProjectId,
      project_title: projectTitle,
      problem_statement: idea,
      domain,
      academic_level: academicLevel || profile?.academicLevel || "Undergraduate",
      budget: budget || "Zero Budget / Free Tier Only",
      student_skills: profile?.skills || [],
      student_skill_assessment: profile?.skillAssessment || null,
      team_size: teamSize,
      duration_weeks: durationWeeks,
      available_hours_per_week: availableHoursPerWeek,
      preferred_technologies: preferredTechnologies,
      available_resources: availableResources,
      constraints,
      previous_report_id: previousReportId || null,
      is_reanalysis: Boolean(isReanalysis),
      clarification_answers: clarificationAnswers || {},
      revised_problem_statement: revisedProblemStatement || null
    });

    const report = feasibilityResult?.data?.report || feasibilityResult?.data || {};
    const metadata = feasibilityResult?.data?.metadata || {};
    const reportId = feasibilityResult?.data?.report_id || "";

    // 2. Downstream Scope Context from Feasibility Agent
    const downstream = feasibilityResult?.data?.downstream_scope_context || {};

    const reportVersion = report.report_version || metadata.report_version || 1;
    const isReanalysisFlag = Boolean(report.is_reanalysis ?? metadata.is_reanalysis);
    const resolvedConcerns = report.resolved_concerns || [];
    const remainingConcerns = report.remaining_concerns || [];
    const newConcerns = report.new_concerns || [];

    // 3. Assemble integrated Blueprint with actual Feasibility Agent outputs
    return {
      status: 200,
      success: true,
      data: {
        idea,
        projectTitle,
        projectId: effectiveProjectId,
        reportId,
        reportVersion,
        isReanalysis: isReanalysisFlag,
        metadata,
        generatedAt: new Date().toISOString(),
        feasibility: {
          score: report.feasibility_score,
          verdict: report.verdict,
          reportVersion,
          previousReportId: report.previous_report_id || metadata.previous_report_id || null,
          isReanalysis: isReanalysisFlag,
          resolvedConcerns,
          remainingConcerns,
          newConcerns,
          categoryScores: report.category_scores || {},
          categoryExplanations: report.category_explanations || {},
          reasoning: report.category_explanations?.technical_feasibility || "Evaluated by Feasibility Analysis Agent.",
          refinedProblemStatement: report.refined_problem_statement || idea,
          strengths: report.strengths || [],
          concerns: report.concerns || [],
          suggestedChanges: report.suggested_changes || [],
          clarifyingQuestions: report.clarifying_questions || [],
          skillGaps: report.skill_gaps || [],
          learningRequirements: report.learning_requirements || [],
          criticalBlockers: report.critical_blockers || [],
          missingInformation: report.missing_information || [],
          assumptions: report.assumptions || [],
          schemaVersion: report.schema_version || "1.0",
          downstreamScopeContext: downstream
        },
        scope: null,
        technologyStack: null,
        weeklyPlan: null,
        risks: [
          ...(report.critical_blockers || []).map((b) => ({ level: "High", risk: b, mitigation: "Address blocker before coding." })),
          ...(report.concerns || []).map((c) => ({ level: "Medium", risk: c, mitigation: "Time-box and monitor in weekly sprint." }))
        ].slice(0, 4)
      }
    };
  },

  askMentor: async ({ message, blueprint }) => {
    await delay(450);
    return {
      status: 200,
      success: true,
      data: {
        message: `For "${blueprint?.idea || 'your project'}", your Feasibility verdict was "${blueprint?.feasibility?.verdict || 'evaluated'}". Next action: ${message.trim()}. Maintain regular git commits and present your weekly milestone to your faculty director.`
      }
    };
  },

  generateProjectReport: async ({ type, blueprint, profile }) => {
    await delay(600);
    const reportTitles = {
      synopsis: "Project Synopsis",
      methodology: "Project Methodology",
      progress: "Project Progress Report"
    };

    const feas = blueprint?.feasibility || {};

    return {
      status: 201,
      success: true,
      data: {
        id: `report-${Date.now()}`,
        name: `${reportTitles[type] || "Project Report"} - ${new Date().toISOString().slice(0, 10)}.txt`,
        type,
        title: reportTitles[type] || "Project Report",
        generatedAt: new Date().toISOString(),
        content: [
          "============================================================",
          `AETHERIS ACADEMIC OS — ${reportTitles[type] || "Project Report"}`,
          "============================================================",
          `Project Title: ${blueprint?.projectTitle || "Student Capstone Project"}`,
          `Student Lead: ${profile?.name || "Student Researcher"}`,
          `Submission ID: ${blueprint?.reportId || "N/A"}`,
          `Generated: ${new Date().toLocaleString()}`,
          "",
          "--- FEASIBILITY AGENT EVALUATION ---",
          `Verdict: ${feas.verdict || "N/A"}`,
          `Overall Score: ${feas.score !== null && feas.score !== undefined ? `${feas.score} / 10` : "Under Review / Too Vague"}`,
          "",
          "Refined Problem Statement:",
          feas.refinedProblemStatement || blueprint?.idea || "N/A",
          "",
          "Category Breakdown:",
          feas.categoryScores
            ? Object.entries(feas.categoryScores)
                .map(([cat, sc]) => `  • ${cat.replace(/_/g, ' ').toUpperCase()}: ${sc !== null ? `${sc}/10` : 'N/A'}`)
                .join("\n")
            : "  • No category breakdown available",
          "",
          "Category Reasoning:",
          feas.categoryExplanations
            ? Object.entries(feas.categoryExplanations)
                .map(([cat, exp]) => `  • ${cat.replace(/_/g, ' ').toUpperCase()}: ${exp}`)
                .join("\n")
            : "  • N/A",
          "",
          "Identified Strengths:",
          (feas.strengths || []).map((s) => `  [+] ${s}`).join("\n") || "  None noted",
          "",
          "Concerns & Risks:",
          (feas.concerns || []).map((c) => `  [-] ${c}`).join("\n") || "  None noted",
          "",
          "Recommended Changes:",
          (feas.suggestedChanges || []).map((c) => `  [*] ${c}`).join("\n") || "  None noted",
          "",
          "Skill Gaps & Learning Requirements:",
          (feas.skillGaps || []).map((g) => `  [!] Gap: ${g}`).join("\n") || "  None noted",
          (feas.learningRequirements || []).map((l) => `  [>] Study: ${l}`).join("\n") || "",
          "",
          "Critical Blockers:",
          (feas.criticalBlockers || []).map((b) => `  [X] BLOCKER: ${b}`).join("\n") || "  No critical blockers",
          "",
          "============================================================"
        ].join("\n")
      }
    };
  },

  // Document Library API (MongoDB Atlas: academic_mentor.documents)
  getDocuments: async (projectId = "", studentId = "") => {
    const params = new URLSearchParams();
    if (projectId) params.append("project_id", projectId);
    if (studentId) params.append("student_id", studentId);
    return request(`/api/documents?${params.toString()}`);
  },

  uploadDocument: async (docData) => {
    return request("/api/documents", {
      method: "POST",
      body: JSON.stringify(docData)
    });
  },

  deleteDocument: async (docId) => {
    return request(`/api/documents/${docId}`, {
      method: "DELETE"
    });
  },

  addDocumentAnnotation: async (docId, annotationData) => {
    return request(`/api/documents/${docId}/annotations`, {
      method: "POST",
      body: JSON.stringify(annotationData)
    });
  },

  resolveDocumentAnnotation: async (docId, annotationId) => {
    return request(`/api/documents/${docId}/annotations/${annotationId}/resolve`, {
      method: "PATCH"
    });
  },

  // Kanban Tasks API (MongoDB Atlas: academic_mentor.tasks)
  getTasks: async (projectId = "", studentId = "") => {
    const params = new URLSearchParams();
    if (projectId) params.append("project_id", projectId);
    if (studentId) params.append("student_id", studentId);
    return request(`/api/tasks?${params.toString()}`);
  },

  createTask: async (taskData) => {
    return request("/api/tasks", {
      method: "POST",
      body: JSON.stringify(taskData)
    });
  },

  updateTask: async (taskId, updates) => {
    return request(`/api/tasks/${taskId}`, {
      method: "PATCH",
      body: JSON.stringify(updates)
    });
  },

  deleteTask: async (taskId) => {
    return request(`/api/tasks/${taskId}`, {
      method: "DELETE"
    });
  }
};
