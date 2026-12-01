import React, { useEffect, useState } from 'react';
import {
  AlertTriangle,
  Bot,
  CalendarClock,
  Check,
  CheckCircle2,
  Clock,
  GitBranch,
  HelpCircle,
  RefreshCw,
  Send,
  Sparkles,
  Trash2,
  UserCheck,
} from 'lucide-react';
import { Badge } from '../../common/Badge';
import { getPriorityBadgeVariant } from './statusTokens';

export const AiPlanningAssistantPanel = ({
  project,
  members,
  proposals,
  onGenerateAiPlan,
  onGenerateAdaptivePlan,
  onAskAssistant,
  onApproveProposal,
  onRejectProposal,
}) => {
  const [title, setTitle] = useState(project?.title || '');
  const [description, setDescription] = useState(project?.description || '');
  const [objectives, setObjectives] = useState('');
  const [startDate, setStartDate] = useState(project?.start_date || '');
  const [durationWeeks, setDurationWeeks] = useState(6);
  const [teamSkills, setTeamSkills] = useState({});

  const [runningAction, setRunningAction] = useState('');
  const [error, setError] = useState('');
  const [statusMessage, setStatusMessage] = useState('');

  // Granular user approval selections for pending proposals
  const [selectedMilestones, setSelectedMilestones] = useState({});
  const [selectedTasks, setSelectedTasks] = useState({});
  const [selectedSchedules, setSelectedSchedules] = useState({});
  const [selectedRedist, setSelectedRedist] = useState({});

  // Assistant Q&A
  const [questionInput, setQuestionInput] = useState('');
  const [assistantMessages, setAssistantMessages] = useState([]);

  useEffect(() => {
    setTitle(project?.title || '');
    setDescription(project?.description || '');
    setStartDate(project?.start_date || '');
    if (project?.start_date && project?.deadline) {
      const s = new Date(project.start_date);
      const e = new Date(project.deadline);
      const diffDays = Math.max(1, Math.round((e - s) / (1000 * 60 * 60 * 24)) + 1);
      setDurationWeeks(Math.max(1, Math.min(52, Math.ceil(diffDays / 7))));
    }
  }, [project?.id]);

  const pendingProposals = (proposals || []).filter((p) => p.status === 'pending_review');
  const historyProposals = (proposals || []).filter((p) => p.status !== 'pending_review');

  useEffect(() => {
    const nextM = {};
    const nextT = {};
    const nextS = {};
    const nextR = {};
    pendingProposals.forEach((p) => {
      if (p.milestones) {
        nextM[p.id] = new Set(p.milestones.map((m) => m.key));
      }
      if (p.weekly_tasks) {
        nextT[p.id] = new Set(p.weekly_tasks.map((t) => t.key));
      }
      if (p.schedule_changes) {
        nextS[p.id] = new Set(p.schedule_changes.map((s) => s.task_id));
      }
      if (p.task_redistributions) {
        nextR[p.id] = new Set(p.task_redistributions.map((r) => r.task_id));
      }
    });
    setSelectedMilestones(nextM);
    setSelectedTasks(nextT);
    setSelectedSchedules(nextS);
    setSelectedRedist(nextR);
  }, [proposals]);

  const toggleSelection = (setter, proposalId, key) => {
    setter((prev) => {
      const nextSet = new Set(prev[proposalId] || []);
      if (nextSet.has(key)) {
        nextSet.delete(key);
      } else {
        nextSet.add(key);
      }
      return { ...prev, [proposalId]: nextSet };
    });
  };

  const handleRunPlan = async (mode) => {
    setError('');
    setStatusMessage('');
    setRunningAction(mode === 'weekly' ? 'regen' : 'plan');
    try {
      const res = await onGenerateAiPlan({
        title: title.trim(),
        description: description.trim(),
        objectives,
        start_date: startDate,
        duration_weeks: Number(durationWeeks),
        team_skills: teamSkills,
        mode,
      });
      setStatusMessage(
        `${res?.message || 'AI recommendations staged below. Review and approve to save.'}${
          res?.model_used
            ? ` (Handled by ${res.model_used}${res.fallback_used ? ' fallback' : ''})`
            : ''
        }`
      );
    } catch (err) {
      setError(err.message || 'Failed to generate AI plan.');
    } finally {
      setRunningAction('');
    }
  };

  const handleRunAdaptive = async () => {
    setError('');
    setStatusMessage('');
    setRunningAction('adaptive');
    try {
      const res = await onGenerateAdaptivePlan({ team_skills: teamSkills });
      setStatusMessage(
        `${res?.message || 'Adaptive schedule suggestions staged below for review.'}${
          res?.model_used
            ? ` (Handled by ${res.model_used}${res.fallback_used ? ' fallback' : ''})`
            : ''
        }`
      );
    } catch (err) {
      setError(err.message || 'Failed to generate adaptive schedule suggestions.');
    } finally {
      setRunningAction('');
    }
  };

  const handleApprove = async (proposal) => {
    setError('');
    setStatusMessage('');
    setRunningAction(`approve-${proposal.id}`);
    try {
      const selection =
        proposal.proposal_type === 'adaptive_schedule'
          ? {
              schedule_task_ids: Array.from(selectedSchedules[proposal.id] || []),
              redistribution_task_ids: Array.from(selectedRedist[proposal.id] || []),
            }
          : {
              milestone_keys: Array.from(selectedMilestones[proposal.id] || []),
              task_keys: Array.from(selectedTasks[proposal.id] || []),
            };
      const res = await onApproveProposal(proposal.id, selection);
      setStatusMessage(res?.message || 'Approved recommendations saved to MongoDB.');
    } catch (err) {
      setError(err.message || 'Failed to apply approved recommendations.');
    } finally {
      setRunningAction('');
    }
  };

  const handleReject = async (proposalId) => {
    setError('');
    setStatusMessage('');
    setRunningAction(`reject-${proposalId}`);
    try {
      await onRejectProposal(proposalId);
      setStatusMessage('AI recommendation discarded. Saved plans remain unchanged.');
    } catch (err) {
      setError(err.message || 'Failed to discard recommendation.');
    } finally {
      setRunningAction('');
    }
  };

  const sendQuestion = async (promptText) => {
    const q = (promptText ?? questionInput).trim();
    if (!q) return;
    setError('');
    setRunningAction('ask');
    setAssistantMessages((prev) => [...prev, { role: 'user', text: q }]);
    if (!promptText) setQuestionInput('');

    try {
      const activePropId = pendingProposals[0]?.id || null;
      const res = await onAskAssistant(q, activePropId);
      setAssistantMessages((prev) => [
        ...prev,
        {
          role: 'assistant',
          text: res.answer,
          recommendations: res.key_recommendations || [],
        },
      ]);
    } catch (err) {
      setError(err.message || 'AI Assistant could not respond.');
    } finally {
      setRunningAction('');
    }
  };

  return (
    <div className="space-y-6">
      {/* Input & Planning Triggers */}
      <div className="glass-panel rounded-2xl p-6 border border-[#FF6B00]/25 space-y-5">
        <div className="flex flex-col sm:flex-row sm:items-start justify-between gap-3 pb-4 border-b border-white/[0.06]">
          <div className="flex items-start gap-3">
            <div className="p-2.5 rounded-xl bg-[#FF6B00]/15 border border-[#FF6B00]/30">
              <Bot className="w-5 h-5 text-[#FF8533]" />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <h3 className="text-sm font-semibold text-white">
                  AI Project Planning Assistant
                </h3>
                <Badge variant="amber" size="xs">GEMINI + STATEFUL AGENT</Badge>
              </div>
              <p className="text-xs text-[#94A3B8] mt-1">
                Provide project goals, timeline, and team skills. The agent drafts milestones, weekly tasks, dependencies, and adaptive schedules for your approval before saving.
              </p>
            </div>
          </div>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-3.5">
          <div className="space-y-1">
            <label className="text-xs font-medium text-[#CBD5E1]">Project Title</label>
            <input
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              className="w-full text-xs px-3 py-2 rounded-xl glass-input"
              placeholder="Project title"
            />
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div className="space-y-1">
              <label className="text-xs font-medium text-[#CBD5E1]">Start Date</label>
              <input
                type="date"
                value={startDate}
                onChange={(e) => setStartDate(e.target.value)}
                className="w-full text-xs px-3 py-2 rounded-xl glass-input"
              />
            </div>
            <div className="space-y-1">
              <label className="text-xs font-medium text-[#CBD5E1]">Duration (Weeks)</label>
              <input
                type="number"
                min={1}
                max={52}
                value={durationWeeks}
                onChange={(e) => setDurationWeeks(e.target.value)}
                className="w-full text-xs px-3 py-2 rounded-xl glass-input"
              />
            </div>
          </div>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-3.5">
          <div className="space-y-1">
            <label className="text-xs font-medium text-[#CBD5E1]">Project Description</label>
            <textarea
              rows={3}
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              placeholder="Describe technical scope, deliverables, and constraints..."
              className="w-full text-xs px-3 py-2 rounded-xl glass-input resize-none"
            />
          </div>

          <div className="space-y-1">
            <label className="text-xs font-medium text-[#CBD5E1]">
              Project Objectives (one per line)
            </label>
            <textarea
              rows={3}
              value={objectives}
              onChange={(e) => setObjectives(e.target.value)}
              placeholder="e.g. Build REST API&#10;Integrate MongoDB Atlas&#10;Achieve 90% test coverage"
              className="w-full text-xs px-3 py-2 rounded-xl glass-input resize-none"
            />
          </div>
        </div>

        {/* Team Member Skills */}
        {members.length > 0 && (
          <div className="space-y-2 pt-1">
            <label className="text-xs font-medium text-[#CBD5E1] block">
              Team Member Skills (used by AI for smart task assignment)
            </label>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
              {members.map((m) => (
                <div
                  key={m.id}
                  className="flex items-center gap-2 p-2.5 rounded-xl bg-white/[0.02] border border-white/[0.06]"
                >
                  <span className="text-xs font-medium text-white shrink-0 min-w-[110px] truncate">
                    {m.name}
                  </span>
                  <input
                    value={teamSkills[m.id] || ''}
                    onChange={(e) =>
                      setTeamSkills((prev) => ({ ...prev, [m.id]: e.target.value }))
                    }
                    placeholder="e.g. React, Python, MongoDB"
                    className="flex-1 text-[11px] px-2.5 py-1.5 rounded-lg glass-input"
                  />
                </div>
              ))}
            </div>
          </div>
        )}

        {/* Agent Action Triggers */}
        <div className="flex flex-wrap gap-2.5 pt-3 border-t border-white/[0.06]">
          <button
            type="button"
            disabled={Boolean(runningAction)}
            onClick={() => handleRunPlan('full')}
            className="px-4 py-2 rounded-xl bg-[#FF6B00] hover:bg-[#FF8533] text-[#06070B] text-xs font-bold flex items-center gap-1.5 disabled:opacity-50"
          >
            <Sparkles className={`w-3.5 h-3.5 ${runningAction === 'plan' ? 'animate-spin' : ''}`} />
            <span>{runningAction === 'plan' ? 'Generating AI Plan...' : 'Generate AI Project Plan'}</span>
          </button>

          <button
            type="button"
            disabled={Boolean(runningAction)}
            onClick={() => handleRunPlan('weekly')}
            className="px-4 py-2 rounded-xl bg-[#FF6B00]/15 hover:bg-[#FF6B00]/25 text-[#FF8533] border border-[#FF6B00]/35 text-xs font-semibold flex items-center gap-1.5 disabled:opacity-50"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${runningAction === 'regen' ? 'animate-spin' : ''}`} />
            <span>{runningAction === 'regen' ? 'Regenerating...' : 'Regenerate Weekly Plan'}</span>
          </button>

          <button
            type="button"
            disabled={Boolean(runningAction)}
            onClick={handleRunAdaptive}
            className="px-4 py-2 rounded-xl bg-[#00F2FE]/15 hover:bg-[#00F2FE]/25 text-[#00F2FE] border border-[#00F2FE]/35 text-xs font-semibold flex items-center gap-1.5 disabled:opacity-50"
          >
            <CalendarClock className={`w-3.5 h-3.5 ${runningAction === 'adaptive' ? 'animate-spin' : ''}`} />
            <span>{runningAction === 'adaptive' ? 'Analyzing Risks...' : 'Suggest Schedule Changes'}</span>
          </button>

          <button
            type="button"
            disabled={Boolean(runningAction)}
            onClick={() =>
              sendQuestion(
                'Explain why these milestones, task durations, dependencies, and team assignments are recommended.'
              )
            }
            className="px-4 py-2 rounded-xl bg-white/[0.05] hover:bg-white/[0.1] text-white border border-white/[0.1] text-xs font-medium flex items-center gap-1.5 disabled:opacity-50"
          >
            <HelpCircle className="w-3.5 h-3.5 text-[#FF8533]" />
            <span>Explain Planning Recommendations</span>
          </button>
        </div>

        {statusMessage && (
          <div className="p-3 rounded-xl bg-[#10B981]/10 border border-[#10B981]/30 text-xs text-[#6EE7B7] flex items-center gap-2">
            <CheckCircle2 className="w-4 h-4 shrink-0" />
            <span>{statusMessage}</span>
          </div>
        )}
        {error && (
          <div role="alert" className="p-3 rounded-xl bg-[#F43F5E]/10 border border-[#F43F5E]/30 text-xs text-[#FDA4AF]">
            {error}
          </div>
        )}
      </div>

      {/* STAGED AI RECOMMENDATIONS (SEPARATE FROM SAVED PLANS) */}
      <div className="glass-panel rounded-2xl p-6 border border-[#FF6B00]/30 space-y-4">
        <div className="flex items-center justify-between pb-3 border-b border-white/[0.06]">
          <div>
            <h4 className="text-sm font-semibold text-white flex items-center gap-2">
              <Sparkles className="w-4 h-4 text-[#FF8533]" />
              Staged AI Recommendations (Awaiting Your Approval)
            </h4>
            <p className="text-[11px] text-[#94A3B8] mt-0.5">
              These proposals are stored separately from your saved project milestones &amp; weekly tasks until you review and approve them.
            </p>
          </div>
          <Badge variant="amber" size="xs">
            {pendingProposals.length} Pending Review
          </Badge>
        </div>

        {pendingProposals.length === 0 ? (
          <p className="text-xs text-[#94A3B8] py-6 text-center">
            No pending AI recommendations. Click &ldquo;Generate AI Project Plan&rdquo; or &ldquo;Suggest Schedule Changes&rdquo; above.
          </p>
        ) : (
          <div className="space-y-6">
            {pendingProposals.map((proposal) => (
              <div
                key={proposal.id}
                className="p-5 rounded-2xl bg-black/25 border border-[#FF6B00]/30 space-y-4"
              >
                <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                  <div>
                    <div className="flex items-center gap-2">
                      <Badge variant="amber" size="xs">
                        {proposal.proposal_type === 'adaptive_schedule'
                          ? 'Adaptive Schedule Proposal'
                          : proposal.proposal_type === 'weekly_regeneration'
                          ? 'Weekly Plan Regeneration'
                          : 'AI Project Plan'}
                      </Badge>
                      {proposal.model_used && (
                        <Badge variant={proposal.fallback_used ? 'amber' : 'teal'} size="xs">
                          Model: {proposal.model_used}
                          {proposal.fallback_used ? ' (Fallback)' : ''}
                        </Badge>
                      )}
                      <span className="text-[11px] font-mono-tabular text-[#94A3B8]">
                        {new Date(proposal.created_at).toLocaleString()}
                      </span>
                    </div>
                    <p className="text-xs text-[#E2E8F0] mt-2 leading-relaxed">
                      {proposal.executive_summary || proposal.progress_assessment}
                    </p>
                    {proposal.workload_notes && (
                      <p className="text-[11px] text-[#94A3B8] mt-1">{proposal.workload_notes}</p>
                    )}
                  </div>

                  <div className="flex items-center gap-2 shrink-0">
                    <button
                      type="button"
                      disabled={Boolean(runningAction)}
                      onClick={() => handleReject(proposal.id)}
                      className="px-3 py-2 rounded-xl bg-white/[0.04] hover:bg-[#F43F5E]/20 text-xs text-[#FDA4AF] border border-white/[0.08] flex items-center gap-1"
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                      <span>Discard</span>
                    </button>
                    <button
                      type="button"
                      disabled={Boolean(runningAction)}
                      onClick={() => handleApprove(proposal)}
                      className="px-4 py-2 rounded-xl bg-[#10B981] hover:bg-[#34D399] text-[#06070B] text-xs font-bold flex items-center gap-1.5"
                    >
                      <Check className="w-3.5 h-3.5" strokeWidth={2.5} />
                      <span>
                        {runningAction === `approve-${proposal.id}`
                          ? 'Applying...'
                          : 'Approve & Save Selected'}
                      </span>
                    </button>
                  </div>
                </div>

                {/* Project Plan Milestones & Tasks */}
                {proposal.milestones && (
                  <div className="space-y-2.5">
                    <h5 className="text-xs font-semibold text-white">
                      Recommended Milestones ({proposal.milestones.length})
                    </h5>
                    <div className="grid grid-cols-1 md:grid-cols-2 gap-2.5">
                      {proposal.milestones.map((m) => {
                        const checked = selectedMilestones[proposal.id]?.has(m.key) ?? true;
                        return (
                          <label
                            key={m.key}
                            className={`p-3 rounded-xl border cursor-pointer flex items-start gap-2.5 transition-all ${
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
                              <p className="text-[11px] text-[#FCD34D]">
                                Why: {m.why_recommended}
                              </p>
                            </div>
                          </label>
                        );
                      })}
                    </div>
                  </div>
                )}

                {proposal.weekly_tasks && (
                  <div className="space-y-2.5">
                    <h5 className="text-xs font-semibold text-white">
                      Recommended Week-wise Tasks ({proposal.weekly_tasks.length})
                    </h5>
                    <div className="space-y-2 max-h-80 overflow-y-auto pr-1">
                      {proposal.weekly_tasks.map((t) => {
                        const checked = selectedTasks[proposal.id]?.has(t.key) ?? true;
                        return (
                          <label
                            key={t.key}
                            className={`p-3 rounded-xl border cursor-pointer flex items-start gap-2.5 transition-all ${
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
                              <p className="text-[11px] text-[#FCD34D]">
                                Why: {t.why_recommended}
                              </p>
                            </div>
                          </label>
                        );
                      })}
                    </div>
                  </div>
                )}

                {/* Adaptive Risks, Schedule Changes, and Redistributions */}
                {proposal.deadline_risks?.length > 0 && (
                  <div className="space-y-2">
                    <h5 className="text-xs font-semibold text-[#F43F5E] flex items-center gap-1.5">
                      <AlertTriangle className="w-3.5 h-3.5" />
                      Detected Deadline Risks ({proposal.deadline_risks.length})
                    </h5>
                    <div className="grid grid-cols-1 md:grid-cols-2 gap-2">
                      {proposal.deadline_risks.map((r, idx) => (
                        <div
                          key={idx}
                          className="p-3 rounded-xl bg-[#F43F5E]/[0.05] border border-[#F43F5E]/25 text-xs space-y-1"
                        >
                          <div className="flex items-center gap-2">
                            <Badge variant={r.severity === 'High' ? 'coral' : 'amber'} size="xs">
                              {r.severity}
                            </Badge>
                            <span className="font-semibold text-white">{r.title}</span>
                          </div>
                          <p className="text-[11px] text-[#CBD5E1]">{r.risk_reason}</p>
                          <p className="text-[11px] text-[#6EE7B7]">Mitigation: {r.mitigation}</p>
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                {proposal.schedule_changes?.length > 0 && (
                  <div className="space-y-2">
                    <h5 className="text-xs font-semibold text-white">
                      Recommended Schedule Revisions ({proposal.schedule_changes.length})
                    </h5>
                    {proposal.schedule_changes.map((sc) => {
                      const checked = selectedSchedules[proposal.id]?.has(sc.task_id) ?? true;
                      return (
                        <label
                          key={sc.task_id}
                          className="p-3 rounded-xl bg-white/[0.03] border border-white/[0.08] flex items-start gap-2.5 cursor-pointer text-xs"
                        >
                          <input
                            type="checkbox"
                            checked={checked}
                            onChange={() =>
                              toggleSelection(setSelectedSchedules, proposal.id, sc.task_id)
                            }
                            className="mt-1 rounded border-white/20 bg-black/40 text-[#00F2FE]"
                          />
                          <div className="space-y-1">
                            <span className="font-semibold text-white">{sc.task_title}</span>
                            <p className="text-[11px] font-mono-tabular text-[#00F2FE]">
                              Week {sc.previous_week_number} ({sc.previous_due_date}) → Week{' '}
                              {sc.new_week_number} ({sc.new_start_date} to {sc.new_due_date})
                            </p>
                            <p className="text-[11px] text-[#94A3B8]">{sc.reason}</p>
                          </div>
                        </label>
                      );
                    })}
                  </div>
                )}

                {proposal.task_redistributions?.length > 0 && (
                  <div className="space-y-2">
                    <h5 className="text-xs font-semibold text-white">
                      Recommended Task Redistributions ({proposal.task_redistributions.length})
                    </h5>
                    {proposal.task_redistributions.map((rd) => {
                      const checked = selectedRedist[proposal.id]?.has(rd.task_id) ?? true;
                      return (
                        <label
                          key={rd.task_id}
                          className="p-3 rounded-xl bg-white/[0.03] border border-white/[0.08] flex items-start gap-2.5 cursor-pointer text-xs"
                        >
                          <input
                            type="checkbox"
                            checked={checked}
                            onChange={() =>
                              toggleSelection(setSelectedRedist, proposal.id, rd.task_id)
                            }
                            className="mt-1 rounded border-white/20 bg-black/40 text-[#00F2FE]"
                          />
                          <div className="space-y-1">
                            <span className="font-semibold text-white">{rd.task_title}</span>
                            <p className="text-[11px] font-mono-tabular text-[#14B8A6]">
                              Reassign: {rd.previous_assignee_name} → {rd.new_assignee_name}
                            </p>
                            <p className="text-[11px] text-[#94A3B8]">{rd.reason}</p>
                          </div>
                        </label>
                      );
                    })}
                  </div>
                )}

                {proposal.updated_weekly_guidance?.length > 0 && (
                  <div className="p-3 rounded-xl bg-white/[0.02] border border-white/[0.06] text-xs space-y-1">
                    <span className="font-semibold text-[#FCD34D] block">
                      Updated Weekly Focus Guidance:
                    </span>
                    {proposal.updated_weekly_guidance.map((g, i) => (
                      <p key={i} className="text-[11px] text-[#CBD5E1]">
                        • {g}
                      </p>
                    ))}
                  </div>
                )}
              </div>
            ))}
          </div>
        )}

        {historyProposals.length > 0 && (
          <div className="pt-3 border-t border-white/[0.06] flex flex-wrap items-center gap-2 text-[11px] text-[#94A3B8]">
            <span>Previous AI Proposals:</span>
            {historyProposals.slice(0, 5).map((hp) => (
              <Badge
                key={hp.id}
                variant={hp.status === 'approved' ? 'emerald' : 'slate'}
                size="xs"
              >
                {hp.proposal_type} ({hp.status})
              </Badge>
            ))}
          </div>
        )}
      </div>

      {/* ASK AI PLANNING ASSISTANT */}
      <div className="glass-panel rounded-2xl p-5 border-white/[0.08] space-y-3">
        <h4 className="text-sm font-semibold text-white flex items-center gap-2">
          <Bot className="w-4 h-4 text-[#FF8533]" />
          Ask AI Planning Assistant
        </h4>

        <div className="space-y-2.5 max-h-64 overflow-y-auto">
          {assistantMessages.length === 0 ? (
            <p className="text-xs text-[#94A3B8]">
              Ask why specific milestones or tasks were scheduled, how to recover from delayed tasks, or how workload is balanced.
            </p>
          ) : (
            assistantMessages.map((msg, idx) => (
              <div
                key={idx}
                className={`p-3 rounded-xl text-xs space-y-1.5 ${
                  msg.role === 'assistant'
                    ? 'bg-[#FF6B00]/10 border border-[#FF6B00]/25 text-[#F1F5F9]'
                    : 'bg-white/[0.04] border border-white/[0.06] text-[#CBD5E1]'
                }`}
              >
                <span className="text-[10px] font-mono-tabular text-[#94A3B8] block">
                  {msg.role === 'assistant' ? 'AI Planning Agent' : 'You'}
                </span>
                <p className="leading-relaxed whitespace-pre-wrap">{msg.text}</p>
                {msg.recommendations?.length > 0 && (
                  <ul className="space-y-1 pt-1 text-[11px] text-[#FCD34D]">
                    {msg.recommendations.map((rec, rIdx) => (
                      <li key={rIdx}>• {rec}</li>
                    ))}
                  </ul>
                )}
              </div>
            ))
          )}
        </div>

        <form
          onSubmit={(e) => {
            e.preventDefault();
            sendQuestion();
          }}
          className="flex gap-2"
        >
          <input
            value={questionInput}
            onChange={(e) => setQuestionInput(e.target.value)}
            placeholder="Ask about milestones, dependencies, deadlines, or workload..."
            className="flex-1 text-xs px-3 py-2 rounded-xl glass-input"
          />
          <button
            type="submit"
            disabled={runningAction === 'ask' || !questionInput.trim()}
            className="px-4 py-2 rounded-xl bg-[#FF6B00] hover:bg-[#FF8533] text-[#06070B] text-xs font-bold flex items-center gap-1.5 disabled:opacity-50"
          >
            <Send className="w-3.5 h-3.5" />
            <span>{runningAction === 'ask' ? 'Thinking...' : 'Ask'}</span>
          </button>
        </form>
      </div>
    </div>
  );
};
