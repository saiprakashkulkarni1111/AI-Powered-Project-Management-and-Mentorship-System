import React, { useState, useEffect, useMemo, useCallback } from 'react';
import { useApp } from '../../context/AppContext';
import { riskApi } from '../../services/api';
import { Badge } from '../common/Badge';
import {
  ShieldAlert,
  Sparkles,
  Activity,
  Plus,
  RefreshCw,
  MessageSquare,
  Trash2,
  CheckCircle2,
  AlertTriangle,
  Loader2,
  CheckSquare,
  History,
  X,
  FolderGit2
} from 'lucide-react';

const CATEGORIES = [
  'All',
  'Technical',
  'Security',
  'Schedule',
  'Resource',
  'Architecture',
  'Compliance',
  'Scope',
  'Dependency'
];
const SEVERITIES = ['All', 'Critical', 'High', 'Medium', 'Low'];
const STATUSES = ['All', 'open', 'mitigating', 'resolved'];

const SEVERITY_BADGE = {
  Critical: 'coral',
  High: 'amber',
  Medium: 'glacier',
  Low: 'emerald'
};

export const RiskAssessmentWorkspace = () => {
  const {
    project,
    studentProjects = [],
    switchProject,
    setActiveStudentView,
    setMentorPendingPrompt,
    refreshDashboardSummary
  } = useApp();

  const [risks, setRisks] = useState([]);
  const [summary, setSummary] = useState(null);
  const [monitorReport, setMonitorReport] = useState(null);
  const [loading, setLoading] = useState(false);
  const [scanning, setScanning] = useState(false);
  const [monitoring, setMonitoring] = useState(false);
  const [errorMsg, setErrorMsg] = useState('');
  const [successMsg, setSuccessMsg] = useState('');

  // Filters
  const [scenarioInput, setScenarioInput] = useState('');
  const [catFilter, setCatFilter] = useState('All');
  const [sevFilter, setSevFilter] = useState('All');
  const [statusFilter, setStatusFilter] = useState('All');
  const [searchTerm, setSearchTerm] = useState('');
  const [matrixCellFilter, setMatrixCellFilter] = useState('');

  // Manual risk modal / drawer
  const [showManualForm, setShowManualForm] = useState(false);
  const [manualDraft, setManualDraft] = useState({
    title: '',
    category: 'Technical',
    description: '',
    likelihood: 3,
    impact: 4,
    mitigations: ''
  });
  const [creatingManual, setCreatingManual] = useState(false);

  // Reassess inline state
  const [reassessTargetId, setReassessTargetId] = useState('');
  const [reassessReason, setReassessReason] = useState('');
  const [reassessLikelihood, setReassessLikelihood] = useState('');
  const [reassessImpact, setReassessImpact] = useState('');
  const [reassessingId, setReassessingId] = useState('');

  // Monitor note edit & task confirmation state
  const [noteEditingId, setNoteEditingId] = useState('');
  const [noteDraft, setNoteDraft] = useState('');
  const [pendingTaskConfirm, setPendingTaskConfirm] = useState(null); // { riskId, stepIndex, proposedTask }
  const [historyModalRisk, setHistoryModalRisk] = useState(null);
  const [busyRiskId, setBusyRiskId] = useState('');

  const loadRisks = useCallback(async (targetPid) => {
    if (!targetPid) {
      setRisks([]);
      setSummary(null);
      return;
    }
    setLoading(true);
    setErrorMsg('');
    try {
      const res = await riskApi.listByProject(targetPid);
      if (res?.success) {
        setRisks(res.risks || []);
        setSummary(res.summary || null);
      }
    } catch (err) {
      setErrorMsg(err.message || 'Failed to load project risks.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    setMonitorReport(null);
    setSuccessMsg('');
    setReassessTargetId('');
    setPendingTaskConfirm(null);
    loadRisks(project?.id);
  }, [project?.id, loadRisks]);

  const handleAnalyzeRisks = async (scenario = '') => {
    if (!project?.id) return;
    setScanning(true);
    setErrorMsg('');
    setSuccessMsg('');
    try {
      const res = await riskApi.assessRisks(project.id, scenario);
      setRisks(res.risks || []);
      setSummary(res.summary || null);
      if (scenario) setScenarioInput('');
      const addedCount = (res.added || []).length;
      const mergedCount = (res.updated_duplicates || []).length;
      setSuccessMsg(
        `Risk Assessment complete (${res.engine || 'Groq'}): ${addedCount} new risk(s) added` +
          (mergedCount > 0 ? `, ${mergedCount} existing risk(s) updated without duplicates.` : '.')
      );
    } catch (err) {
      setErrorMsg(err.message || 'Risk assessment failed.');
    } finally {
      setScanning(false);
    }
  };

  const handleMonitorRisks = async () => {
    if (!project?.id) return;
    setMonitoring(true);
    setErrorMsg('');
    try {
      const res = await riskApi.monitorRisks(project.id);
      setMonitorReport(res.report || null);
      setRisks(res.risks || []);
      setSummary(res.summary || null);
    } catch (err) {
      setErrorMsg(err.message || 'Risk monitoring failed.');
    } finally {
      setMonitoring(false);
    }
  };

  const handleCreateManual = async (e) => {
    e.preventDefault();
    if (!project?.id) return;
    setCreatingManual(true);
    setErrorMsg('');
    try {
      const payload = {
        title: manualDraft.title.trim(),
        category: manualDraft.category,
        description: manualDraft.description.trim(),
        likelihood: Number(manualDraft.likelihood),
        impact: Number(manualDraft.impact),
        mitigations: manualDraft.mitigations
          .split('\n')
          .map((s) => s.trim())
          .filter(Boolean)
      };
      await riskApi.createManualRisk(project.id, payload);
      await loadRisks(project.id);
      setManualDraft({ title: '', category: 'Technical', description: '', likelihood: 3, impact: 4, mitigations: '' });
      setShowManualForm(false);
      setSuccessMsg('Custom risk saved and scored deterministically.');
    } catch (err) {
      setErrorMsg(err.message || 'Failed to add manual risk.');
    } finally {
      setCreatingManual(false);
    }
  };

  const handleChecklistToggle = async (riskId, stepIndex, nextDone) => {
    setBusyRiskId(riskId);
    setErrorMsg('');
    try {
      const res = await riskApi.updateChecklist(riskId, stepIndex, nextDone);
      if (res?.risk) {
        setRisks((prev) => prev.map((r) => (r.risk_id === riskId ? res.risk : r)));
      }
      if (res?.summary) setSummary(res.summary);
    } catch (err) {
      setErrorMsg(err.message || 'Failed to update mitigation checklist.');
    } finally {
      setBusyRiskId('');
    }
  };

  const handleStatusChange = async (riskId, nextStatus) => {
    setBusyRiskId(riskId);
    setErrorMsg('');
    try {
      const res = await riskApi.updateRisk(riskId, { status: nextStatus });
      if (res?.risk) {
        setRisks((prev) => prev.map((r) => (r.risk_id === riskId ? res.risk : r)));
      }
      if (res?.summary) setSummary(res.summary);
    } catch (err) {
      setErrorMsg(err.message || 'Failed to update risk status.');
    } finally {
      setBusyRiskId('');
    }
  };

  const handleSaveMonitorNote = async (riskId) => {
    setBusyRiskId(riskId);
    setErrorMsg('');
    try {
      const res = await riskApi.updateRisk(riskId, { monitor_note: noteDraft });
      if (res?.risk) {
        setRisks((prev) => prev.map((r) => (r.risk_id === riskId ? res.risk : r)));
      }
      setNoteEditingId('');
      setNoteDraft('');
    } catch (err) {
      setErrorMsg(err.message || 'Failed to save monitoring note.');
    } finally {
      setBusyRiskId('');
    }
  };

  const handleReassess = async (riskId) => {
    setReassessingId(riskId);
    setErrorMsg('');
    setSuccessMsg('');
    try {
      const payload = {
        reason: reassessReason.trim(),
        ...(reassessLikelihood !== '' ? { likelihood: Number(reassessLikelihood) } : {}),
        ...(reassessImpact !== '' ? { impact: Number(reassessImpact) } : {})
      };
      const res = await riskApi.reassessRisk(riskId, payload);
      if (res?.risk) {
        setRisks((prev) => prev.map((r) => (r.risk_id === riskId ? res.risk : r)));
      }
      if (res?.summary) setSummary(res.summary);
      setReassessTargetId('');
      setReassessReason('');
      setReassessLikelihood('');
      setReassessImpact('');
      setSuccessMsg(`Reassessed risk score to ${res.risk?.score}/25 (${res.risk?.severity}).`);
    } catch (err) {
      setErrorMsg(err.message || 'Failed to reassess risk.');
    } finally {
      setReassessingId('');
    }
  };

  const handleRequestMitigationTask = async (riskId, stepIndex) => {
    setErrorMsg('');
    try {
      const res = await riskApi.createTaskFromMitigation(riskId, { stepIndex, confirmed: false });
      if (res.requires_confirmation) {
        setPendingTaskConfirm({ riskId, stepIndex, proposedTask: res.proposed_task });
      } else if (res.already_created) {
        setSuccessMsg(`Mitigation step is already linked to task ${res.task_id}.`);
      }
    } catch (err) {
      setErrorMsg(err.message || 'Failed to prepare mitigation task.');
    }
  };

  const handleConfirmMitigationTask = async () => {
    if (!pendingTaskConfirm) return;
    const { riskId, stepIndex } = pendingTaskConfirm;
    setBusyRiskId(riskId);
    setErrorMsg('');
    try {
      const res = await riskApi.createTaskFromMitigation(riskId, {
        stepIndex,
        confirmed: true,
        priority: 'P1'
      });
      if (res?.risk) {
        setRisks((prev) => prev.map((r) => (r.risk_id === riskId ? res.risk : r)));
      }
      setPendingTaskConfirm(null);
      await refreshDashboardSummary(project?.id);
      setSuccessMsg(`Created Kanban task "${res.task?.title}" from approved mitigation.`);
    } catch (err) {
      setErrorMsg(err.message || 'Failed to create task from mitigation.');
    } finally {
      setBusyRiskId('');
    }
  };

  const handleDeleteRisk = async (riskId) => {
    setBusyRiskId(riskId);
    setErrorMsg('');
    try {
      const res = await riskApi.deleteRisk(riskId);
      setRisks((prev) => prev.filter((r) => r.risk_id !== riskId));
      if (res?.summary) setSummary(res.summary);
    } catch (err) {
      setErrorMsg(err.message || 'Failed to delete risk.');
    } finally {
      setBusyRiskId('');
    }
  };

  const handleAskMentor = (risk) => {
    setMentorPendingPrompt({
      prompt: `Explain the "${risk.title}" risk (${risk.severity}, Score ${risk.score}/25, Category: ${risk.category}) in my project and suggest concrete mitigation next steps.`,
      autoSend: true
    });
    setActiveStudentView('mentor');
  };

  const filteredRisks = useMemo(() => {
    const q = searchTerm.trim().toLowerCase();
    return risks.filter((r) => {
      if (catFilter !== 'All' && r.category !== catFilter) return false;
      if (sevFilter !== 'All' && r.severity !== sevFilter) return false;
      if (statusFilter !== 'All' && r.status !== statusFilter) return false;
      if (matrixCellFilter && `${r.likelihood}x${r.impact}` !== matrixCellFilter) return false;
      if (q) {
        const hay = `${r.title} ${r.description} ${r.category} ${r.severity}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });
  }, [risks, catFilter, sevFilter, statusFilter, matrixCellFilter, searchTerm]);

  if (!project?.id) {
    return (
      <div className="glass-panel rounded-2xl p-8 text-center space-y-4 border-white/[0.08]">
        <ShieldAlert className="w-10 h-10 text-[#00F2FE] mx-auto" />
        <h3 className="text-lg font-bold text-white">No Project Selected</h3>
        <p className="text-sm text-[#94A3B8] max-w-md mx-auto">
          Select or create a project first to run the Risk Assessment &amp; Mitigation Agent.
        </p>
        <button
          type="button"
          onClick={() => setActiveStudentView('discovery')}
          className="px-4 py-2 rounded-xl bg-[#00F2FE] text-[#0B0D12] text-xs font-bold"
        >
          Go to Project Discovery
        </button>
      </div>
    );
  }

  const stats = summary || {
    total: risks.length,
    critical: risks.filter((r) => r.severity === 'Critical').length,
    high: risks.filter((r) => r.severity === 'High').length,
    medium: risks.filter((r) => r.severity === 'Medium').length,
    low: risks.filter((r) => r.severity === 'Low').length,
    risk_index: 0,
    status_label: 'Healthy',
    matrix_counts: {}
  };

  return (
    <div className="space-y-5">
      {/* Header + Actions */}
      <div className="glass-panel rounded-2xl p-5 border-white/[0.08] flex flex-col lg:flex-row lg:items-center justify-between gap-4">
        <div className="space-y-1">
          <div className="flex items-center gap-2 flex-wrap">
            <ShieldAlert className="w-5 h-5 text-[#F59E0B]" />
            <h2 className="text-lg font-bold text-white">Risk Assessment &amp; Mitigation Agent</h2>
            <Badge
              variant={
                stats.status_label === 'Critical'
                  ? 'coral'
                  : stats.status_label === 'Elevated'
                  ? 'amber'
                  : stats.status_label === 'Watch'
                  ? 'glacier'
                  : 'emerald'
              }
              size="xs"
            >
              Posture: {stats.status_label} ({stats.risk_index}% Index)
            </Badge>
          </div>
          <p className="text-xs text-[#94A3B8]">
            Identifies AI-predicted project risks (distinct from confirmed Progress Tracking blockers), scores Likelihood × Impact deterministically, and tracks mitigations.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {studentProjects.length > 0 && (
            <div className="flex items-center gap-1.5 mr-1">
              <FolderGit2 className="w-4 h-4 text-[#38BDF8]" />
              <select
                aria-label="Risk workspace active project"
                value={project.id}
                onChange={(e) => switchProject(e.target.value)}
                className="text-xs px-2.5 py-1.5 rounded-lg bg-[#0B0D12] text-white border border-white/[0.12]"
              >
                {studentProjects.map((p) => (
                  <option key={p.project_id} value={p.project_id}>
                    {p.project_title}
                  </option>
                ))}
              </select>
            </div>
          )}

          <button
            type="button"
            onClick={() => handleAnalyzeRisks('')}
            disabled={scanning}
            className="px-3.5 py-2 rounded-xl bg-[#00F2FE] hover:bg-[#38BDF8] text-[#06070B] text-xs font-bold flex items-center gap-1.5 disabled:opacity-50"
          >
            {scanning ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Sparkles className="w-3.5 h-3.5" />}
            <span>{scanning ? 'Analyzing Risks...' : 'Analyze Project Risks'}</span>
          </button>

          <button
            type="button"
            onClick={handleMonitorRisks}
            disabled={monitoring}
            className="px-3 py-2 rounded-xl bg-white/[0.06] hover:bg-white/[0.12] text-white border border-white/[0.12] text-xs font-semibold flex items-center gap-1.5 disabled:opacity-50"
          >
            {monitoring ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Activity className="w-3.5 h-3.5 text-[#38BDF8]" />}
            <span>{monitoring ? 'Monitoring...' : 'Monitor Risks'}</span>
          </button>

          <button
            type="button"
            onClick={() => setShowManualForm((v) => !v)}
            className="px-3 py-2 rounded-xl bg-white/[0.04] hover:bg-white/[0.09] text-[#CBD5E1] border border-white/[0.1] text-xs font-medium flex items-center gap-1"
          >
            <Plus className="w-3.5 h-3.5" />
            <span>Add Manual Risk</span>
          </button>
        </div>
      </div>

      {/* KPI Severity Counters */}
      <div className="grid grid-cols-2 sm:grid-cols-5 gap-3">
        {[
          { label: 'Total Risks', value: stats.total, cls: 'text-white', sev: 'All' },
          { label: 'Critical (16–25)', value: stats.critical, cls: 'text-rose-400', sev: 'Critical' },
          { label: 'High (10–15)', value: stats.high, cls: 'text-amber-400', sev: 'High' },
          { label: 'Medium (5–9)', value: stats.medium, cls: 'text-[#38BDF8]', sev: 'Medium' },
          { label: 'Low (1–4)', value: stats.low, cls: 'text-emerald-400', sev: 'Low' }
        ].map((card) => (
          <button
            key={card.label}
            type="button"
            onClick={() => setSevFilter((prev) => (prev === card.sev && card.sev !== 'All' ? 'All' : card.sev))}
            className={`glass-panel rounded-xl p-3.5 text-left border transition-all ${
              sevFilter === card.sev && card.sev !== 'All'
                ? 'border-[#00F2FE]/50 bg-[#00F2FE]/10'
                : 'border-white/[0.08] hover:border-white/[0.16]'
            }`}
          >
            <span className="text-[11px] text-[#94A3B8] block">{card.label}</span>
            <span className={`text-2xl font-bold font-mono-tabular ${card.cls}`}>{card.value ?? 0}</span>
          </button>
        ))}
      </div>

      {errorMsg && (
        <div className="p-3 rounded-xl bg-rose-500/10 border border-rose-500/30 text-xs text-rose-300 flex items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <AlertTriangle className="w-4 h-4 shrink-0" />
            <span>{errorMsg}</span>
          </div>
          <button type="button" onClick={() => setErrorMsg('')} className="text-xs opacity-75 hover:opacity-100">
            <X className="w-3.5 h-3.5" />
          </button>
        </div>
      )}

      {successMsg && (
        <div className="p-3 rounded-xl bg-emerald-500/10 border border-emerald-500/30 text-xs text-emerald-300 flex items-center gap-2">
          <CheckCircle2 className="w-4 h-4 shrink-0" />
          <span>{successMsg}</span>
        </div>
      )}

      {monitorReport && (
        <div className="glass-panel rounded-2xl p-4 border-[#38BDF8]/35 bg-[#38BDF8]/[0.06] space-y-2">
          <div className="flex items-center justify-between">
            <span className="text-xs font-bold text-[#38BDF8]">
              Risk Monitor Summary — {monitorReport.status_label} (Risk Index {monitorReport.risk_index}%)
            </span>
            <button type="button" onClick={() => setMonitorReport(null)} className="text-xs text-[#94A3B8] hover:text-white">
              Dismiss
            </button>
          </div>
          <p className="text-xs text-[#E2E8F0]">{monitorReport.summary}</p>
          {(monitorReport.alerts || []).length > 0 && (
            <ul className="list-disc list-inside text-[11px] text-[#CBD5E1] space-y-0.5">
              {monitorReport.alerts.map((al, i) => (
                <li key={i}>{al}</li>
              ))}
            </ul>
          )}
          {monitorReport.priority_action && (
            <p className="text-[11px] text-amber-300 font-semibold">
              Priority Action: {monitorReport.priority_action}
            </p>
          )}
        </div>
      )}

      {/* Pending Mitigation -> Task Confirmation Banner */}
      {pendingTaskConfirm && (
        <div className="glass-panel rounded-2xl p-4 border-[#00F2FE]/45 bg-[#00F2FE]/[0.08] flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div className="space-y-1 text-xs">
            <span className="font-bold text-[#00F2FE] flex items-center gap-1.5">
              <CheckSquare className="w-4 h-4" /> Confirm Kanban Task Creation
            </span>
            <p className="text-white">
              Create task: <strong>{pendingTaskConfirm.proposed_task?.title}</strong>
            </p>
            <p className="text-[11px] text-[#94A3B8]">{pendingTaskConfirm.proposed_task?.description}</p>
          </div>
          <div className="flex items-center gap-2 shrink-0">
            <button
              type="button"
              onClick={handleConfirmMitigationTask}
              className="px-3 py-1.5 rounded-lg bg-[#10B981] text-[#06070B] text-xs font-bold"
            >
              Confirm &amp; Create Task
            </button>
            <button
              type="button"
              onClick={() => setPendingTaskConfirm(null)}
              className="px-3 py-1.5 rounded-lg bg-white/[0.06] text-xs text-[#CBD5E1]"
            >
              Cancel
            </button>
          </div>
        </div>
      )}

      {/* Manual Risk Form */}
      {showManualForm && (
        <form onSubmit={handleCreateManual} className="glass-panel rounded-2xl p-5 border-white/[0.1] space-y-3">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-bold text-white">Add Custom Project Risk</h3>
            <button type="button" onClick={() => setShowManualForm(false)} className="text-xs text-[#94A3B8] hover:text-white">
              Cancel
            </button>
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
            <input
              type="text"
              required
              placeholder="Risk title"
              value={manualDraft.title}
              onChange={(e) => setManualDraft((d) => ({ ...d, title: e.target.value }))}
              className="sm:col-span-2 text-xs px-3 py-2 rounded-lg glass-input text-white"
            />
            <select
              value={manualDraft.category}
              onChange={(e) => setManualDraft((d) => ({ ...d, category: e.target.value }))}
              className="text-xs px-3 py-2 rounded-lg bg-[#0B0D12] text-white border border-white/[0.12]"
            >
              {CATEGORIES.filter((c) => c !== 'All').map((c) => (
                <option key={c} value={c}>{c}</option>
              ))}
            </select>
          </div>
          <textarea
            rows={2}
            required
            placeholder="Describe potential risk trigger and impact..."
            value={manualDraft.description}
            onChange={(e) => setManualDraft((d) => ({ ...d, description: e.target.value }))}
            className="w-full text-xs px-3 py-2 rounded-lg glass-input text-white"
          />
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
            <div>
              <label className="text-[11px] text-[#94A3B8] block mb-1">Likelihood (1–5)</label>
              <input
                type="number"
                min={1}
                max={5}
                value={manualDraft.likelihood}
                onChange={(e) => setManualDraft((d) => ({ ...d, likelihood: e.target.value }))}
                className="w-full text-xs px-3 py-1.5 rounded-lg glass-input text-white"
              />
            </div>
            <div>
              <label className="text-[11px] text-[#94A3B8] block mb-1">Impact (1–5)</label>
              <input
                type="number"
                min={1}
                max={5}
                value={manualDraft.impact}
                onChange={(e) => setManualDraft((d) => ({ ...d, impact: e.target.value }))}
                className="w-full text-xs px-3 py-1.5 rounded-lg glass-input text-white"
              />
            </div>
            <div className="flex items-end">
              <div className="text-xs font-mono-tabular text-[#CBD5E1] pb-1.5">
                Computed Score: <strong>{Number(manualDraft.likelihood || 1) * Number(manualDraft.impact || 1)}/25</strong>
              </div>
            </div>
          </div>
          <textarea
            rows={2}
            placeholder="Mitigation steps (one per line)..."
            value={manualDraft.mitigations}
            onChange={(e) => setManualDraft((d) => ({ ...d, mitigations: e.target.value }))}
            className="w-full text-xs px-3 py-2 rounded-lg glass-input text-white"
          />
          <button
            type="submit"
            disabled={creatingManual}
            className="px-4 py-2 rounded-xl bg-[#00F2FE] text-[#06070B] text-xs font-bold disabled:opacity-50"
          >
            {creatingManual ? 'Saving...' : 'Save Risk'}
          </button>
        </form>
      )}

      {/* Scenario Scanner + 5x5 Risk Assessment Matrix */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5 items-start">
        <div className="lg:col-span-5 glass-panel rounded-2xl p-4 border-white/[0.08] space-y-3">
          <div className="flex items-center justify-between">
            <h3 className="text-xs font-bold text-white uppercase tracking-wider font-mono-tabular">
              5×5 Risk Assessment Matrix
            </h3>
            {matrixCellFilter && (
              <button
                type="button"
                onClick={() => setMatrixCellFilter('')}
                className="text-[11px] text-[#00F2FE] hover:underline"
              >
                Clear cell ({matrixCellFilter})
              </button>
            )}
          </div>
          <div className="space-y-1">
            {[5, 4, 3, 2, 1].map((lVal) => (
              <div key={lVal} className="grid grid-cols-6 gap-1 items-center text-[10px] font-mono-tabular">
                <span className="text-[#94A3B8] pr-1 text-right">L{lVal}</span>
                {[1, 2, 3, 4, 5].map((iVal) => {
                  const sc = lVal * iVal;
                  const count = stats.matrix_counts?.[`${lVal}x${iVal}`] || 0;
                  const cellKey = `${lVal}x${iVal}`;
                  const active = matrixCellFilter === cellKey;
                  const bg =
                    sc >= 16
                      ? 'bg-rose-500/25 border-rose-500/40 text-rose-200'
                      : sc >= 10
                      ? 'bg-amber-500/20 border-amber-500/35 text-amber-200'
                      : sc >= 5
                      ? 'bg-sky-500/15 border-sky-500/30 text-sky-200'
                      : 'bg-emerald-500/15 border-emerald-500/30 text-emerald-200';
                  return (
                    <button
                      key={cellKey}
                      type="button"
                      onClick={() => setMatrixCellFilter((prev) => (prev === cellKey ? '' : cellKey))}
                      title={`Likelihood ${lVal} × Impact ${iVal} = ${sc} (${count} risk(s))`}
                      className={`h-8 rounded-md border flex flex-col items-center justify-center transition-all ${bg} ${
                        active ? 'ring-2 ring-[#00F2FE]' : 'opacity-85 hover:opacity-100'
                      }`}
                    >
                      <span className="font-bold">{count > 0 ? count : '·'}</span>
                    </button>
                  );
                })}
              </div>
            ))}
            <div className="grid grid-cols-6 gap-1 text-[10px] font-mono-tabular text-[#94A3B8] pt-1 text-center">
              <span></span>
              {[1, 2, 3, 4, 5].map((i) => (
                <span key={i}>I{i}</span>
              ))}
            </div>
          </div>

          <form
            onSubmit={(e) => {
              e.preventDefault();
              if (scenarioInput.trim()) handleAnalyzeRisks(scenarioInput.trim());
            }}
            className="pt-3 border-t border-white/[0.06] space-y-2"
          >
            <label className="text-[11px] font-semibold text-[#CBD5E1] block">
              Assess Specific Feature or Bottleneck Scenario
            </label>
            <div className="flex gap-2">
              <input
                type="text"
                value={scenarioInput}
                onChange={(e) => setScenarioInput(e.target.value)}
                placeholder="e.g. Concurrent file uploads or tight API rate limit"
                className="flex-1 text-xs px-3 py-1.5 rounded-lg glass-input text-white"
              />
              <button
                type="submit"
                disabled={scanning || !scenarioInput.trim()}
                className="px-3 py-1.5 rounded-lg bg-[#00F2FE]/20 hover:bg-[#00F2FE]/30 text-[#00F2FE] border border-[#00F2FE]/35 text-xs font-bold disabled:opacity-50"
              >
                Scan
              </button>
            </div>
          </form>
        </div>

        {/* Filter Bar & Risk Cards */}
        <div className="lg:col-span-7 space-y-4">
          <div className="glass-panel rounded-2xl p-3.5 border-white/[0.08] grid grid-cols-1 sm:grid-cols-4 gap-2.5">
            <input
              type="text"
              value={searchTerm}
              onChange={(e) => setSearchTerm(e.target.value)}
              placeholder="Filter risks..."
              className="text-xs px-3 py-1.5 rounded-lg glass-input text-white"
            />
            <select
              aria-label="Filter by category"
              value={catFilter}
              onChange={(e) => setCatFilter(e.target.value)}
              className="text-xs px-2.5 py-1.5 rounded-lg bg-[#0B0D12] text-white border border-white/[0.12]"
            >
              {CATEGORIES.map((c) => (
                <option key={c} value={c}>Category: {c}</option>
              ))}
            </select>
            <select
              aria-label="Filter by severity"
              value={sevFilter}
              onChange={(e) => setSevFilter(e.target.value)}
              className="text-xs px-2.5 py-1.5 rounded-lg bg-[#0B0D12] text-white border border-white/[0.12]"
            >
              {SEVERITIES.map((s) => (
                <option key={s} value={s}>Severity: {s}</option>
              ))}
            </select>
            <select
              aria-label="Filter by status"
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
              className="text-xs px-2.5 py-1.5 rounded-lg bg-[#0B0D12] text-white border border-white/[0.12]"
            >
              {STATUSES.map((st) => (
                <option key={st} value={st}>Status: {st}</option>
              ))}
            </select>
          </div>

          {loading ? (
            <div className="glass-panel rounded-2xl p-10 text-center text-xs text-[#94A3B8] flex items-center justify-center gap-2">
              <Loader2 className="w-4 h-4 animate-spin text-[#00F2FE]" /> Loading persisted project risks...
            </div>
          ) : filteredRisks.length === 0 ? (
            <div className="glass-panel rounded-2xl p-10 text-center space-y-3 border-white/[0.08]">
              <ShieldAlert className="w-9 h-9 text-[#94A3B8]/50 mx-auto" />
              <p className="text-sm font-semibold text-white">No Risks Match Current View</p>
              <p className="text-xs text-[#94A3B8] max-w-md mx-auto">
                Click &quot;Analyze Project Risks&quot; to identify grounded Technical, Security, Schedule, and Scope risks for this project, or clear your filters.
              </p>
            </div>
          ) : (
            <div className="space-y-3">
              {filteredRisks.map((risk) => {
                const rid = risk.risk_id || risk.id;
                const isBusy = busyRiskId === rid;
                const isReassessOpen = reassessTargetId === rid;
                const isNoteOpen = noteEditingId === rid;

                return (
                  <article key={rid} className="glass-panel rounded-2xl p-4 border-white/[0.08] space-y-3">
                    <div className="flex items-start justify-between gap-2 flex-wrap">
                      <div className="space-y-1">
                        <div className="flex items-center gap-2 flex-wrap">
                          <h4 className="text-sm font-bold text-white">{risk.title}</h4>
                          <Badge variant={SEVERITY_BADGE[risk.severity] || 'slate'} size="xs">
                            {risk.severity} • {risk.score}/25
                          </Badge>
                          <Badge variant="slate" size="xs">{risk.category}</Badge>
                          <Badge variant="cyan" size="xs">
                            {risk.assessment_source === 'student_manual'
                              ? 'Student Logged'
                              : risk.assessment_source === 'progress_triggered'
                              ? 'Progress Triggered'
                              : 'AI Predicted'}
                          </Badge>
                        </div>
                        <span className="text-[10px] font-mono-tabular text-[#94A3B8]">
                          Likelihood {risk.likelihood}/5 × Impact {risk.impact}/5
                          {risk.last_monitored_at ? ` • Monitored ${new Date(risk.last_monitored_at).toLocaleDateString()}` : ''}
                        </span>
                      </div>

                      <div className="flex items-center gap-1.5">
                        <select
                          aria-label={`Status for ${risk.title}`}
                          value={risk.status || 'open'}
                          disabled={isBusy}
                          onChange={(e) => handleStatusChange(rid, e.target.value)}
                          className="text-[11px] px-2 py-1 rounded-lg bg-[#0B0D12] text-white border border-white/[0.12]"
                        >
                          <option value="open">Open</option>
                          <option value="mitigating">Mitigating</option>
                          <option value="resolved">Resolved</option>
                        </select>
                        <button
                          type="button"
                          onClick={() => handleDeleteRisk(rid)}
                          disabled={isBusy}
                          title="Delete Risk"
                          className="p-1.5 rounded-lg bg-white/[0.04] hover:bg-rose-500/20 text-[#94A3B8] hover:text-rose-400 border border-white/[0.08]"
                        >
                          <Trash2 className="w-3.5 h-3.5" />
                        </button>
                      </div>
                    </div>

                    <p className="text-xs text-[#CBD5E1] leading-relaxed">{risk.description}</p>

                    {risk.monitor_note && (
                      <div className="p-2.5 rounded-lg bg-amber-500/[0.08] border border-amber-500/25 text-[11px] text-amber-200">
                        <strong>Monitoring Note:</strong> {risk.monitor_note}
                      </div>
                    )}

                    {/* Mitigation Checklist */}
                    <div className="space-y-1.5">
                      <span className="text-[10px] font-mono-tabular text-[#94A3B8] uppercase">
                        Mitigation Checklist
                      </span>
                      {(risk.mitigations || []).map((step, idx) => (
                        <div
                          key={step.step_id || idx}
                          className="flex items-center justify-between gap-2 p-2 rounded-lg bg-white/[0.02] border border-white/[0.05] text-xs"
                        >
                          <label className="flex items-center gap-2 cursor-pointer flex-1 min-w-0">
                            <input
                              type="checkbox"
                              checked={Boolean(step.done)}
                              disabled={isBusy}
                              onChange={(e) => handleChecklistToggle(rid, idx, e.target.checked)}
                              className="rounded border-white/20 bg-black/40 text-[#00F2FE]"
                            />
                            <span className={step.done ? 'line-through text-[#64748B]' : 'text-[#E2E8F0]'}>
                              {step.text}
                            </span>
                          </label>

                          {step.linked_task_id ? (
                            <span className="text-[10px] font-mono-tabular text-emerald-400 shrink-0">
                              Task {step.linked_task_id}
                            </span>
                          ) : (
                            <button
                              type="button"
                              onClick={() => handleRequestMitigationTask(rid, idx)}
                              className="px-2 py-0.5 rounded bg-white/[0.05] hover:bg-[#00F2FE]/15 text-[10px] text-[#38BDF8] border border-white/[0.08] shrink-0"
                            >
                              + Convert to Task
                            </button>
                          )}
                        </div>
                      ))}
                    </div>

                    {/* Inline Reassess or Monitor Note Editors */}
                    {isReassessOpen && (
                      <div className="p-3 rounded-xl bg-black/35 border border-[#00F2FE]/30 space-y-2 text-xs">
                        <span className="font-semibold text-[#00F2FE] block">Reassess Risk</span>
                        <input
                          type="text"
                          value={reassessReason}
                          onChange={(e) => setReassessReason(e.target.value)}
                          placeholder="Reason / new evidence (optional for AI reassessment)"
                          className="w-full px-3 py-1.5 rounded-lg glass-input text-white"
                        />
                        <div className="grid grid-cols-2 gap-2">
                          <input
                            type="number"
                            min={1}
                            max={5}
                            value={reassessLikelihood}
                            onChange={(e) => setReassessLikelihood(e.target.value)}
                            placeholder={`Override Likelihood (current ${risk.likelihood})`}
                            className="px-2.5 py-1.5 rounded-lg glass-input text-white"
                          />
                          <input
                            type="number"
                            min={1}
                            max={5}
                            value={reassessImpact}
                            onChange={(e) => setReassessImpact(e.target.value)}
                            placeholder={`Override Impact (current ${risk.impact})`}
                            className="px-2.5 py-1.5 rounded-lg glass-input text-white"
                          />
                        </div>
                        <div className="flex items-center gap-2">
                          <button
                            type="button"
                            disabled={reassessingId === rid}
                            onClick={() => handleReassess(rid)}
                            className="px-3 py-1 rounded-lg bg-[#00F2FE] text-[#06070B] font-bold flex items-center gap-1"
                          >
                            {reassessingId === rid ? <Loader2 className="w-3 h-3 animate-spin" /> : <RefreshCw className="w-3 h-3" />}
                            <span>Confirm Reassessment</span>
                          </button>
                          <button
                            type="button"
                            onClick={() => setReassessTargetId('')}
                            className="px-2.5 py-1 rounded-lg bg-white/[0.06] text-[#CBD5E1]"
                          >
                            Cancel
                          </button>
                        </div>
                      </div>
                    )}

                    {isNoteOpen && (
                      <div className="p-3 rounded-xl bg-black/35 border border-white/[0.12] space-y-2 text-xs">
                        <input
                          type="text"
                          value={noteDraft}
                          onChange={(e) => setNoteDraft(e.target.value)}
                          placeholder="Add risk monitoring note..."
                          className="w-full px-3 py-1.5 rounded-lg glass-input text-white"
                        />
                        <div className="flex items-center gap-2">
                          <button
                            type="button"
                            onClick={() => handleSaveMonitorNote(rid)}
                            className="px-3 py-1 rounded-lg bg-[#10B981] text-[#06070B] font-bold"
                          >
                            Save Note
                          </button>
                          <button
                            type="button"
                            onClick={() => setNoteEditingId('')}
                            className="px-2.5 py-1 rounded-lg bg-white/[0.06] text-[#CBD5E1]"
                          >
                            Cancel
                          </button>
                        </div>
                      </div>
                    )}

                    {/* Action Footer */}
                    <div className="flex items-center justify-between gap-2 pt-2 border-t border-white/[0.06] flex-wrap">
                      <div className="flex items-center gap-2 flex-wrap">
                        <button
                          type="button"
                          onClick={() => {
                            setReassessTargetId(isReassessOpen ? '' : rid);
                            setReassessLikelihood('');
                            setReassessImpact('');
                            setReassessReason('');
                          }}
                          className="px-2.5 py-1 rounded-lg bg-white/[0.04] hover:bg-white/[0.09] text-[11px] text-[#CBD5E1] border border-white/[0.08] flex items-center gap-1"
                        >
                          <RefreshCw className="w-3 h-3" /> Reassess Risk
                        </button>
                        <button
                          type="button"
                          onClick={() => {
                            setNoteEditingId(isNoteOpen ? '' : rid);
                            setNoteDraft(risk.monitor_note || '');
                          }}
                          className="px-2.5 py-1 rounded-lg bg-white/[0.04] hover:bg-white/[0.09] text-[11px] text-[#CBD5E1] border border-white/[0.08]"
                        >
                          Monitoring Note
                        </button>
                        {(risk.history || []).length > 0 && (
                          <button
                            type="button"
                            onClick={() => setHistoryModalRisk(risk)}
                            className="px-2.5 py-1 rounded-lg bg-white/[0.04] hover:bg-white/[0.09] text-[11px] text-[#94A3B8] border border-white/[0.08] flex items-center gap-1"
                          >
                            <History className="w-3 h-3" /> History ({risk.history.length})
                          </button>
                        )}
                      </div>

                      <button
                        type="button"
                        onClick={() => handleAskMentor(risk)}
                        className="px-3 py-1.5 rounded-lg bg-[#00F2FE]/15 hover:bg-[#00F2FE]/25 text-[#00F2FE] border border-[#00F2FE]/35 text-xs font-semibold flex items-center gap-1.5"
                      >
                        <MessageSquare className="w-3.5 h-3.5" />
                        <span>Ask Mentor</span>
                      </button>
                    </div>
                  </article>
                );
              })}
            </div>
          )}
        </div>
      </div>

      {/* Risk History Modal */}
      {historyModalRisk && (
        <div className="fixed inset-0 z-50 bg-black/70 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="glass-panel rounded-2xl max-w-lg w-full p-5 border border-white/[0.15] space-y-3 max-h-[80vh] overflow-y-auto">
            <div className="flex items-center justify-between">
              <h4 className="text-sm font-bold text-white">Risk History: {historyModalRisk.title}</h4>
              <button type="button" onClick={() => setHistoryModalRisk(null)} className="text-[#94A3B8] hover:text-white">
                <X className="w-4 h-4" />
              </button>
            </div>
            <div className="space-y-2 text-xs">
              {(historyModalRisk.history || []).map((h, i) => (
                <div key={i} className="p-2.5 rounded-xl bg-white/[0.03] border border-white/[0.06] space-y-0.5">
                  <div className="flex items-center justify-between">
                    <span className="font-semibold text-[#00F2FE] uppercase font-mono-tabular text-[11px]">{h.event}</span>
                    <span className="text-[10px] text-[#64748B] font-mono-tabular">
                      {h.timestamp ? new Date(h.timestamp).toLocaleString() : ''}
                    </span>
                  </div>
                  {h.score !== undefined && (
                    <p className="text-[#CBD5E1]">Score: {h.score}/25 ({h.severity}) • Status: {h.status || historyModalRisk.status}</p>
                  )}
                  {h.reason && <p className="text-[#94A3B8]">{h.reason}</p>}
                </div>
              ))}
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
