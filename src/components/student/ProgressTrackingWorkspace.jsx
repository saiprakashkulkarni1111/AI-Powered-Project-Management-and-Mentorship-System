import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { motion } from 'framer-motion';
import {
  ResponsiveContainer,
  LineChart,
  Line,
  BarChart,
  Bar,
  PieChart,
  Pie,
  Cell,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
} from 'recharts';
import { useApp } from '../../context/AppContext';
import { progressAgentApi } from '../../services/api';
import { Badge } from '../common/Badge';
import {
  Activity,
  AlertTriangle,
  ArrowUpRight,
  Ban,
  CalendarClock,
  Check,
  CheckCircle2,
  CircleDashed,
  Clock,
  FileCheck2,
  FileText,
  FlaskConical,
  FolderGit2,
  GitBranch,
  History,
  Link2,
  Plus,
  RefreshCw,
  ShieldAlert,
  Sparkles,
  Target,
  TrendingUp,
  Users,
  X,
} from 'lucide-react';

const healthBadgeVariant = (statusOrBand) => {
  const s = String(statusOrBand || '').toLowerCase();
  if (s === 'completed' || s === 'healthy') return 'emerald';
  if (s === 'delayed' || s === 'critical') return 'coral';
  if (s === 'at risk' || s === 'needs attention') return 'amber';
  return 'teal';
};

const ChartTooltip = ({ active, payload, label }) => {
  if (!active || !payload?.length) return null;
  return (
    <div className="rounded-xl bg-[#0B0D14]/95 border border-white/[0.15] px-3 py-2 text-[11px] shadow-xl">
      {label && <p className="font-semibold text-white mb-1">{label}</p>}
      {payload.map((entry) => (
        <div key={entry.name} className="flex items-center justify-between gap-4 text-[#CBD5E1]">
          <span className="flex items-center gap-1.5">
            <span className="w-2 h-2 rounded-full" style={{ backgroundColor: entry.color || '#00F2FE' }} />
            {entry.name}:
          </span>
          <span className="font-mono-tabular font-bold text-white">{entry.value}</span>
        </div>
      ))}
    </div>
  );
};

export const ProgressTrackingWorkspace = () => {
  const { project, progressOverview, refreshDashboardSummary, setActiveStudentView } = useApp();

  const [data, setData] = useState(progressOverview || null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [statusMessage, setStatusMessage] = useState('');

  // Blocker creation form
  const [blockerFormOpen, setBlockerFormOpen] = useState(false);
  const [blockerTitle, setBlockerTitle] = useState('');
  const [blockerDesc, setBlockerDesc] = useState('');
  const [blockerSeverity, setBlockerSeverity] = useState('medium');
  const [blockerTaskId, setBlockerTaskId] = useState('');
  const [submittingBlocker, setSubmittingBlocker] = useState(false);

  // Timeline adjustment controls
  const [proposingAdj, setProposingAdj] = useState(false);
  const [adjBusyId, setAdjBusyId] = useState('');
  const [authorizeExtension, setAuthorizeExtension] = useState({});
  const [generatingReport, setGeneratingReport] = useState(false);

  // What-If Scenario Simulator (read-only)
  const [simTaskId, setSimTaskId] = useState('');
  const [simDelayDays, setSimDelayDays] = useState(5);
  const [simRunning, setSimRunning] = useState(false);
  const [simResult, setSimResult] = useState(null);

  // Dependency Editor
  const [depTaskId, setDepTaskId] = useState('');
  const [depPrereqs, setDepPrereqs] = useState([]);
  const [savingDeps, setSavingDeps] = useState(false);

  // Evidence-backed Task Completion Modal
  const [evidenceTask, setEvidenceTask] = useState(null);
  const [evUrl, setEvUrl] = useState('');
  const [evNotes, setEvNotes] = useState('');
  const [evSummary, setEvSummary] = useState('');
  const [evDocRef, setEvDocRef] = useState('');
  const [savingTaskUpdate, setSavingTaskUpdate] = useState(false);

  // Explicit Groq AI Insights
  const [aiInsights, setAiInsights] = useState(null);
  const [insightsLoading, setInsightsLoading] = useState(false);

  const loadProgress = useCallback(async (orchestrate = false) => {
    if (!project?.id) {
      setData(null);
      return;
    }
    setLoading(true);
    setError('');
    try {
      const res = orchestrate
        ? await progressAgentApi.evaluate(project.id)
        : await progressAgentApi.getOverview(project.id);
      if (res?.success && res.data) {
        setData(res.data);
      }
    } catch (err) {
      setError(err.message || 'Failed to load progress tracking telemetry.');
    } finally {
      setLoading(false);
    }
  }, [project?.id]);

  useEffect(() => {
    if (progressOverview && progressOverview.project_id === project?.id) {
      setData(progressOverview);
    }
  }, [progressOverview, project?.id]);

  useEffect(() => {
    loadProgress(false);
  }, [loadProgress]);

  // Visibility-aware background telemetry refresh (never calls Groq, never writes snapshots)
  useEffect(() => {
    if (!project?.id) return undefined;
    const timer = setInterval(() => {
      if (typeof document !== 'undefined' && document.visibilityState === 'visible') {
        loadProgress(false);
      }
    }, 45000);
    return () => clearInterval(timer);
  }, [project?.id, loadProgress]);

  const incompleteTasks = useMemo(
    () => (data?.tasks || []).filter((t) => t.status !== 'Completed'),
    [data?.tasks]
  );

  useEffect(() => {
    if (incompleteTasks.length > 0 && !simTaskId) {
      setSimTaskId(incompleteTasks[0].id);
    }
    if ((data?.tasks || []).length > 0 && !depTaskId) {
      setDepTaskId(data.tasks[0].id);
      setDepPrereqs(data.tasks[0].dependencies || []);
    }
  }, [incompleteTasks, data?.tasks, simTaskId, depTaskId]);

  const handleReportBlocker = async (e) => {
    e.preventDefault();
    if (!project?.id || !blockerTitle.trim()) return;
    setSubmittingBlocker(true);
    setError('');
    setStatusMessage('');
    try {
      const res = await progressAgentApi.reportBlocker(project.id, {
        title: blockerTitle.trim(),
        description: blockerDesc.trim(),
        severity: blockerSeverity,
        affected_task_id: blockerTaskId || null,
      });
      setBlockerTitle('');
      setBlockerDesc('');
      setBlockerTaskId('');
      setBlockerFormOpen(false);
      setStatusMessage(
        res?.data?.risk_assessment?.available
          ? 'Blocker recorded and Risk Assessment Agent executed.'
          : 'Blocker recorded in MongoDB Atlas.'
      );
      await refreshDashboardSummary(project.id);
      await loadProgress(false);
    } catch (err) {
      setError(err.message || 'Failed to record blocker.');
    } finally {
      setSubmittingBlocker(false);
    }
  };

  const handleResolveBlocker = async (blockerId) => {
    if (!project?.id) return;
    setError('');
    try {
      await progressAgentApi.resolveBlocker(project.id, blockerId, 'Resolved via Progress Tracker');
      setStatusMessage('Blocker resolved and audit trail updated.');
      await refreshDashboardSummary(project.id);
      await loadProgress(false);
    } catch (err) {
      setError(err.message || 'Failed to resolve blocker.');
    }
  };

  const handleProposeTimelineAdjustment = async (customReason = null, extensionDays = null) => {
    if (!project?.id) return;
    setProposingAdj(true);
    setError('');
    setStatusMessage('');
    try {
      const payload = {
        reason: customReason || 'Schedule recovery analysis requested from Progress Tracker',
      };
      if (extensionDays) payload.requested_extension_days = Number(extensionDays);
      const res = await progressAgentApi.proposeTimelineAdjustment(project.id, payload);
      if (res?.success) {
        setStatusMessage('Timeline adjustment proposal generated below. Review Original vs Proposed before approving.');
        await loadProgress(false);
      }
    } catch (err) {
      setError(err.message || 'Failed to propose timeline adjustment.');
    } finally {
      setProposingAdj(false);
    }
  };

  const handleApproveAdjustment = async (adj) => {
    if (!project?.id) return;
    setAdjBusyId(adj.adjustment_id);
    setError('');
    setStatusMessage('');
    try {
      await progressAgentApi.approveTimelineAdjustment(
        project.id,
        adj.adjustment_id,
        Boolean(authorizeExtension[adj.adjustment_id])
      );
      setStatusMessage('Timeline adjustment approved and applied to tasks/milestones.');
      await refreshDashboardSummary(project.id);
      await loadProgress(false);
    } catch (err) {
      setError(err.message || 'Failed to approve timeline adjustment.');
    } finally {
      setAdjBusyId('');
    }
  };

  const handleRejectAdjustment = async (adj) => {
    if (!project?.id) return;
    setAdjBusyId(adj.adjustment_id);
    setError('');
    try {
      await progressAgentApi.rejectTimelineAdjustment(project.id, adj.adjustment_id);
      setStatusMessage('Timeline adjustment proposal rejected.');
      await loadProgress(false);
    } catch (err) {
      setError(err.message || 'Failed to reject timeline adjustment.');
    } finally {
      setAdjBusyId('');
    }
  };

  const handleGenerateWeeklyReport = async () => {
    if (!project?.id) return;
    setGeneratingReport(true);
    setError('');
    try {
      await progressAgentApi.generateReport(project.id, { report_type: 'weekly' });
      setStatusMessage('Weekly progress report generated and saved to MongoDB.');
      await loadProgress(false);
    } catch (err) {
      setError(err.message || 'Failed to generate progress report.');
    } finally {
      setGeneratingReport(false);
    }
  };

  const handleRunSimulation = async (e) => {
    e.preventDefault();
    if (!project?.id || !simTaskId) return;
    setSimRunning(true);
    setError('');
    try {
      const res = await progressAgentApi.simulateDelay(project.id, {
        taskId: simTaskId,
        delayDays: Number(simDelayDays) || 1,
      });
      if (res?.success) {
        setSimResult(res.simulation);
      }
    } catch (err) {
      setError(err.message || 'Failed to run delay simulation.');
    } finally {
      setSimRunning(false);
    }
  };

  const handleSaveDependencies = async (e) => {
    e.preventDefault();
    if (!project?.id || !depTaskId) return;
    setSavingDeps(true);
    setError('');
    setStatusMessage('');
    try {
      const res = await progressAgentApi.updateTaskDependencies(project.id, depTaskId, depPrereqs);
      if (res?.success && res.data) {
        setData(res.data);
        setStatusMessage('Task prerequisite dependencies validated and saved.');
        await refreshDashboardSummary(project.id);
      }
    } catch (err) {
      setError(err.message || 'Dependency validation failed.');
    } finally {
      setSavingDeps(false);
    }
  };

  const handleCompleteWithEvidence = async (e) => {
    e.preventDefault();
    if (!project?.id || !evidenceTask) return;
    setSavingTaskUpdate(true);
    setError('');
    try {
      const hasEv = evUrl.trim() || evNotes.trim() || evSummary.trim() || evDocRef.trim();
      await progressAgentApi.updateTaskStatus(
        project.id,
        evidenceTask.id,
        'Completed',
        'Completed with optional evidence from Progress Center',
        hasEv
          ? {
              repo_or_commit_url: evUrl.trim(),
              testing_notes: evNotes.trim(),
              implementation_summary: evSummary.trim(),
              document_ref: evDocRef.trim(),
            }
          : null
      );
      setEvidenceTask(null);
      setEvUrl('');
      setEvNotes('');
      setEvSummary('');
      setEvDocRef('');
      setStatusMessage(`Task '${evidenceTask.title}' marked Completed and snapshot recorded.`);
      await refreshDashboardSummary(project.id);
      await loadProgress(false);
    } catch (err) {
      setError(err.message || 'Failed to complete task.');
    } finally {
      setSavingTaskUpdate(false);
    }
  };

  const handleGenerateAiInsights = async () => {
    if (!project?.id) return;
    setInsightsLoading(true);
    setError('');
    try {
      const res = await progressAgentApi.generateInsights(project.id);
      if (res?.success) {
        setAiInsights(res.data);
      }
    } catch (err) {
      setError(err.message || 'Failed to generate AI progress insights.');
    } finally {
      setInsightsLoading(false);
    }
  };

  if (!project?.id) {
    return (
      <div className="glass-panel rounded-2xl p-10 text-center border-white/[0.08] space-y-4">
        <FolderGit2 className="w-10 h-10 text-[#00F2FE] mx-auto" />
        <h3 className="text-lg font-bold text-white">No Project Selected</h3>
        <p className="text-xs text-[#94A3B8] max-w-md mx-auto">
          Create or select a project to monitor completion metrics, health score, velocity, team contributions, and schedule simulations.
        </p>
        <button
          type="button"
          onClick={() => setActiveStudentView('discovery')}
          className="px-4 py-2 rounded-xl btn-neon-cyan text-xs"
        >
          Open Project Discovery
        </button>
      </div>
    );
  }

  const pct = data?.overall_completion_pct ?? 0;
  const tStats = data?.task_stats || { total: 0, completed: 0, pending: 0, in_progress: 0, blocked: 0, overdue: 0 };
  const mStats = data?.milestone_stats || { total: 0, completed: 0, delayed: 0, completion_pct: 0 };
  const remainingMilestones = Math.max(0, (mStats.total || 0) - (mStats.completed || 0));
  const health = data?.health || { status: 'On Track', score: 100, band: 'Healthy', factors: [], score_breakdown: [] };
  const forecast = data?.forecast || {};
  const pva = data?.planned_vs_actual || {};
  const viz = data?.visualizations || {};
  const team = data?.team_workload || { has_team_profiles: false, members: [] };
  const depIntel = data?.dependency_intelligence || {};
  const recs = data?.recommendations || [];
  const blockers = data?.blockers || [];
  const adjustments = data?.timeline_adjustments || [];
  const activityFeed = data?.activity_feed || [];
  const reports = data?.progress_reports || [];

  const radius = 44;
  const circumference = 2 * Math.PI * radius;
  const strokeDashoffset = circumference - (circumference * Math.min(100, Math.max(0, pct))) / 100;

  return (
    <motion.div
      initial={{ opacity: 0, y: 10 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.3 }}
      className="space-y-6 pb-8"
    >
      {/* Header Bar */}
      <div className="glass-panel rounded-2xl p-5 border-white/[0.08] flex flex-wrap items-center justify-between gap-4">
        <div>
          <div className="flex items-center gap-2 flex-wrap">
            <h2 className="text-xl font-bold text-white flex items-center gap-2">
              <TrendingUp className="w-5 h-5 text-[#00F2FE]" />
              Project Progress Center
            </h2>
            <Badge variant={healthBadgeVariant(health.band || health.status)} size="sm">
              {health.band || health.status} • {health.score ?? 100}/100
            </Badge>
            <Badge variant={healthBadgeVariant(health.status)} size="xs">
              {health.status}
            </Badge>
            {data?.last_updated_at && (
              <span className="text-[11px] font-mono-tabular text-[#94A3B8]">
                Updated: {new Date(data.last_updated_at).toLocaleString()}
              </span>
            )}
          </div>
          <p className="text-xs text-[#94A3B8] mt-1">
            Deterministic MongoDB analytics for <strong className="text-white">{project.title}</strong> •
            Zero LLM tokens consumed during telemetry evaluation
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => loadProgress(true)}
            disabled={loading}
            className="flex items-center gap-1.5 px-3 py-2 rounded-xl bg-white/[0.06] border border-white/[0.12] text-xs font-semibold text-white hover:bg-white/[0.1] disabled:opacity-50"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} />
            Evaluate &amp; Snapshot
          </button>
          <button
            type="button"
            onClick={() => handleProposeTimelineAdjustment()}
            disabled={proposingAdj}
            className="flex items-center gap-1.5 px-3 py-2 rounded-xl bg-[#00F2FE]/15 border border-[#00F2FE]/30 text-xs font-semibold text-[#00F2FE] hover:bg-[#00F2FE]/25 disabled:opacity-50"
          >
            <CalendarClock className="w-3.5 h-3.5" />
            {proposingAdj ? 'Analyzing...' : 'Propose Timeline'}
          </button>
          <button
            type="button"
            onClick={handleGenerateWeeklyReport}
            disabled={generatingReport}
            className="flex items-center gap-1.5 px-3 py-2 rounded-xl bg-[#10B981] text-[#06070B] text-xs font-bold hover:opacity-90 disabled:opacity-50"
          >
            <FileText className="w-3.5 h-3.5" />
            {generatingReport ? 'Generating...' : 'Weekly Report'}
          </button>
        </div>
      </div>

      {error && (
        <div className="p-3 rounded-xl bg-rose-500/15 border border-rose-500/40 text-xs text-rose-200 flex items-center gap-2">
          <AlertTriangle className="w-4 h-4 shrink-0" />
          <span className="flex-1">{error}</span>
          <button type="button" onClick={() => setError('')} className="text-rose-200 hover:text-white"><X className="w-3.5 h-3.5" /></button>
        </div>
      )}
      {statusMessage && (
        <div className="p-3 rounded-xl bg-emerald-500/15 border border-emerald-500/35 text-xs text-emerald-200 flex items-center gap-2">
          <CheckCircle2 className="w-4 h-4 shrink-0" />
          <span className="flex-1">{statusMessage}</span>
          <button type="button" onClick={() => setStatusMessage('')} className="text-emerald-200 hover:text-white"><X className="w-3.5 h-3.5" /></button>
        </div>
      )}

      {/* Hero Row: Circular Completion + Health Score Formula Breakdown + Overview KPIs */}
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-5">
        {/* Animated Circular Completion Card */}
        <div className="xl:col-span-4 glass-panel rounded-2xl p-5 border-white/[0.08] flex flex-col justify-between gap-4">
          <div className="flex items-center gap-5">
            <div className="relative w-28 h-28 shrink-0 flex items-center justify-center">
              <svg className="w-28 h-28 -rotate-90" viewBox="0 0 104 104">
                <circle cx="52" cy="52" r={radius} stroke="rgba(255,255,255,0.08)" strokeWidth="9" fill="none" />
                <motion.circle
                  cx="52"
                  cy="52"
                  r={radius}
                  stroke="#00F2FE"
                  strokeWidth="9"
                  strokeLinecap="round"
                  fill="none"
                  strokeDasharray={circumference}
                  initial={{ strokeDashoffset: circumference }}
                  animate={{ strokeDashoffset }}
                  transition={{ duration: 0.75, ease: 'easeOut' }}
                />
              </svg>
              <div className="absolute inset-0 flex flex-col items-center justify-center">
                <span className="text-2xl font-bold font-mono-tabular text-white">{pct}%</span>
                <span className="text-[10px] text-[#94A3B8]">Tasks</span>
              </div>
            </div>

            <div className="space-y-1.5 min-w-0">
              <p className="text-[11px] uppercase tracking-wider font-mono-tabular text-[#94A3B8]">Task Execution Summary</p>
              <p className="text-sm font-semibold text-white">
                {tStats.completed} of {tStats.total} Tasks Done ({pct}%)
              </p>
              <p className="text-xs text-[#CBD5E1]">
                Milestones: {mStats.completed} of {mStats.total} Completed ({mStats.completion_pct ?? 0}% • {remainingMilestones} left)
              </p>
              <p className="text-[11px] text-[#38BDF8]">
                Planned Pace: {pva.planned_completion_pct ?? 0}% • Variance:{' '}
                <span className={(pva.variance_pct ?? 0) >= 0 ? 'text-emerald-400' : 'text-amber-400'}>
                  {(pva.variance_pct ?? 0) >= 0 ? '+' : ''}{pva.variance_pct ?? 0}%
                </span>
              </p>
            </div>
          </div>

          <div className="grid grid-cols-3 gap-2 pt-3 border-t border-white/[0.06] text-center">
            <div className="p-2 rounded-xl bg-white/[0.03]">
              <p className="text-[10px] text-[#94A3B8]">Pending</p>
              <p className="text-sm font-bold font-mono-tabular text-white">{tStats.pending}</p>
            </div>
            <div className="p-2 rounded-xl bg-white/[0.03]">
              <p className="text-[10px] text-[#38BDF8]">In Progress</p>
              <p className="text-sm font-bold font-mono-tabular text-[#38BDF8]">{tStats.in_progress}</p>
            </div>
            <div className="p-2 rounded-xl bg-white/[0.03]">
              <p className="text-[10px] text-rose-400">Blocked</p>
              <p className="text-sm font-bold font-mono-tabular text-rose-300">{tStats.blocked}</p>
            </div>
            <div className="p-2 rounded-xl bg-amber-500/10 border border-amber-500/20">
              <p className="text-[10px] text-amber-300">Overdue *</p>
              <p className="text-sm font-bold font-mono-tabular text-amber-200">{tStats.overdue}</p>
            </div>
            <div className="p-2 rounded-xl bg-white/[0.03]">
              <p className="text-[10px] text-emerald-400">MS Done</p>
              <p className="text-sm font-bold font-mono-tabular text-emerald-300">{mStats.completed}</p>
            </div>
            <div className="p-2 rounded-xl bg-white/[0.03]">
              <p className="text-[10px] text-[#94A3B8]">MS Left</p>
              <p className="text-sm font-bold font-mono-tabular text-white">{remainingMilestones}</p>
            </div>
          </div>
          <p className="text-[10px] text-[#64748B]">
            * Overdue is a schedule check that overlaps with In Progress, Pending, or Blocked tasks.
          </p>
        </div>

        {/* Deterministic 0-100 Health Score & Factor Breakdown */}
        <div className="xl:col-span-4 glass-panel rounded-2xl p-5 border-white/[0.08] space-y-3">
          <div className="flex items-start justify-between gap-2">
            <div>
              <h3 className="text-sm font-semibold text-white flex items-center gap-2">
                <Activity className="w-4 h-4 text-[#00F2FE]" /> Project Health Score
              </h3>
              <p className="text-[11px] text-[#94A3B8] mt-0.5">{health.delta_explanation || health.formula_summary}</p>
            </div>
            <div className="text-right shrink-0">
              <span className="text-2xl font-bold font-mono-tabular text-white">{health.score ?? 100}</span>
              <span className="text-xs text-[#94A3B8]">/100</span>
              {typeof health.score_delta === 'number' && health.score_delta !== 0 && (
                <p className={`text-[10px] font-mono-tabular ${health.score_delta > 0 ? 'text-emerald-400' : 'text-rose-400'}`}>
                  {health.score_delta > 0 ? `+${health.score_delta}` : health.score_delta} vs prev
                </p>
              )}
            </div>
          </div>

          <div className="space-y-2">
            {(health.score_breakdown || []).map((f) => (
              <div key={f.key} className="space-y-1">
                <div className="flex items-center justify-between text-[11px]">
                  <span className="text-[#CBD5E1]">{f.label} <span className="text-[#64748B]">({f.weight_pct}%)</span></span>
                  <span className="font-mono-tabular font-semibold text-white">{f.score}/100</span>
                </div>
                <div className="w-full h-1.5 rounded-full bg-white/[0.06] overflow-hidden">
                  <div
                    className={`h-full rounded-full ${f.score >= 80 ? 'bg-[#10B981]' : f.score >= 60 ? 'bg-amber-400' : 'bg-rose-500'}`}
                    style={{ width: `${Math.min(100, Math.max(0, f.score))}%` }}
                  />
                </div>
                <p className="text-[10px] text-[#64748B]">{f.detail}</p>
              </div>
            ))}
          </div>
        </div>

        {/* Predictive Completion & Schedule Intelligence */}
        <div className="xl:col-span-4 glass-panel rounded-2xl p-5 border-white/[0.08] flex flex-col justify-between gap-3">
          <div className="space-y-3">
            <div className="flex items-center justify-between gap-2">
              <h3 className="text-sm font-semibold text-white flex items-center gap-2">
                <Target className="w-4 h-4 text-[#10B981]" /> Completion Forecast
              </h3>
              {forecast.confidence === 'insufficient' || forecast.insufficient_data ? (
                <Badge variant="amber" size="xs">Insufficient Data</Badge>
              ) : forecast.confidence === 'low' || forecast.is_preliminary ? (
                <Badge variant="amber" size="xs">Low Confidence</Badge>
              ) : forecast.confidence === 'medium' ? (
                <Badge variant="glacier" size="xs">Medium Confidence</Badge>
              ) : forecast.confidence === 'high' ? (
                <Badge variant="emerald" size="xs">High Confidence</Badge>
              ) : null}
            </div>

            {forecast.available ? (
              <div className="space-y-2 text-xs">
                <div className="grid grid-cols-2 gap-2">
                  <div className="p-2.5 rounded-xl bg-white/[0.03] border border-white/[0.06]">
                    <span className="text-[10px] text-[#94A3B8] block">Est. Completion</span>
                    <span className="text-sm font-bold font-mono-tabular text-[#00F2FE]">
                      {forecast.estimated_completion_date}
                    </span>
                  </div>
                  <div className="p-2.5 rounded-xl bg-white/[0.03] border border-white/[0.06]">
                    <span className="text-[10px] text-[#94A3B8] block">Target Deadline</span>
                    <span className="text-sm font-bold font-mono-tabular text-white">
                      {forecast.confirmed_deadline || 'Not Set'}
                    </span>
                  </div>
                </div>
                <div className="grid grid-cols-3 gap-2 text-center">
                  <div className="p-2 rounded-lg bg-white/[0.02]">
                    <span className="text-[10px] text-[#94A3B8] block">Weekly Pace</span>
                    <span className="text-xs font-bold font-mono-tabular text-white">
                      {forecast.weekly_velocity_tasks ?? '—'} tasks
                    </span>
                  </div>
                  <div className="p-2 rounded-lg bg-white/[0.02]">
                    <span className="text-[10px] text-[#94A3B8] block">Rem. Duration</span>
                    <span className="text-xs font-bold font-mono-tabular text-white">
                      {forecast.estimated_remaining_days ?? 0}d
                    </span>
                  </div>
                  <div className="p-2 rounded-lg bg-white/[0.02]">
                    <span className="text-[10px] text-[#94A3B8] block">Est. Delay</span>
                    <span className={`text-xs font-bold font-mono-tabular ${(forecast.estimated_delay_days || 0) > 0 ? 'text-rose-400' : 'text-emerald-400'}`}>
                      {forecast.estimated_delay_days !== null && forecast.estimated_delay_days !== undefined ? `${forecast.estimated_delay_days}d` : '—'}
                    </span>
                  </div>
                </div>
                {forecast.confidence_reason && (
                  <p className="text-[10px] text-amber-200/90 bg-amber-500/10 border border-amber-500/20 rounded-lg px-2.5 py-1.5">
                    {forecast.confidence_reason}
                  </p>
                )}
                <p className="text-[11px] text-[#CBD5E1]">{forecast.calculation_explanation}</p>
                {forecast.milestones_at_risk?.length > 0 && (
                  <div className="p-2 rounded-lg bg-amber-500/10 border border-amber-500/25 text-[11px] text-amber-200">
                    <strong>Milestones at Risk:</strong> {forecast.milestones_at_risk.map((m) => m.title).join(', ')}
                  </div>
                )}
              </div>
            ) : (
              <div className="space-y-2.5 text-xs">
                <div className="grid grid-cols-2 gap-2">
                  <div className="p-2.5 rounded-xl bg-white/[0.03] border border-white/[0.06]">
                    <span className="text-[10px] text-[#94A3B8] block">Target Deadline</span>
                    <span className="text-sm font-bold font-mono-tabular text-white">
                      {forecast.confirmed_deadline || 'Not Set'}
                    </span>
                  </div>
                  <div className="p-2.5 rounded-xl bg-white/[0.03] border border-white/[0.06]">
                    <span className="text-[10px] text-[#94A3B8] block">Observation Window</span>
                    <span className="text-sm font-bold font-mono-tabular text-amber-300">
                      {forecast.observed_elapsed_days ?? 0}d / {forecast.min_observation_days ?? 7}d min
                    </span>
                  </div>
                </div>
                <div className="p-3 rounded-xl bg-amber-500/5 border border-dashed border-amber-500/30 text-[#CBD5E1] space-y-1">
                  <p className="font-semibold text-amber-200">Insufficient History for Reliable Forecast</p>
                  <p className="text-[11px] leading-relaxed">{forecast.reason || forecast.calculation_explanation}</p>
                  {(forecast.remaining_tasks > 0 || forecast.remaining_milestones > 0) && (
                    <p className="text-[10px] font-mono-tabular text-[#94A3B8] pt-1">
                      Remaining: {forecast.remaining_tasks ?? 0} task(s) • {forecast.remaining_milestones ?? 0} milestone(s)
                    </p>
                  )}
                </div>
              </div>
            )}
          </div>
          <p className="text-[10px] text-[#64748B]">
            {forecast.note || 'Estimates adjust automatically as tasks complete; not a guaranteed completion date.'}
          </p>
        </div>
      </div>

      {/* Interactive Recharts Visualizations Row 1: Planned vs Actual, Distribution, Weekly Velocity */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
        <div className="lg:col-span-5 glass-panel rounded-2xl p-5 border-white/[0.08] space-y-3">
          <div className="flex items-center justify-between gap-2">
            <div>
              <h3 className="text-sm font-semibold text-white">Actual vs Planned Progress</h3>
              <p className="text-[10px] text-[#94A3B8]">
                Basis: {viz.planned_basis === 'explicit_schedule' ? 'Explicit Project Schedule' : 'Estimated Duration'}
              </p>
            </div>
            <Badge variant="glacier" size="xs">{viz.snapshot_count || 0} snapshots</Badge>
          </div>
          {(viz.planned_vs_actual_series || []).length > 0 ? (
            <div className="h-56">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={viz.planned_vs_actual_series}>
                  <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.06)" />
                  <XAxis dataKey="label" stroke="#94A3B8" fontSize={10} />
                  <YAxis domain={[0, 100]} stroke="#94A3B8" fontSize={10} unit="%" />
                  <Tooltip content={<ChartTooltip />} />
                  <Legend wrapperStyle={{ fontSize: 11 }} />
                  <Line type="monotone" dataKey="planned_pct" name="Planned %" stroke="#94A3B8" strokeDasharray="4 4" strokeWidth={2} dot={false} />
                  <Line type="monotone" dataKey="actual_pct" name="Actual %" stroke="#00F2FE" strokeWidth={2.5} dot={{ r: 3 }} />
                </LineChart>
              </ResponsiveContainer>
            </div>
          ) : (
            <div className="h-56 flex flex-col items-center justify-center rounded-xl border border-dashed border-white/[0.1] p-5 text-center">
              <p className="text-xs font-semibold text-white">Collecting Genuine Progress History</p>
              <p className="text-[11px] text-[#94A3B8] mt-1 max-w-xs">
                No fabricated points shown. Complete tasks or click Evaluate &amp; Snapshot as work progresses to plot your real trajectory.
              </p>
            </div>
          )}
        </div>

        <div className="lg:col-span-3 glass-panel rounded-2xl p-5 border-white/[0.08] space-y-3">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-semibold text-white">Task Status Split</h3>
            {tStats.overdue > 0 && <Badge variant="amber" size="xs">{tStats.overdue} Overdue</Badge>}
          </div>
          {tStats.total > 0 ? (
            <div className="h-56">
              <ResponsiveContainer width="100%" height="100%">
                <PieChart>
                  <Pie
                    data={(viz.task_distribution || []).filter((d) => d.value > 0)}
                    dataKey="value"
                    nameKey="name"
                    cx="50%"
                    cy="48%"
                    innerRadius={45}
                    outerRadius={72}
                    paddingAngle={3}
                  >
                    {(viz.task_distribution || [])
                      .filter((d) => d.value > 0)
                      .map((entry) => (
                        <Cell key={entry.name} fill={entry.color} />
                      ))}
                  </Pie>
                  <Tooltip content={<ChartTooltip />} />
                  <Legend wrapperStyle={{ fontSize: 10 }} />
                </PieChart>
              </ResponsiveContainer>
            </div>
          ) : (
            <div className="h-56 flex items-center justify-center rounded-xl border border-dashed border-white/[0.1] text-xs text-[#94A3B8]">
              No tasks added yet.
            </div>
          )}
        </div>

        <div className="lg:col-span-4 glass-panel rounded-2xl p-5 border-white/[0.08] space-y-3">
          <h3 className="text-sm font-semibold text-white">Weekly Task Completions</h3>
          {(viz.weekly_completions || []).length > 0 ? (
            <div className="h-56">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={viz.weekly_completions}>
                  <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.06)" />
                  <XAxis dataKey="week" stroke="#94A3B8" fontSize={10} />
                  <YAxis stroke="#94A3B8" fontSize={10} allowDecimals={false} />
                  <Tooltip content={<ChartTooltip />} />
                  <Legend wrapperStyle={{ fontSize: 11 }} />
                  <Bar dataKey="total" name="Planned" fill="rgba(148,163,184,0.35)" radius={[4, 4, 0, 0]} />
                  <Bar dataKey="completed" name="Completed" fill="#10B981" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          ) : (
            <div className="h-56 flex items-center justify-center rounded-xl border border-dashed border-white/[0.1] p-4 text-center text-xs text-[#94A3B8]">
              Assign week numbers or due/completion dates to tasks to visualize weekly output.
            </div>
          )}
        </div>
      </div>

      {/* Row 2: Health Score Trend, Progress Velocity Trend, Upcoming Deadlines & Overdue Tasks */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
        <div className="lg:col-span-4 glass-panel rounded-2xl p-5 border-white/[0.08] space-y-3">
          <h3 className="text-sm font-semibold text-white">Project Health Trend</h3>
          {(viz.health_trend || []).length >= 2 ? (
            <div className="h-44">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={viz.health_trend}>
                  <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.06)" />
                  <XAxis dataKey="label" stroke="#94A3B8" fontSize={10} />
                  <YAxis domain={[0, 100]} stroke="#94A3B8" fontSize={10} />
                  <Tooltip content={<ChartTooltip />} />
                  <Line type="monotone" dataKey="health_score" name="Health Score" stroke="#10B981" strokeWidth={2} />
                </LineChart>
              </ResponsiveContainer>
            </div>
          ) : (
            <div className="h-44 flex flex-col items-center justify-center rounded-xl border border-dashed border-white/[0.1] p-4 text-center text-xs text-[#94A3B8]">
              Health trend requires at least 2 saved snapshots. Updates automatically as tasks or blockers change.
            </div>
          )}
        </div>

        <div className="lg:col-span-4 glass-panel rounded-2xl p-5 border-white/[0.08] space-y-3">
          <h3 className="text-sm font-semibold text-white">Progress Velocity Trend</h3>
          {(viz.velocity_trend || []).length >= 2 ? (
            <div className="h-44">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={viz.velocity_trend}>
                  <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.06)" />
                  <XAxis dataKey="label" stroke="#94A3B8" fontSize={10} />
                  <YAxis stroke="#94A3B8" fontSize={10} />
                  <Tooltip content={<ChartTooltip />} />
                  <Bar dataKey="weekly_tasks" name="Tasks/Week" fill="#38BDF8" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          ) : (
            <div className="h-44 flex flex-col items-center justify-center rounded-xl border border-dashed border-white/[0.1] p-4 text-center text-xs text-[#94A3B8]">
              Velocity history populates from genuine snapshots as tasks are completed.
            </div>
          )}
        </div>

        <div className="lg:col-span-4 glass-panel rounded-2xl p-5 border-white/[0.08] space-y-3">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-semibold text-white flex items-center gap-2">
              <Clock className="w-4 h-4 text-amber-400" /> Deadlines &amp; Overdue Watch
            </h3>
            <span className="text-[11px] font-mono-tabular text-[#94A3B8]">
              {(viz.overdue_tasks_list || []).length} late • {(viz.upcoming_deadlines || []).length} due
            </span>
          </div>
          <div className="space-y-2 max-h-44 overflow-y-auto pr-1">
            {(viz.overdue_tasks_list || []).map((t) => (
              <div key={t.id} className="p-2 rounded-lg bg-rose-500/10 border border-rose-500/25 flex items-center justify-between gap-2 text-xs">
                <div className="min-w-0">
                  <p className="font-semibold text-rose-200 truncate">{t.title}</p>
                  <p className="text-[10px] text-rose-300/80">{t.days_overdue}d overdue • Due {t.due_date}</p>
                </div>
                <button
                  type="button"
                  onClick={() => setEvidenceTask(t)}
                  className="px-2 py-1 rounded bg-emerald-500/20 text-emerald-200 text-[10px] shrink-0 hover:bg-emerald-500/30"
                >
                  Complete
                </button>
              </div>
            ))}
            {(viz.upcoming_deadlines || []).slice(0, 5).map((t) => (
              <div key={t.id} className="p-2 rounded-lg bg-white/[0.03] border border-white/[0.06] flex items-center justify-between gap-2 text-xs">
                <div className="min-w-0">
                  <p className="font-medium text-white truncate">{t.title}</p>
                  <p className="text-[10px] text-[#94A3B8]">Due {t.due_date} ({t.days_remaining}d left)</p>
                </div>
                <button
                  type="button"
                  onClick={() => setEvidenceTask(t)}
                  className="px-2 py-1 rounded bg-white/[0.06] text-[#CBD5E1] text-[10px] shrink-0 hover:text-white"
                >
                  Complete
                </button>
              </div>
            ))}
            {(viz.overdue_tasks_list || []).length === 0 && (viz.upcoming_deadlines || []).length === 0 && (
              <p className="text-xs text-[#64748B] py-8 text-center">No overdue or upcoming dated tasks.</p>
            )}
          </div>
        </div>
      </div>

      {/* Milestones Breakdown & Team Workload / Contribution */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
        <div className="lg:col-span-6 glass-panel rounded-2xl p-5 border-white/[0.08] space-y-3">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-semibold text-white">Milestone Timeline &amp; Progress</h3>
            <span className="text-[11px] font-mono-tabular text-[#94A3B8]">{(data?.milestones || []).length} milestones</span>
          </div>
          {(data?.milestones || []).length === 0 ? (
            <p className="text-xs text-[#64748B]">No milestones created yet. Visit Roadmap &amp; Milestones to plan timeline phases.</p>
          ) : (
            <div className="space-y-3 max-h-72 overflow-y-auto pr-1">
              {(data.milestones || []).map((m) => (
                <div key={m.id} className="p-3 rounded-xl bg-white/[0.03] border border-white/[0.06] space-y-1.5">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-xs font-semibold text-white truncate">{m.title}</span>
                    <div className="flex items-center gap-2 shrink-0">
                      <Badge variant={m.status === 'Completed' ? 'emerald' : m.is_overdue ? 'coral' : 'glacier'} size="xs">
                        {m.status}
                      </Badge>
                      <span className="text-xs font-mono-tabular font-bold text-[#00F2FE]">{m.progress_pct}%</span>
                    </div>
                  </div>
                  <div className="w-full h-1.5 rounded-full bg-white/[0.06] overflow-hidden">
                    <div
                      className={`h-full rounded-full ${m.status === 'Completed' ? 'bg-[#10B981]' : m.is_overdue ? 'bg-rose-500' : 'bg-[#00F2FE]'}`}
                      style={{ width: `${Math.min(100, m.progress_pct || 0)}%` }}
                    />
                  </div>
                  <div className="flex justify-between text-[10px] text-[#94A3B8]">
                    <span>{m.completed_tasks}/{m.total_tasks} linked tasks</span>
                    <span>
                      {m.start_date || 'Start'} → {m.deadline || 'No deadline'}
                    </span>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>

        {/* Team Contribution & Workload Dashboard */}
        <div className="lg:col-span-6 glass-panel rounded-2xl p-5 border-white/[0.08] space-y-3">
          <div className="flex items-center justify-between gap-2">
            <div>
              <h3 className="text-sm font-semibold text-white flex items-center gap-2">
                <Users className="w-4 h-4 text-[#00F2FE]" /> Team Contribution &amp; Workload
              </h3>
              <p className="text-[10px] text-[#94A3B8]">
                {team.unassigned_tasks_count > 0 ? `${team.unassigned_tasks_count} unassigned task(s)` : 'All assigned tasks mapped'}
              </p>
            </div>
            <button
              type="button"
              onClick={() => setActiveStudentView('discovery')}
              className="text-[11px] text-[#00F2FE] hover:underline flex items-center gap-1"
            >
              Manage Team <ArrowUpRight className="w-3 h-3" />
            </button>
          </div>

          {team.members?.length > 0 ? (
            <div className="space-y-2.5 max-h-72 overflow-y-auto pr-1">
              {team.members.map((m) => (
                <div key={m.id} className="p-3 rounded-xl bg-white/[0.03] border border-white/[0.06] space-y-1.5">
                  <div className="flex items-center justify-between gap-2">
                    <div>
                      <span className="text-xs font-semibold text-white">{m.name}</span>
                      <span className="text-[10px] text-[#38BDF8] ml-2">{m.role}</span>
                      {!m.is_account_user && (
                        <span className="text-[9px] text-[#64748B] ml-1.5">(Team Profile)</span>
                      )}
                    </div>
                    <div className="text-right text-[11px] font-mono-tabular">
                      <span className="text-[#10B981] font-bold">{m.contribution_pct}% done</span>
                      <span className="text-[#94A3B8] ml-2">{m.workload_pct}% active load</span>
                    </div>
                  </div>
                  <div className="flex flex-wrap gap-2 text-[10px] text-[#CBD5E1]">
                    <span>Assigned: <strong>{m.assigned_tasks}</strong></span>
                    <span className="text-emerald-400">Done: {m.completed_tasks}</span>
                    <span className="text-[#38BDF8]">In Progress: {m.in_progress_tasks}</span>
                    <span className="text-[#94A3B8]">Pending: {m.pending_tasks}</span>
                    {m.overdue_tasks > 0 && <span className="text-rose-400">Overdue: {m.overdue_tasks}</span>}
                  </div>
                  {m.skills?.length > 0 && (
                    <div className="flex flex-wrap gap-1 pt-0.5">
                      {m.skills.slice(0, 6).map((sk) => (
                        <span key={sk} className="px-1.5 py-0.5 rounded bg-white/[0.04] text-[9px] text-[#94A3B8]">
                          {sk}
                        </span>
                      ))}
                    </div>
                  )}
                </div>
              ))}
              <p className="text-[10px] text-[#64748B]">{team.account_note}</p>
            </div>
          ) : (
            <div className="p-6 rounded-xl bg-white/[0.02] border border-dashed border-white/[0.1] text-center space-y-2">
              <p className="text-xs text-[#CBD5E1]">No teammate profiles added yet.</p>
              <button
                type="button"
                onClick={() => setActiveStudentView('discovery')}
                className="px-3 py-1.5 rounded-lg bg-white/[0.06] text-xs text-[#00F2FE] hover:bg-white/[0.1]"
              >
                Add Team Profiles in Project Settings
              </button>
            </div>
          )}
        </div>
      </div>

      {/* Recommendations + Explicit AI Insights & Dependency + What-If Simulator */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
        {/* Recommendations & Explicit AI Insights */}
        <div className="lg:col-span-5 glass-panel rounded-2xl p-5 border-white/[0.08] space-y-4">
          <div className="flex items-center justify-between gap-2">
            <h3 className="text-sm font-semibold text-white flex items-center gap-2">
              <Sparkles className="w-4 h-4 text-[#00F2FE]" /> Intelligent Recommendations
            </h3>
            <button
              type="button"
              onClick={handleGenerateAiInsights}
              disabled={insightsLoading}
              className="px-3 py-1.5 rounded-lg bg-[#00F2FE]/15 border border-[#00F2FE]/35 text-[11px] font-semibold text-[#00F2FE] hover:bg-[#00F2FE]/25 disabled:opacity-50"
            >
              {insightsLoading ? 'Analyzing...' : aiInsights ? 'Refresh AI Insights' : 'Generate AI Insights'}
            </button>
          </div>

          <div className="space-y-2">
            {recs.map((r, i) => (
              <div key={`${r.category}-${i}`} className="p-3 rounded-xl bg-white/[0.03] border border-white/[0.06] space-y-1">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-xs font-semibold text-white">{r.title}</span>
                  <Badge variant={r.priority === 'high' ? 'coral' : r.priority === 'medium' ? 'amber' : 'teal'} size="xs">
                    {r.priority}
                  </Badge>
                </div>
                <p className="text-[11px] text-[#94A3B8]">{r.action}</p>
              </div>
            ))}
          </div>

          {aiInsights?.insights && (
            <div className="p-3.5 rounded-xl bg-[#00F2FE]/10 border border-[#00F2FE]/30 space-y-2 text-xs">
              <div className="flex items-center justify-between">
                <span className="font-semibold text-[#00F2FE]">AI Executive Insight</span>
                <span className="text-[10px] font-mono-tabular text-[#94A3B8]">
                  {aiInsights.model_used} • {aiInsights.token_usage?.total_tokens ?? 0} tokens
                </span>
              </div>
              <p className="text-white">{aiInsights.insights.executive_summary}</p>
              {aiInsights.insights.health_explanation && (
                <p className="text-[11px] text-[#CBD5E1]">{aiInsights.insights.health_explanation}</p>
              )}
              {Array.isArray(aiInsights.insights.priority_actions) && aiInsights.insights.priority_actions.length > 0 && (
                <ul className="list-disc pl-4 space-y-0.5 text-[11px] text-[#CBD5E1]">
                  {aiInsights.insights.priority_actions.map((act, idx) => (
                    <li key={idx}>{act}</li>
                  ))}
                </ul>
              )}
            </div>
          )}
        </div>

        {/* Dependency Intelligence + What-If Delay Simulator */}
        <div className="lg:col-span-7 glass-panel rounded-2xl p-5 border-white/[0.08] space-y-4">
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {/* Task Dependencies */}
            <div className="space-y-3">
              <h3 className="text-sm font-semibold text-white flex items-center gap-2">
                <GitBranch className="w-4 h-4 text-[#38BDF8]" /> Task Dependencies ({depIntel.edge_count || 0})
              </h3>
              {(depIntel.blocking_tasks || []).length > 0 ? (
                <div className="space-y-2 max-h-36 overflow-y-auto pr-1">
                  {depIntel.blocking_tasks.map((b) => (
                    <div key={b.task_id} className="p-2.5 rounded-lg bg-amber-500/10 border border-amber-500/25 text-[11px]">
                      <p className="font-semibold text-amber-200">{b.title}</p>
                      <p className="text-[#CBD5E1] mt-0.5">{b.impact_explanation}</p>
                    </div>
                  ))}
                </div>
              ) : (
                <p className="text-[11px] text-[#94A3B8]">
                  {(depIntel.edge_count || 0) > 0
                    ? 'Dependencies are linked with no delayed prerequisite bottlenecks.'
                    : 'No task dependencies linked yet. Select a task below to connect prerequisites.'}
                </p>
              )}

              {(data?.tasks || []).length >= 2 && (
                <form onSubmit={handleSaveDependencies} className="p-3 rounded-xl bg-white/[0.03] border border-white/[0.06] space-y-2">
                  <span className="text-[11px] font-semibold text-white block">Link Prerequisites</span>
                  <select
                    value={depTaskId}
                    onChange={(e) => {
                      const tid = e.target.value;
                      setDepTaskId(tid);
                      const found = (data?.tasks || []).find((x) => x.id === tid);
                      setDepPrereqs(found?.dependencies || []);
                    }}
                    className="w-full text-xs px-2.5 py-1.5 rounded-lg bg-[#0B0D12] text-white border border-white/[0.12]"
                  >
                    {(data?.tasks || []).map((t) => (
                      <option key={t.id} value={t.id}>{t.title}</option>
                    ))}
                  </select>
                  <select
                    multiple
                    value={depPrereqs}
                    onChange={(e) => setDepPrereqs(Array.from(e.target.selectedOptions, (o) => o.value))}
                    className="w-full h-20 text-xs px-2.5 py-1.5 rounded-lg bg-[#0B0D12] text-white border border-white/[0.12]"
                  >
                    {(data?.tasks || [])
                      .filter((t) => t.id !== depTaskId)
                      .map((t) => (
                        <option key={t.id} value={t.id}>{t.title} ({t.status})</option>
                      ))}
                  </select>
                  <button
                    type="submit"
                    disabled={savingDeps}
                    className="px-3 py-1.5 rounded-lg bg-white/[0.08] text-xs font-semibold text-white hover:bg-white/[0.14]"
                  >
                    {savingDeps ? 'Validating...' : 'Save Dependencies'}
                  </button>
                </form>
              )}
            </div>

            {/* Read-Only What-If Delay Simulator */}
            <div className="space-y-3">
              <div className="flex items-center justify-between">
                <h3 className="text-sm font-semibold text-white flex items-center gap-2">
                  <FlaskConical className="w-4 h-4 text-[#00F2FE]" /> What-If Simulator
                </h3>
                <Badge variant="amber" size="xs">Simulation Only</Badge>
              </div>
              <form onSubmit={handleRunSimulation} className="p-3 rounded-xl bg-white/[0.03] border border-white/[0.06] space-y-2.5">
                <div>
                  <label className="text-[10px] text-[#94A3B8] block mb-1">If this task is delayed...</label>
                  <select
                    value={simTaskId}
                    onChange={(e) => setSimTaskId(e.target.value)}
                    className="w-full text-xs px-2.5 py-1.5 rounded-lg bg-[#0B0D12] text-white border border-white/[0.12]"
                  >
                    {(data?.tasks || []).map((t) => (
                      <option key={t.id} value={t.id}>{t.title} ({t.status})</option>
                    ))}
                  </select>
                </div>
                <div className="flex items-center gap-2">
                  <div className="flex-1">
                    <label className="text-[10px] text-[#94A3B8] block mb-1">Delay (days)</label>
                    <input
                      type="number"
                      min={1}
                      max={180}
                      value={simDelayDays}
                      onChange={(e) => setSimDelayDays(e.target.value)}
                      className="w-full text-xs px-2.5 py-1.5 rounded-lg glass-input text-white"
                    />
                  </div>
                  <button
                    type="submit"
                    disabled={simRunning || !simTaskId}
                    className="mt-4 px-3 py-1.5 rounded-lg bg-[#00F2FE] text-[#06070B] text-xs font-bold hover:opacity-90 disabled:opacity-50"
                  >
                    {simRunning ? 'Simulating...' : 'Simulate'}
                  </button>
                </div>
              </form>

              {simResult && (
                <div className="p-3 rounded-xl bg-[#00F2FE]/10 border border-[#00F2FE]/30 space-y-2 text-xs">
                  <div className="flex items-center justify-between">
                    <span className="font-bold text-[#00F2FE]">Hypothetical Impact (Not Saved)</span>
                    <span className="text-[10px] font-mono-tabular text-white">
                      {simResult.affected_tasks_count} task(s) affected
                    </span>
                  </div>
                  <p className="text-[11px] text-[#CBD5E1]">{simResult.summary}</p>
                  {simResult.exceeds_project_deadline && (
                    <p className="text-[11px] text-rose-300 font-semibold">
                      Warning: Shifts estimated completion past deadline ({simResult.project_deadline}) by {simResult.days_over_project_deadline} day(s).
                    </p>
                  )}
                  <button
                    type="button"
                    onClick={() =>
                      handleProposeTimelineAdjustment(
                        `Simulated ${simResult.hypothetical_delay_days}-day delay on ${simResult.selected_task?.title}`,
                        simResult.days_over_project_deadline > 0 ? simResult.days_over_project_deadline : null
                      )
                    }
                    className="px-2.5 py-1 rounded-lg bg-white/[0.1] text-[11px] text-white hover:bg-white/[0.16]"
                  >
                    Create Real Adjustment Proposal
                  </button>
                </div>
              )}
            </div>
          </div>
        </div>
      </div>

      {/* Blockers & Timeline Adjustments */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <div className="glass-panel rounded-2xl p-5 border-white/[0.08] space-y-3">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-semibold text-white flex items-center gap-2">
              <ShieldAlert className="w-4 h-4 text-rose-400" /> Active Blockers ({blockers.length})
            </h3>
            <button
              type="button"
              onClick={() => setBlockerFormOpen((v) => !v)}
              className="px-2.5 py-1 rounded-lg bg-white/[0.06] border border-white/[0.1] text-[11px] text-white hover:bg-white/[0.1] flex items-center gap-1"
            >
              <Plus className="w-3 h-3" /> Report Blocker
            </button>
          </div>

          {blockerFormOpen && (
            <form onSubmit={handleReportBlocker} className="p-3 rounded-xl bg-white/[0.03] border border-white/[0.08] space-y-2">
              <input
                value={blockerTitle}
                onChange={(e) => setBlockerTitle(e.target.value)}
                required
                placeholder="Blocker title (e.g. Dataset authentication failing)"
                className="w-full text-xs px-3 py-2 rounded-lg glass-input text-white"
              />
              <div className="grid grid-cols-2 gap-2">
                <select
                  value={blockerSeverity}
                  onChange={(e) => setBlockerSeverity(e.target.value)}
                  className="text-xs px-2.5 py-1.5 rounded-lg bg-[#0B0D12] text-white border border-white/[0.12]"
                >
                  <option value="low">Low Severity</option>
                  <option value="medium">Medium Severity</option>
                  <option value="high">High Severity (triggers Risk Check)</option>
                  <option value="critical">Critical Severity (triggers Risk Check)</option>
                </select>
                <select
                  value={blockerTaskId}
                  onChange={(e) => setBlockerTaskId(e.target.value)}
                  className="text-xs px-2.5 py-1.5 rounded-lg bg-[#0B0D12] text-white border border-white/[0.12]"
                >
                  <option value="">Optional linked task</option>
                  {(data?.tasks || []).map((t) => (
                    <option key={t.id} value={t.id}>{t.title}</option>
                  ))}
                </select>
              </div>
              <textarea
                rows={2}
                value={blockerDesc}
                onChange={(e) => setBlockerDesc(e.target.value)}
                placeholder="Describe technical difficulty or bottleneck..."
                className="w-full text-xs px-3 py-2 rounded-lg glass-input text-white"
              />
              <div className="flex justify-end gap-2">
                <button type="button" onClick={() => setBlockerFormOpen(false)} className="text-xs text-[#94A3B8]">Cancel</button>
                <button type="submit" disabled={submittingBlocker} className="px-3 py-1.5 rounded-lg bg-rose-500 text-white text-xs font-bold">
                  {submittingBlocker ? 'Saving...' : 'Save Blocker'}
                </button>
              </div>
            </form>
          )}

          {blockers.length === 0 ? (
            <p className="text-xs text-[#64748B]">No unresolved blockers. Schedule flow is clear.</p>
          ) : (
            <div className="space-y-2 max-h-60 overflow-y-auto pr-1">
              {blockers.map((b) => (
                <div key={b.blocker_id} className="p-3 rounded-xl bg-white/[0.03] border border-white/[0.06] flex items-start justify-between gap-2 text-xs">
                  <div>
                    <div className="flex items-center gap-2">
                      <span className="font-semibold text-white">{b.title}</span>
                      <Badge variant={b.severity === 'critical' || b.severity === 'high' ? 'coral' : 'amber'} size="xs">
                        {b.severity}
                      </Badge>
                    </div>
                    {b.description && <p className="text-[11px] text-[#94A3B8] mt-1">{b.description}</p>}
                  </div>
                  <button
                    type="button"
                    onClick={() => handleResolveBlocker(b.blocker_id)}
                    className="px-2.5 py-1 rounded-lg bg-emerald-500/20 text-emerald-200 text-[11px] shrink-0 hover:bg-emerald-500/30"
                  >
                    Resolve
                  </button>
                </div>
              ))}
            </div>
          )}
        </div>

        {/* Timeline Adjustments */}
        <div className="glass-panel rounded-2xl p-5 border-white/[0.08] space-y-3">
          <h3 className="text-sm font-semibold text-white flex items-center gap-2">
            <CalendarClock className="w-4 h-4 text-[#00F2FE]" /> Timeline Adjustment Proposals ({adjustments.length})
          </h3>
          {adjustments.length === 0 ? (
            <p className="text-xs text-[#64748B]">
              No timeline proposals yet. Click Propose Timeline if tasks fall behind schedule.
            </p>
          ) : (
            <div className="space-y-2.5 max-h-60 overflow-y-auto pr-1">
              {adjustments.map((adj) => {
                const isPending = adj.status === 'pending_approval';
                return (
                  <div key={adj.adjustment_id} className="p-3 rounded-xl bg-white/[0.03] border border-white/[0.08] space-y-2 text-xs">
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-semibold text-white">{adj.reason}</span>
                      <Badge variant={adj.status === 'approved' ? 'emerald' : isPending ? 'amber' : 'slate'} size="xs">
                        {adj.status?.replace('_', ' ')}
                      </Badge>
                    </div>
                    <p className="text-[11px] text-[#94A3B8]">
                      Original Deadline: {adj.original_timeline?.project_deadline || 'N/A'} → Proposed:{' '}
                      <strong className="text-[#00F2FE]">{adj.proposed_timeline?.project_deadline || 'N/A'}</strong>{' '}
                      ({(adj.proposed_timeline?.items || []).length} items adjusted)
                    </p>
                    {isPending && adj.requires_final_deadline_extension && (
                      <label className="flex items-center gap-2 text-[11px] text-amber-200 cursor-pointer">
                        <input
                          type="checkbox"
                          checked={Boolean(authorizeExtension[adj.adjustment_id])}
                          onChange={(e) =>
                            setAuthorizeExtension((prev) => ({ ...prev, [adj.adjustment_id]: e.target.checked }))
                          }
                        />
                        Authorize extending final project deadline
                      </label>
                    )}
                    {isPending && (
                      <div className="flex items-center gap-2 pt-1">
                        <button
                          type="button"
                          disabled={adjBusyId === adj.adjustment_id}
                          onClick={() => handleApproveAdjustment(adj)}
                          className="px-3 py-1 rounded-lg bg-[#10B981] text-[#06070B] text-[11px] font-bold flex items-center gap-1"
                        >
                          <Check className="w-3 h-3" /> Approve &amp; Apply
                        </button>
                        <button
                          type="button"
                          disabled={adjBusyId === adj.adjustment_id}
                          onClick={() => handleRejectAdjustment(adj)}
                          className="px-3 py-1 rounded-lg bg-white/[0.06] text-[#CBD5E1] text-[11px] flex items-center gap-1"
                        >
                          <X className="w-3 h-3" /> Reject
                        </button>
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          )}
        </div>
      </div>

      {/* Chronological Activity Feed & Weekly Progress Reports */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <div className="glass-panel rounded-2xl p-5 border-white/[0.08] space-y-3">
          <h3 className="text-sm font-semibold text-white flex items-center gap-2">
            <History className="w-4 h-4 text-[#38BDF8]" /> Project Activity Feed ({activityFeed.length})
          </h3>
          {activityFeed.length === 0 ? (
            <p className="text-xs text-[#64748B]">No persisted project events yet.</p>
          ) : (
            <div className="space-y-2 max-h-64 overflow-y-auto pr-1">
              {activityFeed.map((ev) => (
                <div key={ev.id} className="p-2.5 rounded-xl bg-white/[0.02] border border-white/[0.06] text-[11px] flex justify-between gap-2">
                  <div className="min-w-0">
                    <span className="font-semibold text-white">{ev.title}</span>
                    <span className="text-[10px] text-[#38BDF8] ml-2">[{ev.type}]</span>
                    <p className="text-[10px] text-[#94A3B8] truncate">{ev.detail}</p>
                  </div>
                  <span className="text-[10px] font-mono-tabular text-[#64748B] shrink-0">
                    {ev.timestamp ? new Date(ev.timestamp).toLocaleDateString() : ''}
                  </span>
                </div>
              ))}
            </div>
          )}
        </div>

        <div className="glass-panel rounded-2xl p-5 border-white/[0.08] space-y-3">
          <h3 className="text-sm font-semibold text-white flex items-center gap-2">
            <FileCheck2 className="w-4 h-4 text-emerald-400" /> Weekly Progress Reports ({reports.length})
          </h3>
          {reports.length === 0 ? (
            <p className="text-xs text-[#64748B]">No structured progress reports generated yet.</p>
          ) : (
            <div className="space-y-2 max-h-64 overflow-y-auto pr-1">
              {reports.map((r) => (
                <div key={r.report_id} className="p-3 rounded-xl bg-white/[0.02] border border-white/[0.06] text-xs space-y-1">
                  <div className="flex items-center justify-between">
                    <span className="font-semibold text-white">{r.report_type?.toUpperCase()} Report — {r.overall_completion_pct}%</span>
                    <Badge variant={healthBadgeVariant(r.project_health)} size="xs">{r.project_health}</Badge>
                  </div>
                  {r.mentor_recommendations?.[0] && (
                    <p className="text-[11px] text-[#CBD5E1]">{r.mentor_recommendations[0]}</p>
                  )}
                  {r.recommended_next_steps?.length > 0 && (
                    <p className="text-[10px] text-[#38BDF8]">Next: {r.recommended_next_steps[0]}</p>
                  )}
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      {/* Optional Evidence-Backed Task Completion Modal */}
      {evidenceTask && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-[#0B0D12]/80 backdrop-blur-md">
          <div className="w-full max-w-md rounded-2xl glass-modal border border-white/[0.14] p-5 space-y-4">
            <div className="flex items-center justify-between">
              <div>
                <span className="text-[10px] font-mono-tabular text-[#00F2FE] uppercase">Complete Task</span>
                <h4 className="text-sm font-bold text-white">{evidenceTask.title}</h4>
              </div>
              <button type="button" onClick={() => setEvidenceTask(null)} className="text-[#94A3B8] hover:text-white">
                <X className="w-4 h-4" />
              </button>
            </div>
            <form onSubmit={handleCompleteWithEvidence} className="space-y-3">
              <div>
                <label className="text-[11px] text-[#94A3B8] block mb-1">
                  Repository / Commit URL (Optional)
                </label>
                <div className="flex items-center gap-2">
                  <Link2 className="w-3.5 h-3.5 text-[#38BDF8] shrink-0" />
                  <input
                    type="url"
                    value={evUrl}
                    onChange={(e) => setEvUrl(e.target.value)}
                    placeholder="https://github.com/..."
                    className="w-full text-xs px-3 py-1.5 rounded-lg glass-input text-white"
                  />
                </div>
              </div>
              <div>
                <label className="text-[11px] text-[#94A3B8] block mb-1">Implementation Summary (Optional)</label>
                <textarea
                  rows={2}
                  value={evSummary}
                  onChange={(e) => setEvSummary(e.target.value)}
                  placeholder="Briefly summarize what was implemented..."
                  className="w-full text-xs px-3 py-1.5 rounded-lg glass-input text-white"
                />
              </div>
              <div>
                <label className="text-[11px] text-[#94A3B8] block mb-1">Testing Notes (Optional)</label>
                <input
                  value={evNotes}
                  onChange={(e) => setEvNotes(e.target.value)}
                  placeholder="Tests verified..."
                  className="w-full text-xs px-3 py-1.5 rounded-lg glass-input text-white"
                />
              </div>
              <div>
                <label className="text-[11px] text-[#94A3B8] block mb-1">Document Reference (Optional)</label>
                <input
                  value={evDocRef}
                  onChange={(e) => setEvDocRef(e.target.value)}
                  placeholder="Document ID or filename"
                  className="w-full text-xs px-3 py-1.5 rounded-lg glass-input text-white"
                />
              </div>
              <div className="flex justify-end gap-2 pt-2">
                <button type="button" onClick={() => setEvidenceTask(null)} className="px-3 py-1.5 text-xs text-[#94A3B8]">
                  Cancel
                </button>
                <button type="submit" disabled={savingTaskUpdate} className="px-4 py-1.5 rounded-xl bg-[#10B981] text-[#06070B] text-xs font-bold">
                  {savingTaskUpdate ? 'Completing...' : 'Confirm Completion'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </motion.div>
  );
};
