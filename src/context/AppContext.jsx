import React, { createContext, useContext, useEffect, useMemo, useState } from 'react';
import { api } from '../services/api';

const AppContext = createContext();
const readStoredUser = () => {
  const value =
    sessionStorage.getItem('aetheris_user') ||
    localStorage.getItem('aetheris_user');
  try {
    return value ? JSON.parse(value) : null;
  } catch {
    return null;
  }
};

const provisionFaculty = async (payload) => {
  const result = await api.provisionFaculty(payload);
  setDashboardSummary(await api.getDashboardSummary());
  return result;
};

const readStoredRole = () =>
  sessionStorage.getItem('aetheris_role') ||
  localStorage.getItem('aetheris_role') ||
  'student';

const normalizeRole = (roleValue) => {
  const role = String(roleValue || '').toLowerCase();
  if (['faculty', 'teacher', 'mentor'].includes(role)) return 'mentor';
  if (['department_admin', 'administrator', 'admin'].includes(role)) return 'admin';
  if (role === 'student') return 'student';
  throw new Error('The server returned an unsupported account role.');
};

const storageForSession = (rememberMe) =>
  rememberMe ? localStorage : sessionStorage;

const toDocumentView = (document, author = '') => ({
  ...document,
  id: document.id || document._id,
  name: document.title,
  category: document.doc_type,
  version: 'v1.0',
  updatedAt: document.generated_at,
  author: document.author || author,
  status: 'Generated',
  summary: document.summary || document.title,
  contentPreview: document.full_markdown || '',
  annotations: document.annotations || []
});

export const AppProvider = ({ children }) => {
  const initialToken =
    sessionStorage.getItem('aetheris_access_token') ||
    localStorage.getItem('aetheris_access_token');
  const [role, setRole] = useState(() => {
    try {
      return normalizeRole(readStoredRole());
    } catch {
      return 'student';
    }
  });
  const [authenticatedUser, setAuthenticatedUser] = useState(readStoredUser);
  const [showLoginPage, setShowLoginPage] = useState(!initialToken);

  const [projects, setProjects] = useState([]);
  const [selectedProjectId, setSelectedProjectId] = useState(null);
  const [projectDetails, setProjectDetails] = useState(null);
  const [dashboardSummary, setDashboardSummary] = useState(null);
  const [workspaceLoading, setWorkspaceLoading] = useState(Boolean(initialToken));
  const [workspaceError, setWorkspaceError] = useState('');
  const [readNotificationIds, setReadNotificationIds] = useState(() => new Set());

  const [commandPaletteOpen, setCommandPaletteOpen] = useState(false);
  const [aiDrawerOpen, setAiDrawerOpen] = useState(false);
  const [aiActiveTab, setAiActiveTab] = useState('recommendations');
  const [createTaskModalOpen, setCreateTaskModalOpen] = useState(false);
  const [authModalOpen, setAuthModalOpen] = useState(false);
  const [selectedDocument, setSelectedDocument] = useState(null);
  const [searchQuery, setSearchQuery] = useState('');
  const [activeStudentView, setActiveStudentView] = useState('kanban');
  const [activeMentorView, setActiveMentorView] = useState('teams');
  const [activeAdminView, setActiveAdminView] = useState('matrix');
  const [rbacMatrix, setRbacMatrix] = useState([]);
  const [localProfile, setLocalProfile] = useState(null);
  const [mentorMessageError, setMentorMessageError] = useState('');
  const [blueprintGenerating, setBlueprintGenerating] = useState(false);

  const currentUser = authenticatedUser || {
    id: '',
    name: '',
    email: '',
    role,
    title: '',
    badge: '',
    profile: {}
  };
  const users = { [role]: currentUser };
  const studentProfile = localProfile || {
    name: currentUser.name || '',
    academicLevel: currentUser.profile?.academic_year || '',
    skills: currentUser.profile?.skills || [],
    interests: currentUser.profile?.interests || ''
  };

  const refreshWorkspace = async (preferredProjectId = selectedProjectId) => {
    setWorkspaceLoading(true);
    setWorkspaceError('');
    try {
      const [nextProjects, nextSummary] = await Promise.all([
        api.getProjects(),
        api.getDashboardSummary()
      ]);
      const nextSelectedId = nextProjects.some(
        (projectItem) => projectItem.id === preferredProjectId
      )
        ? preferredProjectId
        : nextProjects[0]?.id || null;
      setProjects(nextProjects);
      setDashboardSummary(nextSummary);
      setSelectedProjectId(nextSelectedId);
      if (nextSelectedId) {
        setProjectDetails(await api.getProjectDetails(nextSelectedId));
      } else {
        setProjectDetails(null);
      }
    } catch (error) {
      setWorkspaceError(error.message);
      if (error.status === 401) {
        for (const storage of [sessionStorage, localStorage]) {
          storage.removeItem('aetheris_access_token');
          storage.removeItem('aetheris_user');
          storage.removeItem('aetheris_role');
        }
        setAuthenticatedUser(null);
        setShowLoginPage(true);
      }
      throw error;
    } finally {
      setWorkspaceLoading(false);
    }
  };

  useEffect(() => {
    const handleKeyDown = (event) => {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === 'k') {
        event.preventDefault();
        setCommandPaletteOpen((previous) => !previous);
      }
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, []);

  useEffect(() => {
    if (!initialToken) return undefined;
    let active = true;
    const hydrate = async () => {
      try {
        const user = await api.getCurrentUser();
        if (!active) return;
        const normalizedRole = normalizeRole(user.role);
        setAuthenticatedUser(user);
        setRole(normalizedRole);
        setShowLoginPage(false);
        await refreshWorkspace(null);
      } catch (error) {
        if (error.status === 401 && active) {
          try {
            await api.logout();
          } catch (logoutError) {
            setWorkspaceError(logoutError.message);
          }
          setAuthenticatedUser(null);
          setShowLoginPage(true);
        } else if (active) {
          setWorkspaceError(error.message);
        }
      } finally {
        if (active) setWorkspaceLoading(false);
      }
    };
    hydrate();
    return () => {
      active = false;
    };
  }, []);

  const activeProject =
    projectDetails?.project ||
    projects.find((projectItem) => projectItem.id === selectedProjectId) ||
    null;
  const project = activeProject
    ? {
        ...activeProject,
        code: activeProject.domain || '',
        department: activeProject.domain || '',
        sprint: { targetDate: '' },
        repository: {},
        mentor: { name: '' },
        progress: activeProject.progress || 0
      }
    : null;

  const milestones = useMemo(
    () =>
      (activeProject?.timeline?.weeks || []).map((week) => ({
        id: week.week_number,
        weekNumber: week.week_number,
        title: `Week ${week.week_number}: ${week.phase_name}`,
        status: week.status,
        deliverables: (week.deliverables || []).join(' • '),
        dueDate: `${week.estimated_hours}h est.`,
        progress:
          week.status === 'completed'
            ? 100
            : week.status === 'in_progress'
              ? 50
              : 0,
        objectives: week.objectives || [],
        verificationCriteria: week.verification_criteria || []
      })),
    [activeProject]
  );

  const tasks = useMemo(
    () =>
      (activeProject?.timeline?.weeks || []).flatMap((week) => {
        const statusByMilestone = {
          pending: 'backlog',
          in_progress: 'in_progress',
          adjusted: 'in_review',
          completed: 'completed'
        };
        const deliverables = week.deliverables?.length
          ? week.deliverables
          : [week.phase_name];
        return deliverables.map((deliverable, index) => ({
          id: `week-${week.week_number}-${index}`,
          weekNumber: week.week_number,
          deliverableIndex: index,
          deliverable,
          title: deliverable,
          description: (week.objectives || []).join(' '),
          status: statusByMilestone[week.status] || 'backlog',
          priority: 'P1',
          milestone: `Week ${week.week_number}: ${week.phase_name}`,
          dueDate: `${week.estimated_hours}h est.`,
          tags: activeProject.domain ? [activeProject.domain] : [],
          subtasks: []
        }));
      }),
    [activeProject]
  );

  const selectedProjectDocuments = (projectDetails?.documents || []).map(
    (document) => toDocumentView(document, activeProject?.student_name)
  );
  const documents =
    role === 'student'
      ? selectedProjectDocuments
      : (dashboardSummary?.documents || []).map((document) =>
          toDocumentView(document, document.student_name)
        );

  const teams = (dashboardSummary?.projects || []).map((item) => {
    const weeks = item.timeline?.weeks || [];
    const hasReview = weeks.some((week) => week.status === 'adjusted');
    const currentWeek =
      weeks.find((week) => week.status === 'in_progress') ||
      weeks.find((week) => week.status === 'pending');
    const highRisks = (item.risk_assessment?.risks || []).filter(
      (risk) => risk.severity?.toLowerCase() === 'high'
    );
    return {
      ...item,
      name: item.title,
      lead: item.student_name || 'Student',
      membersCount: item.team_size || 0,
      status: highRisks.length ? 'high_risk' : hasReview ? 'in_review' : 'on_track',
      health: item.feasibility_score || 0,
      commitVelocity: 'Not reported',
      pendingDeliverables: weeks.filter((week) => week.status === 'pending').length,
      currentMilestone: currentWeek?.phase_name || 'No pending milestone',
      milestoneProgress: item.progress || 0,
      riskFactors: highRisks.map((risk) => risk.title),
      lastActivity: item.updated_at || item.created_at || '',
      latestCheckin: item.latest_checkin
    };
  });

  const auditLogs = (dashboardSummary?.recent_activity || []).map((event) => ({
    id: event.id,
    timestamp: event.created_at,
    actor: event.actor_name || '',
    actorName: event.actor_name || '',
    actorRole: event.actor_role || '',
    action: event.action || '',
    resource: event.project_title || '',
    ipHash: '',
    severity: 'INFO',
    status: 'SUCCESS',
    details: event.details || ''
  }));

  const notifications = useMemo(() => {
    const risks = (activeProject?.risk_assessment?.risks || [])
      .filter((risk) => risk.severity?.toLowerCase() === 'high')
      .map((risk, index) => ({
        id: `risk-${activeProject.id}-${index}`,
        title: risk.title,
        message: risk.early_warning_sign,
        time: '',
        type: 'risk'
      }));
    const revisions = (activeProject?.plan_revisions || []).map(
      (revision, index) => ({
        id: `revision-${activeProject.id}-${index}`,
        title: 'Milestone plan adjusted',
        message: revision.summary,
        time: revision.created_at,
        type: 'milestone'
      })
    );
    const checkins = (projectDetails?.checkins || []).map((checkin) => ({
      id: `checkin-${checkin.id}`,
      title: 'Mentor check-in received',
      message: checkin.mentor_response?.mentor_reply || '',
      time: checkin.created_at,
      type: 'feedback'
    }));
    return [...risks, ...revisions, ...checkins].map((item) => ({
      ...item,
      unread: !readNotificationIds.has(item.id)
    }));
  }, [activeProject, projectDetails, readNotificationIds]);

  const recommendations = useMemo(
    () =>
      (activeProject?.timeline?.weeks || [])
        .filter((week) => week.status === 'pending' || week.status === 'in_progress')
        .flatMap((week) =>
          (week.deliverables || []).map((deliverable, index) => ({
            id: `week-${week.week_number}-${index}`,
            title: deliverable,
            priority: 'P1',
            estimatedHours: week.estimated_hours,
            reasoning: (week.objectives || []).join(' '),
            tags: activeProject.domain ? [activeProject.domain] : [],
            weekNumber: week.week_number
          }))
        ),
    [activeProject]
  );

  const mentorMessages = (projectDetails?.checkins || [])
    .slice()
    .reverse()
    .flatMap((checkin) => [
      {
        id: `${checkin.id}-student`,
        role: 'student',
        content: checkin.student_message,
        timestamp: checkin.created_at
      },
      {
        id: `${checkin.id}-mentor`,
        role: 'mentor',
        content: checkin.mentor_response?.mentor_reply || '',
        timestamp: checkin.created_at
      }
    ]);
  const generatedReports = selectedProjectDocuments;
  const projectBlueprint = activeProject;

  const selectProject = async (projectId) => {
    setSelectedProjectId(projectId);
    setWorkspaceLoading(true);
    setWorkspaceError('');
    try {
      setProjectDetails(await api.getProjectDetails(projectId));
    } catch (error) {
      setWorkspaceError(error.message);
    } finally {
      setWorkspaceLoading(false);
    }
  };

  const createProject = async (payload) => {
    setBlueprintGenerating(true);
    setWorkspaceError('');
    try {
      const created = await api.bootstrapProject(payload);
      const [nextSummary] = await Promise.all([
        api.getDashboardSummary()
      ]);
      setSelectedProjectId(created.id);
      setProjectDetails({ project: created, checkins: [], documents: [] });
      setProjects((current) => [
        { ...created, progress: 0 },
        ...current.filter((item) => item.id !== created.id)
      ]);
      setDashboardSummary(nextSummary);
      return created;
    } catch (error) {
      setWorkspaceError(error.message);
      throw error;
    } finally {
      setBlueprintGenerating(false);
    }
  };

  const updateProjectMilestone = async (weekNumber, payload) => {
    if (!selectedProjectId) throw new Error('Create or select a project first.');
    setWorkspaceError('');
    try {
      const updatedProject = await api.updateMilestone(
        selectedProjectId,
        weekNumber,
        payload
      );
      setProjectDetails((current) => ({ ...current, project: updatedProject }));
      setProjects((current) =>
        current.map((item) =>
          item.id === updatedProject.id
            ? { ...item, ...updatedProject }
            : item
        )
      );
      const summary = await api.getDashboardSummary();
      setDashboardSummary(summary);
      return updatedProject;
    } catch (error) {
      setWorkspaceError(error.message);
      throw error;
    }
  };

  const submitProjectCheckin = async (payload) => {
    if (!selectedProjectId) throw new Error('Create or select a project first.');
    setWorkspaceError('');
    try {
      const response = await api.submitCheckin(selectedProjectId, payload);
      setProjectDetails((current) => ({
        ...current,
        project: response.project,
        checkins: [response.checkin, ...(current?.checkins || [])]
      }));
      setProjects((current) =>
        current.map((item) =>
          item.id === response.project.id
            ? { ...item, ...response.project }
            : item
        )
      );
      setDashboardSummary(await api.getDashboardSummary());
      return response;
    } catch (error) {
      setWorkspaceError(error.message);
      throw error;
    }
  };

  const generateProjectDocument = async (docType) => {
    if (!selectedProjectId) throw new Error('Create or select a project first.');
    setWorkspaceError('');
    try {
      const document = await api.generateDocument(selectedProjectId, docType);
      setProjectDetails((current) => ({
        ...current,
        documents: [document, ...(current?.documents || [])]
      }));
      setDashboardSummary(await api.getDashboardSummary());
      return document;
    } catch (error) {
      setWorkspaceError(error.message);
      throw error;
    }
  };

  const establishSession = async (response, identifier, expectedRole, rememberMe) => {
    const backendUser = response.user || {};
    const normalizedRole = normalizeRole(backendUser.role || expectedRole);
    if (normalizeRole(backendUser.role || expectedRole) !== normalizeRole(expectedRole)) {
      throw new Error('This account does not have access to the selected portal.');
    }
    const token = response.access_token || response.accessToken || response.token;
    if (!token) throw new Error('The server response did not include an access token.');
    let user = {
      ...backendUser,
      name: backendUser.name || backendUser.full_name || identifier,
      email: backendUser.email || identifier,
      profile: backendUser.profile || {}
    };
    const storage = storageForSession(rememberMe);
    for (const existingStorage of [sessionStorage, localStorage]) {
      existingStorage.removeItem('aetheris_access_token');
      existingStorage.removeItem('aetheris_user');
      existingStorage.removeItem('aetheris_role');
    }
    storage.setItem('aetheris_access_token', token);
    storage.setItem('aetheris_role', normalizedRole);
    try {
      user = await api.getCurrentUser();
    } catch (error) {
      for (const existingStorage of [sessionStorage, localStorage]) {
        existingStorage.removeItem('aetheris_access_token');
        existingStorage.removeItem('aetheris_user');
        existingStorage.removeItem('aetheris_role');
      }
      throw error;
    }
    if (normalizeRole(user.role) !== normalizedRole) {
      throw new Error('The authenticated account role did not match the selected portal.');
    }
    storage.setItem('aetheris_user', JSON.stringify(user));
    setAuthenticatedUser(user);
    setRole(normalizedRole);
    setShowLoginPage(false);
    await refreshWorkspace(null);
    return { ...response, user, role: normalizedRole, authenticated: true };
  };

  const login = async ({ identifier, password, otp, role: requestedRole, rememberMe }) => {
    const response = await api.login({
      identifier,
      password,
      otp,
      role: requestedRole
    });
    return establishSession(response, identifier, requestedRole, rememberMe);
  };

  const register = async (account, rememberMe) => {
    const response = await api.register(account);
    if (!response.access_token && !response.accessToken && !response.token) {
      return { ...response, authenticated: false };
    }
    return establishSession(
      response,
      account.email || account.manager_email,
      account.role,
      rememberMe
    );
  };

  const requestLoginOtp = ({ identifier, role: requestedRole }) =>
    api.requestLoginOtp({ identifier, role: requestedRole });

  const logout = async () => {
    setAuthenticatedUser(null);
    setProjects([]);
    setSelectedProjectId(null);
    setProjectDetails(null);
    setDashboardSummary(null);
    setShowLoginPage(true);
    try {
      await api.logout();
    } catch (error) {
      setWorkspaceError(error.message);
    }
  };

  const updateMilestoneAndRefresh = (weekNumber, payload) =>
    updateProjectMilestone(weekNumber, payload);

  const addTask = async (taskData) => {
    const week = (activeProject?.timeline?.weeks || []).find(
      (item) => `Week ${item.week_number}: ${item.phase_name}` === taskData.milestone
    ) || activeProject?.timeline?.weeks?.find((item) => item.status !== 'completed');
    if (!week) throw new Error('There is no active project milestone for this task.');
    const deliverables = [...(week.deliverables || []), taskData.title.trim()];
    await updateMilestoneAndRefresh(week.week_number, {
      status: week.status,
      deliverables
    });
    return {
      ...taskData,
      id: `week-${week.week_number}-${deliverables.length - 1}`,
      weekNumber: week.week_number,
      title: taskData.title.trim(),
      deliverable: taskData.title.trim()
    };
  };

  const moveTask = async (taskId, newStatus) => {
    const task = tasks.find((item) => item.id === taskId);
    const statusByColumn = {
      backlog: 'pending',
      in_progress: 'in_progress',
      in_review: 'adjusted',
      completed: 'completed'
    };
    const status = statusByColumn[newStatus];
    if (!task || !status) throw new Error('The selected milestone task is unavailable.');
    return updateMilestoneAndRefresh(task.weekNumber, { status });
  };

  const deleteTask = async (taskId) => {
    const task = tasks.find((item) => item.id === taskId);
    const week = (activeProject?.timeline?.weeks || []).find(
      (item) => item.week_number === task?.weekNumber
    );
    if (!task || !week) throw new Error('The selected milestone task is unavailable.');
    const deliverables = (week.deliverables || []).filter(
      (_, index) => index !== task.deliverableIndex
    );
    return updateMilestoneAndRefresh(week.week_number, {
      status: week.status,
      deliverables
    });
  };

  const toggleSubtask = () => {};
  const approveMilestone = (weekNumber) =>
    updateProjectMilestone(weekNumber, { status: 'completed' });
  const requestRevision = (weekNumber) =>
    updateProjectMilestone(weekNumber, { status: 'adjusted' });

  const uploadDocument = () => {
    throw new Error('Only documents generated by the project API are available here.');
  };

  const saveStudentProfile = (profile) => setLocalProfile(profile);

  const generateProjectBlueprint = async (idea, profile = studentProfile) => {
    const created = await createProject({
      title: idea.trim().split(/[.!?]/)[0].slice(0, 100) || 'New academic project',
      problem_statement: idea.trim(),
      domain: profile.interests || 'Academic research',
      target_duration_weeks: 12,
      team_size: 1,
      student_skills: profile.skills || []
    });
    return created;
  };

  const sendMentorMessage = async (message) => {
    if (!message.trim()) return null;
    setMentorMessageError('');
    const response = await submitProjectCheckin({
      completed_tasks: [],
      blockers: [],
      delay_days: 0,
      student_message: message.trim()
    });
    return response.checkin;
  };

  const generateProjectReport = async (type) => {
    const docType = type === 'progress' ? 'progress_report' : type;
    const document = await generateProjectDocument(docType);
    return {
      ...document,
      name: document.title,
      content: document.full_markdown
    };
  };

  const setProject = (updater) => {
    setProjectDetails((current) => {
      const currentProject = current?.project || null;
      const updatedProject =
        typeof updater === 'function' ? updater(currentProject) : updater;
      return current ? { ...current, project: updatedProject } : current;
    });
  };

  const setTeams = () => {};
  const togglePermission = (roleId, permissionKey) => {
    setRbacMatrix((current) =>
      current.map((item) =>
        item.id === roleId
          ? {
              ...item,
              permissions: {
                ...item.permissions,
                [permissionKey]: !item.permissions[permissionKey]
              }
            }
          : item
      )
    );
  };
  const logAudit = () => {};
  const markNotificationRead = (notificationId) =>
    setReadNotificationIds((current) => new Set([...current, notificationId]));
  const markAllNotificationsRead = () =>
    setReadNotificationIds((current) => {
      const next = new Set(current);
      notifications.forEach((item) => next.add(item.id));
      return next;
    });
  const applyRecommendationToBoard = (recommendationId) => {
    const recommendation = recommendations.find(
      (item) => item.id === recommendationId
    );
    if (recommendation) {
      setActiveStudentView('blueprint');
    }
  };
  const addDocumentAnnotation = (documentId, annotation) => {
    const updatedDocuments = (projectDetails?.documents || []).map((document) =>
      document.id === documentId
        ? {
            ...document,
            annotations: [
              {
                ...annotation,
                id: `${documentId}-annotation-${Date.now()}`,
                author: currentUser.name,
                role: currentUser.badge,
                timestamp: new Date().toISOString(),
                resolved: false
              },
              ...(document.annotations || [])
            ]
          }
        : document
    );
    setProjectDetails((current) => ({ ...current, documents: updatedDocuments }));
  };
  const resolveAnnotation = (documentId, annotationId) => {
    setProjectDetails((current) => ({
      ...current,
      documents: (current?.documents || []).map((document) =>
        document.id === documentId
          ? {
              ...document,
              annotations: (document.annotations || []).map((annotation) =>
                annotation.id === annotationId
                  ? { ...annotation, resolved: true }
                  : annotation
              )
            }
          : document
      )
    }));
  };

  const value = {
    role,
    setRole,
    currentUser,
    users,
    project,
    setProject,
    activeProject,
    projects,
    selectedProjectId,
    selectProject,
    projectDetails,
    dashboardSummary,
    workspaceLoading,
    workspaceError,
    refreshWorkspace,
    createProject,
    updateProjectMilestone,
    submitProjectCheckin,
    generateProjectDocument,
    provisionFaculty,
    tasks,
    addTask,
    moveTask,
    deleteTask,
    toggleSubtask,
    milestones,
    approveMilestone,
    requestRevision,
    documents,
    uploadDocument,
    studentProfile,
    saveStudentProfile,
    projectBlueprint,
    blueprintGenerating,
    generateProjectBlueprint,
    mentorMessages,
    sendMentorMessage,
    mentorMessageError,
    generatedReports,
    generateProjectReport,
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
    recommendations,
    applyRecommendationToBoard,
    commandPaletteOpen,
    setCommandPaletteOpen,
    aiDrawerOpen,
    setAiDrawerOpen,
    aiActiveTab,
    setAiActiveTab,
    createTaskModalOpen,
    setCreateTaskModalOpen,
    authModalOpen,
    setAuthModalOpen,
    showLoginPage,
    setShowLoginPage,
    login,
    register,
    requestLoginOtp,
    logout,
    searchQuery,
    setSearchQuery,
    activeStudentView,
    setActiveStudentView,
    activeMentorView,
    setActiveMentorView,
    activeAdminView,
    setActiveAdminView
  };

  return <AppContext.Provider value={value}>{children}</AppContext.Provider>;
};

export const useApp = () => {
  const context = useContext(AppContext);
  if (!context) throw new Error('useApp must be used within an AppProvider');
  return context;
};
