import React, { useState } from 'react';
import { Calendar, Edit3, Flag, Plus, Trash2, X } from 'lucide-react';
import { Badge } from '../../common/Badge';
import {
  MILESTONE_STATUSES,
  PRIORITY_OPTIONS,
  getPriorityBadgeVariant,
  getStatusBadgeVariant,
} from './statusTokens';

const emptyForm = {
  title: '',
  description: '',
  deliverablesText: '',
  completion_criteria: '',
  start_date: '',
  deadline: '',
  priority: 'High',
  status: 'Not Started',
};

export const MilestoneTimelinePanel = ({
  milestones,
  projectStartDate,
  projectDeadline,
  onCreateMilestone,
  onUpdateMilestone,
  onDeleteMilestone,
}) => {
  const [modalOpen, setModalOpen] = useState(false);
  const [editingId, setEditingId] = useState(null);
  const [form, setForm] = useState(emptyForm);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState('');

  const openCreate = () => {
    setEditingId(null);
    setForm({
      ...emptyForm,
      start_date: projectStartDate || '',
      deadline: projectDeadline || '',
    });
    setError('');
    setModalOpen(true);
  };

  const openEdit = (milestone) => {
    setEditingId(milestone.id);
    setForm({
      title: milestone.title || '',
      description: milestone.description || '',
      deliverablesText: Array.isArray(milestone.deliverables)
        ? milestone.deliverables.join(', ')
        : '',
      completion_criteria: milestone.completion_criteria || '',
      start_date: milestone.start_date || '',
      deadline: milestone.deadline || '',
      priority: milestone.priority || 'Medium',
      status: milestone.status || 'Not Started',
    });
    setError('');
    setModalOpen(true);
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');
    setSubmitting(true);
    try {
      const payload = {
        title: form.title,
        description: form.description,
        deliverables: (form.deliverablesText || '')
          .split(',')
          .map((s) => s.trim())
          .filter(Boolean),
        completion_criteria: form.completion_criteria,
        start_date: form.start_date,
        deadline: form.deadline,
        priority: form.priority,
        status: form.status,
      };
      if (editingId) {
        await onUpdateMilestone(editingId, payload);
      } else {
        await onCreateMilestone(payload);
      }
      setModalOpen(false);
    } catch (err) {
      setError(err.message || 'Failed to save milestone.');
    } finally {
      setSubmitting(false);
    }
  };

  const handleQuickStatus = async (milestoneId, nextStatus) => {
    setError('');
    try {
      await onUpdateMilestone(milestoneId, { status: nextStatus });
    } catch (err) {
      setError(err.message || 'Failed to update milestone status.');
    }
  };

  const handleDelete = async (milestoneId) => {
    setError('');
    try {
      await onDeleteMilestone(milestoneId);
    } catch (err) {
      setError(err.message || 'Failed to delete milestone.');
    }
  };

  return (
    <div className="glass-panel rounded-2xl p-6 space-y-5 border-white/[0.08]">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pb-4 border-b border-white/[0.06]">
        <div>
          <h3 className="text-sm font-semibold text-white flex items-center gap-2">
            <Flag className="w-4 h-4 text-[#00F2FE]" strokeWidth={1.5} />
            Project Phases & Milestone Timeline
          </h3>
          <p className="text-xs text-[#94A3B8] mt-0.5">
            Chronologically ordered milestones with phase deadlines, priority, and live task completion
          </p>
        </div>

        <button
          type="button"
          onClick={openCreate}
          className="px-3.5 py-2 rounded-xl bg-[#00F2FE] text-[#06070B] text-xs font-bold hover:bg-[#38BDF8] transition-all flex items-center gap-1.5 w-fit shadow-[0_0_20px_rgba(0,242,254,0.45)]"
        >
          <Plus className="w-3.5 h-3.5" strokeWidth={2.5} />
          <span>Add Milestone</span>
        </button>
      </div>

      {error && (
        <div className="p-3 rounded-xl bg-[#F43F5E]/10 border border-[#F43F5E]/30 text-xs text-[#FDA4AF]">
          {error}
        </div>
      )}

      {milestones.length === 0 ? (
        <div className="p-10 text-center rounded-xl border border-dashed border-white/[0.1] bg-white/[0.02] space-y-2">
          <Flag className="w-8 h-8 text-[#00F2FE]/60 mx-auto" strokeWidth={1.5} />
          <p className="text-xs font-semibold text-white">No milestones defined yet</p>
          <p className="text-[11px] text-[#94A3B8]">
            Create major project phases to structure your timeline and link weekly execution tasks.
          </p>
        </div>
      ) : (
        <div className="relative space-y-4 pl-5 before:content-[''] before:absolute before:left-2 before:top-2 before:bottom-2 before:w-px before:bg-white/[0.1]">
          {milestones.map((m, idx) => {
            const isDelayed = m.status === 'Delayed';
            const isCompleted = m.status === 'Completed';
            return (
              <div
                key={m.id}
                className={`relative p-4 rounded-xl border transition-all ${
                  isDelayed
                    ? 'bg-[#F43F5E]/[0.05] border-[#F43F5E]/35'
                    : isCompleted
                    ? 'bg-[#10B981]/[0.04] border-[#10B981]/30'
                    : 'bg-white/[0.02] border-white/[0.08] hover:border-[#00F2FE]/30'
                }`}
              >
                {/* Timeline Node */}
                <span
                  className={`absolute -left-[18px] top-5 w-3 h-3 rounded-full border-2 border-[#06070B] ${
                    isDelayed
                      ? 'bg-[#F43F5E]'
                      : isCompleted
                      ? 'bg-[#10B981]'
                      : m.status === 'In Progress'
                      ? 'bg-[#00F2FE]'
                      : 'bg-[#64748B]'
                  }`}
                />

                <div className="flex flex-col lg:flex-row lg:items-start justify-between gap-3">
                  <div className="space-y-1.5 min-w-0">
                    <div className="flex items-center gap-2 flex-wrap">
                      <span className="text-[10px] font-mono-tabular px-1.5 py-0.5 rounded bg-white/[0.06] text-[#CBD5E1]">
                        Phase {idx + 1}
                      </span>
                      <h4 className="text-sm font-semibold text-white">{m.title}</h4>
                      <Badge variant={getStatusBadgeVariant(m.status)} size="xs">
                        {m.status}
                      </Badge>
                      <Badge variant={getPriorityBadgeVariant(m.priority)} size="xs">
                        {m.priority}
                      </Badge>
                    </div>
                    {m.description && (
                      <p className="text-xs text-[#94A3B8] leading-relaxed">{m.description}</p>
                    )}
                    {m.deliverables?.length > 0 && (
                      <p className="text-[11px] text-[#CBD5E1]">
                        <strong className="text-white">Deliverables:</strong>{' '}
                        {m.deliverables.join(', ')}
                      </p>
                    )}
                    {m.completion_criteria && (
                      <p className="text-[11px] text-[#6EE7B7]">
                        <strong>Completion Criteria:</strong> {m.completion_criteria}
                      </p>
                    )}
                    {m.ai_rationale && (
                      <p className="text-[11px] text-[#FCD34D]">
                        AI Rationale: {m.ai_rationale}
                      </p>
                    )}
                    <div className="flex items-center gap-4 text-[11px] font-mono-tabular text-[#CBD5E1] pt-1 flex-wrap">
                      <span className="flex items-center gap-1">
                        <Calendar className="w-3 h-3 text-[#00F2FE]" />
                        {m.start_date} → {m.deadline}
                      </span>
                      <span className="text-[#94A3B8]">
                        Tasks: {m.completed_tasks ?? 0}/{m.total_tasks ?? 0} completed
                      </span>
                    </div>
                  </div>

                  <div className="flex items-center gap-2 shrink-0">
                    <select
                      aria-label={`Change status for ${m.title}`}
                      value={m.status}
                      onChange={(e) => handleQuickStatus(m.id, e.target.value)}
                      className="text-[11px] px-2.5 py-1.5 rounded-lg glass-input text-white"
                    >
                      {MILESTONE_STATUSES.map((s) => (
                        <option key={s} value={s} className="bg-[#11141C]">
                          {s}
                        </option>
                      ))}
                    </select>
                    <button
                      type="button"
                      onClick={() => openEdit(m)}
                      title="Edit milestone"
                      className="p-1.5 rounded-lg bg-white/[0.04] hover:bg-white/[0.08] text-[#CBD5E1] hover:text-[#00F2FE] border border-white/[0.08]"
                    >
                      <Edit3 className="w-3.5 h-3.5" />
                    </button>
                    <button
                      type="button"
                      onClick={() => handleDelete(m.id)}
                      title="Delete milestone"
                      className="p-1.5 rounded-lg bg-white/[0.04] hover:bg-[#F43F5E]/20 text-[#CBD5E1] hover:text-[#F43F5E] border border-white/[0.08]"
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                    </button>
                  </div>
                </div>

                {/* Progress Bar */}
                <div className="mt-3 flex items-center gap-3">
                  <div className="flex-1 h-1.5 bg-white/[0.06] rounded-full overflow-hidden">
                    <div
                      className={`h-full transition-all duration-500 ${
                        isDelayed ? 'bg-[#F43F5E]' : isCompleted ? 'bg-[#10B981]' : 'bg-[#00F2FE]'
                      }`}
                      style={{ width: `${m.progress_pct ?? 0}%` }}
                    />
                  </div>
                  <span className="text-[11px] font-mono-tabular text-[#00F2FE] w-12 text-right">
                    {m.progress_pct ?? 0}%
                  </span>
                </div>
              </div>
            );
          })}
        </div>
      )}

      {/* Create / Edit Modal */}
      {modalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-[#06070B]/80 backdrop-blur-md">
          <div className="w-full max-w-lg rounded-2xl glass-modal border border-white/[0.14] overflow-hidden shadow-2xl">
            <div className="flex items-center justify-between px-6 py-4 border-b border-white/[0.08]">
              <h4 className="text-sm font-semibold text-white">
                {editingId ? 'Edit Project Milestone' : 'Create Project Milestone'}
              </h4>
              <button
                type="button"
                onClick={() => setModalOpen(false)}
                className="p-1 rounded-lg text-[#94A3B8] hover:text-white"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            <form onSubmit={handleSubmit} className="p-6 space-y-4">
              <div className="space-y-1">
                <label className="text-xs font-medium text-[#CBD5E1]">Milestone Title *</label>
                <input
                  required
                  value={form.title}
                  onChange={(e) => setForm({ ...form, title: e.target.value })}
                  placeholder="e.g. Phase 1: Architecture & Data Pipeline"
                  className="w-full text-xs px-3 py-2 rounded-lg glass-input"
                />
              </div>

              <div className="space-y-1">
                <label className="text-xs font-medium text-[#CBD5E1]">Description</label>
                <textarea
                  rows={2}
                  value={form.description}
                  onChange={(e) => setForm({ ...form, description: e.target.value })}
                  placeholder="Phase scope and objectives..."
                  className="w-full text-xs px-3 py-2 rounded-lg glass-input resize-none"
                />
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div className="space-y-1">
                  <label className="text-xs font-medium text-[#CBD5E1]">
                    Expected Deliverables (comma-separated)
                  </label>
                  <input
                    value={form.deliverablesText}
                    onChange={(e) => setForm({ ...form, deliverablesText: e.target.value })}
                    placeholder="e.g. REST API, DB Schema, Unit Tests"
                    className="w-full text-xs px-3 py-2 rounded-lg glass-input"
                  />
                </div>
                <div className="space-y-1">
                  <label className="text-xs font-medium text-[#CBD5E1]">Completion Criteria</label>
                  <input
                    value={form.completion_criteria}
                    onChange={(e) => setForm({ ...form, completion_criteria: e.target.value })}
                    placeholder="e.g. All endpoints passing tests"
                    className="w-full text-xs px-3 py-2 rounded-lg glass-input"
                  />
                </div>
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div className="space-y-1">
                  <label className="text-xs font-medium text-[#CBD5E1]">Start Date *</label>
                  <input
                    type="date"
                    required
                    value={form.start_date}
                    onChange={(e) => setForm({ ...form, start_date: e.target.value })}
                    className="w-full text-xs px-3 py-2 rounded-lg glass-input"
                  />
                </div>
                <div className="space-y-1">
                  <label className="text-xs font-medium text-[#CBD5E1]">Deadline *</label>
                  <input
                    type="date"
                    required
                    value={form.deadline}
                    onChange={(e) => setForm({ ...form, deadline: e.target.value })}
                    className="w-full text-xs px-3 py-2 rounded-lg glass-input"
                  />
                </div>
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div className="space-y-1">
                  <label className="text-xs font-medium text-[#CBD5E1]">Priority</label>
                  <select
                    value={form.priority}
                    onChange={(e) => setForm({ ...form, priority: e.target.value })}
                    className="w-full text-xs px-3 py-2 rounded-lg glass-input"
                  >
                    {PRIORITY_OPTIONS.map((p) => (
                      <option key={p} value={p} className="bg-[#11141C]">
                        {p}
                      </option>
                    ))}
                  </select>
                </div>
                <div className="space-y-1">
                  <label className="text-xs font-medium text-[#CBD5E1]">Status</label>
                  <select
                    value={form.status}
                    onChange={(e) => setForm({ ...form, status: e.target.value })}
                    className="w-full text-xs px-3 py-2 rounded-lg glass-input"
                  >
                    {MILESTONE_STATUSES.map((s) => (
                      <option key={s} value={s} className="bg-[#11141C]">
                        {s}
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              {error && <p className="text-xs text-[#F43F5E]">{error}</p>}

              <div className="flex justify-end gap-2 pt-3 border-t border-white/[0.08]">
                <button
                  type="button"
                  onClick={() => setModalOpen(false)}
                  className="px-4 py-2 rounded-lg text-xs text-[#CBD5E1] hover:text-white"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={submitting}
                  className="px-4 py-2 rounded-xl bg-[#00F2FE] text-[#06070B] text-xs font-bold disabled:opacity-50"
                >
                  {submitting ? 'Saving...' : editingId ? 'Update Milestone' : 'Create Milestone'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
};
