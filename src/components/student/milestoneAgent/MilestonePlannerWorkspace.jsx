import React, { useCallback, useEffect, useState } from 'react';
import {
  BarChart3,
  BellRing,
  Bot,
  CalendarDays,
  FileText,
  Flag,
  FolderKanban,
  RefreshCw,
  UserCog,
  Users,
} from 'lucide-react';
import { useApp } from '../../../context/AppContext';
import { milestoneAgentApi } from '../../../services/api';
import { Badge } from '../../common/Badge';
import { AiPlanningAssistantPanel } from './AiPlanningAssistantPanel';
import { DeadlineAlertsPanel } from './DeadlineAlertsPanel';
import { MilestoneTimelinePanel } from './MilestoneTimelinePanel';
import { ProgressAnalyticsPanel } from './ProgressAnalyticsPanel';
import { ProjectDetailsPanel } from './ProjectDetailsPanel';
import { TeamAllocationPanel } from './TeamAllocationPanel';
import { TeamInformationPanel } from './TeamInformationPanel';
import { WeeklyExecutionPlanner } from './WeeklyExecutionPlanner';
import { WeeklyReportsPanel } from './WeeklyReportsPanel';

const SUB_TABS = [
  { id: 'details', label: 'Project Details & AI Plan', icon: FolderKanban },
  { id: 'team_info', label: 'Team Information', icon: UserCog },
  { id: 'milestones', label: 'Milestone Timeline', icon: Flag },
  { id: 'weekly', label: 'Weekly Execution Plan', icon: CalendarDays },
  { id: 'team', label: 'Team Task Allocation', icon: Users },
  { id: 'overview', label: 'Progress Analytics', icon: BarChart3 },
  { id: 'deadlines', label: 'Deadline Alerts', icon: BellRing },
  { id: 'reports', label: 'Weekly Reports', icon: FileText },
  { id: 'ai_assistant', label: 'AI Planning Assistant', icon: Bot },
];

export const MilestonePlannerWorkspace = () => {
  const {
    authUser,
    currentUser,
    project: appProject,
    role,
    logout,
    refreshDashboardSummary,
  } = useApp();

  const [loadingProjects, setLoadingProjects] = useState(true);
  const [sessionUser, setSessionUser] = useState(null);
  const [projects, setProjects] = useState([]);
  const [selectedProjectId, setSelectedProjectId] = useState(appProject?.id || '');
  const [overview, setOverview] = useState(null);
  const [loadingOverview, setLoadingOverview] = useState(false);
  const [activeTab, setActiveTab] = useState('details');
  const [error, setError] = useState('');

  const handleAuthFailure = useCallback(() => {
    if (logout) {
      logout();
    }
  }, [logout]);

  const loadOverview = useCallback(
    async (projectId) => {
      if (!projectId) return;
      setLoadingOverview(true);
      setError('');
      try {
        const data = await milestoneAgentApi.getOverview(projectId);
        setOverview(data);
      } catch (err) {
        if (err.status === 401) {
          handleAuthFailure();
          return;
        }
        setError(err.message || 'Failed to load project timeline data.');
      } finally {
        setLoadingOverview(false);
      }
    },
    [handleAuthFailure]
  );

  const loadWorkspaceProjects = useCallback(async (preferredId = null) => {
    if (!authUser) {
      setLoadingProjects(false);
      return;
    }
    setLoadingProjects(true);
    setError('');
    try {
      const projRes = await milestoneAgentApi.getProjects();
      if (projRes.user) {
        setSessionUser(projRes.user);
      }
      const projList = projRes.projects || [];
      setProjects(projList);
      if (projList.length > 0) {
        const wantedId = preferredId || appProject?.id || selectedProjectId;
        const targetId =
          wantedId && projList.some((p) => p.id === wantedId)
            ? wantedId
            : projList[0].id;
        setSelectedProjectId(targetId);
        await loadOverview(targetId);
      } else {
        setOverview(null);
      }
    } catch (err) {
      if (err.status === 401) {
        handleAuthFailure();
        return;
      }
      setError(err.message || 'Unable to connect to Milestone & Timeline Planning backend.');
    } finally {
      setLoadingProjects(false);
    }
  }, [authUser, appProject?.id, handleAuthFailure, loadOverview, selectedProjectId]);

  useEffect(() => {
    loadWorkspaceProjects(appProject?.id);
  }, [appProject?.id]); // eslint-disable-line react-hooks/exhaustive-deps

  const refreshActiveProject = async () => {
    if (selectedProjectId) {
      await loadOverview(selectedProjectId);
      if (refreshDashboardSummary) {
        await refreshDashboardSummary(selectedProjectId);
      }
    }
  };

  const handleCreateProject = async (payload) => {
    const res = await milestoneAgentApi.createProject(payload);
    const projRes = await milestoneAgentApi.getProjects();
    if (projRes.user) {
      setSessionUser(projRes.user);
    }
    const projList = projRes.projects || [];
    setProjects(projList);
    const newId = res.project_id || projList[0]?.id || '';
    if (newId) {
      setSelectedProjectId(newId);
      await loadOverview(newId);
      if (refreshDashboardSummary) {
        await refreshDashboardSummary(newId);
      }
      setActiveTab('details');
    }
    return res;
  };

  const handleSaveProjectDetails = async (payload) => {
    const res = await milestoneAgentApi.updateProjectDetails(selectedProjectId, payload);
    await refreshActiveProject();
    return res;
  };

  const handleSaveTeam = async (payload) => {
    const res = await milestoneAgentApi.updateProjectTeam(selectedProjectId, payload);
    await refreshActiveProject();
    return res;
  };

  const handleCreateMilestone = async (payload) => {
    await milestoneAgentApi.createMilestone(selectedProjectId, payload);
    await refreshActiveProject();
  };

  const handleUpdateMilestone = async (milestoneId, payload) => {
    await milestoneAgentApi.updateMilestone(selectedProjectId, milestoneId, payload);
    await refreshActiveProject();
  };

  const handleDeleteMilestone = async (milestoneId) => {
    await milestoneAgentApi.deleteMilestone(selectedProjectId, milestoneId);
    await refreshActiveProject();
  };

  const handleGeneratePlan = async (datesPayload) => {
    await milestoneAgentApi.generateWeeklyPlan(selectedProjectId, datesPayload);
    await refreshActiveProject();
  };

  const handleCreateTask = async (payload) => {
    await milestoneAgentApi.createTask(selectedProjectId, payload);
    await refreshActiveProject();
  };

  const handleUpdateTask = async (taskId, payload) => {
    await milestoneAgentApi.updateTask(selectedProjectId, taskId, payload);
    await refreshActiveProject();
  };

  const handleRescheduleTask = async (taskId, payload) => {
    await milestoneAgentApi.rescheduleTask(selectedProjectId, taskId, payload);
    await refreshActiveProject();
  };

  const handleDeleteTask = async (taskId) => {
    await milestoneAgentApi.deleteTask(selectedProjectId, taskId);
    await refreshActiveProject();
  };

  const handleSyncDeadlines = async () => {
    await milestoneAgentApi.syncDeadlines(selectedProjectId);
    await refreshActiveProject();
  };

  const handleAcknowledgeAlert = async (alertId) => {
    await milestoneAgentApi.acknowledgeAlert(selectedProjectId, alertId);
    await refreshActiveProject();
  };

  const handleGenerateReport = async (weekNumber) => {
    const res = await milestoneAgentApi.generateReport(selectedProjectId, weekNumber);
    await refreshActiveProject();
    return res.report;
  };

  const handleGenerateAiPlan = async (payload) => {
    const res = await milestoneAgentApi.generateAiPlan(selectedProjectId, payload);
    await refreshActiveProject();
    return res;
  };

  const handleGenerateAdaptivePlan = async (payload) => {
    const res = await milestoneAgentApi.generateAdaptivePlan(selectedProjectId, payload);
    await refreshActiveProject();
    return res;
  };

  const handleAskAssistant = async (question, proposalId) => {
    return milestoneAgentApi.askAiAssistant(selectedProjectId, question, proposalId);
  };

  const handleApproveAiProposal = async (proposalId, selection) => {
    const res = await milestoneAgentApi.approveAiProposal(
      selectedProjectId,
      proposalId,
      selection
    );
    await refreshActiveProject();
    return res;
  };

  const handleRejectAiProposal = async (proposalId) => {
    const res = await milestoneAgentApi.rejectAiProposal(selectedProjectId, proposalId);
    await refreshActiveProject();
    return res;
  };

  if (loadingProjects) {
    return (
      <div className="glass-panel rounded-2xl p-10 text-center border-white/[0.08]">
        <RefreshCw className="w-6 h-6 text-[#00F2FE] animate-spin mx-auto mb-2" />
        <p className="text-xs text-[#CBD5E1]">
          Loading Milestone &amp; Timeline Planner...
        </p>
      </div>
    );
  }

  const displayUser = sessionUser || currentUser;
  const activeAlertCount = overview?.deadlines?.alerts?.length || 0;
  const project = overview?.project;
  const members = project?.members || [];
  const milestones = overview?.milestones || [];
  const weeklyPlan = overview?.weekly_plan;
  const allocation = overview?.team_allocation;
  const progress = overview?.progress;
  const deadlines = overview?.deadlines;
  const reports = overview?.reports || [];
  const aiProposals = overview?.ai_proposals || [];
  const pendingPlanCount = aiProposals.filter(
    (p) => p.status === 'pending_review' && p.proposal_type !== 'adaptive_schedule'
  ).length;
  const pendingAdaptiveCount = aiProposals.filter(
    (p) => p.status === 'pending_review' && p.proposal_type === 'adaptive_schedule'
  ).length;

  return (
    <div className="space-y-5">
      {/* Top Workspace Control Header */}
      <div className="glass-panel rounded-2xl p-5 border-white/[0.08] flex flex-col lg:flex-row lg:items-center justify-between gap-4">
        <div className="space-y-1">
          <div className="flex items-center gap-2 flex-wrap">
            <Badge variant="glacier" size="xs">MILESTONE &amp; TIMELINE AGENT</Badge>
            <span className="text-[11px] font-mono-tabular text-[#94A3B8]">
              {displayUser?.name} ({sessionUser?.role || role})
            </span>
          </div>
          <h2 className="text-lg font-bold text-white">
            {project ? project.title : 'Milestone & Week-wise Execution Planner'}
          </h2>
          {project && (
            <div className="space-y-1">
              <p className="text-xs font-mono-tabular text-[#94A3B8]">
                Timeline: {project.start_date || 'Not set'} → {project.deadline || 'Not set'} •{' '}
                {project.total_weeks || weeklyPlan?.total_weeks || 6} week(s) • {members.length} team
                member(s)
              </p>
              {(project.feasibility_context || project.scope_context || (project.technology_stack || []).length > 0) && (
                <div className="flex flex-wrap items-center gap-1.5 pt-0.5">
                  {project.feasibility_context && (
                    <Badge variant="emerald" size="xs">
                      Feasibility: {project.feasibility_context.verdict} ({project.feasibility_context.score}/10)
                    </Badge>
                  )}
                  {project.scope_context && (
                    <Badge variant="teal" size="xs">
                      Scope: {project.scope_context.required_concepts?.length || 0} concepts bounded
                    </Badge>
                  )}
                  {(project.technology_stack || []).length > 0 && (
                    <Badge variant="cyan" size="xs">
                      Tech Stack: {project.technology_stack.slice(0, 4).join(', ')}
                    </Badge>
                  )}
                </div>
              )}
            </div>
          )}
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          {projects.length > 0 && (
            <select
              aria-label="Select project"
              value={selectedProjectId}
              onChange={(e) => {
                setSelectedProjectId(e.target.value);
                loadOverview(e.target.value);
              }}
              className="text-xs px-3 py-2 rounded-xl glass-input min-w-[210px]"
            >
              {projects.map((p) => (
                <option key={p.id} value={p.id} className="bg-[#11141C]">
                  {p.title}
                </option>
              ))}
            </select>
          )}

          <button
            type="button"
            onClick={loadWorkspaceProjects}
            title="Refresh from MongoDB"
            className="p-2 rounded-xl bg-white/[0.04] hover:bg-white/[0.08] text-[#CBD5E1] border border-white/[0.08]"
          >
            <RefreshCw className={`w-4 h-4 ${loadingOverview ? 'animate-spin' : ''}`} />
          </button>
        </div>
      </div>

      {error && (
        <div className="p-3.5 rounded-xl bg-[#F43F5E]/10 border border-[#F43F5E]/30 text-xs text-[#FDA4AF]">
          {error}
        </div>
      )}

      {projects.length === 0 ? (
        <ProjectDetailsPanel
          project={null}
          members={[]}
          proposals={[]}
          onCreateProject={handleCreateProject}
          onSaveProjectDetails={handleSaveProjectDetails}
          onGenerateAiPlan={handleGenerateAiPlan}
          onAskAssistant={handleAskAssistant}
          onApproveProposal={handleApproveAiProposal}
          onRejectProposal={handleRejectAiProposal}
        />
      ) : (
        <>
          {/* 8 Focused Sub-navigation Tabs */}
          <div className="flex flex-wrap items-center gap-1.5 p-1 rounded-xl bg-white/[0.03] border border-white/[0.08] w-fit">
            {SUB_TABS.map((tab) => {
              const Icon = tab.icon;
              const isActive = activeTab === tab.id;
              return (
                <button
                  key={tab.id}
                  type="button"
                  onClick={() => setActiveTab(tab.id)}
                  className={`flex items-center gap-2 px-3 py-1.5 rounded-lg text-xs font-medium transition-all ${
                    isActive
                      ? 'bg-white/[0.08] text-[#00F2FE] border border-[#00F2FE]/40'
                      : 'text-[#CBD5E1] hover:text-[#00F2FE] hover:bg-white/[0.02]'
                  }`}
                >
                  <Icon className="w-3.5 h-3.5" strokeWidth={1.5} />
                  <span>{tab.label}</span>
                  {tab.id === 'details' && pendingPlanCount > 0 && (
                    <span className="px-1.5 py-0.2 rounded-full bg-[#FF6B00] text-[#06070B] text-[10px] font-mono-tabular font-bold">
                      {pendingPlanCount}
                    </span>
                  )}
                  {tab.id === 'deadlines' && (activeAlertCount + pendingAdaptiveCount > 0) && (
                    <span className="px-1.5 py-0.2 rounded-full bg-[#F43F5E] text-white text-[10px] font-mono-tabular font-bold">
                      {activeAlertCount + pendingAdaptiveCount}
                    </span>
                  )}
                </button>
              );
            })}
          </div>

          {overview && (
            <>
              {activeTab === 'details' && (
                <ProjectDetailsPanel
                  project={project}
                  members={members}
                  proposals={aiProposals}
                  onCreateProject={handleCreateProject}
                  onSaveProjectDetails={handleSaveProjectDetails}
                  onGenerateAiPlan={handleGenerateAiPlan}
                  onAskAssistant={handleAskAssistant}
                  onApproveProposal={handleApproveAiProposal}
                  onRejectProposal={handleRejectAiProposal}
                  onGoToTeamTab={() => setActiveTab('team_info')}
                  onPlanApproved={() => setActiveTab('milestones')}
                />
              )}
              {activeTab === 'team_info' && (
                <TeamInformationPanel
                  project={project}
                  members={members}
                  onSaveTeam={handleSaveTeam}
                  onGenerateAiPlan={handleGenerateAiPlan}
                  onPlanGenerated={() => setActiveTab('details')}
                />
              )}
              {activeTab === 'milestones' && (
                <MilestoneTimelinePanel
                  milestones={milestones}
                  projectStartDate={project?.start_date}
                  projectDeadline={project?.deadline}
                  onCreateMilestone={handleCreateMilestone}
                  onUpdateMilestone={handleUpdateMilestone}
                  onDeleteMilestone={handleDeleteMilestone}
                />
              )}
              {activeTab === 'weekly' && (
                <WeeklyExecutionPlanner
                  weeklyPlan={weeklyPlan}
                  milestones={milestones}
                  members={members}
                  projectStartDate={project?.start_date}
                  projectDeadline={project?.deadline}
                  onGeneratePlan={handleGeneratePlan}
                  onCreateTask={handleCreateTask}
                  onUpdateTask={handleUpdateTask}
                  onRescheduleTask={handleRescheduleTask}
                  onDeleteTask={handleDeleteTask}
                />
              )}
              {activeTab === 'team' && (
                <TeamAllocationPanel
                  allocation={allocation}
                  members={members}
                  onUpdateTaskStatus={(taskId, status) => handleUpdateTask(taskId, { status })}
                  onReassignTask={(taskId, assignedTo) =>
                    handleUpdateTask(taskId, { assigned_to: assignedTo })
                  }
                />
              )}
              {activeTab === 'overview' && <ProgressAnalyticsPanel progress={progress} />}
              {activeTab === 'deadlines' && (
                <DeadlineAlertsPanel
                  deadlines={deadlines}
                  weeks={weeklyPlan?.weeks || []}
                  proposals={aiProposals}
                  onSyncDeadlines={handleSyncDeadlines}
                  onAcknowledgeAlert={handleAcknowledgeAlert}
                  onRescheduleTask={handleRescheduleTask}
                  onUpdateMilestone={handleUpdateMilestone}
                  onGenerateAdaptivePlan={handleGenerateAdaptivePlan}
                  onApproveProposal={handleApproveAiProposal}
                  onRejectProposal={handleRejectAiProposal}
                />
              )}
              {activeTab === 'reports' && (
                <WeeklyReportsPanel
                  reports={reports}
                  weeks={weeklyPlan?.weeks || []}
                  projectId={selectedProjectId}
                  onGenerateReport={handleGenerateReport}
                  onDownloadPdf={(reportId, label) =>
                    milestoneAgentApi.downloadReportPdf(
                      selectedProjectId,
                      reportId,
                      `${project?.title || 'Project'}_${label || 'Weekly_Report'}.pdf`
                    )
                  }
                  getReportPdfUrl={milestoneAgentApi.getReportPdfUrl}
                />
              )}
              {activeTab === 'ai_assistant' && (
                <AiPlanningAssistantPanel
                  project={project}
                  members={members}
                  proposals={aiProposals}
                  onGenerateAiPlan={handleGenerateAiPlan}
                  onGenerateAdaptivePlan={handleGenerateAdaptivePlan}
                  onAskAssistant={handleAskAssistant}
                  onApproveProposal={handleApproveAiProposal}
                  onRejectProposal={handleRejectAiProposal}
                />
              )}
            </>
          )}
        </>
      )}
    </div>
  );
};
