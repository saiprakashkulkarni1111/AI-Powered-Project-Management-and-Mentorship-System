import React, { useState } from 'react';
import { CalendarDays, Edit3, Plus, RefreshCw, Trash2, UserCheck, X } from 'lucide-react';
import { Badge } from '../../common/Badge';
import {
  PRIORITY_OPTIONS,
  TASK_STATUSES,
  getPriorityBadgeVariant,
  getStatusBadgeVariant,
} from './statusTokens';

export const WeeklyExecutionPlanner = ({
  weeklyPlan,
  milestones,
  members,
  projectStartDate,
  projectDeadline,
  onGeneratePlan,
  onCreateTask,
  onUpdateTask,
  onRescheduleTask,
  onDeleteTask,
}) => {
  const [startDateInput, setStartDateInput] = useState(projectStartDate || '');
  const [deadlineInput, setDeadlineInput] = useState(projectDeadline || '');
  const [generating, setGenerating] = useState(false);

  const [taskModalOpen, setTaskModalOpen] = useState(false);
  const [editingTask, setEditingTask] = useState(null);
  const [taskForm, setTaskForm] = useState({
    title: '',
    description: '',
    assigned_to: '',
    milestone_id: '',
    week_number: 1,
    start_date: '',
    due_date: '',
    priority: 'Medium',
    status: 'Pending',
  });

  const [rescheduleTarget, setRescheduleTarget] = useState(null);
  const [rescheduleForm, setRescheduleForm] = useState({
    week_number: '',
    start_date: '',
    due_date: '',
  });
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');

  const weeks = weeklyPlan?.weeks || [];

  const handleGenerate = async (e) => {
    e.preventDefault();
    setError('');
    setGenerating(true);
    try {
      await onGeneratePlan({
        start_date: startDateInput || projectStartDate,
        deadline: deadlineInput || projectDeadline,
      });
    } catch (err) {
      setError(err.message || 'Unable to generate weekly plan.');
    } finally {
      setGenerating(false);
    }
  };

  const openCreateTask = (weekDoc = null) => {
    setEditingTask(null);
    setTaskForm({
      title: '',
      description: '',
      assigned_to: members[0]?.id || '',
      milestone_id: milestones[0]?.id || '',
      week_number: weekDoc ? weekDoc.week_number : weeks[0]?.week_number || 1,
      start_date: weekDoc?.start_date || projectStartDate || '',
      due_date: weekDoc?.end_date || projectDeadline || '',
      priority: 'Medium',
      status: 'Pending',
    });
    setError('');
    setTaskModalOpen(true);
  };

  const openEditTask = (task) => {
    setEditingTask(task);
    setTaskForm({
      title: task.title || '',
      description: task.description || '',
      assigned_to: task.assigned_to || members[0]?.id || '',
      milestone_id: task.milestone_id || '',
      week_number: task.week_number || 1,
      start_date: task.start_date || '',
      due_date: task.due_date || '',
      priority: task.priority || 'Medium',
      status: task.status || 'Pending',
    });
    setError('');
    setTaskModalOpen(true);
  };

  const handleTaskSubmit = async (e) => {
    e.preventDefault();
    setError('');
    setSaving(true);
    try {
      const payload = {
        ...taskForm,
        week_number: Number(taskForm.week_number),
        milestone_id: taskForm.milestone_id || null,
      };
      if (editingTask) {
        await onUpdateTask(editingTask.id, payload);
      } else {
        await onCreateTask(payload);
      }
      setTaskModalOpen(false);
    } catch (err) {
      setError(err.message || 'Failed to save task.');
    } finally {
      setSaving(false);
    }
  };

  const openRescheduleModal = (task) => {
    setRescheduleTarget(task);
    setRescheduleForm({
      week_number: task.week_number || 1,
      start_date: task.start_date || '',
      due_date: task.due_date || '',
    });
    setError('');
  };

  const handleRescheduleSubmit = async (e) => {
    e.preventDefault();
    if (!rescheduleTarget) return;
    setError('');
    setSaving(true);
    try {
      await onRescheduleTask(rescheduleTarget.id, {
        week_number: Number(rescheduleForm.week_number),
        start_date: rescheduleForm.start_date,
        due_date: rescheduleForm.due_date,
      });
      setRescheduleTarget(null);
    } catch (err) {
      setError(err.message || 'Failed to reschedule task.');
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="space-y-5">
      {/* Plan Generator Control Bar */}
      <div className="glass-panel rounded-2xl p-5 border-white/[0.08] space-y-4">
        <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-4">
          <div>
            <h3 className="text-sm font-semibold text-white flex items-center gap-2">
              <CalendarDays className="w-4 h-4 text-[#00F2FE]" strokeWidth={1.5} />
              Week-wise Execution Plan Generator
            </h3>
            <p className="text-xs text-[#94A3B8] mt-0.5">
              Divide the project window into weekly sprints, assign tasks to real team members, and reschedule as needed
            </p>
          </div>

          <button
            type="button"
            onClick={() => openCreateTask(weeks[0] || null)}
            disabled={members.length === 0}
            className="px-3.5 py-2 rounded-xl bg-[#00F2FE] text-[#06070B] text-xs font-bold hover:bg-[#38BDF8] disabled:opacity-40 flex items-center gap-1.5 w-fit"
          >
            <Plus className="w-3.5 h-3.5" strokeWidth={2.5} />
            <span>Create Weekly Task</span>
          </button>
        </div>

        <form onSubmit={handleGenerate} className="grid grid-cols-1 sm:grid-cols-3 gap-3 items-end pt-2 border-t border-white/[0.06]">
          <div className="space-y-1">
            <label className="text-[11px] font-medium text-[#CBD5E1]">Project Start Date</label>
            <input
              type="date"
              required
              value={startDateInput || projectStartDate || ''}
              onChange={(e) => setStartDateInput(e.target.value)}
              className="w-full text-xs px-3 py-2 rounded-lg glass-input"
            />
          </div>
          <div className="space-y-1">
            <label className="text-[11px] font-medium text-[#CBD5E1]">Project Deadline</label>
            <input
              type="date"
              required
              value={deadlineInput || projectDeadline || ''}
              onChange={(e) => setDeadlineInput(e.target.value)}
              className="w-full text-xs px-3 py-2 rounded-lg glass-input"
            />
          </div>
          <button
            type="submit"
            disabled={generating}
            className="px-4 py-2 rounded-xl bg-[#14B8A6]/20 hover:bg-[#14B8A6]/30 text-[#14B8A6] border border-[#14B8A6]/40 text-xs font-semibold flex items-center justify-center gap-2 transition-all h-[34px]"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${generating ? 'animate-spin' : ''}`} />
            <span>{generating ? 'Generating Weeks...' : 'Generate Weekly Plan'}</span>
          </button>
        </form>

        {error && (
          <div className="p-3 rounded-xl bg-[#F43F5E]/10 border border-[#F43F5E]/30 text-xs text-[#FDA4AF]">
            {error}
          </div>
        )}
      </div>

      {/* Weekly Calendar / Timeline Grid */}
      {weeks.length === 0 ? (
        <div className="glass-panel rounded-2xl p-10 text-center border-white/[0.08] space-y-2">
          <CalendarDays className="w-8 h-8 text-[#00F2FE]/60 mx-auto" />
          <p className="text-xs font-semibold text-white">No weekly plan generated yet</p>
          <p className="text-[11px] text-[#94A3B8]">
            Set your project start date and deadline above, then click &ldquo;Generate Weekly Plan&rdquo;.
          </p>
        </div>
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          {weeks.map((week) => (
            <div
              key={week.week_number}
              className="glass-panel rounded-2xl p-5 border-white/[0.08] space-y-4 flex flex-col justify-between"
            >
              <div className="space-y-3">
                <div className="flex items-center justify-between gap-2 pb-3 border-b border-white/[0.06]">
                  <div>
                    <div className="flex items-center gap-2">
                      <span className="text-xs font-mono-tabular font-bold text-[#00F2FE]">
                        {week.label}
                      </span>
                      <span className="text-[11px] font-mono-tabular text-[#94A3B8]">
                        {week.start_date} → {week.end_date}
                      </span>
                    </div>
                    {week.milestones?.length > 0 && (
                      <div className="flex flex-wrap gap-1.5 mt-1.5">
                        {week.milestones.map((m) => (
                          <Badge key={m.id} variant={getStatusBadgeVariant(m.status)} size="xs">
                            {m.title}
                          </Badge>
                        ))}
                      </div>
                    )}
                  </div>

                  <div className="flex items-center gap-2">
                    <span className="text-xs font-mono-tabular text-[#10B981] font-semibold">
                      {week.completion_pct}%
                    </span>
                    <button
                      type="button"
                      onClick={() => openCreateTask(week)}
                      disabled={members.length === 0}
                      title={`Add task to ${week.label}`}
                      className="p-1.5 rounded-lg bg-white/[0.05] hover:bg-[#00F2FE]/15 text-[#CBD5E1] hover:text-[#00F2FE] border border-white/[0.08]"
                    >
                      <Plus className="w-3.5 h-3.5" />
                    </button>
                  </div>
                </div>

                {/* Task list inside week */}
                {week.tasks.length === 0 ? (
                  <p className="text-[11px] text-[#64748B] italic py-4 text-center">
                    No tasks scheduled for {week.label}.
                  </p>
                ) : (
                  <div className="space-y-2.5">
                    {week.tasks.map((task) => (
                      <div
                        key={task.id}
                        className={`p-3 rounded-xl border transition-all ${
                          task.status === 'Delayed'
                            ? 'bg-[#F43F5E]/[0.06] border-[#F43F5E]/35'
                            : 'bg-white/[0.03] border-white/[0.06]'
                        }`}
                      >
                        <div className="flex items-start justify-between gap-2">
                          <div className="space-y-1 min-w-0">
                            <div className="flex items-center gap-1.5 flex-wrap">
                              <Badge variant={getPriorityBadgeVariant(task.priority)} size="xs">
                                {task.priority}
                              </Badge>
                              <Badge variant={getStatusBadgeVariant(task.status)} size="xs">
                                {task.status}
                              </Badge>
                              {task.milestone_title && (
                                <span className="text-[10px] font-mono-tabular text-[#94A3B8] truncate max-w-[180px]">
                                  • {task.milestone_title}
                                </span>
                              )}
                            </div>
                            <h5 className="text-xs font-semibold text-white">{task.title}</h5>
                            {task.description && (
                              <p className="text-[11px] text-[#94A3B8] line-clamp-2">
                                {task.description}
                              </p>
                            )}
                            {(task.duration_days || task.estimated_hours || task.dependencies?.length > 0) && (
                              <p className="text-[10px] font-mono-tabular text-[#CBD5E1]">
                                {task.duration_days ? `${task.duration_days}d` : ''}
                                {task.estimated_hours ? ` (~${task.estimated_hours}h)` : ''}
                                {task.dependencies?.length > 0
                                  ? ` • Deps: ${task.dependencies.join(', ')}`
                                  : ''}
                              </p>
                            )}
                          </div>

                          <div className="flex items-center gap-1 shrink-0">
                            <button
                              type="button"
                              onClick={() => openRescheduleModal(task)}
                              title="Reschedule task"
                              className="p-1 rounded bg-white/[0.04] hover:bg-white/[0.1] text-[#CBD5E1] hover:text-[#F59E0B]"
                            >
                              <RefreshCw className="w-3 h-3" />
                            </button>
                            <button
                              type="button"
                              onClick={() => openEditTask(task)}
                              title="Edit task"
                              className="p-1 rounded bg-white/[0.04] hover:bg-white/[0.1] text-[#CBD5E1] hover:text-[#00F2FE]"
                            >
                              <Edit3 className="w-3 h-3" />
                            </button>
                            <button
                              type="button"
                              onClick={() => onDeleteTask(task.id)}
                              title="Delete task"
                              className="p-1 rounded bg-white/[0.04] hover:bg-[#F43F5E]/20 text-[#CBD5E1] hover:text-[#F43F5E]"
                            >
                              <Trash2 className="w-3 h-3" />
                            </button>
                          </div>
                        </div>

                        <div className="flex flex-wrap items-center justify-between gap-2 mt-2.5 pt-2 border-t border-white/[0.05] text-[10px] font-mono-tabular text-[#CBD5E1]">
                          <span className="flex items-center gap-1 text-[#00F2FE]">
                            <UserCheck className="w-3 h-3" />
                            {task.assigned_member?.name || 'Unassigned'}
                          </span>
                          <span>
                            {task.start_date} → {task.due_date}
                          </span>
                          <select
                            aria-label={`Status for ${task.title}`}
                            value={task.status}
                            onChange={(e) => onUpdateTask(task.id, { status: e.target.value })}
                            className="text-[10px] px-2 py-1 rounded glass-input"
                          >
                            {TASK_STATUSES.map((s) => (
                              <option key={s} value={s} className="bg-[#11141C]">
                                {s}
                              </option>
                            ))}
                          </select>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>

              <div className="w-full h-1 bg-white/[0.06] rounded-full overflow-hidden">
                <div
                  className="h-full bg-[#14B8A6] transition-all duration-300"
                  style={{ width: `${week.completion_pct}%` }}
                />
              </div>
            </div>
          ))}
        </div>
      )}

      {/* Create / Edit Task Modal */}
      {taskModalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-[#06070B]/80 backdrop-blur-md">
          <div className="w-full max-w-lg rounded-2xl glass-modal border border-white/[0.14] overflow-hidden shadow-2xl">
            <div className="flex items-center justify-between px-6 py-4 border-b border-white/[0.08]">
              <h4 className="text-sm font-semibold text-white">
                {editingTask ? 'Edit Weekly Task' : 'Create Weekly Task'}
              </h4>
              <button
                type="button"
                onClick={() => setTaskModalOpen(false)}
                className="p-1 rounded-lg text-[#94A3B8] hover:text-white"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            <form onSubmit={handleTaskSubmit} className="p-6 space-y-3.5">
              <div className="space-y-1">
                <label className="text-xs font-medium text-[#CBD5E1]">Task Name *</label>
                <input
                  required
                  value={taskForm.title}
                  onChange={(e) => setTaskForm({ ...taskForm, title: e.target.value })}
                  placeholder="e.g. Implement weekly progress aggregation API"
                  className="w-full text-xs px-3 py-2 rounded-lg glass-input"
                />
              </div>

              <div className="space-y-1">
                <label className="text-xs font-medium text-[#CBD5E1]">Description</label>
                <textarea
                  rows={2}
                  value={taskForm.description}
                  onChange={(e) => setTaskForm({ ...taskForm, description: e.target.value })}
                  className="w-full text-xs px-3 py-2 rounded-lg glass-input resize-none"
                />
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div className="space-y-1">
                  <label className="text-xs font-medium text-[#CBD5E1]">Assigned Member *</label>
                  <select
                    required
                    value={taskForm.assigned_to}
                    onChange={(e) => setTaskForm({ ...taskForm, assigned_to: e.target.value })}
                    className="w-full text-xs px-3 py-2 rounded-lg glass-input"
                  >
                    <option value="" className="bg-[#11141C]">Select member</option>
                    {members.map((m) => (
                      <option key={m.id} value={m.id} className="bg-[#11141C]">
                        {m.name} ({m.role})
                      </option>
                    ))}
                  </select>
                </div>

                <div className="space-y-1">
                  <label className="text-xs font-medium text-[#CBD5E1]">Milestone</label>
                  <select
                    value={taskForm.milestone_id}
                    onChange={(e) => setTaskForm({ ...taskForm, milestone_id: e.target.value })}
                    className="w-full text-xs px-3 py-2 rounded-lg glass-input"
                  >
                    <option value="" className="bg-[#11141C]">Unlinked</option>
                    {milestones.map((m) => (
                      <option key={m.id} value={m.id} className="bg-[#11141C]">
                        {m.title}
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              <div className="grid grid-cols-3 gap-3">
                <div className="space-y-1">
                  <label className="text-xs font-medium text-[#CBD5E1]">Week</label>
                  <select
                    value={taskForm.week_number}
                    onChange={(e) => setTaskForm({ ...taskForm, week_number: Number(e.target.value) })}
                    className="w-full text-xs px-3 py-2 rounded-lg glass-input"
                  >
                    {weeks.map((w) => (
                      <option key={w.week_number} value={w.week_number} className="bg-[#11141C]">
                        {w.label}
                      </option>
                    ))}
                  </select>
                </div>

                <div className="space-y-1">
                  <label className="text-xs font-medium text-[#CBD5E1]">Start Date *</label>
                  <input
                    type="date"
                    required
                    value={taskForm.start_date}
                    onChange={(e) => setTaskForm({ ...taskForm, start_date: e.target.value })}
                    className="w-full text-xs px-3 py-2 rounded-lg glass-input"
                  />
                </div>

                <div className="space-y-1">
                  <label className="text-xs font-medium text-[#CBD5E1]">Due Date *</label>
                  <input
                    type="date"
                    required
                    value={taskForm.due_date}
                    onChange={(e) => setTaskForm({ ...taskForm, due_date: e.target.value })}
                    className="w-full text-xs px-3 py-2 rounded-lg glass-input"
                  />
                </div>
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div className="space-y-1">
                  <label className="text-xs font-medium text-[#CBD5E1]">Priority</label>
                  <select
                    value={taskForm.priority}
                    onChange={(e) => setTaskForm({ ...taskForm, priority: e.target.value })}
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
                    value={taskForm.status}
                    onChange={(e) => setTaskForm({ ...taskForm, status: e.target.value })}
                    className="w-full text-xs px-3 py-2 rounded-lg glass-input"
                  >
                    {TASK_STATUSES.map((s) => (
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
                  onClick={() => setTaskModalOpen(false)}
                  className="px-4 py-2 rounded-lg text-xs text-[#CBD5E1]"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={saving}
                  className="px-4 py-2 rounded-xl bg-[#00F2FE] text-[#06070B] text-xs font-bold disabled:opacity-50"
                >
                  {saving ? 'Saving...' : editingTask ? 'Update Task' : 'Create Task'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Reschedule Modal */}
      {rescheduleTarget && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-[#06070B]/80 backdrop-blur-md">
          <div className="w-full max-w-md rounded-2xl glass-modal border border-white/[0.14] overflow-hidden shadow-2xl">
            <div className="flex items-center justify-between px-6 py-4 border-b border-white/[0.08]">
              <h4 className="text-sm font-semibold text-white">
                Reschedule Task: {rescheduleTarget.title}
              </h4>
              <button
                type="button"
                onClick={() => setRescheduleTarget(null)}
                className="p-1 rounded-lg text-[#94A3B8] hover:text-white"
              >
                <X className="w-4 h-4" />
              </button>
            </div>
            <form onSubmit={handleRescheduleSubmit} className="p-6 space-y-4">
              <div className="space-y-1">
                <label className="text-xs font-medium text-[#CBD5E1]">Target Week</label>
                <select
                  value={rescheduleForm.week_number}
                  onChange={(e) => {
                    const wkNum = Number(e.target.value);
                    const wkObj = weeks.find((w) => w.week_number === wkNum);
                    setRescheduleForm({
                      week_number: wkNum,
                      start_date: wkObj?.start_date || rescheduleForm.start_date,
                      due_date: wkObj?.end_date || rescheduleForm.due_date,
                    });
                  }}
                  className="w-full text-xs px-3 py-2 rounded-lg glass-input"
                >
                  {weeks.map((w) => (
                    <option key={w.week_number} value={w.week_number} className="bg-[#11141C]">
                      {w.label} ({w.start_date} → {w.end_date})
                    </option>
                  ))}
                </select>
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div className="space-y-1">
                  <label className="text-xs font-medium text-[#CBD5E1]">New Start Date</label>
                  <input
                    type="date"
                    required
                    value={rescheduleForm.start_date}
                    onChange={(e) => setRescheduleForm({ ...rescheduleForm, start_date: e.target.value })}
                    className="w-full text-xs px-3 py-2 rounded-lg glass-input"
                  />
                </div>
                <div className="space-y-1">
                  <label className="text-xs font-medium text-[#CBD5E1]">New Due Date</label>
                  <input
                    type="date"
                    required
                    value={rescheduleForm.due_date}
                    onChange={(e) => setRescheduleForm({ ...rescheduleForm, due_date: e.target.value })}
                    className="w-full text-xs px-3 py-2 rounded-lg glass-input"
                  />
                </div>
              </div>

              {error && <p className="text-xs text-[#F43F5E]">{error}</p>}

              <div className="flex justify-end gap-2 pt-2 border-t border-white/[0.08]">
                <button
                  type="button"
                  onClick={() => setRescheduleTarget(null)}
                  className="px-4 py-2 rounded-lg text-xs text-[#CBD5E1]"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={saving}
                  className="px-4 py-2 rounded-xl bg-[#00F2FE] text-[#06070B] text-xs font-bold"
                >
                  {saving ? 'Updating...' : 'Apply New Schedule'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
};
