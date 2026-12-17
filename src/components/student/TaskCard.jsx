import React from 'react';
import { useApp } from '../../context/AppContext';
import {
  Calendar,
  ChevronRight,
  ChevronLeft,
  Trash2,
  Check,
  Edit3,
  Clock
} from 'lucide-react';
import { Badge } from '../common/Badge';

export const TaskCard = ({ task, onInspect }) => {
  const { moveTask, deleteTask, toggleSubtask } = useApp();

  const subtasks = task.subtasks || [];
  const completedSubtasks = subtasks.filter((st) => st.done).length;
  const subtaskPercentage = subtasks.length > 0 ? Math.round((completedSubtasks / subtasks.length) * 100) : 0;

  const nextStatus = {
    backlog: 'in_progress',
    in_progress: 'in_review',
    in_review: 'completed',
    blocked: 'in_progress',
    completed: 'backlog'
  };

  const prevStatus = {
    completed: 'in_review',
    in_review: 'in_progress',
    in_progress: 'backlog',
    blocked: 'backlog',
    backlog: 'completed'
  };

  const handleDragStart = (e) => {
    e.dataTransfer.setData('text/plain', task.id);
    e.dataTransfer.effectAllowed = 'move';
  };

  return (
    <div
      draggable
      onDragStart={handleDragStart}
      className="glass-panel-interactive rounded-xl p-3.5 space-y-2.5 relative group cursor-grab active:cursor-grabbing"
    >
      {/* Top Meta: Priority, ID & Controls */}
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-1.5 flex-wrap">
          <Badge
            variant={
              task.priority === 'P0' || task.priority === 'Critical'
                ? 'p0'
                : task.priority === 'P1' || task.priority === 'High'
                ? 'p1'
                : 'p2'
            }
            size="xs"
          >
            {task.priority || 'Medium'}
          </Badge>
          {task.week_number && (
            <Badge variant="cyan" size="xs">W{task.week_number}</Badge>
          )}
          {task.is_delayed && (
            <Badge variant="coral" size="xs">DELAYED</Badge>
          )}
          {task.status === 'blocked' && (
            <Badge variant="amber" size="xs">BLOCKED</Badge>
          )}
          <span className="text-[10px] font-mono-tabular text-[#94A3B8]">{task.id}</span>
        </div>

        <div className="flex items-center gap-1 opacity-80 group-hover:opacity-100 transition-opacity">
          {task.status !== 'backlog' && (
            <button
              onClick={() => moveTask(task.id, prevStatus[task.status])}
              title={`Move back to ${prevStatus[task.status].replace('_', ' ')}`}
              className="p-1 rounded bg-white/[0.04] hover:bg-white/[0.08] text-[#94A3B8] hover:text-white"
            >
              <ChevronLeft className="w-3.5 h-3.5" />
            </button>
          )}
          {task.status !== 'completed' && (
            <button
              onClick={() => moveTask(task.id, nextStatus[task.status])}
              title={`Advance to ${nextStatus[task.status].replace('_', ' ')}`}
              className="p-1 rounded bg-white/[0.04] hover:bg-white/[0.08] text-[#94A3B8] hover:text-[#38BDF8]"
            >
              <ChevronRight className="w-3.5 h-3.5" />
            </button>
          )}
          {onInspect && (
            <button
              onClick={() => onInspect(task)}
              title="View / Edit Task & Activity Logs"
              className="p-1 rounded bg-white/[0.04] hover:bg-[#38BDF8]/20 text-[#94A3B8] hover:text-[#38BDF8]"
            >
              <Edit3 className="w-3.5 h-3.5" />
            </button>
          )}
          <button
            onClick={() => deleteTask(task.id)}
            title="Delete task"
            className="p-1 rounded bg-white/[0.04] hover:bg-rose-500/20 text-[#94A3B8] hover:text-[#F43F5E]"
          >
            <Trash2 className="w-3.5 h-3.5" />
          </button>
        </div>
      </div>

      {/* Title & Description */}
      <div className="space-y-1" onClick={() => onInspect && onInspect(task)}>
        <h4 className="text-xs font-semibold text-white leading-snug group-hover:text-[#00F2FE] transition-colors cursor-pointer">
          {task.title}
        </h4>
        {task.description && (
          <p className="text-[11px] text-[#CBD5E1] leading-relaxed line-clamp-2">
            {task.description}
          </p>
        )}
      </div>

      {/* Milestone badge */}
      {task.milestone && task.milestone !== 'Unassigned' && (
        <div className="text-[10px] font-mono-tabular px-2 py-0.5 rounded bg-[#38BDF8]/10 border border-[#38BDF8]/20 text-[#38BDF8] truncate w-fit max-w-full">
          Milestone: {task.milestone}
        </div>
      )}

      {/* Subtasks Checklist */}
      {subtasks.length > 0 && (
        <div className="space-y-1.5 pt-1 border-t border-white/[0.04]">
          <div className="flex items-center justify-between text-[10px] font-mono-tabular text-[#CBD5E1]">
            <span>Checklist ({subtaskPercentage}%)</span>
            <span>{completedSubtasks}/{subtasks.length}</span>
          </div>

          <div className="w-full h-1 bg-white/[0.06] rounded-full overflow-hidden">
            <div className="h-full bg-[#00F2FE] transition-all duration-300" style={{ width: `${subtaskPercentage}%` }} />
          </div>

          <div className="space-y-1 pt-0.5">
            {subtasks.map((st) => (
              <div
                key={st.id}
                onClick={() => toggleSubtask(task.id, st.id)}
                className="flex items-center gap-2 text-[11px] text-[#CBD5E1] hover:text-white cursor-pointer"
              >
                <div
                  className={`w-3.5 h-3.5 rounded border flex items-center justify-center shrink-0 ${
                    st.done
                      ? 'bg-[#00F2FE]/25 border-[#00F2FE] text-[#00F2FE]'
                      : 'border-[#334155] bg-black/20 hover:border-white/[0.4]'
                  }`}
                >
                  {st.done && <Check className="w-2.5 h-2.5 stroke-[2.5]" />}
                </div>
                <span className={`truncate ${st.done ? 'line-through opacity-60' : ''}`}>
                  {st.title}
                </span>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Footer Timestamps */}
      <div className="flex items-center justify-between pt-1.5 border-t border-white/[0.04] text-[10px] font-mono-tabular text-[#94A3B8]">
        <div className="flex items-center gap-2">
          {task.dueDate && (
            <span className="flex items-center gap-1 text-[#CBD5E1]">
              <Calendar className="w-3 h-3" />
              <span>{task.dueDate}</span>
            </span>
          )}
        </div>
        <span className="flex items-center gap-1" title={`Updated: ${task.updated_at || task.created_at}`}>
          <Clock className="w-3 h-3" />
          <span>{task.updated_at ? new Date(task.updated_at).toLocaleDateString() : 'Today'}</span>
        </span>
      </div>
    </div>
  );
};
