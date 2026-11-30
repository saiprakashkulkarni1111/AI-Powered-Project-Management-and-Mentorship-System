import React, { createContext, useContext, useState, useEffect } from 'react';
import {
  initialProject,
  initialTasks,
  initialMilestones,
  initialDocuments,
  facultyTeams,
  rbacMatrixData,
  initialAuditLogs,
  initialNotifications,
  aiRecommendations
} from '../data/mockData';
import { api } from '../services/api';

const AppContext = createContext();

export const AppProvider = ({ children }) => {
  // Authenticated User State (Loaded from Flask Session)
  const [authUser, setAuthUser] = useState(null);
  const [authLoading, setAuthLoading] = useState(true);
  const [role, setRole] = useState('student');

  // Simulated fallback personas for demo / faculty review
  const fallbackPersonas = {
    student: {
      name: "Student Researcher",
      email: "student@university.edu",
      title: "Student Capstone Lead",
      badge: "Student Researcher",
      avatar: "https://images.unsplash.com/photo-1534528741775-53994a69daeb?w=150&auto=format&fit=crop&q=80"
    },
    mentor: {
      name: "Dr. Elena Vance",
      email: "elena.vance@mit.edu",
      title: "Associate Professor & Capstone Director",
      badge: "Faculty Advisor",
      avatar: "https://images.unsplash.com/photo-1573496359142-b8d87734a5a2?w=150&auto=format&fit=crop&q=80"
    },
    admin: {
      name: "Marcus Thorne",
      email: "marcus.thorne@admin.edu",
      title: "Academic Systems Administrator",
      badge: "System Admin",
      avatar: "https://images.unsplash.com/photo-1472099645785-5658abf4ff4e?w=150&auto=format&fit=crop&q=80"
    }
  };

  const users = fallbackPersonas;

  // Derive currentUser dynamically: uses authenticated user if logged in, otherwise fallback persona
  const currentUser = authUser || fallbackPersonas[role];

  // Core Data States (Empty by default for new real student accounts)
  const [project, setProject] = useState(null);
  const [studentProjects, setStudentProjects] = useState([]);
  const [tasks, setTasks] = useState([]);
  const [milestones, setMilestones] = useState([]);
  const [documents, setDocuments] = useState([]);
  const [teams, setTeams] = useState(facultyTeams);
  const [rbacMatrix, setRbacMatrix] = useState(rbacMatrixData);
  const [auditLogs, setAuditLogs] = useState([]);
  const [notifications, setNotifications] = useState([]);
  const [recommendations, setRecommendations] = useState([]);
  const [studentProfile, setStudentProfile] = useState({
    name: '',
    email: '',
    academicLevel: 'Senior undergraduate',
    skills: [],
    interests: ''
  });
  const [projectBlueprint, setProjectBlueprint] = useState(null);
  const [blueprintGenerating, setBlueprintGenerating] = useState(false);
  const [mentorMessages, setMentorMessages] = useState([]);
  const [generatedReports, setGeneratedReports] = useState([]);
  const [feasibilityHistory, setFeasibilityHistory] = useState([]);

  // UI Interactive States
  const [commandPaletteOpen, setCommandPaletteOpen] = useState(false);
  const [showLoginPage, setShowLoginPage] = useState(true);
  const [aiDrawerOpen, setAiDrawerOpen] = useState(false);
  const [aiActiveTab, setAiActiveTab] = useState('recommendations');
  const [createTaskModalOpen, setCreateTaskModalOpen] = useState(false);
  const [authModalOpen, setAuthModalOpen] = useState(false);
  const [selectedDocument, setSelectedDocument] = useState(null);
  const [searchQuery, setSearchQuery] = useState('');
  const [activeStudentView, setActiveStudentView] = useState('blueprint'); // Start at blueprint for new projects
  const [activeMentorView, setActiveMentorView] = useState('teams');
  const [activeAdminView, setActiveAdminView] = useState('matrix');

  // Check authenticated session from backend on initial mount
  useEffect(() => {
    let isMounted = true;
    const verifySession = async () => {
      try {
        const res = await api.getCurrentUser();
        if (isMounted && res.authenticated && res.user) {
          const userObj = {
            id: res.user.id,
            name: res.user.name,
            email: res.user.email,
            role: res.user.role || 'student',
            badge: res.user.role === 'admin' ? 'System Admin' : res.user.role === 'mentor' ? 'Faculty Advisor' : 'Student Researcher',
            title: res.user.role === 'student' ? 'Student Researcher' : 'Faculty Member',
            avatar: "https://images.unsplash.com/photo-1534528741775-53994a69daeb?w=150&auto=format&fit=crop&q=80"
          };
          setAuthUser(userObj);
          setRole(userObj.role);
          setShowLoginPage(false);
          setStudentProfile({
            id: userObj.id,
            name: userObj.name,
            email: userObj.email,
            academicLevel: 'Senior undergraduate',
            skills: [],
            interests: ''
          });

          await restoreStudentSession(userObj, isMounted);
        } else if (isMounted) {
          setShowLoginPage(true);
        }
      } catch (err) {
        if (isMounted) setShowLoginPage(true);
      } finally {
        if (isMounted) setAuthLoading(false);
      }
    };

    verifySession();
    return () => { isMounted = false; };
  }, []);

  const restoreStudentSession = async (userObj, isMounted = true) => {
    try {
      // 1. Fetch persistent projects for this student from MongoDB Atlas
      let userProjects = [];
      try {
        const projRes = await api.getStudentProjects();
        if (projRes.success && Array.isArray(projRes.data)) {
          userProjects = projRes.data;
          if (isMounted) setStudentProjects(userProjects);
        }
      } catch (_) {}

      // 2. Fetch student's latest feasibility report
      const feasRes = await api.getStudentLatestFeasibility();
      if (feasRes.success && feasRes.data) {
        const doc = feasRes.data;
        const savedProjectId = doc.project_id || (userProjects[0]?.project_id ?? `proj_student_${userObj.id}`);
        const savedProjectTitle = doc.project_title || userProjects[0]?.project_title || "My Capstone Project";
        const savedProblem = doc.original_input?.problem_statement || userProjects[0]?.problem_statement || "";

        if (isMounted) {
          setProject({
            id: savedProjectId,
            code: `CAPSTONE-2026-S${userObj.id}`,
            title: savedProjectTitle,
            description: savedProblem,
            department: "Computer Science & Engineering",
            academicYear: "2026 - 2027",
            progress: 0,
            isNewProject: false,
            team: [{ id: `u_${userObj.id}`, name: userObj.name, email: userObj.email, role: "Student Researcher" }],
            sprint: { current: 1, total: 6, name: "Sprint 1: Problem Definition", daysRemaining: 14, targetDate: "Dec 15, 2026" },
            mentor: { name: "Assigned Faculty Advisor", title: "Faculty Director", email: "advisor@university.edu" },
            repository: { url: "github.com/my-student-capstone", branch: "main", lastCommit: "initial", totalCommits: 0, openIssues: 0 }
          });

          const feas = doc.feasibility_report || {};
          setProjectBlueprint({
            idea: savedProblem || savedProjectTitle,
            projectTitle: savedProjectTitle,
            projectId: savedProjectId,
            reportId: doc.report_id,
            reportVersion: doc.report_version || 1,
            isReanalysis: Boolean(doc.is_reanalysis),
            generatedAt: doc.created_at,
            isRestoredFromDb: true,
            metadata: {
              execution_mode: doc.execution_mode,
              gemini_model: doc.gemini_model_name,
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
              refinedProblemStatement: feas.refined_problem_statement || savedProblem,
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
            },
            scope: null,
            technologyStack: null,
            weeklyPlan: null,
            risks: (feas.critical_blockers || []).map((b) => ({ level: "High", risk: b, mitigation: "Review feasibility report" }))
          });
        }

        api.getStudentFeasibilityHistory(15).then((hRes) => {
          if (hRes.success && isMounted) {
            setFeasibilityHistory(hRes.data || []);
          }
        }).catch(() => {});
      } else if (userProjects.length > 0) {
        // Project exists, but no feasibility analysis yet
        const p = userProjects[0];
        if (isMounted) {
          setProject({
            id: p.project_id,
            code: `CAPSTONE-2026-S${userObj.id}`,
            title: p.project_title || "My Capstone Project",
            description: p.problem_statement || "",
            department: "Computer Science & Engineering",
            academicYear: "2026 - 2027",
            progress: 0,
            isNewProject: false,
            team: [{ id: `u_${userObj.id}`, name: userObj.name, email: userObj.email, role: "Student Researcher" }],
            sprint: { current: 1, total: 6, name: "Sprint 1: Problem Definition", daysRemaining: 14, targetDate: "Pending" },
            mentor: { name: "Assigned Faculty Advisor", title: "Faculty Director", email: "advisor@university.edu" },
            repository: { url: "github.com/my-student-capstone", branch: "main", lastCommit: "initial", totalCommits: 0, openIssues: 0 }
          });
          setProjectBlueprint(null);
          setFeasibilityHistory([]);
        }
      } else {
        // Clean new account
        if (isMounted) {
          setProject(null);
          setProjectBlueprint(null);
          setFeasibilityHistory([]);
        }
      }
    } catch (_) {
      if (isMounted) {
        setProject(null);
        setProjectBlueprint(null);
        setFeasibilityHistory([]);
      }
    }
  };

  // Global Keyboard listener for Cmd+K / Ctrl+K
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
      const userObj = {
        id: res.user.id,
        name: res.user.name,
        email: res.user.email,
        role: res.user.role || 'student',
        badge: res.user.role === 'admin' ? 'System Admin' : res.user.role === 'mentor' ? 'Faculty Advisor' : 'Student Researcher',
        title: res.user.role === 'student' ? 'Student Researcher' : 'Faculty Member',
        avatar: "https://images.unsplash.com/photo-1534528741775-53994a69daeb?w=150&auto=format&fit=crop&q=80"
      };
      setAuthUser(userObj);
      setRole(userObj.role);
      setShowLoginPage(false);
      setStudentProfile({
        id: userObj.id,
        name: userObj.name,
        email: userObj.email,
        academicLevel: 'Senior undergraduate',
        skills: [],
        interests: ''
      });

      // Restore existing projects and feasibility data from MongoDB Atlas
      await restoreStudentSession(userObj, true);
      return userObj;
    }
    throw new Error(res.message || 'Login failed');
  };

  const register = async (name, email, password) => {
    const res = await api.register({ name, email, password });
    if (res.success && res.user) {
      const userObj = {
        id: res.user.id,
        name: res.user.name,
        email: res.user.email,
        role: 'student',
        badge: 'Student Researcher',
        title: 'Student Researcher',
        avatar: "https://images.unsplash.com/photo-1534528741775-53994a69daeb?w=150&auto=format&fit=crop&q=80"
      };
      setAuthUser(userObj);
      setRole('student');
      setShowLoginPage(false);
      setStudentProfile({
        id: userObj.id,
        name: userObj.name,
        email: userObj.email,
        academicLevel: 'Senior undergraduate',
        skills: [],
        interests: ''
      });

      // A newly registered student can have no existing project
      setProject(null);
      setTasks([]);
      setMilestones([]);
      setDocuments([]);
      setProjectBlueprint(null);
      setFeasibilityHistory([]);
      return userObj;
    }
    throw new Error(res.message || 'Registration failed');
  };

  const loginAs = (newRole) => {
    if (authUser && authUser.role === 'student' && newRole !== 'student') {
      alert("Access Denied: Student accounts cannot escalate privileges to Faculty Mentor or System Administrator.");
      return;
    }
    setRole(newRole);
    setShowLoginPage(false);
  };

  const logout = async () => {
    try {
      await api.logout();
    } catch (_) {}
    setAuthUser(null);
    setShowLoginPage(true);
    setProject(null);
    setProjectBlueprint(null);
    setFeasibilityHistory([]);
    setTasks([]);
    setMilestones([]);
    setDocuments([]);
  };

  // Helper to log audit actions
  const logAudit = (action, resource, severity = 'INFO', details = '') => {
    const newLog = {
      id: `audit-${Date.now().toString().slice(-4)}`,
      timestamp: new Date().toISOString(),
      actor: currentUser?.email || 'system',
      actorName: currentUser?.name || 'User',
      actorRole: currentUser?.badge || 'Student',
      action,
      resource,
      ipHash: "198.51.100.82",
      severity,
      status: "SUCCESS",
      details
    };
    setAuditLogs((prev) => [newLog, ...prev]);
  };

  // Task Actions backed by MongoDB Atlas
  const addTask = async (newTaskData) => {
    const payload = {
      project_id: project?.id || "",
      student_id: currentUser?.id ? String(currentUser.id) : "",
      title: newTaskData.title,
      description: newTaskData.description || "",
      status: newTaskData.status || "todo",
      priority: newTaskData.priority || "P1",
      assignee: newTaskData.assignee || { name: currentUser?.name || "Student Researcher" },
      milestone: newTaskData.milestone || "Sprint 1",
      dueDate: newTaskData.dueDate || "End of Sprint",
      subtasks: newTaskData.subtasks || [],
      tags: newTaskData.tags || ["Capstone"]
    };
    try {
      const response = await api.createTask(payload);
      const created = response.data || payload;
      setTasks((prev) => [created, ...prev]);
      logAudit('TASK_CREATED', created.title, 'INFO', `Task created under milestone ${created.milestone}`);
      return created;
    } catch (e) {
      console.warn("Could not create task in Atlas:", e);
    }
  };

  const moveTask = async (taskId, newStatus) => {
    setTasks((prev) =>
      prev.map((t) => (t.id === taskId ? { ...t, status: newStatus } : t))
    );
    const task = tasks.find((t) => t.id === taskId);
    logAudit('TASK_STATE_TRANSITION', task ? task.title : taskId, 'INFO', `Moved to ${newStatus}`);
    try {
      await api.updateTask(taskId, { status: newStatus });
    } catch (_) {}
  };

  const deleteTask = async (taskId) => {
    const task = tasks.find((t) => t.id === taskId);
    setTasks((prev) => prev.filter((t) => t.id !== taskId));
    logAudit('TASK_DELETED', task ? task.title : taskId, 'WARN', 'Task permanently purged');
    try {
      await api.deleteTask(taskId);
    } catch (_) {}
  };

  const toggleSubtask = async (taskId, subtaskId) => {
    let updatedSubtasks = [];
    setTasks((prev) =>
      prev.map((task) => {
        if (task.id === taskId) {
          updatedSubtasks = (task.subtasks || []).map((st) =>
            st.id === subtaskId ? { ...st, done: !st.done } : st
          );
          return { ...task, subtasks: updatedSubtasks };
        }
        return task;
      })
    );
    try {
      await api.updateTask(taskId, { subtasks: updatedSubtasks });
    } catch (_) {}
  };

  // Milestone Actions
  const approveMilestone = async (milestoneId, feedback) => {
    const res = await api.approveMilestone(milestoneId, currentUser.name, feedback);
    if (res.success) {
      setMilestones((prev) =>
        prev.map((m) =>
          m.id === milestoneId
            ? {
                ...m,
                status: 'approved',
                reviewedBy: currentUser.name,
                approvedAt: new Date().toISOString(),
                grade: '96 / 100 (A)',
                feedback: feedback || "Deliverable verified according to IEEE Capstone Criteria."
              }
            : m
        )
      );
      // Update team alpha pending deliverables
      setTeams((prev) =>
        prev.map((tm) =>
          tm.id === 'team-alpha'
            ? { ...tm, pendingDeliverables: Math.max(0, tm.pendingDeliverables - 1), health: 98 }
            : tm
        )
      );
      logAudit('MILESTONE_APPROVED', `Milestone ${milestoneId}`, 'INFO', `Sign-off granted by ${currentUser.name}`);
      
      // Add notification for students
      setNotifications((prev) => [
        {
          id: `notif-${Date.now()}`,
          title: "Milestone Verified & Signed Off",
          message: `${currentUser.name} signed off on Milestone ${milestoneId} with grade: 96 / 100 (A).`,
          time: "Just now",
          type: "milestone",
          unread: true
        },
        ...prev
      ]);
    }
  };

  const requestRevision = async (milestoneId, notes) => {
    const res = await api.requestMilestoneRevision(milestoneId, notes);
    if (res.success) {
      setMilestones((prev) =>
        prev.map((m) =>
          m.id === milestoneId
            ? { ...m, status: 'revision_requested', feedback: notes }
            : m
        )
      );
      logAudit('MILESTONE_REVISION_REQUESTED', `Milestone ${milestoneId}`, 'WARN', notes);
    }
  };

  // Document Annotation Actions backed by MongoDB Atlas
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

    try {
      await api.addDocumentAnnotation(docId, newAnn);
    } catch (_) {}

    setDocuments((prev) =>
      prev.map((doc) => {
        if (doc.id === docId) {
          return {
            ...doc,
            annotations: [newAnn, ...(doc.annotations || [])]
          };
        }
        return doc;
      })
    );

    // Keep selected document in sync
    if (selectedDocument && selectedDocument.id === docId) {
      setSelectedDocument((prev) => ({
        ...prev,
        annotations: [newAnn, ...(prev.annotations || [])]
      }));
    }

    logAudit('ANNOTATION_PINNED', `${docId}`, 'INFO', `Comment added: "${annotationData.comment.slice(0, 45)}..."`);
  };

  const resolveAnnotation = async (docId, annotationId) => {
    try {
      await api.resolveDocumentAnnotation(docId, annotationId);
    } catch (_) {}

    setDocuments((prev) =>
      prev.map((doc) => {
        if (doc.id === docId) {
          return {
            ...doc,
            annotations: (doc.annotations || []).map((ann) =>
              ann.id === annotationId ? { ...ann, resolved: true } : ann
            )
          };
        }
        return doc;
      })
    );

    if (selectedDocument && selectedDocument.id === docId) {
      setSelectedDocument((prev) => ({
        ...prev,
        annotations: (prev.annotations || []).map((ann) =>
          ann.id === annotationId ? { ...ann, resolved: true } : ann
        )
      }));
    }
  };

  const uploadDocument = async (docMetadata) => {
    const newDoc = {
      id: `doc-${Date.now()}`,
      project_id: project?.id || "",
      student_id: currentUser?.id ? String(currentUser.id) : "",
      name: docMetadata.name,
      category: docMetadata.category || "Research Deliverable",
      size: docMetadata.size || "1.4 MB",
      version: docMetadata.version || "v1.0",
      updatedAt: new Date().toISOString(),
      author: currentUser?.name || "Student Researcher",
      status: "Pending Review",
      summary: docMetadata.summary || "Newly submitted technical deliverable for capstone evaluation.",
      contentPreview: docMetadata.contentPreview || "Uploaded document preview content.",
      annotations: []
    };

    try {
      await api.uploadDocument(newDoc);
    } catch (_) {}

    setDocuments((prev) => [newDoc, ...prev]);
    logAudit('DOCUMENT_UPLOADED', newDoc.name, 'INFO', `Uploaded version ${newDoc.version}`);
  };

  const deleteDocument = async (docId) => {
    setDocuments((prev) => prev.filter((d) => d.id !== docId));
    if (selectedDocument?.id === docId) setSelectedDocument(null);
    try {
      await api.deleteDocument(docId);
    } catch (_) {}
    logAudit('DOCUMENT_DELETED', docId, 'WARN', 'Document removed from Atlas');
  };

  const saveStudentProfile = (profile) => {
    setStudentProfile(profile);
    logAudit('STUDENT_PROFILE_UPDATED', profile.name, 'INFO', 'Skill assessment and academic interests updated');
  };

  // Create or register project explicitly in MongoDB Atlas
  const createProject = async (projectData = {}) => {
    const newId = projectData.id || projectData.project_id || `proj_${Date.now()}`;
    const payload = {
      project_id: newId,
      project_title: projectData.title || projectData.project_title || 'New Capstone Project',
      problem_statement: projectData.description || projectData.problem_statement || '',
      department: projectData.department || 'Computer Science & Engineering',
      domain: projectData.domain || 'Computer Science / AI',
      academic_level: projectData.academic_level || 'Undergraduate',
      student_skills: projectData.student_skills || (studentProfile?.skills || []),
      ...projectData
    };

    try {
      const res = await api.saveProject(payload);
      const savedDoc = res.data || payload;
      const formatted = {
        id: savedDoc.project_id || newId,
        code: `CAPSTONE-${new Date().getFullYear()}-${newId.slice(-6).toUpperCase()}`,
        title: savedDoc.project_title,
        description: savedDoc.problem_statement,
        department: savedDoc.department || 'Computer Science & Engineering',
        academicYear: `${new Date().getFullYear()} - ${new Date().getFullYear() + 1}`,
        progress: 0,
        isNewProject: false,
        team: currentUser ? [{ id: `u_${currentUser.id}`, name: currentUser.name, email: currentUser.email, role: "Student Researcher" }] : [],
        sprint: { current: 1, total: 6, name: "Sprint 1: Problem Definition", daysRemaining: 14, targetDate: "Pending" },
        mentor: { name: "Assigned upon approval", title: "Faculty Director", email: "advisor@university.edu" },
        repository: { url: "github.com/my-student-capstone", branch: "main", lastCommit: "initial", totalCommits: 0, openIssues: 0 }
      };
      setProject(formatted);
      setProjectBlueprint(null);
      setFeasibilityHistory([]);
      setStudentProjects((prev) => [savedDoc, ...prev.filter(p => p.project_id !== newId)]);
      logAudit('PROJECT_CREATED', formatted.title, 'INFO', `Created project ${newId} in MongoDB Atlas`);
      return formatted;
    } catch (e) {
      console.warn("Project creation error:", e);
      return null;
    }
  };

  const switchProject = async (targetProjectId) => {
    const target = studentProjects.find((p) => p.project_id === targetProjectId);
    if (!target) return;

    setProject({
      id: target.project_id,
      code: `CAPSTONE-2026-${target.project_id.slice(-6).toUpperCase()}`,
      title: target.project_title,
      description: target.problem_statement || "",
      department: "Computer Science & Engineering",
      academicYear: "2026 - 2027",
      progress: 0,
      isNewProject: false,
      team: currentUser ? [{ id: `u_${currentUser.id}`, name: currentUser.name, email: currentUser.email, role: "Student Researcher" }] : [],
      sprint: { current: 1, total: 6, name: "Sprint 1: Problem Definition", daysRemaining: 14, targetDate: "Pending" },
      mentor: { name: "Assigned Faculty Advisor", title: "Faculty Director", email: "advisor@university.edu" },
      repository: { url: "github.com/my-student-capstone", branch: "main", lastCommit: "initial", totalCommits: 0, openIssues: 0 }
    });

    try {
      const feasRes = await api.getProjectFeasibility(target.project_id);
      if (feasRes.success && feasRes.data) {
        const doc = feasRes.data;
        const feas = doc.feasibility_report || {};
        setProjectBlueprint({
          idea: doc.original_input?.problem_statement || target.problem_statement,
          projectTitle: doc.project_title || target.project_title,
          projectId: target.project_id,
          reportId: doc.report_id,
          reportVersion: doc.report_version || 1,
          isReanalysis: Boolean(doc.is_reanalysis),
          generatedAt: doc.created_at,
          isRestoredFromDb: true,
          metadata: {
            execution_mode: doc.execution_mode,
            gemini_model: doc.gemini_model_name,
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
            refinedProblemStatement: feas.refined_problem_statement || target.problem_statement,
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
          },
          scope: null,
          technologyStack: null,
          weeklyPlan: null,
          risks: (feas.critical_blockers || []).map((b) => ({ level: "High", risk: b, mitigation: "Review feasibility report" }))
        });
      } else {
        setProjectBlueprint(null);
      }
      await loadFeasibilityHistory(target.project_id);
    } catch (_) {
      setProjectBlueprint(null);
    }
  };

  const deleteStudentProject = async (targetProjectId) => {
    try {
      await api.deleteProject(targetProjectId);
      setStudentProjects((prev) => prev.filter(p => p.project_id !== targetProjectId));
      if (project?.id === targetProjectId) {
        const remaining = studentProjects.filter(p => p.project_id !== targetProjectId);
        if (remaining.length > 0) {
          await switchProject(remaining[0].project_id);
        } else {
          setProject(null);
          setProjectBlueprint(null);
          setFeasibilityHistory([]);
        }
      }
      logAudit('PROJECT_DELETED', targetProjectId, 'WARN', 'Deleted project from Atlas');
    } catch (e) {
      console.warn("Failed to delete project:", e);
    }
  };

  // Restore latest saved feasibility report from MongoDB on load / refresh
  useEffect(() => {
    let isMounted = true;
    const fetchLatestFeasibility = async () => {
      const activeProjectId = project?.id;
      // Feasibility report fetching occurs only when a valid project ID exists
      if (!activeProjectId) return;

      try {
        const res = await api.getProjectFeasibility(activeProjectId);
        if (isMounted && res.success && res.data) {
          const doc = res.data;
          const feas = doc.feasibility_report || {};
          setProjectBlueprint((prev) => {
            if (prev) return prev;
            return {
              idea: doc.original_input?.problem_statement || project?.title || doc.project_title || 'Untitled Project',
              projectTitle: doc.project_title || project?.title || 'Untitled Project',
              projectId: doc.project_id || activeProjectId,
              reportId: doc.report_id,
              generatedAt: doc.created_at,
              metadata: {
                execution_mode: doc.execution_mode,
                gemini_model: doc.gemini_model_name,
                created_at: doc.created_at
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
                reasoning: feas.category_explanations?.technical_feasibility || "Restored from MongoDB",
                refinedProblemStatement: feas.refined_problem_statement || doc.original_input?.problem_statement,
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
              },
              isRestoredFromDb: true,
              scope: null,
              technologyStack: null,
              weeklyPlan: null,
              risks: (feas.critical_blockers || []).map((b) => ({ level: "High", risk: b, mitigation: "Review feasibility report" }))
            };
          });
        }
      } catch (_) {
        // Silently skip if no report has been generated yet
      }
    };

    fetchLatestFeasibility();
    return () => { isMounted = false; };
  }, [project?.id]);

  // Synchronize documents and tasks when active project or user changes
  useEffect(() => {
    let isMounted = true;
    const syncProjectArtifacts = async () => {
      const activeProjId = project?.id;
      const activeUserId = currentUser?.id ? String(currentUser.id) : "";
      if (!activeProjId && !activeUserId) return;

      try {
        const dRes = await api.getDocuments(activeProjId || "", activeUserId);
        if (isMounted && dRes.success && Array.isArray(dRes.data)) {
          setDocuments(dRes.data);
        }
      } catch (_) {}

      try {
        const tRes = await api.getTasks(activeProjId || "", activeUserId);
        if (isMounted && tRes.success && Array.isArray(tRes.data)) {
          setTasks(tRes.data);
        }
      } catch (_) {}
    };

    syncProjectArtifacts();
    return () => { isMounted = false; };
  }, [project?.id, currentUser?.id]);

  const loadFeasibilityHistory = async (targetProjectId) => {
    try {
      const studentHist = await api.getStudentFeasibilityHistory(15);
      if (studentHist?.success && Array.isArray(studentHist.data)) {
        setFeasibilityHistory(studentHist.data);
        return studentHist.data;
      }
    } catch (_) {}

    const activeProjectId = targetProjectId || project?.id;
    if (!activeProjectId) return [];

    try {
      const res = await api.getProjectFeasibilityHistory(activeProjectId);
      if (res.success) {
        setFeasibilityHistory(res.data || []);
        return res.data;
      }
    } catch (e) {
      console.warn("Failed to load feasibility history:", e);
    }
    return [];
  };

  const generateProjectBlueprint = async (idea, profile = studentProfile, extraOptions = {}) => {
    if (!idea.trim()) {
      return null;
    }

    setBlueprintGenerating(true);
    try {
      // Project creation generates a valid persistent project ID before feasibility analysis
      let activeProjectId = project?.id;
      let activeProjectTitle = extraOptions.projectTitle || project?.title || idea.trim().slice(0, 40);

      if (!activeProjectId) {
        activeProjectId = `proj_${Date.now()}`;
        const newProject = {
          id: activeProjectId,
          code: `CAPSTONE-${new Date().getFullYear()}-${activeProjectId.slice(-6).toUpperCase()}`,
          title: activeProjectTitle,
          description: idea.trim(),
          department: "Computer Science & Engineering",
          academicYear: `${new Date().getFullYear()} - ${new Date().getFullYear() + 1}`,
          progress: 0,
          isNewProject: false,
          team: currentUser ? [{ id: `u_${currentUser.id}`, name: currentUser.name, email: currentUser.email, role: "Student Researcher" }] : [],
          sprint: { current: 1, total: 6, name: "Sprint 1: Problem Definition", daysRemaining: 14, targetDate: "Pending" },
          mentor: { name: "Assigned upon approval", title: "Faculty Director", email: "advisor@university.edu" },
          repository: { url: "github.com/my-student-capstone", branch: "main", lastCommit: "initial", totalCommits: 0, openIssues: 0 }
        };
        setProject(newProject);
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
      logAudit('PROJECT_BLUEPRINT_GENERATED', idea.trim(), 'INFO', 'Feasibility analysis and planning pipeline completed');

      // Refresh feasibility history in context
      try {
        await loadFeasibilityHistory(activeProjectId);
      } catch (_) {}

      return response.data;
    } finally {
      setBlueprintGenerating(false);
    }
  };

  const sendMentorMessage = async (message) => {
    if (!message.trim()) {
      return null;
    }

    const userMessage = {
      id: `message-${Date.now()}`,
      role: 'student',
      content: message.trim(),
      timestamp: new Date().toISOString()
    };
    setMentorMessages((prev) => [...prev, userMessage]);

    const response = await api.askMentor({ message, blueprint: projectBlueprint });
    if (!response.success) {
      throw new Error('Mentor response failed');
    }

    const mentorMessage = {
      id: `message-${Date.now()}-mentor`,
      role: 'mentor',
      content: response.data.message,
      timestamp: new Date().toISOString()
    };
    setMentorMessages((prev) => [...prev, mentorMessage]);
    return mentorMessage;
  };

  const generateProjectReport = async (type) => {
    const response = await api.generateProjectReport({
      type,
      blueprint: projectBlueprint,
      profile: studentProfile
    });
    if (!response.success) {
      throw new Error('Project report generation failed');
    }
    setGeneratedReports((prev) => [response.data, ...prev]);
    logAudit('REPORT_GENERATED', response.data.title, 'INFO', `Generated ${type} report`);
    return response.data;
  };

  // AI Actions: Apply Recommended Task to Board
  const applyRecommendationToBoard = async (recId) => {
    const rec = recommendations.find((r) => r.id === recId);
    if (!rec) return;

    const newTask = {
      title: rec.suggestedTask.title,
      description: rec.suggestedTask.description,
      status: rec.suggestedTask.status || 'in_progress',
      priority: rec.priority,
      assignee: { name: rec.suggestedAssignee, avatar: "https://images.unsplash.com/photo-1534528741775-53994a69daeb?w=150&auto=format&fit=crop&q=80" },
      milestone: rec.suggestedTask.milestone,
      dueDate: "Dec 04, 2026",
      subtasks: [
        { id: `st-${Date.now()}-1`, title: "Execute initial benchmark run", done: false },
        { id: `st-${Date.now()}-2`, title: "Submit telemetry logs to repository", done: false }
      ],
      commitHash: "ai-synth",
      tags: rec.tags
    };

    await addTask(newTask);

    // Remove recommendation or mark as applied
    setRecommendations((prev) => prev.filter((r) => r.id !== recId));
    logAudit('AI_RECOMMENDATION_APPLIED', rec.title, 'INFO', `AI-generated task injected into Kanban`);
  };

  // RBAC Permission Toggle
  const togglePermission = (roleId, permissionKey) => {
    setRbacMatrix((prev) =>
      prev.map((r) => {
        if (r.id === roleId) {
          const updated = {
            ...r,
            permissions: {
              ...r.permissions,
              [permissionKey]: !r.permissions[permissionKey]
            }
          };
          logAudit('PERMISSION_MUTATED', `${r.name} -> ${permissionKey}`, 'SECURITY', `Toggled to ${updated.permissions[permissionKey]}`);
          return updated;
        }
        return r;
      })
    );
  };

  // Notification helpers
  const markNotificationRead = (notifId) => {
    setNotifications((prev) =>
      prev.map((n) => (n.id === notifId ? { ...n, unread: false } : n))
    );
  };

  const markAllNotificationsRead = () => {
    setNotifications((prev) => prev.map((n) => ({ ...n, unread: false })));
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
        deleteDocument,
        studentProfile,
        saveStudentProfile,
        projectBlueprint,
        blueprintGenerating,
        generateProjectBlueprint,
        feasibilityHistory,
        loadFeasibilityHistory,
        mentorMessages,
        sendMentorMessage,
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
        // UI Navigation & Modals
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
