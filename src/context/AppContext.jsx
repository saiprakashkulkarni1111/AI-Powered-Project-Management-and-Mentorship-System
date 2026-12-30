import React, { createContext, useContext, useState, useEffect, useCallback } from 'react';
import {
  facultyTeams,
  rbacMatrixData
} from '../data/mockData';
import { api, documentationApi, mapScopeDocument, progressAgentApi } from '../services/api';
import { formatLocalCompactDateTime } from '../utils/dateFormat';

const AppContext = createContext();

function formatUserObject(user) {
  const uid = String(user.student_id || user.id);
  const roleVal = user.role || 'student';
  const isStudent = roleVal === 'student';
  const onboardingRequired = isStudent ? user.onboarding_required !== false : false;
  const onboardingCompleted = isStudent
    ? user.onboarding_completed === true || user.onboarding_required === false
    : true;
  return {
    id: uid,
    student_id: uid,
    name: user.name,
    email: user.email,
    role: roleVal,
    skills: user.skills || [],
    selectedTechnologies: user.selected_technologies || user.skills || [],
    noPriorKnowledge: Boolean(user.no_prior_knowledge),
    skillProfile: user.skill_profile || {},
    onboardingRequired,
    onboardingCompleted,
    onboardingStatus: user.onboarding_status || (onboardingCompleted ? 'completed' : 'pending_tech_selection'),
    onboardingCompletedAt: user.onboarding_completed_at || null,
    onboardingAssessmentId: user.onboarding_assessment_id || null,
    academicLevel: user.academic_level || 'Undergraduate',
    interests: user.interests || '',
    timezone: user.timezone || 'UTC',
    lastSelectedProjectId: user.last_selected_project_id || null,
    badge: roleVal === 'admin' ? 'System Admin' : (roleVal === 'mentor' || roleVal === 'faculty') ? 'Faculty Advisor' : 'Student Researcher',
    title: roleVal === 'student' ? 'Student Researcher' : 'Faculty Member',
    avatar: "https://images.unsplash.com/photo-1534528741775-53994a69daeb?w=150&auto=format&fit=crop&q=80"
  };
}

function formatProjectObject(p, userObj) {
  if (!p) return null;
  const pid = p.project_id || p.id;
  const selTech = p.selected_technologies || p.preferred_technologies || p.technology_stack || [];
  return {
    id: pid,
    project_id: pid,
    code: p.code || `CAPSTONE-${new Date(p.created_at || Date.now()).getFullYear()}-${String(pid).slice(-6).toUpperCase()}`,
    title: p.project_title || p.title || 'Academic Capstone Project',
    description: p.problem_statement || p.description || '',
    domain: p.domain || 'Computer Science & Engineering',
    department: p.department || p.domain || 'Computer Science & Engineering',
    academicLevel: p.academic_level || 'Undergraduate',
    academicYear: `${new Date().getFullYear()} - ${new Date().getFullYear() + 1}`,
    durationWeeks: p.duration_weeks || p.total_weeks || 12,
    teamSize: p.team_size || 1,
    studentSkills: p.student_skills || [],
    selectedTechnologies: selTech,
    preferredTechnologies: p.preferred_technologies || selTech,
    availableResources: p.available_resources || [],
    constraints: p.constraints || [],
    objectives: p.objectives || [],
    expectedOutcome: p.expected_outcome || '',
    createdAt: p.created_at || null,
    updatedAt: p.updated_at || null,
    mentorId: p.mentor_id || null,
    facultyId: p.faculty_id || null,
    progress: typeof p.progress === 'number' ? p.progress : 0,
    isNewProject: false,
    teamProfiles: Array.isArray(p.team_profiles) ? p.team_profiles : [],
    team: Array.isArray(p.team_profiles) && p.team_profiles.length > 0
      ? p.team_profiles
      : userObj
      ? [{ id: userObj.id, name: userObj.name, email: userObj.email, role: "Student Researcher", is_account_user: true }]
      : []
  };
}

function mapFeasibilityDoc(doc, projDoc = null) {
  if (!doc) return null;
  const feas = doc.feasibility_report || {};
  return {
    idea: doc.original_input?.problem_statement || projDoc?.problem_statement || doc.project_title || '',
    projectTitle: doc.project_title || projDoc?.project_title || 'Untitled Project',
    projectId: doc.project_id,
    reportId: doc.report_id,
    reportVersion: doc.report_version || 1,
    isReanalysis: Boolean(doc.is_reanalysis),
    generatedAt: doc.created_at,
    isRestoredFromDb: true,
    metadata: {
      ai_model: doc.ai_model || doc.gemini_model_name,
      execution_mode: doc.execution_mode || 'live',
      created_at: doc.created_at,
      report_version: doc.report_version || 1
    },
    feasibility: {
      score: doc.feasibility_score,
      verdict: doc.verdict,
      reportVersion: doc.report_version || 1,
      previousReportId: doc.previous_report_id || null,
      isReanalysis: Boolean(doc.is_reanalysis),
      resolvedConcerns: feas.resolved_concerns || [],
      remainingConcerns: feas.remaining_concerns || [],
      newConcerns: feas.new_concerns || [],
      categoryScores: feas.category_scores || {},
      categoryExplanations: feas.category_explanations || {},
      reasoning: feas.category_explanations?.technical_feasibility || "Restored from MongoDB Atlas",
      refinedProblemStatement: feas.refined_problem_statement || doc.original_input?.problem_statement || '',
      strengths: feas.strengths || [],
      concerns: feas.concerns || [],
      suggestedChanges: feas.suggested_changes || [],
      clarifyingQuestions: feas.clarifying_questions || [],
      skillGaps: feas.skill_gaps || [],
      learningRequirements: feas.learning_requirements || [],
      criticalBlockers: feas.critical_blockers || [],
      missingInformation: feas.missing_information || [],
      assumptions: feas.assumptions || [],
      schemaVersion: feas.schema_version || "1.0",
      downstreamScopeContext: doc.downstream_scope_context || null
    }
  };
}

export const AppProvider = ({ children }) => {
  const [authUser, setAuthUser] = useState(null);
  const [authLoading, setAuthLoading] = useState(true);
  const [role, setRole] = useState('student');

  const users = {
    student: authUser?.role === 'student' ? authUser : { name: 'Student Researcher', email: '', badge: 'Student Researcher' },
    mentor: (authUser?.role === 'mentor' || authUser?.role === 'faculty')
      ? authUser
      : { name: "Dr. Elena Vance", email: "elena.vance@mit.edu", badge: "Faculty Advisor" },
    admin: authUser?.role === 'admin' ? authUser : { name: "Marcus Thorne", email: "marcus.thorne@admin.edu", badge: "System Admin" }
  };

  const currentUser = authUser;

  // Persistent Student Workspace States (Strictly MongoDB Atlas backed)
  const [project, setProject] = useState(null);
  const [studentProjects, setStudentProjects] = useState([]);
  const [tasks, setTasks] = useState([]);
  const [taskActivityLogs, setTaskActivityLogs] = useState([]);
  const [milestones, setMilestones] = useState([]);
  const [documents, setDocuments] = useState([]);
  const [dashboardSummary, setDashboardSummary] = useState(null);
  const [progressOverview, setProgressOverview] = useState(null);

  // Admin / Faculty oversight states
  const [teams, setTeams] = useState(facultyTeams);
  const [rbacMatrix, setRbacMatrix] = useState(rbacMatrixData);
  const [auditLogs, setAuditLogs] = useState([]);
  const [notifications, setNotifications] = useState([]);
  const [recommendations, setRecommendations] = useState([]);

  const [studentProfile, setStudentProfile] = useState({
    id: '',
    name: '',
    email: '',
    academicLevel: 'Undergraduate',
    skills: [],
    interests: ''
  });

  const [projectBlueprint, setProjectBlueprint] = useState(null);
  const [blueprintGenerating, setBlueprintGenerating] = useState(false);
  const [activeWorkflow, setActiveWorkflow] = useState(null);
  const [feasibilityHistory, setFeasibilityHistory] = useState([]);
  const [scopeHistory, setScopeHistory] = useState([]);
  const [scopeInteractions, setScopeInteractions] = useState({ chat_messages: [], audit_logs: [], agent_scope: null });
  const [mentorMessages, setMentorMessages] = useState([]);
  const [generatedReports, setGeneratedReports] = useState([]);
  const [documentationDocs, setDocumentationDocs] = useState([]);
  const [documentationTokenUsage, setDocumentationTokenUsage] = useState(null);
  const [mentorPendingPrompt, setMentorPendingPrompt] = useState(null);
  const [pendingMentorConnectTarget, setPendingMentorConnectTarget] = useState(null);
  const [mentorStudioOpen, setMentorStudioOpen] = useState(false);
  const [mentorStudioMinimized, setMentorStudioMinimized] = useState(false);
  const [activeMentorConvId, setActiveMentorConvId] = useState(null);

  // UI States
  const [commandPaletteOpen, setCommandPaletteOpen] = useState(false);
  const [showLoginPage, setShowLoginPage] = useState(true);
  const [createTaskModalOpen, setCreateTaskModalOpen] = useState(false);
  const [authModalOpen, setAuthModalOpen] = useState(false);
  const [selectedDocument, setSelectedDocument] = useState(null);
  const [searchQuery, setSearchQuery] = useState('');
  const [activeStudentView, setActiveStudentViewState] = useState(() => {
    if (typeof window === 'undefined') return 'dashboard';
    try {
      const saved = window.sessionStorage.getItem('aetheris_active_student_view');
      return saved && saved !== 'reports' ? saved : 'dashboard';
    } catch {
      return 'dashboard';
    }
  });
  const setActiveStudentView = useCallback((view) => {
    const next = view === 'reports' ? 'documents' : view || 'dashboard';
    setActiveStudentViewState(next);
    try {
      window.sessionStorage.setItem('aetheris_active_student_view', next);
    } catch {
      // non-fatal
    }
  }, []);
  const [activeMentorView, setActiveMentorView] = useState('summaries');
  const [activeAdminView, setActiveAdminView] = useState('matrix');

  const clearWorkspaceData = useCallback(() => {
    setProject(null);
    setStudentProjects([]);
    setProjectBlueprint(null);
    setActiveWorkflow(null);
    setFeasibilityHistory([]);
    setScopeHistory([]);
    setScopeInteractions({ chat_messages: [], audit_logs: [], agent_scope: null });
    setTasks([]);
    setTaskActivityLogs([]);
    setMilestones([]);
    setDocuments([]);
    setGeneratedReports([]);
    setDocumentationDocs([]);
    setDocumentationTokenUsage(null);
    setMentorMessages([]);
    setDashboardSummary(null);
    setProgressOverview(null);
    setNotifications([]);
    setSelectedDocument(null);
  }, []);

  /**
   * Loads ALL persisted records from MongoDB Atlas for a given projectId:
   * feasibility report + history, scope report + history + teammate interactions,
   * workflow state, documents, tasks, milestones, generated reports, mentor chat, summary.
   */
  const loadFullProjectWorkspace = useCallback(async (targetProjectId, userObj = null, projList = null) => {
    if (!targetProjectId) {
      setProjectBlueprint(null);
      setActiveWorkflow(null);
      setFeasibilityHistory([]);
      setScopeHistory([]);
      setScopeInteractions({ chat_messages: [], audit_logs: [], agent_scope: null });
      setTasks([]);
      setTaskActivityLogs([]);
      setMilestones([]);
      setDocuments([]);
      setGeneratedReports([]);
      setDocumentationDocs([]);
      setDocumentationTokenUsage(null);
      setMentorMessages([]);
      setDashboardSummary(null);
      setProgressOverview(null);
      return;
    }

    const activeList = projList || studentProjects;
    const projDoc = activeList.find((p) => (p.project_id || p.id) === targetProjectId) || null;

    const [
      feasLatestRes,
      feasHistRes,
      scopeLatestRes,
      scopeHistRes,
      scopeIntRes,
      wfLatestRes,
      docsRes,
      tasksRes,
      actRes,
      msRes,
      genRepsRes,
      docAgentRes,
      docTokRes,
      mentorRes,
      dashRes,
      progRes
    ] = await Promise.allSettled([
      api.getProjectFeasibility(targetProjectId),
      api.getProjectFeasibilityHistory(targetProjectId, 15),
      api.getProjectLatestScope(targetProjectId),
      api.getProjectScopeHistory(targetProjectId),
      api.getProjectScopeInteractions(targetProjectId),
      api.getProjectLatestWorkflow(targetProjectId),
      api.getDocuments(targetProjectId),
      api.getTasks(targetProjectId),
      api.getProjectTaskActivity(targetProjectId),
      api.getProjectMilestones(targetProjectId),
      api.getProjectGeneratedReports(targetProjectId),
      documentationApi.listByProject(targetProjectId),
      documentationApi.getTokenUsage(targetProjectId),
      api.getMentorHistory(targetProjectId),
      api.getDashboardSummary(targetProjectId),
      progressAgentApi.getOverview(targetProjectId)
    ]);

    const feasDoc = feasLatestRes.status === 'fulfilled' && feasLatestRes.value?.success ? feasLatestRes.value.data : null;
    const scopeDoc = scopeLatestRes.status === 'fulfilled' && scopeLatestRes.value?.success ? scopeLatestRes.value.report : null;
    const wfDoc = wfLatestRes.status === 'fulfilled' && wfLatestRes.value?.success ? wfLatestRes.value.workflow : null;

    setActiveWorkflow(wfDoc);
    setFeasibilityHistory(feasHistRes.status === 'fulfilled' && feasHistRes.value?.success ? (feasHistRes.value.data || []) : []);
    setScopeHistory(scopeHistRes.status === 'fulfilled' && scopeHistRes.value?.success ? (scopeHistRes.value.history || []) : []);
    setScopeInteractions(
      scopeIntRes.status === 'fulfilled' && scopeIntRes.value?.success
        ? scopeIntRes.value.data
        : { chat_messages: [], audit_logs: [], agent_scope: null }
    );
    setDocuments(docsRes.status === 'fulfilled' && docsRes.value?.success ? (docsRes.value.data || []) : []);
    setTasks(tasksRes.status === 'fulfilled' && tasksRes.value?.success ? (tasksRes.value.data || []) : []);
    setTaskActivityLogs(actRes.status === 'fulfilled' && actRes.value?.success ? (actRes.value.data || []) : []);
    setMilestones(msRes.status === 'fulfilled' && msRes.value?.success ? (msRes.value.data || []) : []);
    setGeneratedReports(genRepsRes.status === 'fulfilled' && genRepsRes.value?.success ? (genRepsRes.value.data || []) : []);
    setDocumentationDocs(docAgentRes.status === 'fulfilled' && docAgentRes.value?.success ? (docAgentRes.value.data || []) : []);
    setDocumentationTokenUsage(docTokRes.status === 'fulfilled' && docTokRes.value?.success ? docTokRes.value.data : null);
    setMentorMessages(
      mentorRes.status === 'fulfilled' && mentorRes.value?.success
        ? (mentorRes.value.data || []).map((m, idx) => ({
            id: m.message_id || m._id || `m_${idx}`,
            turn_id: m.turn_id || null,
            conversation_id: m.conversation_id || null,
            role: m.role,
            content: m.content,
            timestamp: m.created_at,
            token_usage: m.token_usage || null,
            model_used: m.model_used || null,
            scope_status: m.scope_status || null
          }))
        : []
    );
    setDashboardSummary(dashRes.status === 'fulfilled' && dashRes.value?.success ? dashRes.value.data : null);
    setProgressOverview(progRes.status === 'fulfilled' && progRes.value?.success ? progRes.value.data : null);

    // Build unified projectBlueprint if feasibility or scope exists
    if (feasDoc || scopeDoc) {
      const baseBp = feasDoc
        ? mapFeasibilityDoc(feasDoc, projDoc)
        : {
            idea: projDoc?.problem_statement || '',
            projectTitle: projDoc?.project_title || 'Academic Project',
            projectId: targetProjectId,
            reportId: scopeDoc?.feasibility_report_id || '',
            generatedAt: scopeDoc?.created_at,
            isRestoredFromDb: true,
            feasibility: null,
            metadata: {}
          };

      baseBp.workflowId = wfDoc?.workflow_id || null;
      baseBp.workflow = wfDoc;
      baseBp.scope = mapScopeDocument(scopeDoc);
      baseBp.technologyStack = null;
      baseBp.weeklyPlan = null;
      baseBp.risks = (baseBp.feasibility?.criticalBlockers || []).map((b) => ({
        level: "High",
        risk: b,
        mitigation: "Review feasibility report"
      }));
      setProjectBlueprint(baseBp);
    } else {
      setProjectBlueprint(null);
    }

    if (dashRes.status === 'fulfilled' && dashRes.value?.success && dashRes.value.data?.project) {
      setProject(formatProjectObject(dashRes.value.data.project, userObj || authUser));
    }
  }, [authUser, studentProjects]);

  const refreshDocumentationData = useCallback(async (targetProjectId = null) => {
    const pid = targetProjectId || project?.id;
    if (!pid) return;
    try {
      const [docsListRes, docTokRes, libDocsRes] = await Promise.allSettled([
        documentationApi.listByProject(pid),
        documentationApi.getTokenUsage(pid),
        api.getDocuments(pid)
      ]);
      if (docsListRes.status === 'fulfilled' && docsListRes.value?.success) {
        setDocumentationDocs(docsListRes.value.data || []);
      }
      if (docTokRes.status === 'fulfilled' && docTokRes.value?.success) {
        setDocumentationTokenUsage(docTokRes.value.data || null);
      }
      if (libDocsRes.status === 'fulfilled' && libDocsRes.value?.success) {
        setDocuments(libDocsRes.value.data || []);
      }
    } catch (_) {}
  }, [project?.id]);

  const refreshNotifications = useCallback(async () => {
    try {
      const res = await api.getNotifications();
      if (res?.success && Array.isArray(res.notifications)) {
        setNotifications(
          res.notifications.map((n) => ({
            id: n.notification_id || n.id,
            type: n.type || 'feedback',
            source: n.source || 'ai_mentor',
            title: n.title,
            message: n.message,
            projectId: n.project_id || null,
            metadata: n.metadata || {},
            createdAt: n.created_at || null,
            unread: n.unread !== undefined ? Boolean(n.unread) : !(n.read || n.is_read),
            time: formatLocalCompactDateTime(n.created_at, ''),
          }))
        );
      }
    } catch (_) {}
  }, []);

  const refreshDashboardSummary = useCallback(async (targetProjectId = null) => {
    const pid = targetProjectId || project?.id;
    if (!pid) return;
    try {
      const [dashRes, actRes, docsRes, msRes, tasksRes, progRes] = await Promise.allSettled([
        api.getDashboardSummary(pid),
        api.getProjectTaskActivity(pid),
        api.getDocuments(pid),
        api.getProjectMilestones(pid),
        api.getTasks(pid),
        progressAgentApi.getOverview(pid)
      ]);
      if (dashRes.status === 'fulfilled' && dashRes.value?.success) {
        setDashboardSummary(dashRes.value.data);
        if (dashRes.value.data?.project) {
          setProject(formatProjectObject(dashRes.value.data.project, authUser));
        }
      }
      if (actRes.status === 'fulfilled' && actRes.value?.success) {
        setTaskActivityLogs(actRes.value.data || []);
      }
      if (docsRes.status === 'fulfilled' && docsRes.value?.success) {
        setDocuments(docsRes.value.data || []);
      }
      if (msRes.status === 'fulfilled' && msRes.value?.success) {
        setMilestones(msRes.value.data || []);
      }
      if (tasksRes.status === 'fulfilled' && tasksRes.value?.success) {
        setTasks(tasksRes.value.data || []);
      }
      if (progRes.status === 'fulfilled' && progRes.value?.success) {
        setProgressOverview(progRes.value.data);
      }
      await refreshNotifications();
    } catch (_) {}
  }, [project?.id, authUser, refreshNotifications]);

  const restoreStudentSession = useCallback(async (userObj) => {
    clearWorkspaceData();

    let userProjects = [];
    try {
      const projRes = await api.getStudentProjects();
      if (projRes?.success && Array.isArray(projRes.data)) {
        userProjects = projRes.data;
        setStudentProjects(userProjects);
      }
    } catch (_) {}

    // Determine active project: honor user's saved lastSelectedProjectId if it exists
    let targetProj = null;
    if (userObj.lastSelectedProjectId && userProjects.length > 0) {
      targetProj = userProjects.find((p) => p.project_id === userObj.lastSelectedProjectId) || null;
    }
    if (!targetProj && userProjects.length > 0) {
      targetProj = userProjects[0];
    }

    // Fallback check: see if feasibility report exists even if project record wasn't matched cleanly
    if (!targetProj) {
      try {
        const feasLatest = await api.getStudentLatestFeasibility();
        if (feasLatest?.success && feasLatest.data?.project_id) {
          targetProj = {
            project_id: feasLatest.data.project_id,
            project_title: feasLatest.data.project_title || "Restored Capstone Project",
            problem_statement: feasLatest.data.original_input?.problem_statement || "",
            created_at: feasLatest.data.created_at
          };
          setStudentProjects([targetProj]);
        }
      } catch (_) {}
    }

    if (targetProj) {
      const formatted = formatProjectObject(targetProj, userObj);
      setProject(formatted);
      await loadFullProjectWorkspace(formatted.id, userObj, userProjects.length ? userProjects : [targetProj]);
    } else {
      setProject(null);
    }
    await refreshNotifications();
  }, [clearWorkspaceData, loadFullProjectWorkspace, refreshNotifications]);

  const initializeAuthenticatedWorkspace = useCallback(async (userObj) => {
    const normalizedRole = String(userObj?.role || 'student').toLowerCase();
    if (normalizedRole === 'student') {
      if (userObj.onboardingCompleted) {
        await restoreStudentSession(userObj);
      } else {
        clearWorkspaceData();
      }
      return;
    }
    // Faculty, mentor, and admin sessions must not run student-only project/feasibility restoration
    clearWorkspaceData();
    if (normalizedRole === 'mentor' || normalizedRole === 'faculty') {
      setActiveMentorView('summaries');
      await refreshNotifications();
    } else if (normalizedRole === 'admin') {
      setActiveAdminView('matrix');
    }
  }, [clearWorkspaceData, restoreStudentSession, refreshNotifications]);

  // Verify authenticated session on initial mount / browser reload
  useEffect(() => {
    let isMounted = true;
    const verifySession = async () => {
      try {
        const res = await api.getCurrentUser();
        if (isMounted && res.authenticated && res.user) {
          const userObj = formatUserObject(res.user);
          setAuthUser(userObj);
          setRole(userObj.role);
          setShowLoginPage(false);
          setStudentProfile({
            id: userObj.id,
            name: userObj.name,
            email: userObj.email,
            academicLevel: userObj.academicLevel || 'Undergraduate',
            skills: userObj.skills || [],
            interests: userObj.interests || '',
            skillProfile: userObj.skillProfile || {},
          });
          await initializeAuthenticatedWorkspace(userObj);
        } else if (isMounted) {
          setShowLoginPage(true);
        }
      } catch (_) {
        if (isMounted) setShowLoginPage(true);
      } finally {
        if (isMounted) setAuthLoading(false);
      }
    };

    verifySession();
    return () => { isMounted = false; };
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  // Global Cmd+K shortcut
  useEffect(() => {
    const handleKeyDown = (e) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        setCommandPaletteOpen((prev) => !prev);
      }
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, []);

  const login = async (email, password) => {
    const res = await api.login({ email, password });
    if (res.success && res.user) {
      const userObj = formatUserObject(res.user);
      setAuthUser(userObj);
      setRole(userObj.role);
      setShowLoginPage(false);
      setStudentProfile({
        id: userObj.id,
        name: userObj.name,
        email: userObj.email,
        academicLevel: userObj.academicLevel || 'Undergraduate',
        skills: userObj.skills || [],
        interests: userObj.interests || '',
        skillProfile: userObj.skillProfile || {},
      });
      await initializeAuthenticatedWorkspace(userObj);
      return userObj;
    }
    throw new Error(res.message || 'Login failed');
  };

  const register = async (name, email, password, extras = {}) => {
    const res = await api.register({
      name,
      email,
      password,
      role: extras.role || 'student',
      invitation_code: extras.invitationCode || '',
      registration_request_id: extras.registrationRequestId || '',
      academic_level: extras.academic_level || 'Undergraduate',
      interests: extras.interests || '',
    });
    if (res.success && res.user) {
      const userObj = formatUserObject(res.user);
      setAuthUser(userObj);
      setRole(userObj.role);
      setShowLoginPage(false);
      setStudentProfile({
        id: userObj.id,
        name: userObj.name,
        email: userObj.email,
        academicLevel: userObj.academicLevel || 'Undergraduate',
        skills: userObj.skills || [],
        interests: userObj.interests || '',
        skillProfile: userObj.skillProfile || {},
      });
      await initializeAuthenticatedWorkspace(userObj);
      return userObj;
    }
    throw new Error(res.message || 'Registration failed');
  };

  const refreshCurrentUser = useCallback(async () => {
    const res = await api.getCurrentUser();
    if (res?.authenticated && res.user) {
      const userObj = formatUserObject(res.user);
      setAuthUser(userObj);
      setRole(userObj.role);
      setStudentProfile({
        id: userObj.id,
        name: userObj.name,
        email: userObj.email,
        academicLevel: userObj.academicLevel || 'Undergraduate',
        skills: userObj.skills || [],
        interests: userObj.interests || '',
        skillProfile: userObj.skillProfile || {},
      });
      return userObj;
    }
    return null;
  }, []);

  const completeStudentOnboarding = useCallback(async () => {
    const updatedUser = await refreshCurrentUser();
    if (updatedUser && updatedUser.onboardingCompleted) {
      setShowLoginPage(false);
      setActiveStudentView('dashboard');
      await restoreStudentSession(updatedUser);
    }
    return updatedUser;
  }, [refreshCurrentUser, restoreStudentSession]);

  // Listen for server-side 403 ONBOARDING_REQUIRED events
  useEffect(() => {
    const onOnboardingRequired = () => {
      setAuthUser((prev) =>
        prev && prev.role === 'student'
          ? { ...prev, onboardingRequired: true, onboardingCompleted: false }
          : prev
      );
    };
    window.addEventListener('aetheris:onboarding-required', onOnboardingRequired);
    return () => window.removeEventListener('aetheris:onboarding-required', onOnboardingRequired);
  }, []);

  // Periodic visibility-aware notification refresh for authenticated students & faculty/mentors
  useEffect(() => {
    if (!authUser || showLoginPage) return;
    const normRole = String(authUser.role || 'student').toLowerCase();
    if (normRole === 'admin') return;
    if (normRole === 'student' && authUser.onboardingRequired && !authUser.onboardingCompleted) return;

    const timer = setInterval(() => {
      if (typeof document !== 'undefined' && document.hidden) return;
      refreshNotifications();
    }, 15000);
    return () => clearInterval(timer);
  }, [authUser, showLoginPage, refreshNotifications]);

  // Redirect any stale saved 'reports' student view safely to Document Library
  useEffect(() => {
    if (activeStudentView === 'reports') {
      setActiveStudentView('documents');
    }
  }, [activeStudentView]);

  const openNotificationTarget = useCallback(
    async (item) => {
      if (!item) return;
      await markNotificationRead(item.id);
      const isMc =
        item.source === 'mentor_connect' ||
        String(item.type || '').startsWith('mentor_connect_');
      if (isMc && item.metadata?.conversation_id) {
        const normRole = String(authUser?.role || role || 'student').toLowerCase();
        setPendingMentorConnectTarget({
          conversationId: item.metadata.conversation_id,
          documentId: item.metadata.document_id || item.metadata.document_ids?.[0] || null,
          reminderId: item.metadata.reminder_id || null,
          type: item.type,
          ts: Date.now(),
        });
        if (normRole === 'faculty' || normRole === 'mentor') {
          setActiveMentorView('connect');
        } else if (normRole === 'student') {
          setActiveStudentView('mentor_connect');
        }
      }
    },
    [authUser?.role, role] // eslint-disable-line react-hooks/exhaustive-deps
  );

  const loginAs = (newRole) => {
    if (!authUser) return;
    const verifiedRole = String(authUser.role || 'student').toLowerCase();
    const requested = String(newRole || '').toLowerCase();
    const sameRoleGroup =
      requested === verifiedRole ||
      ((verifiedRole === 'mentor' || verifiedRole === 'faculty') &&
        (requested === 'mentor' || requested === 'faculty'));
    if (!sameRoleGroup) {
      alert('Access Denied: Dashboard role is strictly determined by your authenticated MongoDB account.');
      return;
    }
    setRole(verifiedRole);
    setShowLoginPage(false);
  };

  const logout = async () => {
    try {
      await api.logout();
    } catch (_) {}
    setAuthUser(null);
    setShowLoginPage(true);
    setStudentProfile({ id: '', name: '', email: '', academicLevel: 'Undergraduate', skills: [], interests: '' });
    clearWorkspaceData();
  };

  const logAudit = (action, resource, severity = 'INFO', details = '') => {
    const newLog = {
      id: `audit-${Date.now().toString().slice(-4)}`,
      timestamp: new Date().toISOString(),
      actor: currentUser?.email || 'system',
      actorName: currentUser?.name || 'User',
      actorRole: currentUser?.badge || 'Student',
      action,
      resource,
      severity,
      status: "SUCCESS",
      details
    };
    setAuditLogs((prev) => [newLog, ...prev]);
  };

  // ============================================================
  // Project Switching & Creation (MongoDB Atlas)
  // ============================================================

  const createProject = async (projectData = {}) => {
    const newId = projectData.id || projectData.project_id || `proj_${Date.now()}`;
    const payload = {
      project_id: newId,
      project_title: projectData.title || projectData.project_title || 'New Capstone Project',
      problem_statement: projectData.description || projectData.problem_statement || '',
      domain: projectData.domain || 'Computer Science / AI',
      academic_level: projectData.academic_level || studentProfile?.academicLevel || 'Undergraduate',
      student_skills: projectData.student_skills || studentProfile?.skills || [],
      duration_weeks: projectData.duration_weeks || 12,
      team_size: projectData.team_size || 1,
      ...projectData
    };

    const res = await api.saveProject(payload);
    const savedDoc = res.data || payload;
    const formatted = formatProjectObject(savedDoc, authUser);

    setStudentProjects((prev) => [savedDoc, ...prev.filter((p) => p.project_id !== savedDoc.project_id)]);
    setProject(formatted);
    await loadFullProjectWorkspace(formatted.id, authUser, [savedDoc, ...studentProjects]);
    logAudit('PROJECT_CREATED', formatted.title, 'INFO', `Created project ${formatted.id} in MongoDB Atlas`);
    return formatted;
  };

  const switchProject = async (targetProjectId) => {
    if (!targetProjectId) return;
    const target = studentProjects.find((p) => (p.project_id || p.id) === targetProjectId);
    if (!target) return;

    const formatted = formatProjectObject(target, authUser);
    setProject(formatted);
    setSelectedDocument(null);

    try {
      await api.updateProfile({ last_selected_project_id: formatted.id });
    } catch (_) {}

    await loadFullProjectWorkspace(formatted.id, authUser, studentProjects);
  };

  const deleteStudentProject = async (targetProjectId) => {
    await api.deleteProject(targetProjectId);
    const remaining = studentProjects.filter((p) => p.project_id !== targetProjectId);
    setStudentProjects(remaining);
    if (project?.id === targetProjectId) {
      if (remaining.length > 0) {
        const nextFormatted = formatProjectObject(remaining[0], authUser);
        setProject(nextFormatted);
        await loadFullProjectWorkspace(nextFormatted.id, authUser, remaining);
      } else {
        clearWorkspaceData();
      }
    }
    logAudit('PROJECT_DELETED', targetProjectId, 'WARN', 'Deleted project from MongoDB Atlas');
  };

  // ============================================================
  // Tasks & Kanban (MongoDB Atlas + Milestone Sync)
  // ============================================================

  const addTask = async (newTaskData) => {
    if (!project?.id) throw new Error("Please select or create a project first.");
    const payload = {
      project_id: project.id,
      title: newTaskData.title,
      description: newTaskData.description || "",
      status: newTaskData.status || "backlog",
      priority: newTaskData.priority || "P1",
      assignee: newTaskData.assignee || { name: currentUser?.name || "Student Researcher" },
      milestone: newTaskData.milestone || "Unassigned",
      milestone_id: newTaskData.milestone_id || null,
      dueDate: newTaskData.dueDate || "",
      subtasks: newTaskData.subtasks || [],
      tags: newTaskData.tags || []
    };
    const response = await api.createTask(payload);
    const created = response.data;
    setTasks((prev) => [created, ...prev]);
    await refreshDashboardSummary(project.id);
    logAudit('TASK_CREATED', created.title, 'INFO', `Task created in ${created.status}`);
    return created;
  };

  const updateTaskDetails = async (taskId, updates) => {
    const response = await api.updateTask(taskId, updates);
    if (response?.success && response.data) {
      setTasks((prev) => prev.map((t) => (t.id === taskId ? response.data : t)));
      await refreshDashboardSummary(project?.id);
      return response.data;
    }
    return null;
  };

  const moveTask = async (taskId, newStatus) => {
    setTasks((prev) => prev.map((t) => (t.id === taskId ? { ...t, status: newStatus } : t)));
    const res = await api.updateTask(taskId, { status: newStatus });
    if (res?.success && res.data) {
      setTasks((prev) => prev.map((t) => (t.id === taskId ? res.data : t)));
    }
    await refreshDashboardSummary(project?.id);
  };

  const deleteTask = async (taskId) => {
    await api.deleteTask(taskId);
    setTasks((prev) => prev.filter((t) => t.id !== taskId));
    await refreshDashboardSummary(project?.id);
  };

  const toggleSubtask = async (taskId, subtaskId) => {
    const targetTask = tasks.find((t) => t.id === taskId);
    if (!targetTask) return;
    const updatedSubtasks = (targetTask.subtasks || []).map((st) =>
      st.id === subtaskId ? { ...st, done: !st.done } : st
    );
    const res = await api.updateTask(taskId, { subtasks: updatedSubtasks });
    if (res?.success && res.data) {
      setTasks((prev) => prev.map((t) => (t.id === taskId ? res.data : t)));
    }
    await refreshDashboardSummary(project?.id);
  };

  // ============================================================
  // Milestones (MongoDB Atlas Backed)
  // ============================================================

  const createMilestone = async (milestoneData) => {
    const pid = milestoneData.project_id || project?.id;
    if (!pid) throw new Error("Please select or create a project first.");
    const res = await api.createMilestone({ ...milestoneData, project_id: pid });
    if (res?.success && res.data) {
      await refreshDashboardSummary(pid);
      return res.data;
    }
    return null;
  };

  const updateMilestone = async (milestoneId, updates) => {
    const res = await api.updateMilestone(milestoneId, updates);
    if (res?.success && res.data) {
      await refreshDashboardSummary(project?.id);
      return res.data;
    }
    return null;
  };

  const deleteMilestone = async (milestoneId) => {
    await api.deleteMilestone(milestoneId);
    setMilestones((prev) => prev.filter((m) => m.id !== milestoneId));
    await refreshDashboardSummary(project?.id);
  };

  const approveMilestone = async (milestoneId, feedback) => {
    return await updateMilestone(milestoneId, { status: 'completed', feedback });
  };

  const requestRevision = async (milestoneId, notes) => {
    return await updateMilestone(milestoneId, { status: 'in_progress', feedback: notes });
  };

  // ============================================================
  // Document Library (GridFS Upload & Generated Deliverables)
  // ============================================================

  const uploadFileDocument = async ({ file, title, category, summary, version }) => {
    if (!project?.id) throw new Error("Please select or create a project before uploading documents.");
    const res = await api.uploadMultipartDocument({
      file,
      projectId: project.id,
      title,
      category,
      summary,
      version
    });
    if (res?.success && res.data) {
      await refreshDashboardSummary(project.id);
      return res.data;
    }
    throw new Error("Upload failed.");
  };

  const uploadDocument = async (docMetadata) => {
    if (docMetadata?.file) {
      return await uploadFileDocument(docMetadata);
    }
    throw new Error("Please select a file to upload.");
  };

  const deleteDocument = async (docId) => {
    await api.deleteDocument(docId);
    setDocuments((prev) => prev.filter((d) => d.id !== docId));
    if (selectedDocument?.id === docId) setSelectedDocument(null);
    await refreshDashboardSummary(project?.id);
  };

  const addDocumentAnnotation = async (docId, annotationData) => {
    const newAnn = {
      id: `ann-${Date.now()}`,
      author: currentUser?.name || "Student Researcher",
      role: currentUser?.badge || "Student",
      timestamp: new Date().toISOString(),
      highlightedText: annotationData.highlightedText,
      comment: annotationData.comment,
      resolved: false
    };
    await api.addDocumentAnnotation(docId, newAnn);
    setDocuments((prev) =>
      prev.map((doc) => (doc.id === docId ? { ...doc, annotations: [newAnn, ...(doc.annotations || [])] } : doc))
    );
    if (selectedDocument?.id === docId) {
      setSelectedDocument((prev) => ({ ...prev, annotations: [newAnn, ...(prev.annotations || [])] }));
    }
  };

  const resolveAnnotation = async (docId, annotationId) => {
    await api.resolveDocumentAnnotation(docId, annotationId);
    setDocuments((prev) =>
      prev.map((doc) =>
        doc.id === docId
          ? { ...doc, annotations: (doc.annotations || []).map((a) => (a.id === annotationId ? { ...a, resolved: true } : a)) }
          : doc
      )
    );
    if (selectedDocument?.id === docId) {
      setSelectedDocument((prev) => ({
        ...prev,
        annotations: (prev.annotations || []).map((a) => (a.id === annotationId ? { ...a, resolved: true } : a))
      }));
    }
  };

  // ============================================================
  // Student Profile & AI Pipeline Execution
  // ============================================================

  const saveStudentProfile = async (profile) => {
    setStudentProfile(profile);
    if (authUser) {
      try {
        await api.updateProfile({
          name: profile.name,
          skills: profile.skills || [],
          academic_level: profile.academicLevel || 'Undergraduate',
          interests: profile.interests || ''
        });
      } catch (_) {}
    }
  };

  const loadFeasibilityHistory = async (targetProjectId) => {
    const pid = targetProjectId || project?.id;
    if (!pid) return [];
    try {
      const res = await api.getProjectFeasibilityHistory(pid);
      if (res?.success) {
        setFeasibilityHistory(res.data || []);
        return res.data || [];
      }
    } catch (_) {}
    return [];
  };

  const loadScopeHistory = async (targetProjectId) => {
    const pid = targetProjectId || project?.id;
    if (!pid) return [];
    try {
      const res = await api.getProjectScopeHistory(pid);
      if (res?.success) {
        setScopeHistory(res.history || []);
        return res.history || [];
      }
    } catch (_) {}
    return [];
  };

  const loadScopeInteractions = async (targetProjectId) => {
    const pid = targetProjectId || project?.id;
    if (!pid) return { chat_messages: [], audit_logs: [], agent_scope: null };
    try {
      const res = await api.getProjectScopeInteractions(pid);
      if (res?.success) {
        setScopeInteractions(res.data || { chat_messages: [], audit_logs: [], agent_scope: null });
        return res.data;
      }
    } catch (_) {}
    return { chat_messages: [], audit_logs: [], agent_scope: null };
  };

  const generateScopeForProject = async () => {
    if (!project?.id) throw new Error("Select or create a project first.");
    const feas = projectBlueprint?.feasibility;
    const feasId = feas?.reportId || projectBlueprint?.reportId || `feas_manual_${Date.now()}`;
    const res = await api.generateScope({
      student_id: authUser?.id || studentProfile?.id || "student",
      project_id: project.id,
      feasibility_report_id: feasId,
      project_title: project.title,
      original_problem_statement: project.description || project.title,
      approved_problem_statement: feas?.refinedProblemStatement || project.description || project.title,
      academic_level: project.academicLevel || studentProfile?.academicLevel || "Undergraduate",
      project_domain: project.domain || "Computer Science",
      student_skills: project.studentSkills?.length ? project.studentSkills : (studentProfile?.skills || []),
      feasibility_score: feas?.score ?? null,
      feasibility_verdict: feas?.verdict || "feasible",
      feasibility_recommendations: feas?.suggestedChanges || [],
      identified_risks: feas?.concerns || [],
      duration_weeks: project.durationWeeks || 12,
      team_size: project.teamSize || 1,
      available_resources: project.availableResources || [],
      constraints: project.constraints || [],
    });
    if (res?.success) {
      await loadFullProjectWorkspace(project.id, authUser, studentProjects);
      return res;
    }
    throw new Error(res?.error || "Scope generation failed.");
  };

  const saveProjectTechnologies = async (technologies = []) => {
    if (!project?.id) throw new Error("Select a project first.");
    const cleaned = Array.from(new Set((technologies || []).map((t) => String(t).trim()).filter(Boolean)));
    const res = await api.updateProject(project.id, {
      selected_technologies: cleaned,
      preferred_technologies: cleaned,
      technology_stack: cleaned
    });
    if (res?.success && res.data) {
      const formatted = formatProjectObject(res.data, authUser);
      setProject(formatted);
      setStudentProjects((prev) =>
        prev.map((p) => ((p.project_id || p.id) === project.id ? res.data : p))
      );
      return formatted;
    }
    throw new Error(res?.error || "Failed to save selected technologies.");
  };

  const updateProjectTeamProfiles = async (teamMembers = []) => {
    if (!project?.id) throw new Error("Select a project first.");
    const res = await api.updateProjectTeam(project.id, teamMembers);
    if (res?.success && res.data) {
      await refreshDashboardSummary(project.id);
      return res.data.members || [];
    }
    throw new Error(res?.error || "Failed to update project team profiles.");
  };

  const generateProjectBlueprint = async (idea, profile = studentProfile, extraOptions = {}) => {
    if (!idea.trim()) return null;

    setBlueprintGenerating(true);
    try {
      let activeProjectId = project?.id;
      let activeProjectTitle = extraOptions.projectTitle || project?.title || idea.trim().slice(0, 60);

      if (!activeProjectId) {
        activeProjectId = `proj_${Date.now()}`;
        const savedProj = await createProject({
          project_id: activeProjectId,
          project_title: activeProjectTitle,
          problem_statement: idea.trim(),
          domain: extraOptions.domain,
          academic_level: extraOptions.academicLevel || profile?.academicLevel || 'Undergraduate',
          student_skills: profile?.skills || [],
          team_size: extraOptions.teamSize || 1,
          duration_weeks: extraOptions.durationWeeks || 12
        });
        activeProjectId = savedProj.id;
      }

      const response = await api.generateProjectBlueprint({
        idea: idea.trim(),
        profile,
        projectId: activeProjectId,
        projectTitle: activeProjectTitle,
        domain: extraOptions.domain,
        academicLevel: extraOptions.academicLevel || profile?.academicLevel || 'Undergraduate',
        budget: extraOptions.budget || 'Zero Budget / Free Tier Only',
        teamSize: extraOptions.teamSize,
        durationWeeks: extraOptions.durationWeeks,
        availableHoursPerWeek: extraOptions.availableHoursPerWeek,
        preferredTechnologies: extraOptions.preferredTechnologies,
        availableResources: extraOptions.availableResources,
        constraints: extraOptions.constraints,
        previousReportId: extraOptions.previousReportId || projectBlueprint?.reportId || null,
        isReanalysis: Boolean(extraOptions.isReanalysis),
        clarificationAnswers: extraOptions.clarificationAnswers || {},
        revisedProblemStatement: extraOptions.revisedProblemStatement || null
      });

      if (!response.success) {
        throw new Error('Project blueprint generation failed');
      }

      setProjectBlueprint(response.data);
      if (response.data.workflow) {
        setActiveWorkflow(response.data.workflow);
      }

      // Sync all restored collections (projects list, documents, scope interactions, dashboard summary)
      try {
        const projRes = await api.getStudentProjects();
        if (projRes?.success) {
          setStudentProjects(projRes.data || []);
        }
      } catch (_) {}

      await loadFullProjectWorkspace(activeProjectId, authUser);
      return response.data;
    } finally {
      setBlueprintGenerating(false);
    }
  };

  const submitWorkflowClarifications = async (workflowId, answers) => {
    setBlueprintGenerating(true);
    try {
      const res = await api.submitWorkflowClarifications(workflowId, answers);
      if (res?.success) {
        setActiveWorkflow(res.workflow);
        if (project?.id) {
          await loadFullProjectWorkspace(project.id, authUser);
        }
      }
      return res;
    } finally {
      setBlueprintGenerating(false);
    }
  };

  const confirmWorkflow = async (workflowId, action = 'approve', revisedStatement = null) => {
    setBlueprintGenerating(true);
    try {
      const res = await api.confirmWorkflow(workflowId, action, revisedStatement);
      if (res?.success) {
        setActiveWorkflow(res.workflow);
        if (project?.id) {
          await loadFullProjectWorkspace(project.id, authUser);
        }
      }
      return res;
    } finally {
      setBlueprintGenerating(false);
    }
  };

  const retryWorkflow = async (workflowId, stageName = null) => {
    setBlueprintGenerating(true);
    try {
      const res = await api.retryWorkflow(workflowId, stageName);
      if (res?.success) {
        setActiveWorkflow(res.workflow);
        if (project?.id) {
          await loadFullProjectWorkspace(project.id, authUser);
        }
      }
      return res;
    } finally {
      setBlueprintGenerating(false);
    }
  };

  const resumeWorkflow = async (workflowId) => {
    setBlueprintGenerating(true);
    try {
      const res = await api.resumeWorkflow(workflowId);
      if (res?.success) {
        setActiveWorkflow(res.workflow);
        if (project?.id) {
          await loadFullProjectWorkspace(project.id, authUser);
        }
      }
      return res;
    } finally {
      setBlueprintGenerating(false);
    }
  };

  // Interactive Teammate Scope Check & Chat
  const checkScopeQuery = async (question, mode = 'chat') => {
    if (!project?.id) throw new Error("Select or analyze a project first.");
    const res = mode === 'check'
      ? await api.checkProjectScope(project.id, question)
      : await api.chatProjectScope(project.id, question);

    if (res?.success) {
      try {
        const intRes = await api.getProjectScopeInteractions(project.id);
        if (intRes?.success) {
          setScopeInteractions(intRes.data);
        }
      } catch (_) {}
      return res.data;
    }
    throw new Error("Scope query failed.");
  };

  const sendMentorMessage = async (message) => {
    if (!message.trim()) return null;
    const userMessage = {
      id: `msg-${Date.now()}`,
      role: 'student',
      content: message.trim(),
      timestamp: new Date().toISOString()
    };
    setMentorMessages((prev) => [...prev, userMessage]);

    const response = await api.askMentor({ projectId: project?.id, message });
    if (!response.success) throw new Error('Mentor response failed');

    const mentorMessage = {
      id: response.data.assistant_message_id || `msg-${Date.now()}-mentor`,
      turn_id: response.data.turn_id || null,
      conversation_id: response.data.conversation_id || null,
      role: 'mentor',
      content: response.data.message,
      timestamp: new Date().toISOString(),
      token_usage: response.data.token_usage || null,
      model_used: response.data.model_used || null,
      structured_results: response.data.structured_results || [],
      scope_status: response.data.scope_classification?.classification || null,
      pending_confirmations: response.data.pending_confirmations || []
    };
    setMentorMessages((prev) => [...prev, mentorMessage]);
    if (project?.id && response.data?.tools_invoked?.length > 0) {
      await refreshDashboardSummary(project.id);
    }
    return mentorMessage;
  };

  const generateProjectReport = async (reportType) => {
    if (!project?.id) throw new Error("Please select or create a project first.");
    const response = await api.generateProjectReport({
      projectId: project.id,
      reportType
    });
    if (!response.success) throw new Error('Report generation failed');

    const doc = response.data;
    setGeneratedReports((prev) => [doc, ...prev]);
    await refreshDashboardSummary(project.id);
    return doc;
  };

  const applyRecommendationToBoard = async (recId) => {
    const rec = recommendations.find((r) => r.id === recId);
    if (!rec) return;
    await addTask({
      title: rec.suggestedTask.title,
      description: rec.suggestedTask.description,
      status: rec.suggestedTask.status || 'backlog',
      priority: rec.priority,
      milestone: rec.suggestedTask.milestone || "Unassigned",
      tags: rec.tags
    });
    setRecommendations((prev) => prev.filter((r) => r.id !== recId));
  };

  const togglePermission = (roleId, permissionKey) => {
    setRbacMatrix((prev) =>
      prev.map((r) =>
        r.id === roleId
          ? { ...r, permissions: { ...r.permissions, [permissionKey]: !r.permissions[permissionKey] } }
          : r
      )
    );
  };

  const markNotificationRead = async (notifId) => {
    setNotifications((prev) => prev.map((n) => (n.id === notifId ? { ...n, unread: false } : n)));
    try {
      await api.markNotificationRead(notifId);
    } catch (_) {}
  };

  const markAllNotificationsRead = async () => {
    setNotifications((prev) => prev.map((n) => ({ ...n, unread: false })));
    try {
      await api.markAllNotificationsRead();
    } catch (_) {}
  };

  return (
    <AppContext.Provider
      value={{
        role,
        setRole,
        currentUser,
        authUser,
        authLoading,
        login,
        register,
        users,
        project,
        setProject,
        studentProjects,
        createProject,
        switchProject,
        deleteStudentProject,
        dashboardSummary,
        refreshDashboardSummary,
        progressOverview,
        refreshNotifications,
        tasks,
        taskActivityLogs,
        addTask,
        updateTaskDetails,
        moveTask,
        deleteTask,
        toggleSubtask,
        milestones,
        createMilestone,
        updateMilestone,
        deleteMilestone,
        approveMilestone,
        requestRevision,
        documents,
        uploadFileDocument,
        uploadDocument,
        deleteDocument,
        studentProfile,
        saveStudentProfile,
        projectBlueprint,
        blueprintGenerating,
        generateProjectBlueprint,
        feasibilityHistory,
        loadFeasibilityHistory,
        activeWorkflow,
        setActiveWorkflow,
        scopeHistory,
        loadScopeHistory,
        scopeInteractions,
        loadScopeInteractions,
        generateScopeForProject,
        saveProjectTechnologies,
        updateProjectTeamProfiles,
        checkScopeQuery,
        submitWorkflowClarifications,
        confirmWorkflow,
        retryWorkflow,
        resumeWorkflow,
        mentorMessages,
        sendMentorMessage,
        generatedReports,
        generateProjectReport,
        documentationDocs,
        setDocumentationDocs,
        documentationTokenUsage,
        setDocumentationTokenUsage,
        refreshDocumentationData,
        mentorPendingPrompt,
        setMentorPendingPrompt,
        selectedDocument,
        setSelectedDocument,
        addDocumentAnnotation,
        resolveAnnotation,
        teams,
        setTeams,
        rbacMatrix,
        togglePermission,
        auditLogs,
        logAudit,
        notifications,
        markNotificationRead,
        markAllNotificationsRead,
        openNotificationTarget,
        pendingMentorConnectTarget,
        setPendingMentorConnectTarget,
        mentorStudioOpen,
        setMentorStudioOpen,
        mentorStudioMinimized,
        setMentorStudioMinimized,
        activeMentorConvId,
        setActiveMentorConvId,
        recommendations,
        applyRecommendationToBoard,
        commandPaletteOpen,
        setCommandPaletteOpen,
        createTaskModalOpen,
        setCreateTaskModalOpen,
        authModalOpen,
        setAuthModalOpen,
        showLoginPage,
        setShowLoginPage,
        refreshCurrentUser,
        completeStudentOnboarding,
        loginAs,
        logout,
        searchQuery,
        setSearchQuery,
        activeStudentView,
        setActiveStudentView,
        activeMentorView,
        setActiveMentorView,
        activeAdminView,
        setActiveAdminView
      }}
    >
      {children}
    </AppContext.Provider>
  );
};

export const useApp = () => {
  const context = useContext(AppContext);
  if (!context) {
    throw new Error('useApp must be used within an AppProvider');
  }
  return context;
};
