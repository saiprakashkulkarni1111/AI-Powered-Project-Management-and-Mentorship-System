import React, { useEffect, useState } from 'react';
import {
  Bot,
  Check,
  CheckCircle2,
  Clock,
  FolderKanban,
  GitBranch,
  HelpCircle,
  PlusCircle,
  RefreshCw,
  Save,
  Send,
  Sparkles,
  Trash2,
  UserCheck,
} from 'lucide-react';
import { Badge } from '../../common/Badge';
import { getPriorityBadgeVariant } from './statusTokens';

const EMPTY_ARRAY = [];

export const ProjectDetailsPanel = ({
  project,
  members = EMPTY_ARRAY,
  proposals = EMPTY_ARRAY,
  onCreateProject,
  onSaveProjectDetails,
  onGenerateAiPlan,
  onAskAssistant,
  onApproveProposal,
  onRejectProposal,
  onGoToTeamTab,
  onPlanApproved,
}) => {
  const [formMode, setFormMode] = useState(project ? 'edit' : 'create');
  const [title, setTitle] = useState(project?.title || '');
  const [description, setDescription] = useState(project?.description || '');
  const [objectives, setObjectives] = useState(
    Array.isArray(project?.objectives) ? project.objectives.join('\n') : ''
  );
  const [expectedOutcome, setExpectedOutcome] = useState(project?.expected_outcome || '');
  const [technologyStack, setTechnologyStack] = useState(
    Array.isArray(project?.technology_stack) ? project.technology_stack.join(', ') : ''
  );
  const [startDate, setStartDate] = useState(
    project?.start_date || new Date().toISOString().slice(0, 10)
  );
  const [deadline, setDeadline] = useState(project?.deadline || '');
  const [totalWeeks, setTotalWeeks] = useState(project?.total_weeks || 6);

  // Proposal review selections
  const [selectedMilestones, setSelectedMilestones] = useState({});
  const [selectedTasks, setSelectedTasks] = useState({});

  // Planning Q&A assistant
  const [questionInput, setQuestionInput] = useState('');
  const [assistantMessages, setAssistantMessages] = useState([]);

  const [busyAction, setBusyAction] = useState('');
  const [statusMessage, setStatusMessage] = useState('');
  const [error, setError] = useState('');

  useEffect(() => {
    if (!project) {
      setFormMode('create');
      return;
    }
    if (formMode === 'edit') {
      setTitle(project.title || '');
      setDescription(project.description || '');
      setObjectives(Array.isArray(project.objectives) ? project.objectives.join('\n') : '');
      setExpectedOutcome(project.expected_outcome || '');
      setTechnologyStack(
        Array.isArray(project.technology_stack) ? project.technology_stack.join(', ') : ''
      );
      setStartDate(project.start_date || new Date().toISOString().slice(0, 10));
      setDeadline(project.deadline || '');
      setTotalWeeks(project.total_weeks || 6);
    }
  }, [project, formMode]);

  const pendingProposals = (proposals || []).filter(
    (p) => p.status === 'pending_review' && p.proposal_type !== 'adaptive_schedule'
  );

  useEffect(() => {
    const mSel = {};
    const tSel = {};
    pendingProposals.forEach((p) => {
      if (p.milestones) mSel[p.id] = new Set(p.milestones.map((m) => m.key));
      if (p.weekly_tasks) tSel[p.id] = new Set(p.weekly_tasks.map((t) => t.key));
    });
    setSelectedMilestones(mSel);
    setSelectedTasks(tSel);
  }, [proposals]);

  const switchMode = (nextMode) => {
    setFormMode(nextMode);
    setError('');
    setStatusMessage('');
    if (nextMode === 'create') {
      const todayIso = new Date().toISOString().slice(0, 10);
      setTitle('');
      setDescription('');
      setObjectives('');
      setExpectedOutcome('');
      setTechnologyStack('');
      setStartDate(todayIso);
      setDeadline('');
      setTotalWeeks(6);
    } else if (project) {
      setTitle(project.title || '');
      setDescription(project.description || '');
      setObjectives(Array.isArray(project.objectives) ? project.objectives.join('\n') : '');
      setExpectedOutcome(project.expected_outcome || '');
      setTechnologyStack(
        Array.isArray(project.technology_stack) ? project.technology_stack.join(', ') : ''
      );
      setStartDate(project.start_date || new Date().toISOString().slice(0, 10));
      setDeadline(project.deadline || '');
      setTotalWeeks(project.total_weeks || 6);
    }
  };

  const syncDatesFromWeeks = (nextStart, nextWeeks) => {
    const wk = Number(nextWeeks);
    if (!nextStart || !wk || wk < 1) return;
    const d = new Date(`${nextStart}T00:00:00Z`);
    if (Number.isNaN(d.getTime())) return;
    d.setUTCDate(d.getUTCDate() + wk * 7 - 1);
    setDeadline(d.toISOString().slice(0, 10));
  };

  const syncWeeksFromDeadline = (nextStart, nextDeadline) => {
    if (!nextStart || !nextDeadline) return;
    const s = new Date(`${nextStart}T00:00:00Z`);
    const e = new Date(`${nextDeadline}T00:00:00Z`);
    const diffDays = Math.round((e - s) / (1000 * 60 * 60 * 24)) + 1;
    if (diffDays > 0) {
      setTotalWeeks(Math.max(1, Math.min(52, Math.ceil(diffDays / 7))));
    }
  };

  const buildPayload = () => ({
    title: title.trim(),
    description: description.trim(),
    objectives,
    expected_outcome: expectedOutcome.trim(),
    technology_stack: technologyStack,
    start_date: startDate,
    deadline: deadline || undefined,
    total_weeks: Number(totalWeeks) || 6,
  });

  const handleSaveDetails = async (e) => {
    e.preventDefault();
    setError('');
    setStatusMessage('');
    setBusyAction('save');
    try {
      const payload = buildPayload();
      if (!project || formMode === 'create') {
        const res = await onCreateProject(payload);
        setFormMode('edit');
        setStatusMessage(res?.message || 'Project created and saved to MongoDB.');
      } else {
        const res = await onSaveProjectDetails(payload);
        setStatusMessage(res?.message || 'Project details updated in MongoDB.');
      }
    } catch (err) {
      setError(err.message || 'Failed to save project details.');
    } finally {
      setBusyAction('');
    }
  };

  const handleGeneratePlan = async (mode = 'full') => {
    if (!project || formMode === 'create') {
      setError('Save your project details first before generating the AI execution plan.');
      return;
    }
    setError('');
    setStatusMessage('');
    setBusyAction(mode === 'weekly' ? 'regen' : 'plan');
    try {
      const payload = buildPayload();
      await onSaveProjectDetails(payload);
      const res = await onGenerateAiPlan({
        ...payload,
        duration_weeks: Number(totalWeeks) || 6,
        mode,
      });
      setStatusMessage(
        `${res?.message || 'AI execution plan staged below for confirmation.'}${
          res?.model_used
            ? ` (Model: ${res.model_used}${res.fallback_used ? ' Fallback' : ''})`
            : ''
        }`
      );
    } catch (err) {
      setError(err.message || 'Failed to generate AI execution plan.');
    } finally {
      setBusyAction('');
    }
  };

  const toggleSelection = (setter, proposalId, key) => {
    setter((prev) => {
      const nextSet = new Set(prev[proposalId] || []);
      if (nextSet.has(key)) nextSet.delete(key);
      else nextSet.add(key);
      return { ...prev, [proposalId]: nextSet };
    });
  };

  const handleApprove = async (proposal) => {
    setError('');
    setStatusMessage('');
    setBusyAction(`approve-${proposal.id}`);
    try {
      const selection = {
        milestone_keys: proposal.milestones
          ? Array.from(selectedMilestones[proposal.id] || [])
          : undefined,
        task_keys: proposal.weekly_tasks
          ? Array.from(selectedTasks[proposal.id] || [])
          : undefined,
      };
      const res = await onApproveProposal(proposal.id, selection);
      setStatusMessage(
        `${res?.message || 'Approved milestones and weekly tasks saved to MongoDB.'}`
      );
      if (onPlanApproved) onPlanApproved();
    } catch (err) {
      setError(err.message || 'Failed to approve plan.');
    } finally {
      setBusyAction('');
    }
  };

  const handleReject = async (proposalId) => {
    setError('');
    setStatusMessage('');
    setBusyAction(`reject-${proposalId}`);
    try {
      await onRejectProposal(proposalId);
      setStatusMessage('Staged proposal discarded. Existing saved work remains untouched.');
    } catch (err) {
      setError(err.message || 'Failed to discard proposal.');
    } finally {
      setBusyAction('');
    }
  };

  const sendQuestion = async (promptText) => {
    const q = (promptText ?? questionInput).trim();
    if (!q || !project) return;
    setError('');
    setBusyAction('ask');
    setAssistantMessages((prev) => [...prev, { role: 'user', text: q }]);
    if (!promptText) setQuestionInput('');
    try {
      const res = await onAskAssistant(q, pendingProposals[0]?.id || null);
      setAssistantMessages((prev) => [
        ...prev,
        {
          role: 'assistant',
          text: res.answer,
          recommendations: res.key_recommendations || [],
        },
      ]);
    } catch (err) {
      setError(err.message || 'Unable to query planning assistant.');
    } finally {
      setBusyAction('');
    }
  };

  return (
    <div className="space-y-6">
      {/* Project Details Form */}
      <div className="glass-panel rounded-2xl p-6 border border-[#00F2FE]/25 space-y-5">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pb-3 border-b border-white/[0.06]">
          <div className="flex items-start gap-3">
            <div className="w-10 h-10 rounded-xl bg-[#00F2FE]/15 border border-[#00F2FE]/35 flex items-center justify-center shrink-0">
              <FolderKanban className="w-5 h-5 text-[#00F2FE]" />
            </div>
            <div>
              <h3 className="text-sm font-bold text-white flex items-center gap-2">
                Project Details &amp; AI Plan Generator
                <Badge variant="glacier" size="xs">
                  AI MILESTONE AGENT
                </Badge>
              </h3>
              <p className="text-xs text-[#94A3B8] mt-0.5">
                Define scope, objectives, expected outcome, technology stack, and project dates.
                Builds realistic phases, weekly tasks, dependencies, and skill-matched
                assignments.
              </p>
            </div>
          </div>

          {project && (
            <div className="flex items-center gap-1.5 bg-white/[0.03] border border-white/[0.08] p-1 rounded-xl shrink-0">
              <button
                type="button"
                onClick={() => switchMode('edit')}
                className={`px-3 py-1.5 rounded-lg text-[11px] font-medium transition-all ${
                  formMode === 'edit'
                    ? 'bg-[#00F2FE]/15 text-[#00F2FE] border border-[#00F2FE]/35'
                    : 'text-[#CBD5E1] hover:text-white'
                }`}
              >
                Current Project
              </button>
              <button
                type="button"
                onClick={() => switchMode('create')}
                className={`px-3 py-1.5 rounded-lg text-[11px] font-medium flex items-center gap-1 transition-all ${
                  formMode === 'create'
                    ? 'bg-[#FF6B00]/20 text-[#FF8533] border border-[#FF6B00]/40'
                    : 'text-[#CBD5E1] hover:text-white'
                }`}
              >
                <PlusCircle className="w-3 h-3" />
                <span>New Project</span>
              </button>
            </div>
          )}
        </div>

        <form onSubmit={handleSaveDetails} className="space-y-4">
          <div className="grid grid-cols-1 md:grid-cols-4 gap-3.5">
            <div className="md:col-span-2 space-y-1">
              <label className="text-xs font-medium text-[#CBD5E1]">Project Title *</label>
              <input
                required
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                placeholder="e.g. Smart Campus Energy Monitoring Platform"
                className="w-full text-xs px-3 py-2 rounded-xl glass-input"
              />
            </div>
            <div className="space-y-1">
              <label className="text-xs font-medium text-[#CBD5E1]">Start Date *</label>
              <input
                type="date"
                required
                value={startDate}
                onChange={(e) => {
                  setStartDate(e.target.value);
                  syncDatesFromWeeks(e.target.value, totalWeeks);
                }}
                className="w-full text-xs px-3 py-2 rounded-xl glass-input"
              />
            </div>
            <div className="space-y-1">
              <label className="text-xs font-medium text-[#CBD5E1]">Total Available Weeks *</label>
              <input
                type="number"
                required
                min={1}
                max={52}
                value={totalWeeks}
                onChange={(e) => {
                  setTotalWeeks(e.target.value);
                  syncDatesFromWeeks(startDate, e.target.value);
                }}
                className="w-full text-xs px-3 py-2 rounded-xl glass-input"
              />
            </div>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-3 gap-3.5">
            <div className="space-y-1">
              <label className="text-xs font-medium text-[#CBD5E1]">Final Deadline *</label>
              <input
                type="date"
                required
                value={deadline}
                onChange={(e) => {
                  setDeadline(e.target.value);
                  syncWeeksFromDeadline(startDate, e.target.value);
                }}
                className="w-full text-xs px-3 py-2 rounded-xl glass-input"
              />
            </div>
            <div className="md:col-span-2 space-y-1">
              <label className="text-xs font-medium text-[#CBD5E1]">
                Technology Stack (comma-separated)
              </label>
              <input
                value={technologyStack}
                onChange={(e) => setTechnologyStack(e.target.value)}
                placeholder="e.g. React, Flask, MongoDB Atlas, Python, Tailwind CSS"
                className="w-full text-xs px-3 py-2 rounded-xl glass-input"
              />
            </div>
          </div>

          <div className="space-y-1">
            <label className="text-xs font-medium text-[#CBD5E1]">Project Description *</label>
            <textarea
              required
              rows={3}
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              placeholder="Describe scope, architecture, core modules, and technical requirements..."
              className="w-full text-xs px-3 py-2 rounded-xl glass-input resize-none"
            />
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-3.5">
            <div className="space-y-1">
              <label className="text-xs font-medium text-[#CBD5E1]">
                Project Objectives (one per line)
              </label>
              <textarea
                rows={3}
                value={objectives}
                onChange={(e) => setObjectives(e.target.value)}
                placeholder="Build telemetry ingestion REST API&#10;Design MongoDB schema and indexes&#10;Deliver interactive analytics dashboard"
                className="w-full text-xs px-3 py-2 rounded-xl glass-input resize-none"
              />
            </div>
            <div className="space-y-1">
              <label className="text-xs font-medium text-[#CBD5E1]">Expected Outcome</label>
              <textarea
                rows={3}
                value={expectedOutcome}
                onChange={(e) => setExpectedOutcome(e.target.value)}
                placeholder="Production-ready web app with tested APIs, automated weekly progress tracking, and deployment docs."
                className="w-full text-xs px-3 py-2 rounded-xl glass-input resize-none"
              />
            </div>
          </div>

          {/* Save & AI Plan Actions */}
          <div className="flex flex-wrap items-center justify-between gap-3 pt-3 border-t border-white/[0.06]">
            <div className="flex flex-wrap items-center gap-2 text-xs text-[#94A3B8]">
              <span>
                Active team: <strong className="text-white">{members.length || 1} member(s)</strong>
              </span>
              {project && onGoToTeamTab && (
                <button
                  type="button"
                  onClick={onGoToTeamTab}
                  className="text-[#00F2FE] hover:underline font-medium"
                >
                  Edit Team &amp; Skills →
                </button>
              )}
            </div>

            <div className="flex flex-wrap items-center gap-2.5">
              <button
                type="submit"
                disabled={Boolean(busyAction)}
                className="px-4 py-2 rounded-xl bg-white/[0.06] hover:bg-white/[0.12] text-white border border-white/[0.1] text-xs font-semibold flex items-center gap-1.5 disabled:opacity-50"
              >
                <Save className="w-3.5 h-3.5 text-[#00F2FE]" />
                <span>
                  {busyAction === 'save'
                    ? 'Saving...'
                    : !project || formMode === 'create'
                    ? 'Create Project'
                    : 'Save Project Details'}
                </span>
              </button>

              {project && formMode === 'edit' && (
                <>
                  <button
                    type="button"
                    disabled={Boolean(busyAction)}
                    onClick={() => handleGeneratePlan('full')}
                    className="px-4 py-2 rounded-xl bg-[#FF6B00] hover:bg-[#FF8533] text-[#06070B] text-xs font-bold flex items-center gap-1.5 disabled:opacity-50"
                  >
                    <Sparkles
                      className={`w-3.5 h-3.5 ${busyAction === 'plan' ? 'animate-spin' : ''}`}
                    />
                    <span>
                      {busyAction === 'plan'
                        ? 'Generating Plan...'
                        : 'Generate Execution Plan'}
                    </span>
                  </button>

                  <button
                    type="button"
                    disabled={Boolean(busyAction)}
                    onClick={() => handleGeneratePlan('weekly')}
                    className="px-4 py-2 rounded-xl bg-[#00F2FE]/15 hover:bg-[#00F2FE]/25 text-[#00F2FE] border border-[#00F2FE]/35 text-xs font-semibold flex items-center gap-1.5 disabled:opacity-50"
                  >
                    <RefreshCw
                      className={`w-3.5 h-3.5 ${busyAction === 'regen' ? 'animate-spin' : ''}`}
                    />
                    <span>
                      {busyAction === 'regen'
                        ? 'Regenerating...'
                        : 'Regenerate Plan (Preserve Completed)'}
                    </span>
                  </button>
                </>
              )}
            </div>
          </div>
        </form>

        {statusMessage && (
          <div className="p-3 rounded-xl bg-[#10B981]/10 border border-[#10B981]/30 text-xs text-[#6EE7B7] flex items-center gap-2">
            <CheckCircle2 className="w-4 h-4 shrink-0" />
            <span>{statusMessage}</span>
          </div>
        )}
        {error && (
          <div
            role="alert"
            className="p-3 rounded-xl bg-[#F43F5E]/10 border border-[#F43F5E]/30 text-xs text-[#FDA4AF]"
          >
            {error}
          </div>
        )}
      </div>

      {/* Staged Groq AI Execution Plan Proposal (Confirmation Required Before Saving) */}
      {pendingProposals.length > 0 && (
        <div className="glass-panel rounded-2xl p-6 border border-[#FF6B00]/35 space-y-5">
          <div className="flex items-center justify-between pb-3 border-b border-white/[0.06]">
            <div>
              <h4 className="text-sm font-semibold text-white flex items-center gap-2">
                <Sparkles className="w-4 h-4 text-[#FF8533]" />
                Generated Milestone &amp; Week-wise Plan (Review &amp; Confirm)
              </h4>
              <p className="text-[11px] text-[#94A3B8] mt-0.5">
                Inspect phases, deliverables, task durations, dependencies, and skill-matched
                assignments before saving to MongoDB.
              </p>
            </div>
            <Badge variant="amber" size="xs">
              {pendingProposals.length} Pending Review
            </Badge>
          </div>

          {pendingProposals.map((proposal) => (
            <div key={proposal.id} className="space-y-4">
              <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                <div>
                  <div className="flex items-center gap-2 flex-wrap">
                    <Badge variant="amber" size="xs">
                      {proposal.proposal_type === 'weekly_regeneration'
                        ? 'Regenerated Execution Plan'
                        : 'AI Milestone & Weekly Plan'}
                    </Badge>
                    {proposal.model_used && (
                      <Badge variant={proposal.fallback_used ? 'amber' : 'teal'} size="xs">
                        Model: {proposal.model_used}
                        {proposal.fallback_used ? ' (Fallback)' : ''}
                      </Badge>
                    )}
                  </div>
                  <p className="text-xs text-[#E2E8F0] mt-2 leading-relaxed">
                    {proposal.executive_summary}
                  </p>
                  {proposal.workload_notes && (
                    <p className="text-[11px] text-[#94A3B8] mt-1">{proposal.workload_notes}</p>
                  )}
                </div>

                <div className="flex items-center gap-2 shrink-0">
                  <button
                    type="button"
                    disabled={Boolean(busyAction)}
                    onClick={() => handleReject(proposal.id)}
                    className="px-3 py-2 rounded-xl bg-white/[0.04] hover:bg-[#F43F5E]/20 text-xs text-[#FDA4AF] border border-white/[0.08] flex items-center gap-1"
                  >
                    <Trash2 className="w-3.5 h-3.5" />
                    <span>Discard</span>
                  </button>
                  <button
                    type="button"
                    disabled={Boolean(busyAction)}
                    onClick={() => handleApprove(proposal)}
                    className="px-4 py-2 rounded-xl bg-[#10B981] hover:bg-[#34D399] text-[#06070B] text-xs font-bold flex items-center gap-1.5"
                  >
                    <Check className="w-3.5 h-3.5" strokeWidth={2.5} />
                    <span>
                      {busyAction === `approve-${proposal.id}`
                        ? 'Saving Plan...'
                        : 'Approve & Save Selected'}
                    </span>
                  </button>
                </div>
              </div>

              {/* Milestones Draft */}
              {proposal.milestones?.length > 0 && (
                <div className="space-y-2">
                  <h5 className="text-xs font-semibold text-white">
                    Proposed Milestones ({proposal.milestones.length})
                  </h5>
                  <div className="grid grid-cols-1 md:grid-cols-2 gap-2.5">
                    {proposal.milestones.map((m) => {
                      const checked = selectedMilestones[proposal.id]?.has(m.key) ?? true;
                      return (
                        <label
                          key={m.key}
                          className={`p-3 rounded-xl border cursor-pointer flex items-start gap-2.5 ${
                            checked
                              ? 'bg-white/[0.04] border-[#FF6B00]/40'
                              : 'bg-white/[0.01] border-white/[0.06] opacity-55'
                          }`}
                        >
                          <input
                            type="checkbox"
                            checked={checked}
                            onChange={() =>
                              toggleSelection(setSelectedMilestones, proposal.id, m.key)
                            }
                            className="mt-1 rounded border-white/20 bg-black/40 text-[#FF6B00]"
                          />
                          <div className="space-y-1 min-w-0">
                            <div className="flex items-center gap-2 flex-wrap">
                              <span className="text-xs font-semibold text-white">{m.title}</span>
                              <Badge variant={getPriorityBadgeVariant(m.priority)} size="xs">
                                {m.priority}
                              </Badge>
                            </div>
                            <p className="text-[10px] font-mono-tabular text-[#00F2FE]">
                              {m.start_date} → {m.deadline}
                            </p>
                            <p className="text-[11px] text-[#94A3B8]">{m.description}</p>
                            {m.deliverables?.length > 0 && (
                              <p className="text-[11px] text-[#CBD5E1]">
                                <strong className="text-white">Deliverables:</strong>{' '}
                                {m.deliverables.join(', ')}
                              </p>
                            )}
                            {m.completion_criteria && (
                              <p className="text-[11px] text-[#6EE7B7]">
                                <strong>Done Criteria:</strong> {m.completion_criteria}
                              </p>
                            )}
                          </div>
                        </label>
                      );
                    })}
                  </div>
                </div>
              )}

              {/* Weekly Tasks Draft */}
              {proposal.weekly_tasks?.length > 0 && (
                <div className="space-y-2">
                  <h5 className="text-xs font-semibold text-white">
                    Proposed Week-wise Tasks ({proposal.weekly_tasks.length})
                  </h5>
                  <div className="space-y-2 max-h-80 overflow-y-auto pr-1">
                    {proposal.weekly_tasks.map((t) => {
                      const checked = selectedTasks[proposal.id]?.has(t.key) ?? true;
                      return (
                        <label
                          key={t.key}
                          className={`p-3 rounded-xl border cursor-pointer flex items-start gap-2.5 ${
                            checked
                              ? 'bg-white/[0.04] border-[#00F2FE]/35'
                              : 'bg-white/[0.01] border-white/[0.06] opacity-55'
                          }`}
                        >
                          <input
                            type="checkbox"
                            checked={checked}
                            onChange={() =>
                              toggleSelection(setSelectedTasks, proposal.id, t.key)
                            }
                            className="mt-1 rounded border-white/20 bg-black/40 text-[#00F2FE]"
                          />
                          <div className="flex-1 min-w-0 space-y-1">
                            <div className="flex items-center justify-between gap-2 flex-wrap">
                              <div className="flex items-center gap-2 flex-wrap">
                                <span className="text-[10px] font-mono-tabular px-1.5 py-0.5 rounded bg-[#00F2FE]/15 text-[#00F2FE]">
                                  Week {t.week_number}
                                </span>
                                <span className="text-xs font-semibold text-white">{t.title}</span>
                                <Badge variant={getPriorityBadgeVariant(t.priority)} size="xs">
                                  {t.priority}
                                </Badge>
                              </div>
                              <span className="text-[10px] font-mono-tabular text-[#CBD5E1] flex items-center gap-1">
                                <Clock className="w-3 h-3 text-[#00F2FE]" />
                                {t.duration_days}d (~{t.estimated_hours}h)
                              </span>
                            </div>
                            <div className="flex flex-wrap items-center gap-3 text-[10px] font-mono-tabular text-[#94A3B8]">
                              <span className="flex items-center gap-1 text-[#14B8A6]">
                                <UserCheck className="w-3 h-3" />
                                {t.suggested_assignee_name}
                              </span>
                              <span>
                                {t.start_date} → {t.due_date}
                              </span>
                              {t.dependencies?.length > 0 && (
                                <span className="flex items-center gap-1 text-[#CBD5E1]">
                                  <GitBranch className="w-3 h-3" />
                                  Deps: {t.dependencies.join(', ')}
                                </span>
                              )}
                            </div>
                            <p className="text-[11px] text-[#FCD34D]">Why: {t.why_recommended}</p>
                          </div>
                        </label>
                      );
                    })}
                  </div>
                </div>
              )}
            </div>
          ))}
        </div>
      )}

      {/* Ask Planning Agent Q&A (strictly grounded in project plan) */}
      {project && formMode === 'edit' && (
        <div className="glass-panel rounded-2xl p-6 border-white/[0.08] space-y-3">
          <div className="flex items-center justify-between">
            <h4 className="text-xs font-semibold text-white flex items-center gap-2">
              <Bot className="w-4 h-4 text-[#00F2FE]" />
              Plan Explanation Assistant
            </h4>
            <button
              type="button"
              disabled={Boolean(busyAction)}
              onClick={() =>
                sendQuestion(
                  'Explain how milestones, task dependencies, and team skill assignments fit the project deadline.'
                )
              }
              className="text-[11px] text-[#00F2FE] hover:underline flex items-center gap-1"
            >
              <HelpCircle className="w-3.5 h-3.5" />
              Explain Timeline Rationale
            </button>
          </div>

          {assistantMessages.length > 0 && (
            <div className="space-y-2 max-h-56 overflow-y-auto pr-1">
              {assistantMessages.map((msg, i) => (
                <div
                  key={i}
                  className={`p-3 rounded-xl text-xs ${
                    msg.role === 'user'
                      ? 'bg-[#00F2FE]/10 border border-[#00F2FE]/25 text-white ml-8'
                      : 'bg-white/[0.03] border border-white/[0.08] text-[#E2E8F0] mr-8 space-y-1.5'
                  }`}
                >
                  <p className="leading-relaxed whitespace-pre-line">{msg.text}</p>
                  {msg.recommendations?.length > 0 && (
                    <ul className="list-disc list-inside text-[11px] text-[#FCD34D] space-y-0.5">
                      {msg.recommendations.map((rec, rIdx) => (
                        <li key={rIdx}>{rec}</li>
                      ))}
                    </ul>
                  )}
                </div>
              ))}
            </div>
          )}

          <div className="flex gap-2">
            <input
              value={questionInput}
              onChange={(e) => setQuestionInput(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === 'Enter') {
                  e.preventDefault();
                  sendQuestion();
                }
              }}
              placeholder="Ask about phase rationale, task dependencies, or workload distribution..."
              className="flex-1 text-xs px-3 py-2 rounded-xl glass-input"
            />
            <button
              type="button"
              disabled={busyAction === 'ask' || !questionInput.trim()}
              onClick={() => sendQuestion()}
              className="px-4 py-2 rounded-xl bg-[#00F2FE] text-[#06070B] text-xs font-bold flex items-center gap-1.5 disabled:opacity-40"
            >
              <Send className="w-3.5 h-3.5" />
              <span>{busyAction === 'ask' ? 'Thinking...' : 'Ask'}</span>
            </button>
          </div>
        </div>
      )}
    </div>
  );
};
