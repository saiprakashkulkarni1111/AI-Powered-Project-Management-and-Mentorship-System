import React from 'react';
import { useApp } from '../../context/AppContext';
import { KanbanBoard } from './KanbanBoard';
import { DocumentManager } from './DocumentManager';
import { ProjectBlueprint } from './ProjectBlueprint';
import { SkillAssessment } from './SkillAssessment';
import { ProjectDiscoveryWorkspace } from './ProjectDiscoveryWorkspace';
import { ScopeAgentWorkspace } from './ScopeAgentWorkspace';
import { TechStackWorkspace } from './TechStackWorkspace';
import { MilestonePlannerWorkspace } from './milestoneAgent/MilestonePlannerWorkspace';
import { ReportsWorkspace } from './ReportsWorkspace';
import { AiTokenUsagePanel } from './AiTokenUsagePanel';
import { MentorWorkspace } from './MentorWorkspace';
import { ProgressTrackingWorkspace } from './ProgressTrackingWorkspace';
import { DocumentationAgentWorkspace } from './documentationAgent/DocumentationAgentWorkspace';
import { RiskAssessmentWorkspace } from './RiskAssessmentWorkspace';
import {
  LayoutDashboard,
  Award,
  FolderGit2,
  ShieldCheck,
  ShieldAlert,
  Compass,
  Cpu,
  CalendarDays,
  Layers,
  FolderOpen,
  FileText,
  FileCheck2,
  Sparkles,
  Plus,
  User,
  Activity,
  ArrowRight,
  BarChart3,
  MessageSquare,
  TrendingUp
} from 'lucide-react';
import { Badge } from '../common/Badge';

const STUDENT_NAV_WORKSPACES = [
  { id: 'dashboard', label: 'Dashboard Overview', icon: LayoutDashboard },
  { id: 'skills', label: 'Skill Assessment', icon: Award },
  { id: 'discovery', label: 'Project Discovery', icon: FolderGit2 },
  { id: 'feasibility', label: 'Feasibility Agent', icon: ShieldCheck },
  { id: 'scope', label: 'Scope Definition Agent', icon: Compass },
  { id: 'tech_stack', label: 'Technology Stack Agent', icon: Cpu },
  { id: 'milestones', label: 'Milestone & Timeline Agent', icon: CalendarDays },
  { id: 'progress_tracker', label: 'Progress Tracker', icon: TrendingUp },
  { id: 'risks', label: 'Risk Assessment', icon: ShieldAlert },
  { id: 'mentor', label: 'Conversational Mentor', icon: MessageSquare },
  { id: 'kanban', label: 'Kanban Task Board', icon: Layers },
  { id: 'documentation', label: 'Documentation Agent', icon: FileCheck2 },
  { id: 'documents', label: 'Document Library', icon: FolderOpen },
  { id: 'reports', label: 'Project Reports', icon: FileText },
  { id: 'token_usage', label: 'AI Token Usage', icon: BarChart3 },
];

export const StudentDashboard = () => {
  const {
    currentUser,
    studentProfile,
    project,
    studentProjects = [],
    switchProject,
    projectBlueprint,
    activeWorkflow,
    tasks = [],
    milestones = [],
    documents = [],
    generatedReports = [],
    dashboardSummary,
    taskActivityLogs = [],
    activeStudentView,
    setActiveStudentView,
    setCreateTaskModalOpen,
    setSelectedDocument
  } = useApp();

  // Support backward-compatible view keys smoothly
  const resolvedView =
    activeStudentView === 'blueprint'
      ? 'feasibility'
      : activeStudentView === 'timeline'
      ? 'milestones'
      : activeStudentView || 'dashboard';

  const hasProject = Boolean(project?.id);
  const projectCode = project?.code || 'NO PROJECT SELECTED';
  const projectDomain = project?.domain || 'Academic Capstone';
  const projectTitle = project?.title || 'Create or Select a Project to Begin';
  const projectDescription =
    project?.description ||
    'Initialize a project in Project Discovery or submit your idea in Feasibility Agent to launch the multi-agent pipeline.';

  const totalTasks = dashboardSummary?.task_counts?.total ?? tasks.length;
  const pendingTasks =
    dashboardSummary?.task_counts?.pending ??
    tasks.filter((t) => t.status === 'backlog').length;
  const inProgressTasks =
    dashboardSummary?.task_counts?.in_progress ??
    tasks.filter((t) => t.status === 'in_progress' || t.status === 'in_review').length;
  const completedTasks =
    dashboardSummary?.task_counts?.completed ??
    tasks.filter((t) => t.status === 'completed').length;

  const totalMilestones = dashboardSummary?.milestone_stats?.total ?? milestones.length;
  const completedMilestones =
    dashboardSummary?.milestone_stats?.completed ??
    milestones.filter((m) => m.status === 'completed').length;
  const progressPercent =
    dashboardSummary?.milestone_stats?.progress ??
    (milestones.length > 0
      ? Math.round(milestones.reduce((acc, m) => acc + (m.progress || 0), 0) / milestones.length)
      : totalTasks > 0
      ? Math.round((completedTasks / totalTasks) * 100)
      : 0);

  const feas = projectBlueprint?.feasibility;
  const scope = projectBlueprint?.scope;
  const recentActivity = dashboardSummary?.recent_activity || taskActivityLogs || [];

  const wfStatus = activeWorkflow?.workflow_status
    ? activeWorkflow.workflow_status.replace(/_/g, ' ').toUpperCase()
    : feas
    ? 'FEASIBILITY COMPLETED'
    : 'NOT STARTED';

  return (
    <div className="space-y-5">
      {/* Persistent Profile & Active Project Context Bar */}
      <div className="glass-panel rounded-2xl p-4 sm:p-5 border-white/[0.08] flex flex-col lg:flex-row lg:items-center justify-between gap-4">
        <div className="flex items-center gap-3.5">
          <div className="w-10 h-10 rounded-xl bg-[#00F2FE]/10 border border-[#00F2FE]/30 flex items-center justify-center text-[#00F2FE] shrink-0">
            <User className="w-5 h-5" />
          </div>
          <div>
            <div className="flex items-center gap-2 flex-wrap">
              <span className="text-sm font-bold text-white">
                {studentProfile?.name || currentUser?.name || 'Student'}
              </span>
              <span className="text-[11px] font-mono-tabular text-[#94A3B8]">
                ({studentProfile?.email || currentUser?.email})
              </span>
              <Badge variant="glacier" size="xs">
                {studentProfile?.academicLevel || 'Undergraduate'}
              </Badge>
            </div>
            <div className="flex items-center gap-1.5 flex-wrap mt-1">
              <span className="text-[10px] text-[#94A3B8] font-mono-tabular">Skills:</span>
              {(studentProfile?.skills || []).length > 0 ? (
                studentProfile.skills.slice(0, 6).map((s) => (
                  <span key={s} className="text-[10px] px-1.5 py-0.5 rounded bg-white/[0.05] text-[#CBD5E1] font-mono-tabular">
                    {s}
                  </span>
                ))
              ) : (
                <span className="text-[10px] text-[#64748B]">Verify skills in Skill Assessment or Feasibility Agent</span>
              )}
            </div>
          </div>
        </div>

        {/* Project Switcher & Quick Create Task */}
        <div className="flex items-center gap-2.5 flex-wrap">
          <FolderGit2 className="w-4 h-4 text-[#38BDF8]" />
          <span className="text-xs text-[#94A3B8]">Projects ({studentProjects.length}):</span>
          <select
            aria-label="Active project switcher"
            value={project?.id || ''}
            onChange={(e) => switchProject(e.target.value)}
            disabled={studentProjects.length === 0}
            className="text-xs px-3 py-1.5 rounded-lg bg-[#0B0D12] text-white border border-white/[0.12] focus:outline-none focus:border-[#00F2FE]"
          >
            {studentProjects.length === 0 && <option value="">No saved projects</option>}
            {studentProjects.map((p) => (
              <option key={p.project_id} value={p.project_id}>
                {p.project_title}
              </option>
            ))}
          </select>

          {resolvedView === 'kanban' && (
            <button
              onClick={() => setCreateTaskModalOpen(true)}
              className="px-3.5 py-1.5 rounded-lg bg-[#00F2FE] text-[#06070B] text-xs font-bold hover:bg-[#38BDF8] transition-all flex items-center gap-1.5"
            >
              <Plus className="w-3.5 h-3.5" strokeWidth={2.5} />
              <span>Create Task</span>
            </button>
          )}
        </div>
      </div>

      {/* 10-Section Clean Modular Navigation Bar */}
      <nav aria-label="Student Workspaces" className="flex flex-wrap items-center gap-1.5 p-1.5 rounded-2xl bg-white/[0.03] border border-white/[0.08]">
        {STUDENT_NAV_WORKSPACES.map((item) => {
          const Icon = item.icon;
          const isActive = resolvedView === item.id;
          let countBadge = null;
          if (item.id === 'kanban' && totalTasks > 0) countBadge = totalTasks;
          if (item.id === 'milestones' && totalMilestones > 0) countBadge = totalMilestones;
          if (item.id === 'documents' && documents.length > 0) countBadge = documents.length;
          if (item.id === 'reports' && generatedReports.length > 0) countBadge = generatedReports.length;

          return (
            <button
              key={item.id}
              type="button"
              onClick={() => setActiveStudentView(item.id)}
              className={`flex items-center gap-1.5 px-3 py-2 rounded-xl text-xs font-medium transition-all ${
                isActive
                  ? 'bg-[#00F2FE]/15 text-[#00F2FE] border border-[#00F2FE]/40 shadow-sm'
                  : 'text-[#CBD5E1] hover:text-white hover:bg-white/[0.04] border border-transparent'
              }`}
            >
              <Icon className={`w-3.5 h-3.5 ${isActive ? 'text-[#00F2FE]' : 'text-[#94A3B8]'}`} strokeWidth={1.6} />
              <span>{item.label}</span>
              {countBadge !== null && (
                <span className="px-1.5 py-0.2 rounded-full bg-white/[0.08] text-[10px] font-mono-tabular text-[#CBD5E1]">
                  {countBadge}
                </span>
              )}
            </button>
          );
        })}
      </nav>

      {/* ACTIVE WORKSPACE CONTENT */}

      {/* 1. Dashboard Overview */}
      {resolvedView === 'dashboard' && (
        <div className="space-y-5">
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
            <div className="lg:col-span-8 p-6 rounded-2xl glass-panel relative overflow-hidden flex flex-col justify-between border-white/[0.08]">
              <div className="space-y-3">
                <div className="flex items-center gap-2.5 flex-wrap">
                  <span className="text-[11px] font-mono-tabular px-2 py-0.5 rounded bg-[#38BDF8]/10 text-[#38BDF8] border border-[#38BDF8]/25 font-semibold">
                    {projectCode}
                  </span>
                  <span className="text-xs text-[#94A3B8]">{projectDomain}</span>
                  <Badge variant={activeWorkflow?.workflow_status === 'completed' ? 'emerald' : 'amber'} size="xs">
                    Pipeline: {wfStatus}
                  </Badge>
                </div>

                <h1 className="text-xl sm:text-2xl font-bold text-white tracking-tight">
                  {projectTitle}
                </h1>

                <p className="text-xs text-[#CBD5E1] max-w-2xl leading-relaxed line-clamp-2">
                  {projectDescription}
                </p>
              </div>

              <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 pt-5 mt-5 border-t border-white/[0.06] text-xs">
                <button
                  type="button"
                  onClick={() => setActiveStudentView('feasibility')}
                  className="text-left p-2.5 rounded-xl bg-white/[0.02] hover:bg-white/[0.05] border border-white/[0.05]"
                >
                  <span className="text-[10px] font-mono-tabular text-[#94A3B8] block">Feasibility Agent</span>
                  {feas ? (
                    <span className="font-bold text-emerald-400 font-mono-tabular">
                      {feas.score ?? 'N/A'}/10 ({String(feas.verdict || '').replace(/_/g, ' ')})
                    </span>
                  ) : (
                    <span className="text-[#64748B]">Open Agent →</span>
                  )}
                </button>

                <button
                  type="button"
                  onClick={() => setActiveStudentView('scope')}
                  className="text-left p-2.5 rounded-xl bg-white/[0.02] hover:bg-white/[0.05] border border-white/[0.05]"
                >
                  <span className="text-[10px] font-mono-tabular text-[#94A3B8] block">Scope Agent</span>
                  {scope ? (
                    <span className="font-bold text-[#38BDF8] font-mono-tabular flex items-center gap-1">
                      <ShieldCheck className="w-3.5 h-3.5" />
                      {scope.scopeClassificationStatus || 'WITHIN_SCOPE'} (v{scope.scopeVersion || 1})
                    </span>
                  ) : (
                    <span className="text-[#64748B]">Open 7-Tab Agent →</span>
                  )}
                </button>

                <button
                  type="button"
                  onClick={() => setActiveStudentView('kanban')}
                  className="text-left p-2.5 rounded-xl bg-white/[0.02] hover:bg-white/[0.05] border border-white/[0.05]"
                >
                  <span className="text-[10px] font-mono-tabular text-[#94A3B8] block">Tasks Breakdown</span>
                  <span className="font-bold text-white font-mono-tabular">
                    {totalTasks} Total ({pendingTasks} Pending • {inProgressTasks} Active • {completedTasks} Done)
                  </span>
                </button>

                <button
                  type="button"
                  onClick={() => setActiveStudentView('milestones')}
                  className="text-left p-2.5 rounded-xl bg-white/[0.02] hover:bg-white/[0.05] border border-white/[0.05]"
                >
                  <span className="text-[10px] font-mono-tabular text-[#94A3B8] block">Milestones</span>
                  <span className="font-bold text-[#14B8A6] font-mono-tabular">
                    {completedMilestones} / {totalMilestones} Completed
                  </span>
                </button>
              </div>
            </div>

            <div className="lg:col-span-4 p-6 rounded-2xl glass-panel flex flex-col justify-between border-white/[0.08]">
              <div className="flex items-center justify-between">
                <span className="text-xs font-semibold text-white">Overall Project Progress</span>
                <Badge variant={progressPercent >= 75 ? 'emerald' : 'glacier'} size="xs">MongoDB Verified</Badge>
              </div>

              <div className="flex items-center justify-center py-3 gap-5">
                <div className="relative w-24 h-24 flex items-center justify-center">
                  <svg className="w-full h-full -rotate-90" viewBox="0 0 100 100">
                    <circle cx="50" cy="50" r="40" className="stroke-white/[0.06]" strokeWidth="8" fill="transparent" />
                    <circle
                      cx="50"
                      cy="50"
                      r="40"
                      className="stroke-[#14B8A6] transition-all duration-700 ease-out"
                      strokeWidth="8"
                      strokeDasharray={251.2}
                      strokeDashoffset={251.2 - (251.2 * progressPercent) / 100}
                      strokeLinecap="round"
                      fill="transparent"
                    />
                  </svg>
                  <div className="absolute flex flex-col items-center justify-center">
                    <span className="text-xl font-bold font-mono-tabular text-[#10B981]">{progressPercent}%</span>
                    <span className="text-[9px] font-mono-tabular text-[#CBD5E1] uppercase">Done</span>
                  </div>
                </div>

                <div className="space-y-1.5 text-xs font-mono-tabular">
                  <div>
                    <span className="text-[10px] text-[#94A3B8] block">Stored Documents</span>
                    <span className="text-white font-semibold">{documents.length} files</span>
                  </div>
                  <div>
                    <span className="text-[10px] text-[#94A3B8] block">Project Duration</span>
                    <span className="text-[#38BDF8] font-semibold">{project?.durationWeeks || 12} Weeks</span>
                  </div>
                </div>
              </div>

              <div className="grid grid-cols-2 gap-2">
                <button
                  onClick={() => setActiveStudentView(hasProject ? 'mentor' : 'discovery')}
                  className="py-2 px-3 rounded-xl bg-[#00F2FE]/10 hover:bg-[#00F2FE]/20 text-[#00F2FE] border border-[#00F2FE]/30 text-xs font-medium flex items-center justify-center gap-1.5"
                >
                  <MessageSquare className="w-3.5 h-3.5" />
                  <span>{hasProject ? 'AI Mentor' : 'New Project'}</span>
                </button>
                <button
                  onClick={() => setActiveStudentView('progress_tracker')}
                  className="py-2 px-3 rounded-xl bg-white/[0.05] hover:bg-white/[0.09] text-white border border-white/[0.1] text-xs font-medium flex items-center justify-center gap-1.5"
                >
                  <TrendingUp className="w-3.5 h-3.5 text-[#14B8A6]" />
                  <span>Progress</span>
                </button>
              </div>
            </div>
          </div>

          {hasProject && (
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
              <div className="glass-panel rounded-2xl p-4 border-white/[0.08] space-y-2.5">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-semibold text-white flex items-center gap-1.5">
                    <FileText className="w-3.5 h-3.5 text-[#38BDF8]" /> Recent Project Documents ({documents.length})
                  </span>
                  <button onClick={() => setActiveStudentView('documents')} className="text-[11px] text-[#38BDF8] hover:underline flex items-center gap-1">
                    Open Library <ArrowRight className="w-3 h-3" />
                  </button>
                </div>
                {documents.length === 0 ? (
                  <p className="text-xs text-[#64748B]">No documents uploaded or generated for this project yet.</p>
                ) : (
                  <div className="space-y-1.5">
                    {documents.slice(0, 4).map((d) => (
                      <div
                        key={d.id}
                        onClick={() => {
                          setSelectedDocument(d);
                          setActiveStudentView('documents');
                        }}
                        className="flex items-center justify-between p-2 rounded-lg bg-white/[0.02] hover:bg-white/[0.05] border border-white/[0.05] text-xs cursor-pointer"
                      >
                        <span className="text-[#F1F5F9] font-medium truncate">{d.name}</span>
                        <span className="text-[10px] font-mono-tabular text-[#94A3B8] shrink-0 ml-2">{d.category}</span>
                      </div>
                    ))}
                  </div>
                )}
              </div>

              <div className="glass-panel rounded-2xl p-4 border-white/[0.08] space-y-2.5">
                <span className="text-xs font-semibold text-white flex items-center gap-1.5">
                  <Activity className="w-3.5 h-3.5 text-emerald-400" /> Recent Project Activity
                </span>
                {recentActivity.length === 0 ? (
                  <p className="text-xs text-[#64748B]">No recent task or agent executions recorded for this project.</p>
                ) : (
                  <div className="space-y-1.5 max-h-36 overflow-y-auto">
                    {recentActivity.slice(0, 5).map((act, idx) => (
                      <div key={act.id || act.log_id || idx} className="flex items-center justify-between text-[11px] p-1.5 rounded bg-black/20">
                        <span className="text-[#CBD5E1] truncate">
                          <strong className="text-white">{act.title || act.task_title}:</strong> {act.details}
                        </span>
                        <span className="text-[10px] font-mono-tabular text-[#64748B] shrink-0 ml-2">
                          {act.timestamp ? new Date(act.timestamp).toLocaleDateString() : ''}
                        </span>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </div>
          )}

          {/* Live AI Token Usage Section */}
          <AiTokenUsagePanel
            compact
            project={project}
            onOpenFullView={() => setActiveStudentView('token_usage')}
          />
        </div>
      )}

      {/* 2. Skill Assessment */}
      {resolvedView === 'skills' && <SkillAssessment />}

      {/* 3. Project Discovery */}
      {resolvedView === 'discovery' && <ProjectDiscoveryWorkspace />}

      {/* 4. Feasibility Analysis Agent */}
      {resolvedView === 'feasibility' && <ProjectBlueprint />}

      {/* 5. Scope Definition Agent (7 Independent Sections) */}
      {resolvedView === 'scope' && <ScopeAgentWorkspace />}

      {/* 6. Technology Stack Agent (Teammate Frontend + Verified Selection) */}
      {resolvedView === 'tech_stack' && <TechStackWorkspace />}

      {/* 7. Milestone & Timeline Planning Agent */}
      {resolvedView === 'milestones' && <MilestonePlannerWorkspace />}

      {/* 8. Kanban Task Board */}
      {resolvedView === 'kanban' && <KanbanBoard />}

      {/* 9. Document Library */}
      {resolvedView === 'documents' && <DocumentManager />}

      {/* 10. Project Reports */}
      {resolvedView === 'reports' && <ReportsWorkspace />}

      {/* 11. AI Token Usage Analytics */}
      {resolvedView === 'token_usage' && <AiTokenUsagePanel project={project} />}

      {/* 12. Conversational Mentor Agent */}
      {resolvedView === 'mentor' && <MentorWorkspace />}

      {/* 13. Progress Tracking Agent */}
      {resolvedView === 'progress_tracker' && <ProgressTrackingWorkspace />}

      {/* 14. Documentation Generation Agent */}
      {resolvedView === 'documentation' && <DocumentationAgentWorkspace />}

      {/* 15. Risk Assessment & Mitigation Agent */}
      {resolvedView === 'risks' && <RiskAssessmentWorkspace />}
    </div>
  );
};
