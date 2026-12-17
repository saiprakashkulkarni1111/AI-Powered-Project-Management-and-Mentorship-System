import React, { useState, useEffect } from 'react';
import { useApp } from '../../context/AppContext';
import { api } from '../../services/api';
import { TaskCard } from './TaskCard';
import {
  Plus,
  CircleDot,
  Clock,
  CheckCircle2,
  AlertCircle,
  Search,
  X,
  Trash2,
  Activity,
  Ban
} from 'lucide-react';

export const KanbanBoard = () => {
  const {
    tasks = [],
    milestones = [],
    setCreateTaskModalOpen,
    moveTask,
    updateTaskDetails,
    deleteTask,
    project
  } = useApp();

  const [dragOverCol, setDragOverCol] = useState(null);
  const [priorityFilter, setPriorityFilter] = useState('all');
  const [milestoneFilter, setMilestoneFilter] = useState('all');
  const [searchTerm, setSearchTerm] = useState('');

  // Task Inspect / Edit Modal
  const [editingTask, setEditingTask] = useState(null);
  const [editTitle, setEditTitle] = useState('');
  const [editDesc, setEditDesc] = useState('');
  const [editPriority, setEditPriority] = useState('P1');
  const [editMilestone, setEditMilestone] = useState('Unassigned');
  const [editStatus, setEditStatus] = useState('backlog');
  const [editDueDate, setEditDueDate] = useState('');
  const [editSubtasks, setEditSubtasks] = useState([]);
  const [editDependencies, setEditDependencies] = useState([]);
  const [editEvidenceUrl, setEditEvidenceUrl] = useState('');
  const [editEvidenceNotes, setEditEvidenceNotes] = useState('');
  const [newSubInput, setNewSubInput] = useState('');
  const [taskLogs, setTaskLogs] = useState([]);
  const [savingEdit, setSavingEdit] = useState(false);

  const openTaskModal = async (task) => {
    setEditingTask(task);
    setEditTitle(task.title || '');
    setEditDesc(task.description || '');
    setEditPriority(task.priority || 'P1');
    setEditMilestone(task.milestone || 'Unassigned');
    setEditStatus(task.status || 'backlog');
    setEditDueDate(task.dueDate || '');
    setEditSubtasks(task.subtasks || []);
    setEditDependencies(Array.isArray(task.dependencies) ? task.dependencies : []);
    setEditEvidenceUrl(task.completion_evidence?.repo_or_commit_url || '');
    setEditEvidenceNotes(task.completion_evidence?.implementation_summary || '');
    setTaskLogs([]);
    try {
      const res = await api.getTaskActivity(task.id);
      if (res?.success) setTaskLogs(res.data || []);
    } catch (_) {}
  };

  useEffect(() => {
    if (editingTask) {
      const latest = tasks.find((t) => t.id === editingTask.id);
      if (latest) setEditSubtasks(latest.subtasks || []);
    }
  }, [tasks, editingTask]);

  const handleSaveEdit = async (e) => {
    e.preventDefault();
    if (!editingTask) return;
    setSavingEdit(true);
    try {
      const matchedMs = milestones.find((m) => m.title === editMilestone);
      const hasEvidence = editEvidenceUrl.trim() || editEvidenceNotes.trim();
      await updateTaskDetails(editingTask.id, {
        title: editTitle.trim(),
        description: editDesc.trim(),
        priority: editPriority,
        status: editStatus,
        milestone: editMilestone,
        milestone_id: matchedMs?.id || null,
        dueDate: editDueDate,
        subtasks: editSubtasks,
        dependencies: editDependencies,
        ...(hasEvidence
          ? {
              completion_evidence: {
                repo_or_commit_url: editEvidenceUrl.trim(),
                implementation_summary: editEvidenceNotes.trim(),
              },
            }
          : {}),
      });
      setEditingTask(null);
    } finally {
      setSavingEdit(false);
    }
  };

  const columns = [
    { id: 'backlog', title: 'Backlog', icon: CircleDot, accent: 'slate' },
    { id: 'in_progress', title: 'In Progress', icon: Clock, accent: 'glacier' },
    { id: 'in_review', title: 'In Review', icon: AlertCircle, accent: 'amber' },
    { id: 'blocked', title: 'Blocked', icon: Ban, accent: 'coral' },
    { id: 'completed', title: 'Completed', icon: CheckCircle2, accent: 'emerald' }
  ];

  const filteredTasks = tasks.filter((t) => {
    if (priorityFilter !== 'all' && t.priority !== priorityFilter) return false;
    if (milestoneFilter !== 'all' && (t.milestone || 'Unassigned') !== milestoneFilter) return false;
    if (searchTerm.trim()) {
      const q = searchTerm.toLowerCase();
      if (!(t.title || '').toLowerCase().includes(q) && !(t.description || '').toLowerCase().includes(q)) {
        return false;
      }
    }
    return true;
  });

  const handleDrop = async (e, colId) => {
    e.preventDefault();
    setDragOverCol(null);
    const taskId = e.dataTransfer.getData('text/plain');
    if (taskId) {
      await moveTask(taskId, colId);
    }
  };

  return (
    <div className="space-y-4">
      {/* Kanban Filter Bar */}
      <div className="glass-panel rounded-xl p-3 border-white/[0.08] flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2 flex-wrap">
          <div className="relative">
            <Search className="w-3.5 h-3.5 text-[#94A3B8] absolute left-2.5 top-2" />
            <input
              type="text"
              value={searchTerm}
              onChange={(e) => setSearchTerm(e.target.value)}
              placeholder="Filter tasks..."
              className="text-xs pl-8 pr-3 py-1.5 rounded-lg bg-[#0B0D12] text-white border border-white/[0.1] focus:border-[#00F2FE] focus:outline-none"
            />
          </div>

          <select
            value={priorityFilter}
            onChange={(e) => setPriorityFilter(e.target.value)}
            className="text-xs px-2.5 py-1.5 rounded-lg bg-[#0B0D12] text-white border border-white/[0.1]"
          >
            <option value="all">All Priorities</option>
            <option value="P0">P0 - Critical</option>
            <option value="P1">P1 - Core</option>
            <option value="P2">P2 - Normal</option>
          </select>

          <select
            value={milestoneFilter}
            onChange={(e) => setMilestoneFilter(e.target.value)}
            className="text-xs px-2.5 py-1.5 rounded-lg bg-[#0B0D12] text-white border border-white/[0.1]"
          >
            <option value="all">All Milestones</option>
            <option value="Unassigned">Unassigned</option>
            {milestones.map((m) => (
              <option key={m.id} value={m.title}>{m.title}</option>
            ))}
          </select>
        </div>

        <span className="text-[11px] font-mono-tabular text-[#94A3B8]">
          Project: <strong className="text-white">{project?.title || 'None selected'}</strong> • Drag cards across columns to update status
        </span>
      </div>

      {/* Kanban 5-Column Board */}
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-5 gap-4">
        {columns.map((col) => {
          const Icon = col.icon;
          const columnTasks = filteredTasks.filter((t) => t.status === col.id);

          return (
            <div
              key={col.id}
              onDragOver={(e) => {
                e.preventDefault();
                setDragOverCol(col.id);
              }}
              onDragLeave={() => setDragOverCol(null)}
              onDrop={(e) => handleDrop(e, col.id)}
              className={`flex flex-col rounded-xl glass-panel p-3 min-h-[480px] transition-colors border ${
                dragOverCol === col.id ? 'border-[#00F2FE] bg-[#00F2FE]/5' : 'border-white/[0.08]'
              }`}
            >
              <div className="flex items-center justify-between pb-3 mb-3 border-b border-white/[0.06]">
                <div className="flex items-center gap-2">
                  <Icon
                    className={`w-4 h-4 ${
                      col.accent === 'glacier'
                        ? 'text-[#00F2FE]'
                        : col.accent === 'amber'
                        ? 'text-[#FF8533]'
                        : col.accent === 'emerald'
                        ? 'text-[#14B8A6]'
                        : 'text-[#CBD5E1]'
                    }`}
                  />
                  <h3 className="text-xs font-semibold text-white">{col.title}</h3>
                  <span className="text-[10px] font-mono-tabular px-1.5 py-0.5 rounded bg-white/[0.05] text-[#CBD5E1]">
                    {columnTasks.length}
                  </span>
                </div>

                {col.id === 'backlog' && (
                  <button
                    onClick={() => setCreateTaskModalOpen(true)}
                    className="p-1 rounded-md text-[#CBD5E1] hover:text-[#00F2FE] hover:bg-white/[0.04]"
                    title="Create Task"
                  >
                    <Plus className="w-3.5 h-3.5" />
                  </button>
                )}
              </div>

              <div className="flex-1 space-y-3 overflow-y-auto">
                {columnTasks.length === 0 ? (
                  <div className="h-32 flex flex-col items-center justify-center border border-dashed border-white/[0.06] rounded-xl text-center p-4">
                    <p className="text-[11px] text-[#94A3B8]">No tasks in {col.title.toLowerCase()}</p>
                  </div>
                ) : (
                  columnTasks.map((task) => (
                    <TaskCard key={task.id} task={task} onInspect={openTaskModal} />
                  ))
                )}
              </div>
            </div>
          );
        })}
      </div>

      {/* View / Edit Task Modal + Activity Logs */}
      {editingTask && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-[#0B0D12]/80 backdrop-blur-md">
          <div className="relative w-full max-w-2xl rounded-2xl glass-modal border border-white/[0.14] shadow-2xl overflow-hidden max-h-[90vh] flex flex-col">
            <div className="flex items-center justify-between px-6 py-4 border-b border-white/[0.08]">
              <div>
                <span className="text-[10px] font-mono-tabular text-[#38BDF8]">{editingTask.id}</span>
                <h3 className="text-sm font-bold text-white">Task Details, Edit &amp; Activity History</h3>
              </div>
              <button onClick={() => setEditingTask(null)} className="p-1.5 text-[#94A3B8] hover:text-white">
                <X className="w-4 h-4" />
              </button>
            </div>

            <form onSubmit={handleSaveEdit} className="p-6 space-y-4 overflow-y-auto">
              <div>
                <label className="text-xs text-[#94A3B8] block mb-1">Task Title</label>
                <input
                  value={editTitle}
                  onChange={(e) => setEditTitle(e.target.value)}
                  required
                  className="w-full text-xs px-3 py-2 rounded-lg glass-input text-white"
                />
              </div>

              <div>
                <label className="text-xs text-[#94A3B8] block mb-1">Technical Description</label>
                <textarea
                  rows={3}
                  value={editDesc}
                  onChange={(e) => setEditDesc(e.target.value)}
                  className="w-full text-xs px-3 py-2 rounded-lg glass-input text-white"
                />
              </div>

              <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                <div>
                  <label className="text-[11px] text-[#94A3B8] block mb-1">Status</label>
                  <select value={editStatus} onChange={(e) => setEditStatus(e.target.value)} className="w-full text-xs px-2.5 py-1.5 rounded-lg bg-[#0B0D12] text-white border border-white/[0.12]">
                    <option value="backlog">Backlog</option>
                    <option value="in_progress">In Progress</option>
                    <option value="in_review">In Review</option>
                    <option value="blocked">Blocked</option>
                    <option value="completed">Completed</option>
                  </select>
                </div>
                <div>
                  <label className="text-[11px] text-[#94A3B8] block mb-1">Priority</label>
                  <select value={editPriority} onChange={(e) => setEditPriority(e.target.value)} className="w-full text-xs px-2.5 py-1.5 rounded-lg bg-[#0B0D12] text-white border border-white/[0.12]">
                    <option value="P0">P0 - Critical</option>
                    <option value="P1">P1 - Core</option>
                    <option value="P2">P2 - Normal</option>
                  </select>
                </div>
                <div>
                  <label className="text-[11px] text-[#94A3B8] block mb-1">Milestone</label>
                  <select value={editMilestone} onChange={(e) => setEditMilestone(e.target.value)} className="w-full text-xs px-2.5 py-1.5 rounded-lg bg-[#0B0D12] text-white border border-white/[0.12]">
                    <option value="Unassigned">Unassigned</option>
                    {milestones.map((m) => (
                      <option key={m.id} value={m.title}>{m.title}</option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="text-[11px] text-[#94A3B8] block mb-1">Due Date</label>
                  <input type="date" value={editDueDate} onChange={(e) => setEditDueDate(e.target.value)} className="w-full text-xs px-2.5 py-1.5 rounded-lg bg-[#0B0D12] text-white border border-white/[0.12]" />
                </div>
              </div>

              {/* Subtasks editor */}
              <div className="space-y-2">
                <label className="text-xs text-[#94A3B8] block">Checklist Subtasks</label>
                <div className="flex gap-2">
                  <input
                    value={newSubInput}
                    onChange={(e) => setNewSubInput(e.target.value)}
                    placeholder="Add subtask..."
                    className="flex-1 text-xs px-3 py-1.5 rounded-lg glass-input text-white"
                  />
                  <button
                    type="button"
                    onClick={() => {
                      if (newSubInput.trim()) {
                        setEditSubtasks([...editSubtasks, { id: `st-${Date.now()}`, title: newSubInput.trim(), done: false }]);
                        setNewSubInput('');
                      }
                    }}
                    className="px-3 py-1.5 rounded-lg bg-white/[0.08] text-xs text-white"
                  >
                    Add
                  </button>
                </div>
                <div className="space-y-1 max-h-28 overflow-y-auto">
                  {editSubtasks.map((st) => (
                    <div key={st.id} className="flex items-center justify-between text-xs p-1.5 rounded bg-white/[0.02]">
                      <label className="flex items-center gap-2 cursor-pointer text-[#CBD5E1]">
                        <input
                          type="checkbox"
                          checked={Boolean(st.done)}
                          onChange={() =>
                            setEditSubtasks(editSubtasks.map((x) => (x.id === st.id ? { ...x, done: !x.done } : x)))
                          }
                        />
                        <span className={st.done ? 'line-through opacity-60' : ''}>{st.title}</span>
                      </label>
                      <button
                        type="button"
                        onClick={() => setEditSubtasks(editSubtasks.filter((x) => x.id !== st.id))}
                        className="text-[#94A3B8] hover:text-rose-400"
                      >
                        <Trash2 className="w-3 h-3" />
                      </button>
                    </div>
                  ))}
                </div>
              </div>

              {/* Optional Dependencies & Completion Evidence */}
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 pt-1">
                <div>
                  <label className="text-[11px] text-[#94A3B8] block mb-1">Prerequisite Dependencies (Optional)</label>
                  <select
                    multiple
                    value={editDependencies}
                    onChange={(e) =>
                      setEditDependencies(Array.from(e.target.selectedOptions, (opt) => opt.value))
                    }
                    className="w-full h-20 text-xs px-2.5 py-1.5 rounded-lg bg-[#0B0D12] text-white border border-white/[0.12]"
                  >
                    {tasks
                      .filter((t) => t.id !== editingTask.id)
                      .map((t) => (
                        <option key={t.id} value={t.id}>
                          {t.title} ({t.status})
                        </option>
                      ))}
                  </select>
                </div>
                <div className="space-y-2">
                  <div>
                    <label className="text-[11px] text-[#94A3B8] block mb-1">Completion Evidence URL (Optional)</label>
                    <input
                      type="url"
                      value={editEvidenceUrl}
                      onChange={(e) => setEditEvidenceUrl(e.target.value)}
                      placeholder="https://github.com/org/repo/commit/..."
                      className="w-full text-xs px-2.5 py-1.5 rounded-lg glass-input text-white"
                    />
                  </div>
                  <div>
                    <label className="text-[11px] text-[#94A3B8] block mb-1">Implementation / Testing Notes (Optional)</label>
                    <input
                      value={editEvidenceNotes}
                      onChange={(e) => setEditEvidenceNotes(e.target.value)}
                      placeholder="Summary or test results..."
                      className="w-full text-xs px-2.5 py-1.5 rounded-lg glass-input text-white"
                    />
                  </div>
                </div>
              </div>

              {/* Timestamps & Activity Log */}
              <div className="p-3 rounded-xl bg-black/30 border border-white/[0.06] space-y-2">
                <div className="flex items-center justify-between text-[11px] text-[#94A3B8]">
                  <span className="font-semibold text-white flex items-center gap-1.5">
                    <Activity className="w-3.5 h-3.5 text-[#38BDF8]" />
                    MongoDB Task Activity Log
                  </span>
                  <span>Created: {editingTask.created_at ? new Date(editingTask.created_at).toLocaleString() : 'N/A'}</span>
                </div>
                {taskLogs.length === 0 ? (
                  <p className="text-[11px] text-[#64748B]">No activity log entries recorded yet.</p>
                ) : (
                  <div className="space-y-1 max-h-28 overflow-y-auto text-[11px]">
                    {taskLogs.map((log) => (
                      <div key={log.log_id} className="flex justify-between text-[#CBD5E1]">
                        <span><strong className="text-[#38BDF8]">{log.action}:</strong> {log.details}</span>
                        <span className="text-[#64748B] font-mono-tabular shrink-0 ml-2">
                          {new Date(log.timestamp).toLocaleTimeString()}
                        </span>
                      </div>
                    ))}
                  </div>
                )}
              </div>

              <div className="flex items-center justify-between pt-2 border-t border-white/[0.08]">
                <button
                  type="button"
                  onClick={async () => {
                    await deleteTask(editingTask.id);
                    setEditingTask(null);
                  }}
                  className="px-3 py-1.5 rounded-lg bg-rose-500/15 hover:bg-rose-500/25 text-rose-300 text-xs"
                >
                  Delete Task
                </button>
                <div className="flex gap-2">
                  <button type="button" onClick={() => setEditingTask(null)} className="px-4 py-2 text-xs text-[#94A3B8] hover:text-white">
                    Cancel
                  </button>
                  <button type="submit" disabled={savingEdit} className="px-4 py-2 rounded-xl bg-[#00F2FE] text-[#06070B] text-xs font-bold">
                    {savingEdit ? 'Saving...' : 'Save Changes'}
                  </button>
                </div>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
};
