/**
 * AETHERIS REST API Adapter Service
 * Connects React frontend exclusively to Python Flask REST API backend,
 * Orchestrator Agent, Feasibility Analysis Agent, Integrated Teammate Scope Agent,
 * ReportLab PDF Generator, GridFS Document Repository, and MongoDB Atlas persistence.
 */

const API_BASE_URL = import.meta.env.VITE_API_URL || "";

const delay = (ms = 180) => new Promise((resolve) => setTimeout(resolve, ms));

export function mapScopeDocument(sDoc) {
  if (!sDoc || !sDoc.scope_report_id) return null;
  const sRep = sDoc.generated_scope || {};
  return {
    scopeReportId: sDoc.scope_report_id,
    scopeVersion: sDoc.scope_version || 1,
    scopeStatus: sDoc.scope_status || "completed",
    createdAt: sDoc.created_at,
    agentScopeId: sRep.agent_scope_id || sDoc.model_metadata?.agent_scope_id || null,
    domainClassification: sRep.domain_classification || sDoc.input_snapshot?.project_domain || null,
    scopeClassificationStatus: sRep.scope_classification_status || "WITHIN_SCOPE",
    classificationConfidence: sRep.classification_confidence ?? null,
    classificationReasoning: sRep.classification_reasoning || null,
    allowedTopics: sRep.allowed_topics || [],
    restrictedTopics: sRep.restricted_topics || [],
    safetyRulesApplied: sRep.safety_rules_applied || [],
    safetyCheckPassed: sRep.safety_check_passed ?? true,
    responseValidationPassed: sRep.response_validation_passed ?? true,
    langgraphRoutingPath: sRep.langgraph_routing_path || sDoc.model_metadata?.langgraph_routing_path || null,
    knowledgeSourcesUsed: sRep.knowledge_sources_used || [],
    conceptCheckResults: sRep.concept_check_results || [],
    executionStatus: sRep.execution_status || "completed",
    executionTimeMs: sRep.execution_time_ms ?? null,
    overview: sRep.project_overview,
    objectives: sRep.project_objectives || [],
    requiredConcepts: sRep.required_concepts || [],
    coreModules: sRep.core_modules || [],
    functionalRequirements: sRep.functional_requirements || [],
    nonFunctionalRequirements: sRep.non_functional_requirements || [],
    inScope: sRep.in_scope_features || [],
    outOfScope: sRep.out_of_scope_features || [],
    projectBoundaries: sRep.project_boundaries || [],
    limitations: sRep.limitations || [],
    assumptions: sRep.assumptions || [],
    dependencies: sRep.dependencies || [],
    deliverables: sRep.expected_deliverables || [],
    successCriteria: sRep.success_criteria || [],
    clarificationQuestions: sRep.clarification_questions || [],
    unrelatedTopicsExcluded: sRep.unrelated_topics_excluded || []
  };
}

/**
 * Robust fetch wrapper with JSON parsing, AbortController timeout, and structured HTTP error propagation.
 */
async function request(endpoint, options = {}) {
  const cleanBase = API_BASE_URL ? API_BASE_URL.replace(/\/+$/, '') : '';
  const cleanPath = endpoint.startsWith('/') ? endpoint : `/${endpoint}`;
  const url = `${cleanBase}${cleanPath}`;

  const timeoutMs = options.timeout || 45000;
  const controller = new AbortController();
  const timeoutId = setTimeout(() => controller.abort(), timeoutMs);

  const isFormData = options.body instanceof FormData;
  const headers = isFormData
    ? { ...(options.headers || {}) }
    : { 'Content-Type': 'application/json', ...(options.headers || {}) };

  try {
    const response = await fetch(url, {
      ...options,
      headers,
      credentials: 'include',
      signal: controller.signal
    });
    clearTimeout(timeoutId);

    const data = await response.json().catch(() => ({}));

    if (!response.ok) {
      const errorMsg = data.error || data.message || `Backend returned status ${response.status}`;
      const err = new Error(errorMsg);
      err.status = response.status;
      err.code = data.code || null;
      err.details = data.details || null;
      if (response.status === 403 && data.code === 'ONBOARDING_REQUIRED' && typeof window !== 'undefined') {
        window.dispatchEvent(new CustomEvent('aetheris:onboarding-required', { detail: data }));
      }
      throw err;
    }

    return data;
  } catch (err) {
    clearTimeout(timeoutId);
    if (err.name === 'AbortError') {
      const seconds = Math.round(timeoutMs / 1000);
      throw new Error(`Request timed out after ${seconds}s. Please try again.`);
    }
    if (err.name === 'TypeError' && err.message.includes('fetch')) {
      throw new Error(`Cannot reach Flask backend at ${API_BASE_URL || 'localhost:5000'}. Ensure Flask is running on port 5000.`);
    }
    throw err;
  }
}

async function downloadBinaryEndpoint(endpoint, fallbackFilename = "download.pdf") {
  const cleanBase = API_BASE_URL ? API_BASE_URL.replace(/\/+$/, '') : '';
  const cleanPath = endpoint.startsWith('/') ? endpoint : `/${endpoint}`;
  const url = `${cleanBase}${cleanPath}`;

  const response = await fetch(url, {
    method: 'GET',
    credentials: 'include'
  });

  if (!response.ok) {
    const errJson = await response.json().catch(() => ({}));
    throw new Error(errJson.error || errJson.message || `Download failed (${response.status})`);
  }

  const blob = await response.blob();
  const disp = response.headers.get('Content-Disposition') || '';
  const match = disp.match(/filename\*?=(?:UTF-8''|")?([^";\n]+)/i);
  const filename = match ? decodeURIComponent(match[1].replace(/"/g, '').trim()) : fallbackFilename;

  const blobUrl = URL.createObjectURL(blob);
  const anchor = document.createElement('a');
  anchor.href = blobUrl;
  anchor.download = filename;
  document.body.appendChild(anchor);
  anchor.click();
  document.body.removeChild(anchor);
  URL.revokeObjectURL(blobUrl);

  return { filename, size: blob.size };
}

export const api = {
  // ============================================================
  // Authentication & Student Profile (MongoDB Atlas)
  // ============================================================

  login: async ({ email, password }) => {
    return await request('/api/v1/auth/login', {
      method: 'POST',
      body: JSON.stringify({ email, password })
    });
  },

  register: async ({
    name,
    email,
    password,
    role = 'student',
    invitation_code = '',
    registration_request_id = '',
    academic_level = 'Undergraduate',
    interests = ''
  }) => {
    return await request('/api/v1/auth/register', {
      method: 'POST',
      body: JSON.stringify({
        name,
        email,
        password,
        role,
        ...(invitation_code ? { invitation_code } : {}),
        ...(registration_request_id ? { registration_request_id } : {}),
        academic_level,
        interests
      })
    });
  },

  getCurrentUser: async () => {
    return await request('/api/v1/auth/me');
  },

  updateProfile: async (updates) => {
    return await request('/api/v1/auth/profile', {
      method: 'PUT',
      body: JSON.stringify(updates)
    });
  },

  logout: async () => {
    return await request('/api/v1/auth/logout', {
      method: 'POST'
    });
  },

  // ============================================================
  // Student Projects & Dashboard Summary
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

  updateProject: async (projectId, updates) => {
    return await request(`/api/projects/${encodeURIComponent(projectId)}`, {
      method: 'PATCH',
      body: JSON.stringify(updates)
    });
  },

  getProjectTeam: async (projectId) => {
    return await request(`/api/projects/${encodeURIComponent(projectId)}/team`);
  },

  updateProjectTeam: async (projectId, teamMembers) => {
    return await request(`/api/projects/${encodeURIComponent(projectId)}/team`, {
      method: 'PUT',
      body: JSON.stringify({ team_members: teamMembers })
    });
  },

  deleteProject: async (projectId) => {
    return await request(`/api/projects/${projectId}`, {
      method: 'DELETE'
    });
  },

  getDashboardSummary: async (projectId) => {
    return await request(`/api/v1/projects/${projectId}/dashboard-summary`);
  },

  // ============================================================
  // Feasibility Analysis Agent Endpoints
  // ============================================================

  analyzeFeasibility: async (payload) => {
    return await request('/api/feasibility/analyze', {
      method: 'POST',
      body: JSON.stringify(payload),
      timeout: 240000
    });
  },

  getFeasibilityReport: async (reportId) => {
    return await request(`/api/feasibility/reports/${reportId}`);
  },

  getProjectFeasibility: async (projectId) => {
    return await request(`/api/projects/${projectId}/feasibility`);
  },

  getProjectFeasibilityHistory: async (projectId, limit = 10) => {
    return await request(`/api/projects/${projectId}/feasibility/history?limit=${limit}`);
  },

  getStudentLatestFeasibility: async () => {
    return await request('/api/student/feasibility/latest');
  },

  getStudentFeasibilityHistory: async (limit = 15) => {
    return await request(`/api/student/feasibility/history?limit=${limit}`);
  },

  getFeasibilityHealth: async () => {
    return await request('/api/feasibility/health');
  },

  // ============================================================
  // Skill Assessment Endpoints (MongoDB Atlas Backed)
  // ============================================================

  generateSkillQuestions: async (payloadOrSkills) => {
    const body = Array.isArray(payloadOrSkills)
      ? { skills: payloadOrSkills }
      : payloadOrSkills || {};
    return await request('/api/v1/skill-assessment/generate', {
      method: 'POST',
      body: JSON.stringify(body),
      timeout: 180000
    });
  },

  getSkillAssessmentConfig: async () => {
    return await request('/api/v1/skill-assessment/config');
  },

  getActiveSkillAssessment: async (mode = null) => {
    const query = mode ? `?mode=${encodeURIComponent(mode)}` : '';
    return await request(`/api/v1/skill-assessment/active${query}`);
  },

  saveSkillAssessmentProgress: async (assessmentId, answers, currentQuestionIndex = 0) => {
    return await request(`/api/v1/skill-assessment/sessions/${encodeURIComponent(assessmentId)}/progress`, {
      method: 'PATCH',
      body: JSON.stringify({ answers, current_question_index: currentQuestionIndex })
    });
  },

  submitSkillAssessment: async (assessmentId, answers) => {
    return await request('/api/v1/skill-assessment/submit', {
      method: 'POST',
      body: JSON.stringify({ assessment_id: assessmentId, answers })
    });
  },

  completeOnboarding: async () => {
    return await request('/api/v1/skill-assessment/complete-onboarding', {
      method: 'POST',
      body: JSON.stringify({})
    });
  },

  getSkillProfile: async () => {
    return await request('/api/v1/skill-assessment/profile');
  },

  getSkillAssessmentHistory: async () => {
    return await request('/api/v1/skill-assessment/history');
  },

  // ============================================================
  // Multi-Agent Workflow Orchestrator
  // ============================================================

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
    const effectiveProjectId = projectId || `proj_${Date.now()}`;
    const studentId = profile?.id ? String(profile.id) : "";

    const startRes = await api.startWorkflow({
      student_id: studentId,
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

    const workflowId = startRes?.workflow_id;
    let workflowData = startRes?.workflow;

    if (!workflowId) {
      throw new Error("Orchestrator did not return a workflow ID.");
    }

    const maxPollAttempts = 160;
    let attempts = 0;

    while (attempts < maxPollAttempts) {
      await delay(1500);
      attempts++;

      const pollRes = await api.getWorkflowStatus(workflowId);
      if (pollRes?.success && pollRes?.workflow) {
        workflowData = pollRes.workflow;
        const status = workflowData.workflow_status;

        if (
          status === "completed" ||
          status === "awaiting_clarification" ||
          status === "awaiting_confirmation" ||
          status === "paused_not_feasible" ||
          status === "failed"
        ) {
          break;
        }
      }
    }

    const resultsRes = await api.getWorkflowResults(workflowId);
    if (!resultsRes?.success) {
      throw new Error("Failed to retrieve workflow results.");
    }

    const feasDoc = resultsRes.feasibility_report || {};
    const feasRep = feasDoc.feasibility_report || {};
    const scopeDoc = resultsRes.scope_report || {};

    const reportId = feasDoc.report_id || "";
    const reportVersion = feasDoc.report_version || 1;

    return {
      status: 200,
      success: true,
      data: {
        idea,
        projectTitle,
        projectId: effectiveProjectId,
        reportId,
        reportVersion,
        isReanalysis: Boolean(feasDoc.is_reanalysis),
        workflowId,
        workflow: workflowData,
        executions: resultsRes.executions || [],
        metadata: {
          workflow_id: workflowId,
          feasibility_report_id: reportId,
          scope_report_id: scopeDoc.scope_report_id,
          ai_model: feasDoc.ai_model || feasDoc.gemini_model_name,
          execution_mode: feasDoc.execution_mode || "live",
          created_at: feasDoc.created_at
        },
        generatedAt: feasDoc.created_at || new Date().toISOString(),
        feasibility: feasDoc.report_id ? {
          score: feasDoc.feasibility_score,
          verdict: feasDoc.verdict,
          reportVersion,
          previousReportId: feasDoc.previous_report_id || null,
          isReanalysis: Boolean(feasDoc.is_reanalysis),
          resolvedConcerns: feasRep.resolved_concerns || [],
          remainingConcerns: feasRep.remaining_concerns || [],
          newConcerns: feasRep.new_concerns || [],
          categoryScores: feasRep.category_scores || {},
          categoryExplanations: feasRep.category_explanations || {},
          reasoning: feasRep.category_explanations?.technical_feasibility || "Evaluated by Feasibility Analysis Agent.",
          refinedProblemStatement: feasRep.refined_problem_statement || idea,
          strengths: feasRep.strengths || [],
          concerns: feasRep.concerns || [],
          suggestedChanges: feasRep.suggested_changes || [],
          clarifyingQuestions: feasRep.clarifying_questions || [],
          skillGaps: feasRep.skill_gaps || [],
          learningRequirements: feasRep.learning_requirements || [],
          criticalBlockers: feasRep.critical_blockers || [],
          missingInformation: feasRep.missing_information || [],
          assumptions: feasRep.assumptions || [],
          schemaVersion: feasRep.schema_version || "1.0",
          downstreamScopeContext: feasDoc.downstream_scope_context || null
        } : null,
        scope: mapScopeDocument(scopeDoc),
        technologyStack: null,
        weeklyPlan: null,
        risks: [
          ...(feasRep.critical_blockers || []).map((b) => ({ level: "High", risk: b, mitigation: "Address blocker before coding." })),
          ...(feasRep.concerns || []).map((c) => ({ level: "Medium", risk: c, mitigation: "Time-box and monitor in weekly sprint." }))
        ].slice(0, 4)
      }
    };
  },

  startWorkflow: async (payload) => {
    return await request('/api/v1/workflows/start', {
      method: 'POST',
      body: JSON.stringify(payload)
    });
  },

  getWorkflowStatus: async (workflowId) => {
    return await request(`/api/v1/workflows/${workflowId}`);
  },

  getProjectLatestWorkflow: async (projectId) => {
    return await request(`/api/v1/projects/${projectId}/workflows/latest`);
  },

  getProjectWorkflows: async (projectId) => {
    return await request(`/api/v1/projects/${projectId}/workflows`);
  },

  submitWorkflowClarifications: async (workflowId, answers) => {
    return await request(`/api/v1/workflows/${workflowId}/clarifications`, {
      method: 'POST',
      body: JSON.stringify({ answers }),
      timeout: 240000
    });
  },

  confirmWorkflow: async (workflowId, action = 'approve', revisedStatement = null) => {
    return await request(`/api/v1/workflows/${workflowId}/confirm`, {
      method: 'POST',
      body: JSON.stringify({ action, revised_statement: revisedStatement }),
      timeout: 240000
    });
  },

  retryWorkflow: async (workflowId, stageName = null) => {
    return await request(`/api/v1/workflows/${workflowId}/retry`, {
      method: 'POST',
      body: JSON.stringify({ stage_name: stageName }),
      timeout: 240000
    });
  },

  resumeWorkflow: async (workflowId) => {
    return await request(`/api/v1/workflows/${workflowId}/resume`, {
      method: 'POST',
      timeout: 240000
    });
  },

  getWorkflowResults: async (workflowId) => {
    return await request(`/api/v1/workflows/${workflowId}/results`);
  },

  runWorkflowMilestones: async (workflowId) => {
    return await request(`/api/v1/workflows/${workflowId}/milestones/plan`, {
      method: 'POST',
      timeout: 240000
    });
  },

  getAgentsRegistry: async () => {
    return await request('/api/v1/agents/registry');
  },

  // ============================================================
  // Integrated Scope Agent (Report + Teammate Classification + Q&A)
  // ============================================================

  generateScope: async (payload) => {
    return await request('/api/v1/scope/generate', {
      method: 'POST',
      body: JSON.stringify(payload),
      timeout: 240000
    });
  },

  checkProjectScope: async (projectId, question) => {
    return await request('/api/v1/scope/check', {
      method: 'POST',
      body: JSON.stringify({ project_id: projectId, question })
    });
  },

  chatProjectScope: async (projectId, question, sessionId = null) => {
    return await request('/api/v1/scope/chat', {
      method: 'POST',
      body: JSON.stringify({ project_id: projectId, question, session_id: sessionId })
    });
  },

  getProjectScopeInteractions: async (projectId) => {
    return await request(`/api/v1/projects/${projectId}/scope/interactions`);
  },

  getScopeReport: async (reportId) => {
    return await request(`/api/v1/scope/reports/${reportId}`);
  },

  getProjectLatestScope: async (projectId) => {
    return await request(`/api/v1/projects/${projectId}/scope/latest`);
  },

  getProjectScopeHistory: async (projectId) => {
    return await request(`/api/v1/projects/${projectId}/scope/history`);
  },

  getScopeHealth: async () => {
    return await request('/api/v1/scope/health');
  },

  // ============================================================
  // Blueprint Generated Reports & Backend ReportLab PDF Downloads
  // ============================================================

  generateProjectReport: async ({ projectId, reportType }) => {
    return await request('/api/v1/reports/generate', {
      method: 'POST',
      body: JSON.stringify({ project_id: projectId, report_type: reportType }),
      timeout: 180000
    });
  },

  getProjectGeneratedReports: async (projectId) => {
    return await request(`/api/v1/projects/${projectId}/reports`);
  },

  downloadReportPdf: async (reportType, reportId, fallbackName) => {
    return await downloadBinaryEndpoint(
      `/api/v1/reports/pdf/${reportType}/${reportId}`,
      fallbackName || `AETHERIS_${reportType}_Report.pdf`
    );
  },

  // ============================================================
  // Document Library (GridFS Upload, Preview, Download, Annotations)
  // ============================================================

  getDocuments: async (projectId = "", query = "", source = "all") => {
    const params = new URLSearchParams();
    if (projectId) params.append("project_id", projectId);
    if (query) params.append("q", query);
    if (source && source !== "all") params.append("source", source);
    return request(`/api/documents?${params.toString()}`);
  },

  uploadMultipartDocument: async ({ file, projectId, title, category, summary, version = "v1.0" }) => {
    const formData = new FormData();
    formData.append("file", file);
    formData.append("project_id", projectId);
    if (title) formData.append("title", title);
    if (category) formData.append("category", category);
    if (summary) formData.append("summary", summary);
    if (version) formData.append("version", version);

    return request('/api/documents/upload', {
      method: 'POST',
      body: formData,
      timeout: 120000
    });
  },

  downloadDocumentFile: async (docId, fallbackName = "document") => {
    return await downloadBinaryEndpoint(`/api/documents/${docId}/download`, fallbackName);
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

  // ============================================================
  // Kanban Tasks & Task Activity Logs
  // ============================================================

  getTasks: async (projectId = "") => {
    const params = new URLSearchParams();
    if (projectId) params.append("project_id", projectId);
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
  },

  getTaskActivity: async (taskId) => {
    return request(`/api/tasks/${taskId}/activity`);
  },

  getProjectTaskActivity: async (projectId) => {
    return request(`/api/tasks/project/${projectId}/activity`);
  },

  // ============================================================
  // Milestone Timeline (MongoDB Atlas Backed)
  // ============================================================

  getProjectMilestones: async (projectId) => {
    return request(`/api/v1/projects/${projectId}/milestones`);
  },

  createMilestone: async (payload) => {
    return request('/api/v1/milestones', {
      method: 'POST',
      body: JSON.stringify(payload)
    });
  },

  updateMilestone: async (milestoneId, updates) => {
    return request(`/api/v1/milestones/${milestoneId}`, {
      method: 'PATCH',
      body: JSON.stringify(updates)
    });
  },

  deleteMilestone: async (milestoneId) => {
    return request(`/api/v1/milestones/${milestoneId}`, {
      method: 'DELETE'
    });
  },

  // ============================================================
  // Conversational AI Project Mentor
  // ============================================================

  askMentor: async ({ projectId, message, conversationId = null, checkinMode = null }) => {
    return await request('/api/v1/mentor/ask', {
      method: 'POST',
      body: JSON.stringify({
        project_id: projectId,
        message,
        conversation_id: conversationId,
        checkin_mode: checkinMode
      }),
      timeout: 120000
    });
  },

  getMentorHistory: async (projectId) => {
    return await request(`/api/v1/projects/${projectId}/mentor/history`);
  },

  getMentorConversations: async (projectId = null) => {
    const query = projectId ? `?project_id=${encodeURIComponent(projectId)}` : '';
    return await request(`/api/v1/mentor/conversations${query}`);
  },

  createMentorConversation: async ({ projectId = null, title = 'New Mentoring Session' } = {}) => {
    return await request('/api/v1/mentor/conversations', {
      method: 'POST',
      body: JSON.stringify({ project_id: projectId, title })
    });
  },

  getMentorConversationMessages: async (conversationId) => {
    return await request(`/api/v1/mentor/conversations/${encodeURIComponent(conversationId)}/messages`);
  },

  initiateMentorSession: async ({ projectId = null, conversationId = null, timezone = null } = {}) => {
    return await request('/api/v1/mentor/initiate', {
      method: 'POST',
      body: JSON.stringify({
        project_id: projectId,
        conversation_id: conversationId,
        timezone: timezone || (typeof Intl !== 'undefined' ? Intl.DateTimeFormat().resolvedOptions().timeZone : 'UTC')
      })
    });
  },

  sendMentorChat: async ({ projectId = null, conversationId = null, message, checkinMode = null, timezone = null, inputMode = 'text' }) => {
    return await request('/api/v1/mentor/chat', {
      method: 'POST',
      body: JSON.stringify({
        project_id: projectId,
        conversation_id: conversationId,
        message,
        checkin_mode: checkinMode,
        input_mode: inputMode === 'voice' ? 'voice' : 'text',
        timezone: timezone || (typeof Intl !== 'undefined' ? Intl.DateTimeFormat().resolvedOptions().timeZone : 'UTC')
      }),
      timeout: 120000
    });
  },

  transcribeMentorAudio: async ({ audioBlob, filename = 'recording.webm', language = 'en-IN' } = {}) => {
    const formData = new FormData();
    formData.append('audio', audioBlob, filename);
    if (language) {
      formData.append('language', language);
    }
    return await request('/api/v1/mentor/transcribe', {
      method: 'POST',
      body: formData,
      timeout: 60000,
    });
  },

  confirmMentorAction: async (confirmationId, idempotencyKey = null) => {
    return await request(`/api/v1/mentor/confirmations/${encodeURIComponent(confirmationId)}/confirm`, {
      method: 'POST',
      body: JSON.stringify(idempotencyKey ? { idempotency_key: idempotencyKey } : {})
    });
  },

  cancelMentorAction: async (confirmationId) => {
    return await request(`/api/v1/mentor/confirmations/${encodeURIComponent(confirmationId)}/cancel`, {
      method: 'POST'
    });
  },

  getDailyCheckins: async (projectId) => {
    return await request(`/api/v1/mentor/checkins/daily?project_id=${encodeURIComponent(projectId)}`);
  },

  submitDailyCheckin: async (payload) => {
    return await request('/api/v1/mentor/checkins/daily', {
      method: 'POST',
      body: JSON.stringify(payload),
      timeout: 120000
    });
  },

  getWeeklyCheckins: async (projectId) => {
    return await request(`/api/v1/mentor/checkins/weekly?project_id=${encodeURIComponent(projectId)}`);
  },

  submitWeeklyCheckin: async (payload) => {
    return await request('/api/v1/mentor/checkins/weekly', {
      method: 'POST',
      body: JSON.stringify(payload),
      timeout: 120000
    });
  },

  getMentorSummaries: async (projectId) => {
    return await request(`/api/v1/mentor/summaries?project_id=${encodeURIComponent(projectId)}`);
  },

  generateMentorSummary: async ({ projectId, summaryType = 'progress', conversationId = null }) => {
    return await request('/api/v1/mentor/summaries', {
      method: 'POST',
      body: JSON.stringify({
        project_id: projectId,
        summary_type: summaryType,
        conversation_id: conversationId
      }),
      timeout: 120000
    });
  },

  getNotifications: async () => {
    return await request('/api/v1/mentor/notifications');
  },

  markNotificationRead: async (notificationId) => {
    return await request(`/api/v1/mentor/notifications/${encodeURIComponent(notificationId)}/read`, {
      method: 'PATCH'
    });
  },

  markAllNotificationsRead: async () => {
    return await request('/api/v1/mentor/notifications/read-all', {
      method: 'PATCH'
    });
  },

  triggerScheduledReminders: async (projectId = null, kind = 'all') => {
    return await request('/api/v1/cron/reminders', {
      method: 'POST',
      body: JSON.stringify({ project_id: projectId, kind })
    });
  },

  // ============================================================
  // AI Token Usage Analytics (MongoDB Atlas Backed)
  // ============================================================

  getTokenUsageSummary: async ({ projectId = null, agent = null, limit = 50, offset = 0 } = {}) => {
    const params = new URLSearchParams();
    if (projectId) params.set('project_id', projectId);
    if (agent) params.set('agent', agent);
    params.set('limit', String(limit));
    params.set('offset', String(offset));
    return await request(`/api/v1/token-usage/summary?${params.toString()}`);
  },

  getTokenUsageByAgent: async ({ projectId = null } = {}) => {
    const query = projectId ? `?project_id=${encodeURIComponent(projectId)}` : '';
    return await request(`/api/v1/token-usage/by-agent${query}`);
  },

  getProjectTokenUsage: async (projectId, { agent = null, limit = 50, offset = 0 } = {}) => {
    const params = new URLSearchParams();
    if (agent) params.set('agent', agent);
    params.set('limit', String(limit));
    params.set('offset', String(offset));
    return await request(`/api/v1/token-usage/projects/${encodeURIComponent(projectId)}?${params.toString()}`);
  },

  getTokenUsageHistory: async ({ projectId = null, agent = null, limit = 50, offset = 0 } = {}) => {
    const params = new URLSearchParams();
    if (projectId) params.set('project_id', projectId);
    if (agent) params.set('agent', agent);
    params.set('limit', String(limit));
    params.set('offset', String(offset));
    return await request(`/api/v1/token-usage/history?${params.toString()}`);
  },

  getTokenUsageByTurn: async ({ projectId = null, conversationId = null, agent = null, limit = 30, offset = 0 } = {}) => {
    const params = new URLSearchParams();
    if (projectId) params.set('project_id', projectId);
    if (conversationId) params.set('conversation_id', conversationId);
    if (agent) params.set('agent', agent);
    params.set('limit', String(limit));
    params.set('offset', String(offset));
    return await request(`/api/v1/token-usage/turns?${params.toString()}`);
  }
};

// ============================================================
// Integrated Milestone & Timeline Planning Agent API
// ============================================================

export const milestoneAgentApi = {
  getProjects: () => request('/api/v1/milestone-agent/projects'),

  createProject: (payload) =>
    request('/api/v1/milestone-agent/projects', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  getOverview: (projectId) =>
    request(`/api/v1/milestone-agent/projects/${encodeURIComponent(projectId)}/overview`),

  updateProjectDetails: (projectId, payload) =>
    request(`/api/v1/milestone-agent/projects/${encodeURIComponent(projectId)}/details`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),

  updateProjectTeam: (projectId, payload) =>
    request(`/api/v1/milestone-agent/projects/${encodeURIComponent(projectId)}/team`, {
      method: 'PUT',
      body: JSON.stringify(payload),
    }),

  updateScheduleWindow: (projectId, payload) =>
    request(`/api/v1/milestone-agent/projects/${encodeURIComponent(projectId)}/schedule`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),

  getMembers: (projectId) =>
    request(`/api/v1/milestone-agent/projects/${encodeURIComponent(projectId)}/members`),

  getMilestones: (projectId) =>
    request(`/api/v1/milestone-agent/projects/${encodeURIComponent(projectId)}/milestones`),

  createMilestone: (projectId, data) =>
    request(`/api/v1/milestone-agent/projects/${encodeURIComponent(projectId)}/milestones`, {
      method: 'POST',
      body: JSON.stringify(data),
    }),

  updateMilestone: (projectId, milestoneId, data) =>
    request(
      `/api/v1/milestone-agent/projects/${encodeURIComponent(projectId)}/milestones/${encodeURIComponent(milestoneId)}`,
      {
        method: 'PATCH',
        body: JSON.stringify(data),
      }
    ),

  deleteMilestone: (projectId, milestoneId) =>
    request(
      `/api/v1/milestone-agent/projects/${encodeURIComponent(projectId)}/milestones/${encodeURIComponent(milestoneId)}`,
      { method: 'DELETE' }
    ),

  generateWeeklyPlan: (projectId, body = {}) =>
    request(`/api/v1/milestone-agent/projects/${encodeURIComponent(projectId)}/weekly-plan/generate`, {
      method: 'POST',
      body: JSON.stringify(body),
    }),

  getWeeklyPlan: (projectId) =>
    request(`/api/v1/milestone-agent/projects/${encodeURIComponent(projectId)}/weekly-plan`),

  createTask: (projectId, data) =>
    request(`/api/v1/milestone-agent/projects/${encodeURIComponent(projectId)}/tasks`, {
      method: 'POST',
      body: JSON.stringify(data),
    }),

  updateTask: (projectId, taskId, data) =>
    request(
      `/api/v1/milestone-agent/projects/${encodeURIComponent(projectId)}/tasks/${encodeURIComponent(taskId)}`,
      {
        method: 'PATCH',
        body: JSON.stringify(data),
      }
    ),

  rescheduleTask: (projectId, taskId, data) =>
    request(
      `/api/v1/milestone-agent/projects/${encodeURIComponent(projectId)}/tasks/${encodeURIComponent(taskId)}/reschedule`,
      {
        method: 'PATCH',
        body: JSON.stringify(data),
      }
    ),

  deleteTask: (projectId, taskId) =>
    request(
      `/api/v1/milestone-agent/projects/${encodeURIComponent(projectId)}/tasks/${encodeURIComponent(taskId)}`,
      { method: 'DELETE' }
    ),

  getTeamAllocation: (projectId) =>
    request(`/api/v1/milestone-agent/projects/${encodeURIComponent(projectId)}/team-allocation`),

  getProgress: (projectId) =>
    request(`/api/v1/milestone-agent/projects/${encodeURIComponent(projectId)}/progress`),

  getDeadlines: (projectId) =>
    request(`/api/v1/milestone-agent/projects/${encodeURIComponent(projectId)}/deadlines`),

  syncDeadlines: (projectId) =>
    request(`/api/v1/milestone-agent/projects/${encodeURIComponent(projectId)}/deadlines/sync`, {
      method: 'POST',
    }),

  acknowledgeAlert: (projectId, alertId) =>
    request(
      `/api/v1/milestone-agent/projects/${encodeURIComponent(projectId)}/alerts/${encodeURIComponent(alertId)}/acknowledge`,
      { method: 'PATCH' }
    ),

  getReports: (projectId) =>
    request(`/api/v1/milestone-agent/projects/${encodeURIComponent(projectId)}/reports`),

  generateReport: (projectId, weekNumber = null) =>
    request(`/api/v1/milestone-agent/projects/${encodeURIComponent(projectId)}/reports/generate`, {
      method: 'POST',
      body: JSON.stringify(weekNumber ? { week_number: weekNumber } : {}),
    }),

  getReportPdfUrl: (projectId, reportId) =>
    `${API_BASE_URL}/api/v1/milestone-agent/projects/${encodeURIComponent(projectId)}/reports/${encodeURIComponent(reportId)}/pdf`,

  downloadReportPdf: async (projectId, reportId, fallbackFilename = 'weekly_progress_report.pdf') =>
    downloadBinaryEndpoint(
      `/api/v1/milestone-agent/projects/${encodeURIComponent(projectId)}/reports/${encodeURIComponent(reportId)}/pdf`,
      fallbackFilename
    ),

  getAiProposals: (projectId) =>
    request(`/api/v1/milestone-agent/projects/${encodeURIComponent(projectId)}/ai/proposals`),

  generateAiPlan: (projectId, data) =>
    request(`/api/v1/milestone-agent/projects/${encodeURIComponent(projectId)}/ai/plan`, {
      method: 'POST',
      body: JSON.stringify(data),
      timeout: 240000,
    }),

  generateAdaptivePlan: (projectId, data = {}) =>
    request(`/api/v1/milestone-agent/projects/${encodeURIComponent(projectId)}/ai/adaptive-plan`, {
      method: 'POST',
      body: JSON.stringify(data),
      timeout: 240000,
    }),

  askAiAssistant: (projectId, question, proposalId = null) =>
    request(`/api/v1/milestone-agent/projects/${encodeURIComponent(projectId)}/ai/assistant`, {
      method: 'POST',
      body: JSON.stringify({ question, proposal_id: proposalId }),
      timeout: 180000,
    }),

  approveAiProposal: (projectId, proposalId, selection = null) =>
    request(
      `/api/v1/milestone-agent/projects/${encodeURIComponent(projectId)}/ai/proposals/${encodeURIComponent(proposalId)}/approve`,
      {
        method: 'POST',
        body: JSON.stringify(selection ? { selection } : {}),
      }
    ),

  rejectAiProposal: (projectId, proposalId) =>
    request(
      `/api/v1/milestone-agent/projects/${encodeURIComponent(projectId)}/ai/proposals/${encodeURIComponent(proposalId)}/reject`,
      {
        method: 'POST',
      }
    ),
};

// ============================================================
// Progress Tracking Agent API
// ============================================================

export const progressAgentApi = {
  getOverview: (projectId, orchestrate = false) =>
    request(
      `/api/v1/progress/projects/${encodeURIComponent(projectId)}${orchestrate ? '?orchestrate=true' : ''}`
    ),

  evaluate: (projectId) =>
    request(`/api/v1/progress/projects/${encodeURIComponent(projectId)}/evaluate`, {
      method: 'POST',
    }),

  updateTaskStatus: (projectId, taskId, status, reason = 'Updated from Progress Tracker', completionEvidence = null) =>
    request(
      `/api/v1/progress/projects/${encodeURIComponent(projectId)}/tasks/${encodeURIComponent(taskId)}/status`,
      {
        method: 'PATCH',
        body: JSON.stringify({
          status,
          reason,
          ...(completionEvidence ? { completion_evidence: completionEvidence } : {}),
        }),
      }
    ),

  updateTaskDependencies: (projectId, taskId, dependencies = []) =>
    request(
      `/api/v1/progress/projects/${encodeURIComponent(projectId)}/tasks/${encodeURIComponent(taskId)}/dependencies`,
      {
        method: 'PATCH',
        body: JSON.stringify({ dependencies }),
      }
    ),

  simulateDelay: (projectId, { taskId, delayDays }) =>
    request(`/api/v1/progress/projects/${encodeURIComponent(projectId)}/simulate`, {
      method: 'POST',
      body: JSON.stringify({ task_id: taskId, delay_days: delayDays }),
    }),

  getActivityFeed: (projectId, limit = 30) =>
    request(`/api/v1/progress/projects/${encodeURIComponent(projectId)}/activity-feed?limit=${limit}`),

  generateInsights: (projectId) =>
    request(`/api/v1/progress/projects/${encodeURIComponent(projectId)}/insights`, {
      method: 'POST',
    }),

  updateMilestoneStatus: (projectId, milestoneId, payload) =>
    request(
      `/api/v1/progress/projects/${encodeURIComponent(projectId)}/milestones/${encodeURIComponent(milestoneId)}/status`,
      {
        method: 'PATCH',
        body: JSON.stringify(payload),
      }
    ),

  getBlockers: (projectId, includeResolved = false) =>
    request(
      `/api/v1/progress/projects/${encodeURIComponent(projectId)}/blockers?include_resolved=${includeResolved}`
    ),

  reportBlocker: (projectId, payload) =>
    request(`/api/v1/progress/projects/${encodeURIComponent(projectId)}/blockers`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  resolveBlocker: (projectId, blockerId, resolutionNotes = '') =>
    request(
      `/api/v1/progress/projects/${encodeURIComponent(projectId)}/blockers/${encodeURIComponent(blockerId)}/resolve`,
      {
        method: 'PATCH',
        body: JSON.stringify({ resolution_notes: resolutionNotes }),
      }
    ),

  proposeTimelineAdjustment: (projectId, payload = {}) =>
    request(
      `/api/v1/progress/projects/${encodeURIComponent(projectId)}/timeline-adjustments/propose`,
      {
        method: 'POST',
        body: JSON.stringify(payload),
      }
    ),

  approveTimelineAdjustment: (projectId, adjustmentId, authorizeFinalDeadlineExtension = false) =>
    request(
      `/api/v1/progress/projects/${encodeURIComponent(projectId)}/timeline-adjustments/${encodeURIComponent(adjustmentId)}/approve`,
      {
        method: 'POST',
        body: JSON.stringify({ authorize_final_deadline_extension: authorizeFinalDeadlineExtension }),
      }
    ),

  rejectTimelineAdjustment: (projectId, adjustmentId, reason = 'Rejected by student') =>
    request(
      `/api/v1/progress/projects/${encodeURIComponent(projectId)}/timeline-adjustments/${encodeURIComponent(adjustmentId)}/reject`,
      {
        method: 'POST',
        body: JSON.stringify({ reason }),
      }
    ),

  getHistory: (projectId) =>
    request(`/api/v1/progress/projects/${encodeURIComponent(projectId)}/history`),

  generateReport: (projectId, payload = {}) =>
    request(`/api/v1/progress/projects/${encodeURIComponent(projectId)}/reports/generate`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
};

// ============================================================
// Unified Documentation Generation Agent API (Groq-Backed)
// ============================================================

export const documentationApi = {
  getHealth: () => request('/api/v1/documentation/health'),

  getContext: (projectId) =>
    request(`/api/v1/documentation/projects/${encodeURIComponent(projectId)}/context`),

  generate: ({ projectId, capability, inputs = {} }) =>
    request('/api/v1/documentation/generate', {
      method: 'POST',
      body: JSON.stringify({
        project_id: projectId,
        capability,
        inputs,
      }),
      timeout: 180000,
    }),

  listByProject: (projectId, capability = '') => {
    const qs = capability ? `?capability=${encodeURIComponent(capability)}` : '';
    return request(`/api/v1/documentation/projects/${encodeURIComponent(projectId)}${qs}`);
  },

  getLatest: (projectId, capability = '') => {
    const qs = capability ? `?capability=${encodeURIComponent(capability)}` : '';
    return request(`/api/v1/documentation/projects/${encodeURIComponent(projectId)}/latest${qs}`);
  },

  getById: (docId) =>
    request(`/api/v1/documentation/${encodeURIComponent(docId)}`),

  updateDocument: (docId, { title, sections, status }) =>
    request(`/api/v1/documentation/${encodeURIComponent(docId)}`, {
      method: 'PATCH',
      body: JSON.stringify({ title, sections, status }),
    }),

  regenerateSection: (docId, { sectionKey, instruction = '' }) =>
    request(`/api/v1/documentation/${encodeURIComponent(docId)}/regenerate-section`, {
      method: 'POST',
      body: JSON.stringify({
        section_key: sectionKey,
        instruction,
      }),
      timeout: 180000,
    }),

  retryIncomplete: (docId) =>
    request(`/api/v1/documentation/${encodeURIComponent(docId)}/retry-incomplete`, {
      method: 'POST',
      timeout: 180000,
    }),

  downloadPdf: (docId, fallbackFilename = 'AETHERIS_Documentation.pdf') =>
    downloadBinaryEndpoint(
      `/api/v1/documentation/${encodeURIComponent(docId)}/pdf`,
      fallbackFilename
    ),

  getTokenUsage: (projectId = '', capability = '') => {
    const params = new URLSearchParams();
    if (projectId) params.append('project_id', projectId);
    if (capability) params.append('capability', capability);
    const qs = params.toString();
    return request(`/api/v1/documentation/token-usage${qs ? `?${qs}` : ''}`);
  },
};

// ============================================================
// Risk Assessment & Mitigation Agent API (Groq-Backed)
// ============================================================

export const riskApi = {
  getHealth: () => request('/api/v1/risks/health'),

  listByProject: (projectId, { category = '', severity = '', status = '' } = {}) => {
    const params = new URLSearchParams();
    if (category) params.append('category', category);
    if (severity) params.append('severity', severity);
    if (status) params.append('status', status);
    const qs = params.toString();
    return request(`/api/v1/risks/projects/${encodeURIComponent(projectId)}${qs ? `?${qs}` : ''}`);
  },

  assessRisks: (projectId, scenario = '') =>
    request(`/api/v1/risks/projects/${encodeURIComponent(projectId)}/assess`, {
      method: 'POST',
      body: JSON.stringify({ scenario, include_progress_context: true }),
      timeout: 120000,
    }),

  monitorRisks: (projectId) =>
    request(`/api/v1/risks/projects/${encodeURIComponent(projectId)}/monitor`, {
      method: 'POST',
      timeout: 120000,
    }),

  createManualRisk: (projectId, payload) =>
    request(`/api/v1/risks/projects/${encodeURIComponent(projectId)}/manual`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  getRisk: (riskId) => request(`/api/v1/risks/${encodeURIComponent(riskId)}`),

  updateRisk: (riskId, updates) =>
    request(`/api/v1/risks/${encodeURIComponent(riskId)}`, {
      method: 'PATCH',
      body: JSON.stringify(updates),
    }),

  updateChecklist: (riskId, stepIndex, done) =>
    request(`/api/v1/risks/${encodeURIComponent(riskId)}/checklist`, {
      method: 'PATCH',
      body: JSON.stringify({ step_index: stepIndex, done }),
    }),

  reassessRisk: (riskId, payload = {}) =>
    request(`/api/v1/risks/${encodeURIComponent(riskId)}/reassess`, {
      method: 'POST',
      body: JSON.stringify(payload),
      timeout: 120000,
    }),

  createTaskFromMitigation: (riskId, { stepIndex, confirmed = false, priority = 'P1', dueDate = null }) =>
    request(`/api/v1/risks/${encodeURIComponent(riskId)}/create-task`, {
      method: 'POST',
      body: JSON.stringify({ step_index: stepIndex, confirmed, priority, due_date: dueDate }),
    }),

  deleteRisk: (riskId) =>
    request(`/api/v1/risks/${encodeURIComponent(riskId)}`, { method: 'DELETE' }),
};

// ============================================================
// Technology Stack Recommendation Agent API (Shared Groq)
// ============================================================

export const techStackApi = {
  getHealth: () => request('/api/v1/tech-stack/health'),

  getState: (projectId) =>
    request(`/api/v1/tech-stack/projects/${encodeURIComponent(projectId)}`),

  recommend: (projectId, preferences = null) =>
    request(`/api/v1/tech-stack/projects/${encodeURIComponent(projectId)}/recommend`, {
      method: 'POST',
      body: JSON.stringify(preferences ? { preferences } : {}),
      timeout: 120000,
    }),

  saveSelection: (projectId, technologies = [], assessTechRisks = false) =>
    request(`/api/v1/tech-stack/projects/${encodeURIComponent(projectId)}/select`, {
      method: 'PUT',
      body: JSON.stringify({
        selected_technologies: technologies,
        assess_tech_risks: assessTechRisks,
      }),
      timeout: 120000,
    }),
};

// ============================================================
// Faculty Automated Mentor Summaries API
// ============================================================

export const facultyMentorApi = {
  getSummaries: ({ priority = '', search = '', needsConsultation = false, onTrack = false } = {}) => {
    const params = new URLSearchParams();
    if (priority) params.append('priority', priority);
    if (search) params.append('search', search);
    if (needsConsultation) params.append('needs_consultation', 'true');
    if (onTrack) params.append('on_track', 'true');
    const qs = params.toString();
    return request(`/api/v1/faculty/mentor-summaries${qs ? `?${qs}` : ''}`);
  },

  getStudentDetail: (studentId) =>
    request(`/api/v1/faculty/mentor-summaries/${encodeURIComponent(studentId)}`),

  getTeamDetail: (teamId) =>
    request(`/api/v1/faculty/mentor-summaries/team/${encodeURIComponent(teamId)}`),

  generateSummaries: ({
    projectId = null,
    teamId = null,
    studentId = null,
    force = false,
    attentionOnly = false,
  } = {}) =>
    request('/api/v1/faculty/mentor-summaries/generate', {
      method: 'POST',
      body: JSON.stringify({
        ...(projectId ? { project_id: projectId } : {}),
        ...(teamId ? { team_id: teamId } : {}),
        ...(studentId ? { student_id: studentId } : {}),
        force,
        attention_only: attentionOnly,
      }),
      timeout: 180000,
    }),

  listMentors: () => request('/api/v1/projects/advisors'),

  assignProjectAdvisor: (projectId, mentorId) =>
    request(`/api/v1/projects/${encodeURIComponent(projectId)}/advisor`, {
      method: 'PUT',
      body: JSON.stringify({ mentor_id: mentorId || null }),
    }),

  getMyAssignments: () => request('/api/v1/faculty/my-assignments'),

  getAdminFacultyMembers: () => request('/api/v1/admin/faculty-members'),

  getAdminStudents: () => request('/api/v1/admin/students'),

  getAdminTeamsProjects: () => request('/api/v1/admin/teams-projects'),

  getAssignments: () => request('/api/v1/admin/faculty-assignments'),

  getFacultyAssignment: (facultyId) =>
    request(`/api/v1/admin/faculty-assignments/${encodeURIComponent(facultyId)}`),

  saveFacultyAssignment: ({
    facultyId,
    projectIds = [],
    mode = 'replace',
  }) =>
    request('/api/v1/admin/faculty-assignments', {
      method: 'POST',
      body: JSON.stringify({
        faculty_id: facultyId,
        project_ids: projectIds,
        mode,
      }),
    }),

  updateFacultyAssignment: (facultyId, { projectIds = [] }) =>
    request(`/api/v1/admin/faculty-assignments/${encodeURIComponent(facultyId)}`, {
      method: 'PUT',
      body: JSON.stringify({
        project_ids: projectIds,
      }),
    }),

  deleteFacultyAssignment: (facultyId, { projectIds = null } = {}) =>
    request(`/api/v1/admin/faculty-assignments/${encodeURIComponent(facultyId)}`, {
      method: 'DELETE',
      body: JSON.stringify({
        ...(projectIds ? { project_ids: projectIds } : {}),
      }),
    }),

  assignFacultyTarget: ({ facultyId, projectId = null, studentId = null, teamId = null }) =>
    request('/api/v1/faculty/assignments', {
      method: 'POST',
      body: JSON.stringify({
        faculty_id: facultyId,
        ...(projectId ? { project_id: projectId } : {}),
        ...(studentId ? { student_id: studentId } : {}),
        ...(teamId ? { team_id: teamId } : {}),
      }),
    }),

  unassignFacultyTarget: ({ facultyId, projectId = null, studentId = null, teamId = null }) =>
    request('/api/v1/faculty/assignments', {
      method: 'DELETE',
      body: JSON.stringify({
        faculty_id: facultyId,
        ...(projectId ? { project_id: projectId } : {}),
        ...(studentId ? { student_id: studentId } : {}),
        ...(teamId ? { team_id: teamId } : {}),
      }),
    }),
};

export const adminAuthApi = {
  listInvitations: () => request('/api/v1/admin/invitations'),

  createInvitation: ({ targetRole = 'faculty', email = '', expiresInHours = 72 }) =>
    request('/api/v1/admin/invitations', {
      method: 'POST',
      body: JSON.stringify({
        target_role: targetRole,
        ...(email ? { email } : {}),
        expires_in_hours: expiresInHours,
      }),
    }),

  revokeInvitation: (inviteId) =>
    request(`/api/v1/admin/invitations/${encodeURIComponent(inviteId)}`, {
      method: 'DELETE',
    }),

  submitRoleRequest: ({ requestedRole, reason = '' }) =>
    request('/api/v1/auth/role-requests', {
      method: 'POST',
      body: JSON.stringify({ requested_role: requestedRole, reason }),
    }),

  listRoleRequests: () => request('/api/v1/admin/role-requests'),

  decideRoleRequest: (requestId, decision) =>
    request(`/api/v1/admin/role-requests/${encodeURIComponent(requestId)}/decision`, {
      method: 'POST',
      body: JSON.stringify({ decision }),
    }),
};

// ============================================================
// Mentor Connect API (Human-to-Human Faculty–Student Messaging)
// ============================================================

export const mentorConnectApi = {
  listConversations: (search = '') => {
    const qs = search ? `?search=${encodeURIComponent(search)}` : '';
    return request(`/api/v1/mentor-connect/conversations${qs}`);
  },

  getOrCreateConversation: ({ projectId, studentId = null, facultyId = null }) =>
    request('/api/v1/mentor-connect/conversations', {
      method: 'POST',
      body: JSON.stringify({
        project_id: projectId,
        ...(studentId ? { student_id: studentId } : {}),
        ...(facultyId ? { faculty_id: facultyId } : {}),
      }),
    }),

  getMessages: (conversationId, { afterSeq = null, beforeSeq = null, limit = 50 } = {}) => {
    const params = new URLSearchParams();
    if (afterSeq !== null && afterSeq !== undefined) params.append('after_seq', String(afterSeq));
    if (beforeSeq !== null && beforeSeq !== undefined) params.append('before_seq', String(beforeSeq));
    if (limit) params.append('limit', String(limit));
    const qs = params.toString();
    return request(`/api/v1/mentor-connect/conversations/${encodeURIComponent(conversationId)}/messages${qs ? `?${qs}` : ''}`);
  },

  sendMessage: (conversationId, { body, clientMessageId = null }) =>
    request(`/api/v1/mentor-connect/conversations/${encodeURIComponent(conversationId)}/messages`, {
      method: 'POST',
      body: JSON.stringify({
        body,
        ...(clientMessageId ? { client_message_id: clientMessageId } : {}),
      }),
    }),

  markRead: (conversationId, upToSeq = null) =>
    request(`/api/v1/mentor-connect/conversations/${encodeURIComponent(conversationId)}/read`, {
      method: 'POST',
      body: JSON.stringify(upToSeq !== null ? { up_to_seq: upToSeq } : {}),
    }),

  uploadAttachments: (conversationId, { files = [], body = '', clientMessageId = null, revisesDocumentId = null, onProgress = null }) =>
    new Promise((resolve, reject) => {
      const formData = new FormData();
      files.forEach((f) => formData.append('files', f));
      if (body) formData.append('body', body);
      if (clientMessageId) formData.append('client_message_id', clientMessageId);
      if (revisesDocumentId) formData.append('revises_document_id', revisesDocumentId);

      const xhr = new XMLHttpRequest();
      xhr.open('POST', `${API_BASE_URL}/api/v1/mentor-connect/conversations/${encodeURIComponent(conversationId)}/attachments`, true);
      xhr.withCredentials = true;

      if (typeof onProgress === 'function' && xhr.upload) {
        xhr.upload.onprogress = (evt) => {
          if (evt.lengthComputable && evt.total > 0) {
            onProgress(Math.min(100, Math.round((evt.loaded / evt.total) * 100)));
          }
        };
      }

      xhr.onload = () => {
        let data = null;
        try {
          data = JSON.parse(xhr.responseText || '{}');
        } catch {
          data = {};
        }
        if (xhr.status >= 200 && xhr.status < 300) {
          resolve(data);
        } else {
          const err = new Error(data.error || data.message || `Upload failed (${xhr.status})`);
          err.status = xhr.status;
          reject(err);
        }
      };
      xhr.onerror = () => reject(new Error('Network error during file upload.'));
      xhr.send(formData);
    }),

  getDocumentDownloadUrl: (documentId) =>
    `${API_BASE_URL}/api/v1/mentor-connect/documents/${encodeURIComponent(documentId)}/download`,

  getDocumentPreviewUrl: (documentId) =>
    `${API_BASE_URL}/api/v1/mentor-connect/documents/${encodeURIComponent(documentId)}/preview`,

  fetchDocumentPreviewBlob: async (documentId) => {
    const cleanBase = API_BASE_URL ? API_BASE_URL.replace(/\/+$/, '') : '';
    const url = `${cleanBase}/api/v1/mentor-connect/documents/${encodeURIComponent(documentId)}/preview`;
    const response = await fetch(url, {
      method: 'GET',
      credentials: 'include',
    });
    if (!response.ok) {
      const errJson = await response.json().catch(() => ({}));
      const err = new Error(
        errJson.error || errJson.message || `Preview failed (${response.status})`
      );
      err.status = response.status;
      throw err;
    }
    const contentType = (response.headers.get('Content-Type') || 'application/octet-stream')
      .split(';')[0]
      .trim()
      .toLowerCase();
    const rawBlob = await response.blob();
    const blob =
      rawBlob.type === contentType
        ? rawBlob
        : new Blob([rawBlob], { type: contentType });
    const disp = response.headers.get('Content-Disposition') || '';
    const match = disp.match(/filename\*?=(?:UTF-8''|")?([^";\n]+)/i);
    const filename = match ? decodeURIComponent(match[1].replace(/"/g, '').trim()) : 'document';
    return { blob, mimeType: contentType, filename };
  },

  submitReview: (documentId, { status, comments = '' }) =>
    request(`/api/v1/mentor-connect/documents/${encodeURIComponent(documentId)}/review`, {
      method: 'POST',
      body: JSON.stringify({ status, comments }),
    }),

  getReviewHistory: (documentId) =>
    request(`/api/v1/mentor-connect/documents/${encodeURIComponent(documentId)}/reviews`),

  getProjectItems: (conversationId) =>
    request(`/api/v1/mentor-connect/conversations/${encodeURIComponent(conversationId)}/project-items`),

  listReminders: (conversationId = '') => {
    const qs = conversationId ? `?conversation_id=${encodeURIComponent(conversationId)}` : '';
    return request(`/api/v1/mentor-connect/reminders${qs}`);
  },

  createReminder: (conversationId, payload) =>
    request(`/api/v1/mentor-connect/conversations/${encodeURIComponent(conversationId)}/reminders`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  acknowledgeReminder: (reminderId) =>
    request(`/api/v1/mentor-connect/reminders/${encodeURIComponent(reminderId)}/acknowledge`, {
      method: 'POST',
      body: JSON.stringify({}),
    }),

  listNotifications: (unreadOnly = false) =>
    request(`/api/v1/mentor-connect/notifications${unreadOnly ? '?unread_only=true' : ''}`),

  markNotificationRead: (notificationId) =>
    request(`/api/v1/mentor-connect/notifications/${encodeURIComponent(notificationId)}/read`, {
      method: 'PATCH',
    }),
};
