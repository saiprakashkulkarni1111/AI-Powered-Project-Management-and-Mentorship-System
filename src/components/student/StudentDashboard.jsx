import React, { useMemo } from 'react';
import { motion } from 'framer-motion';
import { useApp } from '../../context/AppContext';
import { KanbanBoard } from './KanbanBoard';
import { DocumentManager } from './DocumentManager';
import { ProjectBlueprint } from './ProjectBlueprint';
import { SkillAssessment } from './SkillAssessment';
import { ProjectDiscoveryWorkspace } from './ProjectDiscoveryWorkspace';
import { ScopeAgentWorkspace } from './ScopeAgentWorkspace';
import { TechStackWorkspace } from './TechStackWorkspace';
import { MilestonePlannerWorkspace } from './milestoneAgent/MilestonePlannerWorkspace';
import { AiTokenUsagePanel } from './AiTokenUsagePanel';
import { MentorWorkspace } from './MentorWorkspace';
import { MentorConnectWorkspace } from '../common/MentorConnectWorkspace';
import { ProgressTrackingWorkspace } from './ProgressTrackingWorkspace';
import { DocumentationAgentWorkspace } from './documentationAgent/DocumentationAgentWorkspace';
import { RiskAssessmentWorkspace } from './RiskAssessmentWorkspace';
import {
  FolderGit2,
  ShieldCheck,
  ShieldAlert,
  Compass,
  Cpu,
  CalendarDays,
  Layers,
  FileText,
  FileCheck2,
  Plus,
  User,
  Activity,
  ArrowRight,
  MessageSquare,
  MessageCircle,
  TrendingUp,
  CheckCircle2,
  Sparkles,
  AlertTriangle,
  Clock,
} from 'lucide-react';
import { Badge } from '../common/Badge';
import { AE_EASE } from '../ui/MotionPrimitives';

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
    dashboardSummary,
    progressOverview,
    taskActivityLogs = [],
    activeStudentView,
    setActiveStudentView,
    setCreateTaskModalOpen,
    setSelectedDocument,
  } = useApp();

  // Preserve backward-compatible view keys smoothly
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

  const totalTasks =
    progressOverview?.task_stats?.total ??
    dashboardSummary?.task_counts?.total ??
    tasks.length;
  const pendingTasks =
    progressOverview?.task_stats?.pending ??
    dashboardSummary?.task_counts?.pending ??
    tasks.filter((t) => t.status === 'backlog').length;
  const inProgressTasks =
    progressOverview?.task_stats?.in_progress ??
    dashboardSummary?.task_counts?.in_progress ??
    tasks.filter((t) => t.status === 'in_progress' || t.status === 'in_review').length;
  const completedTasks =
    progressOverview?.task_stats?.completed ??
    dashboardSummary?.task_counts?.completed ??
    tasks.filter((t) => t.status === 'completed').length;
  const overdueTasks = progressOverview?.task_stats?.overdue ?? 0;

  const totalMilestones =
    progressOverview?.milestone_stats?.total ??
    dashboardSummary?.milestone_stats?.total ??
    milestones.length;
  const completedMilestones =
    progressOverview?.milestone_stats?.completed ??
    dashboardSummary?.milestone_stats?.completed ??
    milestones.filter((m) => m.status === 'completed').length;

  // Canonical progress metric: matches Progress Tracker & Faculty Dashboard
  const taskCompletionPct =
    progressOverview?.overall_completion_pct ??
    dashboardSummary?.task_counts?.completion_pct ??
    (totalTasks > 0 ? Math.round((completedTasks / totalTasks) * 1000) / 10 : 0);
  const milestoneCompletionPct =
    progressOverview?.milestone_stats?.completion_pct ??
    dashboardSummary?.milestone_stats?.completion_pct ??
    (totalMilestones > 0 ? Math.round((completedMilestones / totalMilestones) * 1000) / 10 : 0);
  const milestoneAvgProgress =
    dashboardSummary?.milestone_stats?.avg_progress ??
    dashboardSummary?.milestone_stats?.progress ??
    (milestones.length > 0
      ? Math.round(milestones.reduce((acc, m) => acc + (m.progress || 0), 0) / milestones.length)
      : null);
  const progressPercent =
    totalTasks > 0
      ? taskCompletionPct
      : dashboardSummary?.overall_completion_pct ?? milestoneCompletionPct;
  const healthScore = progressOverview?.health?.score ?? null;
  const healthBand = progressOverview?.health?.band || progressOverview?.health?.status || null;
  const scheduleStatus = progressOverview?.health?.status || null;

  const feas = projectBlueprint?.feasibility;
  const scope = projectBlueprint?.scope;
  const recentActivity = dashboardSummary?.recent_activity || taskActivityLogs || [];

  const getFeasibilityTextColor = (verdict, score) => {
    const v = String(verdict || '').toLowerCase();
    if (v === 'not_feasible' || (typeof score === 'number' && score < 5)) return 'text-[#F43F5E]';
    if (v === 'too_vague') return 'text-[#38BDF8]';
    if (v === 'feasible_with_changes' || (typeof score === 'number' && score < 7.5)) return 'text-amber-400';
    return 'text-emerald-400';
  };

  const getPipelineBadgeVariant = (status) => {
    const s = String(status || '').toLowerCase();
    if (s === 'completed') return 'emerald';
    if (s === 'paused_not_feasible' || s === 'failed') return 'coral';
    if (s === 'awaiting_clarification' || s === 'awaiting_confirmation') return 'cyan';
    return 'amber';
  };

  const wfStatus = activeWorkflow?.workflow_status
    ? activeWorkflow.workflow_status.replace(/_/g, ' ').toUpperCase()
    : feas
    ? 'FEASIBILITY COMPLETED'
    : 'NOT STARTED';

  // Interactive Project Journey stages computed strictly from real project state
  const journeyStages = useMemo(() => {
    const feasVerdict = String(feas?.verdict || '').toLowerCase();
    const feasState = !feas
      ? hasProject
        ? 'ready'
        : 'locked'
      : feasVerdict === 'not_feasible'
      ? 'paused'
      : feasVerdict === 'feasible_with_changes'
      ? 'attention'
      : 'done';
    const hasTech =
      Array.isArray(project?.selected_technologies) && project.selected_technologies.length > 0;
    return [
      { id: 'discovery', label: 'Discover', icon: FolderGit2, state: hasProject ? 'done' : 'ready' },
      { id: 'feasibility', label: 'Feasibility', icon: ShieldCheck, state: feasState },
      { id: 'scope', label: 'Scope', icon: Compass, state: scope ? 'done' : feas ? 'ready' : 'pending' },
      { id: 'tech_stack', label: 'Tech Stack', icon: Cpu, state: hasTech ? 'done' : 'ready' },
      { id: 'milestones', label: 'Milestones', icon: CalendarDays, state: totalMilestones > 0 ? (completedMilestones === totalMilestones ? 'done' : 'active') : 'ready' },
      { id: 'kanban', label: 'Execute', icon: Layers, state: totalTasks > 0 ? (completedTasks === totalTasks ? 'done' : 'active') : 'ready' },
      { id: 'documentation', label: 'Document', icon: FileCheck2, state: documents.length > 0 ? 'active' : 'ready' },
    ];
  }, [hasProject, feas, scope, project?.selected_technologies, totalMilestones, completedMilestones, totalTasks, completedTasks, documents.length]);

  // Context-aware next actions derived from real MongoDB state
  const nextActions = useMemo(() => {
    const actions = [];
    if (!hasProject) {
      actions.push({
        id: 'act-discovery',
        title: 'Create your first project',
        desc: 'Initialize your capstone idea in Project Discovery to unlock AI agents.',
        view: 'discovery',
        icon: FolderGit2,
        tone: 'cyan',
      });
    } else if (!feas) {
      actions.push({
        id: 'act-feas',
        title: 'Run Feasibility Analysis',
        desc: 'Evaluate idea viability, skills, timeline, and blockers before planning.',
        view: 'feasibility',
        icon: ShieldCheck,
        tone: 'amber',
      });
    } else if (String(feas.verdict || '').toLowerCase() === 'not_feasible') {
      actions.push({
        id: 'act-revise',
        title: 'Revise feasibility blockers',
        desc: 'Your current idea scored Not Feasible — refine scope and re-analyze to unpause the pipeline.',
        view: 'feasibility',
        icon: AlertTriangle,
        tone: 'coral',
      });
    }
    if (hasProject && !scope && feas && String(feas.verdict || '').toLowerCase() !== 'not_feasible') {
      actions.push({
        id: 'act-scope',
        title: 'Define academic scope',
        desc: 'Generate your 7-section scope boundaries and deliverables.',
        view: 'scope',
        icon: Compass,
        tone: 'cyan',
      });
    }
    if (hasProject && overdueTasks > 0) {
      actions.push({
        id: 'act-overdue',
        title: `Review ${overdueTasks} overdue task(s)`,
        desc: 'Inspect schedule impact and propose timeline recovery if needed.',
        view: 'progress_tracker',
        icon: Clock,
        tone: 'amber',
      });
    } else if (hasProject && totalTasks === 0) {
      actions.push({
        id: 'act-tasks',
        title: 'Break down execution tasks',
        desc: 'Add tasks on your Kanban board or plan milestones to begin tracking.',
        view: 'milestones',
        icon: CalendarDays,
        tone: 'emerald',
      });
    }
    if (hasProject) {
      actions.push({
        id: 'act-connect',
        title: 'Collaborate in Mentor Connect',
        desc: 'Share PDF drafts securely and review feedback from your assigned advisor.',
        view: 'mentor_connect',
        icon: MessageCircle,
        tone: 'indigo',
      });
    }
    return actions.slice(0, 3);
  }, [hasProject, feas, scope, overdueTasks, totalTasks]);

  const radius = 40;
  const circumference = 2 * Math.PI * radius;
  const dashOffset = circumference - (circumference * Math.min(100, Math.max(0, progressPercent))) / 100;

  return (
    <div className="space-y-5">
      {/* Compact Persistent Profile & Active Project Context Bar */}
      <div className="glass-panel rounded-2xl px-4 py-3 sm:px-5 border-white/[0.08] flex flex-col lg:flex-row lg:items-center justify-between gap-3">
        <div className="flex items-center gap-3 min-w-0">
          <div className="w-9 h-9 rounded-xl bg-[#00F2FE]/12 border border-[#00F2FE]/30 flex items-center justify-center text-[#00F2FE] shrink-0">
            <User className="w-4 h-4" />
          </div>
          <div className="min-w-0">
            <div className="flex items-center gap-2 flex-wrap">
              <span className="text-sm font-bold text-white truncate">
                {studentProfile?.name || currentUser?.name || 'Student'}
              </span>
              <Badge variant="glacier" size="xs">
                {studentProfile?.academicLevel || 'Undergraduate'}
              </Badge>
              {(studentProfile?.skills || []).slice(0, 4).map((s) => (
                <span
                  key={s}
                  className="hidden sm:inline-block text-[10px] px-1.5 py-0.5 rounded bg-white/[0.05] text-[#CBD5E1] font-mono-tabular"
                >
                  {s}
                </span>
              ))}
            </div>
            <span className="text-[11px] font-mono-tabular text-[#94A3B8] truncate block">
              {studentProfile?.email || currentUser?.email}
            </span>
          </div>
        </div>

        {/* Project Switcher & Quick Action */}
        <div className="flex items-center gap-2 flex-wrap">
          <FolderGit2 className="w-4 h-4 text-[#38BDF8] shrink-0" />
          <select
            aria-label="Active project switcher"
            value={project?.id || ''}
            onChange={(e) => switchProject(e.target.value)}
            disabled={studentProjects.length === 0}
            className="text-xs px-3 py-1.5 rounded-xl glass-input max-w-[260px]"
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
              type="button"
              onClick={() => setCreateTaskModalOpen(true)}
              className="px-3.5 py-1.5 rounded-xl btn-neon-cyan text-xs flex items-center gap-1.5"
            >
              <Plus className="w-3.5 h-3.5" strokeWidth={2.5} />
              <span>Create Task</span>
            </button>
          )}
        </div>
      </div>

      {/* 1. Mission Control Bento Dashboard Overview */}
      {resolvedView === 'dashboard' && (
        <motion.div
          initial={{ opacity: 0, y: 8 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.25, ease: AE_EASE }}
          className="space-y-5"
        >
          {/* Row 1: Mission Control Hero + Execution Progress Bento */}
          <div className="grid grid-cols-1 xl:grid-cols-12 gap-4">
            {/* Hero Mission Control Card (8 cols) */}
            <div className="xl:col-span-8 p-6 rounded-2xl glass-panel relative overflow-hidden flex flex-col justify-between gap-5">
              <div
                className="absolute -top-24 -right-24 w-64 h-64 rounded-full blur-[90px] pointer-events-none opacity-15"
                style={{ backgroundColor: '#00F2FE' }}
              />
              <div className="relative space-y-3">
                <div className="flex items-center gap-2 flex-wrap">
                  <span className="text-[11px] font-mono-tabular px-2 py-0.5 rounded-md bg-[#38BDF8]/12 text-[#38BDF8] border border-[#38BDF8]/25 font-semibold">
                    {projectCode}
                  </span>
                  <span className="text-xs text-[#94A3B8]">{projectDomain}</span>
                  <Badge variant={getPipelineBadgeVariant(activeWorkflow?.workflow_status)} size="xs">
                    Pipeline: {wfStatus}
                  </Badge>
                  {scheduleStatus && (
                    <Badge
                      variant={
                        scheduleStatus === 'Delayed'
                          ? 'coral'
                          : scheduleStatus === 'At Risk'
                          ? 'amber'
                          : 'emerald'
                      }
                      size="xs"
                    >
                      Schedule: {scheduleStatus}
                    </Badge>
                  )}
                </div>

                <h1 className="text-xl sm:text-2xl font-extrabold text-white tracking-tight">
                  {projectTitle}
                </h1>
                <p className="text-xs text-[#CBD5E1] max-w-2xl leading-relaxed line-clamp-2">
                  {projectDescription}
                </p>
              </div>

              {/* Project Intelligence Cards (4-way split) */}
              <div className="relative grid grid-cols-2 lg:grid-cols-4 gap-3 pt-4 border-t border-white/[0.08] text-xs">
                <button
                  type="button"
                  onClick={() => setActiveStudentView('feasibility')}
                  className="text-left p-3 rounded-xl glass-panel-interactive"
                >
                  <span className="text-[10px] font-mono-tabular text-[#94A3B8] block mb-1">
                    Feasibility (Idea Viability)
                  </span>
                  {feas ? (
                    <span className={`font-bold font-mono-tabular block ${getFeasibilityTextColor(feas.verdict, feas.score)}`}>
                      {feas.score ?? 'N/A'}/10 ({String(feas.verdict || '').replace(/_/g, ' ')})
                    </span>
                  ) : (
                    <span className="text-[#64748B]">Open Agent →</span>
                  )}
                </button>

                <button
                  type="button"
                  onClick={() => setActiveStudentView('scope')}
                  className="text-left p-3 rounded-xl glass-panel-interactive"
                >
                  <span className="text-[10px] font-mono-tabular text-[#94A3B8] block mb-1">
                    Scope Agent
                  </span>
                  {scope ? (
                    <span className="font-bold text-[#38BDF8] font-mono-tabular flex items-center gap-1">
                      <ShieldCheck className="w-3.5 h-3.5 shrink-0" />
                      <span className="truncate">
                        {scope.scopeClassificationStatus || 'WITHIN_SCOPE'} (v{scope.scopeVersion || 1})
                      </span>
                    </span>
                  ) : (
                    <span className="text-[#64748B]">Open Scope →</span>
                  )}
                </button>

                <button
                  type="button"
                  onClick={() => setActiveStudentView('kanban')}
                  className="text-left p-3 rounded-xl glass-panel-interactive"
                >
                  <span className="text-[10px] font-mono-tabular text-[#94A3B8] block mb-1">
                    Tasks Breakdown
                  </span>
                  <span className="font-bold text-white font-mono-tabular block">
                    {completedTasks}/{totalTasks} Done
                  </span>
                  <span className="text-[10px] font-mono-tabular text-[#94A3B8]">
                    {pendingTasks} pending • {inProgressTasks} active
                  </span>
                </button>

                <button
                  type="button"
                  onClick={() => setActiveStudentView('milestones')}
                  className="text-left p-3 rounded-xl glass-panel-interactive"
                >
                  <span className="text-[10px] font-mono-tabular text-[#94A3B8] block mb-1">
                    Milestones
                  </span>
                  <span className="font-bold text-[#14B8A6] font-mono-tabular block">
                    {completedMilestones} / {totalMilestones} ({milestoneCompletionPct}%)
                  </span>
                </button>
              </div>
            </div>

            {/* Execution Progress & Health Ring Card (4 cols) */}
            <div className="xl:col-span-4 p-6 rounded-2xl glass-panel flex flex-col justify-between gap-4">
              <div className="flex items-start justify-between gap-2">
                <div>
                  <span className="text-xs font-bold text-white block">Overall Task Completion</span>
                  <span className="text-[10px] text-[#94A3B8]">
                    Execution progress (matches Progress Tracker)
                  </span>
                </div>
                <Badge variant={progressPercent >= 75 ? 'emerald' : 'glacier'} size="xs">
                  Verified
                </Badge>
              </div>

              <div className="flex items-center justify-center gap-5 py-1">
                <div className="relative w-28 h-28 flex items-center justify-center shrink-0">
                  <svg className="w-full h-full -rotate-90" viewBox="0 0 100 100">
                    <circle cx="50" cy="50" r={radius} className="stroke-white/[0.08]" strokeWidth="8.5" fill="transparent" />
                    <motion.circle
                      cx="50"
                      cy="50"
                      r={radius}
                      className="stroke-[#14B8A6]"
                      strokeWidth="8.5"
                      strokeDasharray={circumference}
                      initial={{ strokeDashoffset: circumference }}
                      animate={{ strokeDashoffset: dashOffset }}
                      transition={{ duration: 0.7, ease: 'easeOut' }}
                      strokeLinecap="round"
                      fill="transparent"
                    />
                  </svg>
                  <div className="absolute flex flex-col items-center justify-center">
                    <span className="text-xl font-extrabold font-mono-tabular text-[#10B981]">
                      {progressPercent}%
                    </span>
                    <span className="text-[9px] font-mono-tabular text-[#94A3B8] uppercase tracking-wider">
                      Tasks
                    </span>
                  </div>
                </div>

                <div className="space-y-1.5 text-xs font-mono-tabular min-w-0">
                  <div>
                    <span className="text-[10px] text-[#94A3B8] block">Milestones Done</span>
                    <span className="text-[#14B8A6] font-semibold">
                      {completedMilestones}/{totalMilestones} ({milestoneCompletionPct}%)
                    </span>
                  </div>
                  {milestoneAvgProgress !== null && totalMilestones > 0 && Math.abs(milestoneAvgProgress - milestoneCompletionPct) >= 1 && (
                    <div>
                      <span className="text-[10px] text-[#94A3B8] block">Phase Avg Progress</span>
                      <span className="text-white font-semibold">{milestoneAvgProgress}%</span>
                    </div>
                  )}
                  {healthScore !== null && (
                    <div>
                      <span className="text-[10px] text-[#94A3B8] block">Execution Health</span>
                      <span className="text-[#38BDF8] font-semibold">
                        {healthScore}/100{healthBand ? ` • ${healthBand}` : ''}
                      </span>
                    </div>
                  )}
                  <div>
                    <span className="text-[10px] text-[#94A3B8] block">Docs • Duration</span>
                    <span className="text-white font-semibold">
                      {documents.length} files • {project?.durationWeeks || 12}w
                    </span>
                  </div>
                </div>
              </div>

              <div className="grid grid-cols-2 gap-2">
                <button
                  type="button"
                  onClick={() => setActiveStudentView(hasProject ? 'mentor' : 'discovery')}
                  className="py-2 px-3 rounded-xl btn-neon-cyan text-xs flex items-center justify-center gap-1.5"
                >
                  <MessageSquare className="w-3.5 h-3.5" />
                  <span>{hasProject ? 'Mentor Studio' : 'New Project'}</span>
                </button>
                <button
                  type="button"
                  onClick={() => setActiveStudentView('progress_tracker')}
                  className="py-2 px-3 rounded-xl bg-white/[0.05] hover:bg-white/[0.09] text-white border border-white/[0.1] text-xs font-semibold flex items-center justify-center gap-1.5 transition-colors"
                >
                  <TrendingUp className="w-3.5 h-3.5 text-[#14B8A6]" />
                  <span>Progress</span>
                </button>
              </div>
            </div>
          </div>

          {/* Row 2: Interactive Project Journey Strip */}
          <div className="glass-panel rounded-2xl p-4 sm:p-5 space-y-3">
            <div className="flex items-center justify-between gap-2 flex-wrap">
              <div className="flex items-center gap-2">
                <Sparkles className="w-4 h-4 text-[#00F2FE]" />
                <h2 className="text-xs font-bold text-white uppercase tracking-wider font-mono-tabular">
                  Interactive Project Journey
                </h2>
              </div>
              <span className="text-[11px] text-[#94A3B8]">
                Click any phase to jump directly into its workspace
              </span>
            </div>

            <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-7 gap-2.5">
              {journeyStages.map((stage, idx) => {
                const SIcon = stage.icon;
                const toneClasses =
                  stage.state === 'done'
                    ? 'bg-emerald-500/10 border-emerald-500/35 text-emerald-400'
                    : stage.state === 'paused'
                    ? 'bg-rose-500/10 border-rose-500/35 text-rose-400'
                    : stage.state === 'attention'
                    ? 'bg-amber-500/10 border-amber-500/35 text-amber-400'
                    : stage.state === 'active'
                    ? 'bg-[#00F2FE]/10 border-[#00F2FE]/40 text-[#00F2FE]'
                    : 'bg-white/[0.03] border-white/[0.08] text-[#94A3B8]';
                const stateLabel =
                  stage.state === 'done'
                    ? 'Complete'
                    : stage.state === 'paused'
                    ? 'Paused'
                    : stage.state === 'attention'
                    ? 'Needs Review'
                    : stage.state === 'active'
                    ? 'In Progress'
                    : 'Ready';

                return (
                  <button
                    key={stage.id}
                    type="button"
                    onClick={() => setActiveStudentView(stage.id)}
                    className={`p-3 rounded-xl border text-left transition-all hover:-translate-y-0.5 ${toneClasses}`}
                  >
                    <div className="flex items-center justify-between mb-1.5">
                      <SIcon className="w-4 h-4" />
                      <span className="text-[9px] font-mono-tabular opacity-75">0{idx + 1}</span>
                    </div>
                    <span className="text-xs font-bold text-white block truncate">{stage.label}</span>
                    <span className="text-[10px] font-mono-tabular flex items-center gap-1 mt-0.5">
                      {stage.state === 'done' && <CheckCircle2 className="w-2.5 h-2.5" />}
                      {stateLabel}
                    </span>
                  </button>
                );
              })}
            </div>
          </div>

          {/* Row 3: Context-Aware Next Actions + Documents + Activity Timeline */}
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
            {/* Next Actions (4 cols) */}
            <div className="lg:col-span-4 glass-panel rounded-2xl p-5 space-y-3">
              <h2 className="text-xs font-bold text-white flex items-center gap-2 uppercase tracking-wider font-mono-tabular">
                <Sparkles className="w-3.5 h-3.5 text-[#00F2FE]" />
                Recommended Next Actions
              </h2>
              <div className="space-y-2">
                {nextActions.map((act) => {
                  const AIcon = act.icon;
                  return (
                    <button
                      key={act.id}
                      type="button"
                      onClick={() => setActiveStudentView(act.view)}
                      className="w-full text-left p-3 rounded-xl glass-panel-interactive flex items-start gap-3 group"
                    >
                      <div
                        className={`w-8 h-8 rounded-lg flex items-center justify-center shrink-0 ${
                          act.tone === 'coral'
                            ? 'bg-rose-500/15 text-rose-400'
                            : act.tone === 'amber'
                            ? 'bg-amber-500/15 text-amber-400'
                            : act.tone === 'emerald'
                            ? 'bg-emerald-500/15 text-emerald-400'
                            : act.tone === 'indigo'
                            ? 'bg-indigo-500/15 text-indigo-400'
                            : 'bg-[#00F2FE]/15 text-[#00F2FE]'
                        }`}
                      >
                        <AIcon className="w-4 h-4" />
                      </div>
                      <div className="min-w-0 flex-1">
                        <div className="flex items-center justify-between gap-2">
                          <span className="text-xs font-bold text-white truncate">{act.title}</span>
                          <ArrowRight className="w-3.5 h-3.5 text-[#94A3B8] group-hover:text-[#00F2FE] shrink-0" />
                        </div>
                        <p className="text-[11px] text-[#94A3B8] mt-0.5 leading-snug">{act.desc}</p>
                      </div>
                    </button>
                  );
                })}
              </div>
            </div>

            {/* Recent Documents (4 cols) */}
            <div className="lg:col-span-4 glass-panel rounded-2xl p-5 space-y-3">
              <div className="flex items-center justify-between">
                <h2 className="text-xs font-bold text-white flex items-center gap-2 uppercase tracking-wider font-mono-tabular">
                  <FileText className="w-3.5 h-3.5 text-[#38BDF8]" />
                  Documents ({documents.length})
                </h2>
                <button
                  type="button"
                  onClick={() => setActiveStudentView('documents')}
                  className="text-[11px] text-[#38BDF8] hover:underline flex items-center gap-1"
                >
                  Open Library <ArrowRight className="w-3 h-3" />
                </button>
              </div>
              {documents.length === 0 ? (
                <p className="text-xs text-[#64748B] py-4">
                  No documents uploaded or generated for this project yet.
                </p>
              ) : (
                <div className="space-y-1.5">
                  {documents.slice(0, 4).map((d) => (
                    <button
                      type="button"
                      key={d.id}
                      onClick={() => {
                        setSelectedDocument(d);
                        setActiveStudentView('documents');
                      }}
                      className="w-full flex items-center justify-between p-2.5 rounded-xl bg-white/[0.03] hover:bg-white/[0.06] border border-white/[0.06] text-xs text-left transition-colors"
                    >
                      <span className="text-white font-medium truncate">{d.name}</span>
                      <span className="text-[10px] font-mono-tabular text-[#94A3B8] shrink-0 ml-2">
                        {d.category}
                      </span>
                    </button>
                  ))}
                </div>
              )}
            </div>

            {/* Activity Timeline (4 cols) */}
            <div className="lg:col-span-4 glass-panel rounded-2xl p-5 space-y-3">
              <h2 className="text-xs font-bold text-white flex items-center gap-2 uppercase tracking-wider font-mono-tabular">
                <Activity className="w-3.5 h-3.5 text-emerald-400" />
                Recent Activity Timeline
              </h2>
              {recentActivity.length === 0 ? (
                <p className="text-xs text-[#64748B] py-4">
                  No recent task or agent executions recorded for this project.
                </p>
              ) : (
                <div className="space-y-2 max-h-52 overflow-y-auto pr-1">
                  {recentActivity.slice(0, 6).map((act, idx) => (
                    <div
                      key={act.id || act.log_id || idx}
                      className="flex items-start gap-2.5 text-[11px] p-2 rounded-xl bg-white/[0.03] border border-white/[0.05]"
                    >
                      <span className="w-1.5 h-1.5 rounded-full bg-emerald-400 mt-1.5 shrink-0" />
                      <div className="min-w-0 flex-1">
                        <span className="text-white font-semibold block truncate">
                          {act.title || act.task_title}
                        </span>
                        <span className="text-[#94A3B8] line-clamp-1">{act.details}</span>
                      </div>
                      <span className="text-[10px] font-mono-tabular text-[#64748B] shrink-0">
                        {act.timestamp ? new Date(act.timestamp).toLocaleDateString() : ''}
                      </span>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>

          {/* Live AI Token Usage Compact Card */}
          <AiTokenUsagePanel
            compact
            project={project}
            onOpenFullView={() => setActiveStudentView('token_usage')}
          />
        </motion.div>
      )}

      {/* Existing Workspaces (100% preserved) */}
      {resolvedView === 'skills' && <SkillAssessment />}
      {resolvedView === 'discovery' && <ProjectDiscoveryWorkspace />}
      {resolvedView === 'feasibility' && <ProjectBlueprint />}
      {resolvedView === 'scope' && <ScopeAgentWorkspace />}
      {resolvedView === 'tech_stack' && <TechStackWorkspace />}
      {resolvedView === 'milestones' && <MilestonePlannerWorkspace />}
      {resolvedView === 'kanban' && <KanbanBoard />}
      {resolvedView === 'documents' && <DocumentManager />}
      {resolvedView === 'token_usage' && <AiTokenUsagePanel project={project} />}
      {resolvedView === 'mentor' && <MentorWorkspace />}
      {resolvedView === 'mentor_connect' && <MentorConnectWorkspace roleOverride="student" />}
      {resolvedView === 'progress_tracker' && <ProgressTrackingWorkspace />}
      {resolvedView === 'documentation' && <DocumentationAgentWorkspace />}
      {resolvedView === 'risks' && <RiskAssessmentWorkspace />}
    </div>
  );
};
