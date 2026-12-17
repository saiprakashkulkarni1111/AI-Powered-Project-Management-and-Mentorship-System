import React, { useState } from 'react';
import { useApp } from '../../context/AppContext';
import {
  Calendar,
  CheckCircle2,
  Clock,
  Plus,
  Edit3,
  Trash2,
  Check,
  Sparkles,
  Bot,
  AlertCircle
} from 'lucide-react';
import { Badge } from '../common/Badge';

export const TimelineView = () => {
  const {
    milestones = [],
    tasks = [],
    project,
    projectBlueprint,
    activeWorkflow,
    createMilestone,
    updateMilestone,
    deleteMilestone
  } = useApp();

  const [showForm, setShowForm] = useState(false);
  const [editingId, setEditingId] = useState(null);
  const [title, setTitle] = useState('');
  const [description, setDescription] = useState('');
  const [startDate, setStartDate] = useState('');
  const [targetDate, setTargetDate] = useState('');
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');

  const feas = projectBlueprint?.feasibility;
  const scope = projectBlueprint?.scope;
  const duration = project?.durationWeeks || 12;
  const createdStr = project?.createdAt ? new Date(project.createdAt).toLocaleDateString() : 'N/A';

  const overallProgress =
    milestones.length > 0
      ? Math.round(milestones.reduce((acc, m) => acc + (m.progress || 0), 0) / milestones.length)
      : 0;

  const openCreateForm = () => {
    setEditingId(null);
    setTitle('');
    setDescription('');
    setStartDate('');
    setTargetDate('');
    setError('');
    setShowForm(true);
  };

  const openEditForm = (m) => {
    setEditingId(m.id);
    setTitle(m.title || '');
    setDescription(m.description || m.deliverables || '');
    setStartDate(m.start_date || '');
    setTargetDate(m.target_date || m.dueDate || '');
    setError('');
    setShowForm(true);
  };

  const handleSave = async (e) => {
    e.preventDefault();
    setError('');
    if (!project?.id) {
      setError('Please select or create a project first.');
      return;
    }
    if (!title.trim()) {
      setError('Milestone name is required.');
      return;
    }

    setSaving(true);
    try {
      if (editingId) {
        await updateMilestone(editingId, {
          title: title.trim(),
          description: description.trim(),
          deliverables: description.trim(),
          start_date: startDate,
          target_date: targetDate
        });
      } else {
        await createMilestone({
          title: title.trim(),
          description: description.trim(),
          deliverables: description.trim(),
          start_date: startDate,
          target_date: targetDate,
          status: 'upcoming'
        });
      }
      setShowForm(false);
    } catch (err) {
      setError(err.message || 'Failed to save milestone.');
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="space-y-6">
      {/* Header Card with Project Details */}
      <div className="glass-panel rounded-2xl p-6 space-y-4 border-white/[0.08]">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 pb-4 border-b border-white/[0.06]">
          <div className="space-y-1">
            <div className="flex items-center gap-2 flex-wrap">
              <span className="text-[11px] font-mono-tabular px-2 py-0.5 rounded bg-[#38BDF8]/10 text-[#38BDF8] border border-[#38BDF8]/25 font-semibold">
                {project?.title || 'No Project Selected'}
              </span>
              <span className="text-[11px] font-mono-tabular text-[#94A3B8]">
                Created: {createdStr}
              </span>
            </div>
            <h3 className="text-base font-bold text-white">Project Milestone Timeline &amp; Agent Stage Status</h3>
            <p className="text-xs text-[#94A3B8]">
              Milestone progress is computed automatically from linked Kanban tasks (Completed=100%, In Review=75%, In Progress=subtask%/50%).
            </p>
          </div>

          <div className="flex items-center gap-3">
            <div className="px-3 py-1.5 rounded-xl bg-white/[0.03] border border-white/[0.08] text-right font-mono-tabular">
              <span className="text-[10px] text-[#94A3B8] block">Duration</span>
              <span className="text-xs font-bold text-[#38BDF8]">{duration} Weeks</span>
            </div>
            <div className="px-3 py-1.5 rounded-xl bg-white/[0.03] border border-white/[0.08] text-right font-mono-tabular">
              <span className="text-[10px] text-[#94A3B8] block">Overall Progress</span>
              <span className="text-xs font-bold text-emerald-400">{overallProgress}%</span>
            </div>
            <button
              onClick={openCreateForm}
              className="px-3.5 py-2 rounded-xl bg-[#00F2FE] text-[#06070B] text-xs font-bold hover:bg-[#38BDF8] flex items-center gap-1.5"
            >
              <Plus className="w-4 h-4" />
              <span>Add Milestone</span>
            </button>
          </div>
        </div>

        {/* Agent Analysis Stages vs Pending Agents Notice */}
        <div className="space-y-2">
          <span className="text-[11px] font-mono-tabular text-[#94A3B8] uppercase font-semibold block">
            Agent Analysis Stages (Clearly Distinguished from Manual Milestones)
          </span>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-2.5 text-xs">
            {[
              { name: 'Feasibility Analysis Agent', done: Boolean(feas), state: feas ? `Completed (${feas.verdict})` : 'Not Run' },
              { name: 'Scope Definition Agent', done: Boolean(scope), state: scope ? `Completed (v${scope.scopeVersion || 1})` : 'Awaiting' },
              { name: 'Tech Stack Agent', done: Boolean(project?.selectedTechnologies?.length), state: project?.selectedTechnologies?.length ? `${project.selectedTechnologies.length} Selected` : 'Ready' },
              { name: 'Milestone Planning Agent', done: milestones.length > 0, state: milestones.length > 0 ? `${milestones.length} Milestone(s)` : 'Ready' }
            ].map((st) => (
              <div
                key={st.name}
                className={`p-2.5 rounded-xl border ${
                  st.done
                    ? 'bg-emerald-500/10 border-emerald-500/30 text-emerald-300'
                    : 'bg-white/[0.02] border-white/[0.06] text-[#94A3B8]'
                }`}
              >
                <div className="flex items-center gap-1.5 font-semibold text-[11px]">
                  {st.done ? <CheckCircle2 className="w-3.5 h-3.5 text-emerald-400" /> : <Bot className="w-3.5 h-3.5 text-[#64748B]" />}
                  <span className="truncate">{st.name}</span>
                </div>
                <span className="text-[10px] font-mono-tabular block mt-1">{st.state}</span>
              </div>
            ))}
          </div>
          {activeWorkflow?.workflow_status && (
            <span className="text-[10px] font-mono-tabular text-[#94A3B8] block">
              Orchestrator Status: <strong className="text-white">{activeWorkflow.workflow_status.toUpperCase()}</strong>
            </span>
          )}
        </div>
      </div>

      {/* Create / Edit Milestone Modal/Panel */}
      {showForm && (
        <form onSubmit={handleSave} className="glass-panel rounded-2xl p-5 border border-[#00F2FE]/30 space-y-3">
          <div className="flex items-center justify-between">
            <h4 className="text-sm font-bold text-white">
              {editingId ? 'Edit Project Milestone' : 'Create Manual Milestone'}
            </h4>
            <button type="button" onClick={() => setShowForm(false)} className="text-xs text-[#94A3B8] hover:text-white">
              Cancel
            </button>
          </div>
          {error && (
            <div className="p-2.5 rounded-lg bg-rose-500/10 border border-rose-500/30 text-xs text-rose-300 flex items-center gap-2">
              <AlertCircle className="w-4 h-4" />
              <span>{error}</span>
            </div>
          )}
          <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
            <input
              type="text"
              required
              placeholder="Milestone Name (e.g. M1: Dataset Collection & Cleaning)"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              className="text-xs px-3 py-2 rounded-lg glass-input text-white"
            />
            <input
              type="date"
              value={startDate}
              onChange={(e) => setStartDate(e.target.value)}
              className="text-xs px-3 py-2 rounded-lg bg-[#0B0D12] text-white border border-white/[0.12]"
              title="Start Date"
            />
            <input
              type="date"
              value={targetDate}
              onChange={(e) => setTargetDate(e.target.value)}
              className="text-xs px-3 py-2 rounded-lg bg-[#0B0D12] text-white border border-white/[0.12]"
              title="Target Date"
            />
          </div>
          <textarea
            rows={2}
            placeholder="Milestone description and expected deliverables..."
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            className="w-full text-xs px-3 py-2 rounded-lg glass-input text-white"
          />
          <div className="flex justify-end">
            <button
              type="submit"
              disabled={saving}
              className="px-4 py-2 rounded-xl bg-[#00F2FE] text-[#06070B] text-xs font-bold"
            >
              {saving ? 'Saving to MongoDB...' : editingId ? 'Update Milestone' : 'Save Milestone'}
            </button>
          </div>
        </form>
      )}

      {/* Milestones List */}
      <div className="glass-panel rounded-2xl p-6 space-y-4 border-white/[0.08]">
        {milestones.length === 0 ? (
          <div className="p-10 rounded-xl bg-white/[0.01] border border-dashed border-white/[0.08] text-center space-y-3">
            <Clock className="w-8 h-8 text-[#F59E0B] mx-auto" />
            <Badge variant="amber" size="xs">AI MILESTONE PLANNING AGENT AWAITING INTEGRATION</Badge>
            <h4 className="text-sm font-semibold text-white">No Milestones Created for This Project Yet</h4>
            <p className="text-xs text-[#94A3B8] max-w-md mx-auto">
              Automated Milestone Planning Agent integration is pending. Create manual milestones above to organize deliverables and connect Kanban tasks to live progress tracking.
            </p>
            <button
              onClick={openCreateForm}
              className="px-4 py-2 rounded-xl bg-[#00F2FE]/15 hover:bg-[#00F2FE]/25 text-[#00F2FE] border border-[#00F2FE]/30 text-xs font-semibold inline-flex items-center gap-1.5"
            >
              <Plus className="w-4 h-4" /> Create First Manual Milestone
            </button>
          </div>
        ) : (
          milestones.map((m) => {
            const linkedTasks =
              m.associated_tasks ||
              tasks.filter((t) => t.milestone_id === m.id || t.milestone === m.title);
            const pct = m.progress ?? m.completion_percentage ?? 0;
            const isCompleted = m.status === 'completed';

            return (
              <div
                key={m.id}
                className={`p-4 rounded-xl border space-y-3 ${
                  isCompleted
                    ? 'bg-emerald-500/[0.04] border-emerald-500/30'
                    : 'bg-white/[0.02] border-white/[0.08]'
                }`}
              >
                <div className="flex flex-col md:flex-row md:items-center justify-between gap-3">
                  <div className="space-y-1">
                    <div className="flex items-center gap-2 flex-wrap">
                      <span className="text-xs font-bold text-white">{m.title}</span>
                      <Badge variant={isCompleted ? 'emerald' : m.status === 'in_progress' ? 'glacier' : 'slate'} size="xs">
                        {String(m.status || 'upcoming').replace(/_/g, ' ').toUpperCase()}
                      </Badge>
                      <Badge variant={m.source === 'ai_generated' ? 'amber' : 'slate'} size="xs">
                        {m.source === 'ai_generated' ? 'AI Generated' : 'Manual Milestone'}
                      </Badge>
                    </div>
                    {m.description && <p className="text-xs text-[#94A3B8]">{m.description}</p>}
                  </div>

                  <div className="flex items-center gap-3 text-xs font-mono-tabular shrink-0">
                    <div className="text-right">
                      <span className="text-[10px] text-[#94A3B8] block">Window</span>
                      <span className="text-[#CBD5E1]">
                        {m.start_date || 'Start'} → {m.target_date || m.dueDate || 'TBD'}
                      </span>
                    </div>
                    <div className="text-right w-14">
                      <span className="text-[10px] text-[#94A3B8] block">Progress</span>
                      <span className="text-emerald-400 font-bold">{pct}%</span>
                    </div>

                    <div className="flex items-center gap-1">
                      {!isCompleted && (
                        <button
                          onClick={() => updateMilestone(m.id, { status: 'completed', progress: 100 })}
                          title="Mark Milestone Complete"
                          className="p-1.5 rounded-lg bg-emerald-500/15 text-emerald-400 hover:bg-emerald-500/25"
                        >
                          <Check className="w-3.5 h-3.5" />
                        </button>
                      )}
                      <button
                        onClick={() => openEditForm(m)}
                        title="Edit Milestone"
                        className="p-1.5 rounded-lg bg-white/[0.04] text-[#94A3B8] hover:text-white"
                      >
                        <Edit3 className="w-3.5 h-3.5" />
                      </button>
                      <button
                        onClick={() => deleteMilestone(m.id)}
                        title="Delete Milestone"
                        className="p-1.5 rounded-lg bg-white/[0.04] text-[#94A3B8] hover:text-rose-400"
                      >
                        <Trash2 className="w-3.5 h-3.5" />
                      </button>
                    </div>
                  </div>
                </div>

                {/* Progress Bar */}
                <div className="w-full h-1.5 bg-white/[0.06] rounded-full overflow-hidden">
                  <div
                    className={`h-full transition-all duration-500 ${isCompleted ? 'bg-emerald-400' : 'bg-[#00F2FE]'}`}
                    style={{ width: `${pct}%` }}
                  />
                </div>

                {/* Linked Kanban Tasks */}
                <div className="pt-1 flex items-center gap-2 flex-wrap text-[11px]">
                  <span className="text-[#94A3B8] font-mono-tabular">
                    Linked Tasks ({linkedTasks.length}):
                  </span>
                  {linkedTasks.length === 0 ? (
                    <span className="text-[#64748B]">No Kanban tasks linked yet. Assign tasks to "{m.title}" on the Kanban Board.</span>
                  ) : (
                    linkedTasks.map((t) => (
                      <span
                        key={t.id}
                        className="px-2 py-0.5 rounded bg-black/30 border border-white/[0.06] text-[#CBD5E1] font-mono-tabular"
                      >
                        {t.title} ({t.status})
                      </span>
                    ))
                  )}
                </div>
              </div>
            );
          })
        )}
      </div>
    </div>
  );
};
