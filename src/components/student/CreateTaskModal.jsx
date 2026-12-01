import React, { useState, useEffect } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import { useApp } from '../../context/AppContext';
import { X, Plus, CheckSquare, Trash2, AlertCircle } from 'lucide-react';

export const CreateTaskModal = () => {
  const {
    createTaskModalOpen,
    setCreateTaskModalOpen,
    addTask,
    milestones = [],
    createMilestone,
    project,
    currentUser
  } = useApp();

  const [title, setTitle] = useState('');
  const [description, setDescription] = useState('');
  const [priority, setPriority] = useState('P1');
  const [status, setStatus] = useState('backlog');
  const [milestone, setMilestone] = useState('Unassigned');
  const [dueDate, setDueDate] = useState('');
  const [subtasks, setSubtasks] = useState([]);
  const [subtaskInput, setSubtaskInput] = useState('');

  // Quick inline milestone creation
  const [creatingMilestone, setCreatingMilestone] = useState(false);
  const [newMilestoneTitle, setNewMilestoneTitle] = useState('');
  const [newMilestoneDate, setNewMilestoneDate] = useState('');

  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    if (createTaskModalOpen) {
      setError('');
      setMilestone(milestones[0]?.title || 'Unassigned');
    }
  }, [createTaskModalOpen, milestones]);

  if (!createTaskModalOpen) return null;

  const handleAddSubtask = () => {
    if (subtaskInput.trim()) {
      setSubtasks([
        ...subtasks,
        { id: `st-${Date.now()}-${subtasks.length}`, title: subtaskInput.trim(), done: false }
      ]);
      setSubtaskInput('');
    }
  };

  const handleQuickCreateMilestone = async () => {
    if (!newMilestoneTitle.trim()) return;
    setError('');
    try {
      const created = await createMilestone({
        title: newMilestoneTitle.trim(),
        target_date: newMilestoneDate || '',
        status: 'in_progress'
      });
      if (created) {
        setMilestone(created.title);
        setCreatingMilestone(false);
        setNewMilestoneTitle('');
        setNewMilestoneDate('');
      }
    } catch (err) {
      setError(err.message || 'Failed to create milestone.');
    }
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');
    if (!project?.id) {
      setError('Please select or create a project before creating a task.');
      return;
    }
    if (!title.trim()) {
      setError('Task title is required.');
      return;
    }

    const matchedMilestone = milestones.find((m) => m.title === milestone);

    setSubmitting(true);
    try {
      await addTask({
        title: title.trim(),
        description: description.trim(),
        priority,
        status,
        milestone: milestone || 'Unassigned',
        milestone_id: matchedMilestone?.id || null,
        dueDate: dueDate || '',
        assignee: currentUser,
        subtasks
      });

      setTitle('');
      setDescription('');
      setPriority('P1');
      setStatus('backlog');
      setDueDate('');
      setSubtasks([]);
      setCreateTaskModalOpen(false);
    } catch (err) {
      setError(err.message || 'Failed to deploy task to board.');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <AnimatePresence>
      <div className="fixed inset-0 z-50 flex items-center justify-center p-4">
        <motion.div
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          exit={{ opacity: 0 }}
          onClick={() => setCreateTaskModalOpen(false)}
          className="fixed inset-0 bg-[#0B0D12]/80 backdrop-blur-md"
        />

        <motion.div
          initial={{ opacity: 0, scale: 0.96, y: 10 }}
          animate={{ opacity: 1, scale: 1, y: 0 }}
          exit={{ opacity: 0, scale: 0.96, y: 10 }}
          className="relative w-full max-w-lg rounded-2xl glass-modal z-10 overflow-hidden shadow-2xl border border-white/[0.12] max-h-[90vh] flex flex-col"
        >
          <div className="flex items-center justify-between px-6 py-4 border-b border-white/[0.08] bg-white/[0.02]">
            <div className="flex items-center gap-2">
              <CheckSquare className="w-5 h-5 text-[#38BDF8]" strokeWidth={1.5} />
              <h3 className="text-sm font-semibold text-[#F1F5F9]">
                Create Engineering Task
              </h3>
            </div>
            <button
              onClick={() => setCreateTaskModalOpen(false)}
              className="p-1.5 rounded-lg text-[#94A3B8] hover:text-[#F1F5F9] hover:bg-white/[0.06]"
            >
              <X className="w-4 h-4" />
            </button>
          </div>

          <form onSubmit={handleSubmit} className="p-6 space-y-4 overflow-y-auto">
            {error && (
              <div className="p-3 rounded-xl bg-rose-500/10 border border-rose-500/30 text-xs text-rose-300 flex items-center gap-2">
                <AlertCircle className="w-4 h-4 shrink-0" />
                <span>{error}</span>
              </div>
            )}

            <div className="space-y-1.5">
              <label className="text-xs font-medium text-[#94A3B8]">Task Title *</label>
              <input
                type="text"
                required
                placeholder="e.g. Implement URL lexical feature extraction"
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                className="w-full text-xs px-3 py-2 rounded-lg glass-input text-[#F1F5F9]"
              />
            </div>

            <div className="space-y-1.5">
              <label className="text-xs font-medium text-[#94A3B8]">
                Technical Description &amp; Acceptance Criteria
              </label>
              <textarea
                rows={3}
                placeholder="Describe technical steps, dataset requirements, or acceptance criteria..."
                value={description}
                onChange={(e) => setDescription(e.target.value)}
                className="w-full text-xs px-3 py-2 rounded-lg glass-input text-[#F1F5F9] resize-none"
              />
            </div>

            <div className="grid grid-cols-2 sm:grid-cols-3 gap-3">
              <div className="space-y-1.5">
                <label className="text-xs font-medium text-[#94A3B8]">Priority</label>
                <select
                  value={priority}
                  onChange={(e) => setPriority(e.target.value)}
                  className="w-full text-xs px-3 py-2 rounded-lg bg-[#0B0D12] text-[#F1F5F9] border border-white/[0.12]"
                >
                  <option value="P0">P0 - Critical</option>
                  <option value="P1">P1 - Core</option>
                  <option value="P2">P2 - Normal</option>
                </select>
              </div>

              <div className="space-y-1.5">
                <label className="text-xs font-medium text-[#94A3B8]">Initial Column</label>
                <select
                  value={status}
                  onChange={(e) => setStatus(e.target.value)}
                  className="w-full text-xs px-3 py-2 rounded-lg bg-[#0B0D12] text-[#F1F5F9] border border-white/[0.12]"
                >
                  <option value="backlog">Backlog</option>
                  <option value="in_progress">In Progress</option>
                  <option value="in_review">In Review</option>
                  <option value="completed">Completed</option>
                </select>
              </div>

              <div className="space-y-1.5 col-span-2 sm:col-span-1">
                <label className="text-xs font-medium text-[#94A3B8]">Due Date</label>
                <input
                  type="date"
                  value={dueDate}
                  onChange={(e) => setDueDate(e.target.value)}
                  className="w-full text-xs px-3 py-2 rounded-lg bg-[#0B0D12] text-[#F1F5F9] border border-white/[0.12]"
                />
              </div>
            </div>

            {/* Associated Milestone */}
            <div className="space-y-1.5">
              <div className="flex items-center justify-between">
                <label className="text-xs font-medium text-[#94A3B8]">Associated Milestone</label>
                <button
                  type="button"
                  onClick={() => setCreatingMilestone(!creatingMilestone)}
                  className="text-[11px] text-[#00F2FE] hover:underline flex items-center gap-1"
                >
                  <Plus className="w-3 h-3" />
                  {creatingMilestone ? 'Cancel New Milestone' : 'Create New Milestone'}
                </button>
              </div>

              {creatingMilestone ? (
                <div className="p-3 rounded-xl bg-white/[0.03] border border-[#00F2FE]/30 space-y-2">
                  <input
                    type="text"
                    placeholder="New Milestone Title (e.g. M1: Data Pipeline)"
                    value={newMilestoneTitle}
                    onChange={(e) => setNewMilestoneTitle(e.target.value)}
                    className="w-full text-xs px-3 py-1.5 rounded-lg glass-input text-white"
                  />
                  <div className="flex items-center gap-2">
                    <input
                      type="date"
                      value={newMilestoneDate}
                      onChange={(e) => setNewMilestoneDate(e.target.value)}
                      className="text-xs px-2.5 py-1.5 rounded-lg bg-[#0B0D12] text-white border border-white/[0.12]"
                    />
                    <button
                      type="button"
                      onClick={handleQuickCreateMilestone}
                      className="px-3 py-1.5 rounded-lg bg-[#00F2FE] text-[#06070B] text-xs font-bold"
                    >
                      Save Milestone
                    </button>
                  </div>
                </div>
              ) : (
                <select
                  value={milestone}
                  onChange={(e) => setMilestone(e.target.value)}
                  className="w-full text-xs px-3 py-2 rounded-lg bg-[#0B0D12] text-[#F1F5F9] border border-white/[0.12]"
                >
                  <option value="Unassigned">Unassigned (No Milestone)</option>
                  {milestones.map((m) => (
                    <option key={m.id} value={m.title}>
                      {m.title}
                    </option>
                  ))}
                </select>
              )}
            </div>

            {/* Subtasks Checklist */}
            <div className="space-y-2 pt-1">
              <label className="text-xs font-medium text-[#94A3B8]">
                Checklist / Subtasks
              </label>
              <div className="flex gap-2">
                <input
                  type="text"
                  placeholder="Add verifiable subtask..."
                  value={subtaskInput}
                  onChange={(e) => setSubtaskInput(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter') {
                      e.preventDefault();
                      handleAddSubtask();
                    }
                  }}
                  className="flex-1 text-xs px-3 py-1.5 rounded-lg glass-input text-[#F1F5F9]"
                />
                <button
                  type="button"
                  onClick={handleAddSubtask}
                  className="px-3 py-1.5 rounded-lg bg-white/[0.06] text-xs font-medium text-[#F1F5F9] hover:bg-white/[0.1] border border-white/[0.08]"
                >
                  Add
                </button>
              </div>

              <div className="space-y-1 max-h-28 overflow-y-auto">
                {subtasks.map((st) => (
                  <div key={st.id} className="flex items-center justify-between text-xs text-[#CBD5E1] px-2 py-1 rounded bg-white/[0.02]">
                    <span className="truncate">• {st.title}</span>
                    <button
                      type="button"
                      onClick={() => setSubtasks(subtasks.filter((x) => x.id !== st.id))}
                      className="text-[#94A3B8] hover:text-rose-400"
                    >
                      <Trash2 className="w-3 h-3" />
                    </button>
                  </div>
                ))}
              </div>
            </div>

            <div className="flex items-center justify-end gap-3 pt-3 border-t border-white/[0.08]">
              <button
                type="button"
                onClick={() => setCreateTaskModalOpen(false)}
                className="px-4 py-2 rounded-lg text-xs font-medium text-[#CBD5E1] hover:text-white"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={submitting}
                className="px-4 py-2 rounded-xl bg-[#00F2FE] text-[#06070B] text-xs font-bold hover:bg-[#38BDF8] disabled:opacity-50 transition-all shadow-[0_0_24px_rgba(0,242,254,0.45)]"
              >
                {submitting ? 'Saving to MongoDB...' : 'Deploy Task to Board'}
              </button>
            </div>
          </form>
        </motion.div>
      </div>
    </AnimatePresence>
  );
};
