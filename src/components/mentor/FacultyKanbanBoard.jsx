import React, { useMemo } from 'react';
import { Clock, AlertTriangle, CheckCircle2, Circle, Loader2, Ban, Milestone } from 'lucide-react';
import { formatLocalShortDate } from '../../utils/dateFormat';

/**
 * Canonical task status normalization aligned with backend `_ms_task_status`
 * so student Kanban and faculty read-only Kanban ALWAYS match.
 * Overdue is strictly a deadline indicator and never replaces workflow status.
 */
export function normalizeTaskStatus(rawStatus) {
  const clean = String(rawStatus || 'Pending').trim().toLowerCase();
  if (clean === 'completed' || clean === 'done') return 'Completed';
  if (
    clean === 'in_progress' ||
    clean === 'in progress' ||
    clean === 'in_review' ||
    clean === 'in review' ||
    clean === 'ongoing'
  ) {
    return 'In Progress';
  }
  if (clean === 'blocked') return 'Blocked';
  return 'Pending';
}

const COLUMNS = [
  {
    id: 'Pending',
    label: 'Pending',
    icon: Circle,
    accent: 'text-slate-300',
    badgeCls: 'bg-slate-500/20 text-slate-200 border-slate-400/30',
    cardCls: 'border-white/[0.08] bg-black/25',
  },
  {
    id: 'In Progress',
    label: 'In Progress',
    icon: Loader2,
    accent: 'text-sky-300',
    badgeCls: 'bg-sky-500/20 text-sky-200 border-sky-400/30',
    cardCls: 'border-sky-400/25 bg-sky-500/[0.06]',
  },
  {
    id: 'Completed',
    label: 'Completed',
    icon: CheckCircle2,
    accent: 'text-emerald-300',
    badgeCls: 'bg-emerald-500/20 text-emerald-200 border-emerald-400/30',
    cardCls: 'border-emerald-400/25 bg-emerald-500/[0.06]',
  },
  {
    id: 'Blocked',
    label: 'Blocked',
    icon: Ban,
    accent: 'text-rose-300',
    badgeCls: 'bg-rose-500/20 text-rose-200 border-rose-400/30',
    cardCls: 'border-rose-400/25 bg-rose-500/[0.06]',
  },
];

export const FacultyKanbanBoard = ({ tasks = [], milestones = [], title = 'Read-Only Task Board' }) => {
  const milestoneTitleMap = useMemo(() => {
    const m = {};
    (milestones || []).forEach((ms) => {
      const id = String(ms.id || ms.milestone_id || '').trim();
      if (id) m[id] = ms.title || ms.name || '';
    });
    return m;
  }, [milestones]);

  const grouped = useMemo(() => {
    const buckets = {
      Pending: [],
      'In Progress': [],
      Completed: [],
      Blocked: [],
    };
    (tasks || []).forEach((t) => {
      const status = normalizeTaskStatus(t?.status);
      buckets[status].push(t);
    });
    return buckets;
  }, [tasks]);

  const visibleColumns = COLUMNS.filter(
    (col) => col.id !== 'Blocked' || grouped.Blocked.length > 0
  );

  const overdueCount = useMemo(
    () => (tasks || []).filter((t) => Boolean(t?.is_overdue) && normalizeTaskStatus(t?.status) !== 'Completed').length,
    [tasks]
  );

  return (
    <div className="space-y-3" data-testid="faculty-kanban-board">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <h4 className="text-xs font-bold text-white">{title}</h4>
          <span className="text-[10px] px-2 py-0.5 rounded-full bg-white/[0.06] border border-white/[0.1] text-[#CBD5E1]">
            Read-Only View
          </span>
        </div>
        <div className="flex flex-wrap items-center gap-2 text-[10px] font-mono-tabular">
          <span className="text-slate-300">Total: {(tasks || []).length}</span>
          <span className="text-slate-400">Pending: {grouped.Pending.length}</span>
          <span className="text-sky-300">In Progress: {grouped['In Progress'].length}</span>
          <span className="text-emerald-300">Completed: {grouped.Completed.length}</span>
          {grouped.Blocked.length > 0 && (
            <span className="text-rose-300">Blocked: {grouped.Blocked.length}</span>
          )}
          {overdueCount > 0 && (
            <span className="px-1.5 py-0.5 rounded bg-rose-500/20 text-rose-200 border border-rose-400/30">
              {overdueCount} Overdue
            </span>
          )}
        </div>
      </div>

      <div
        className={`grid grid-cols-1 ${
          visibleColumns.length === 4 ? 'md:grid-cols-2 xl:grid-cols-4' : 'md:grid-cols-3'
        } gap-3`}
      >
        {visibleColumns.map((col) => {
          const Icon = col.icon;
          const items = grouped[col.id] || [];
          return (
            <div
              key={col.id}
              data-testid={`faculty-kanban-col-${col.id.toLowerCase().replace(/\s+/g, '-')}`}
              className="rounded-xl bg-white/[0.02] border border-white/[0.08] p-3 flex flex-col gap-2.5 min-h-[160px]"
            >
              <div className="flex items-center justify-between gap-2 pb-1.5 border-b border-white/[0.06]">
                <span className={`text-xs font-semibold flex items-center gap-1.5 ${col.accent}`}>
                  <Icon className="w-3.5 h-3.5" />
                  {col.label}
                </span>
                <span className={`text-[10px] font-mono-tabular px-1.5 py-0.5 rounded border ${col.badgeCls}`}>
                  {items.length}
                </span>
              </div>

              {items.length === 0 ? (
                <p className="text-[11px] text-[#64748B] italic py-4 text-center">No tasks</p>
              ) : (
                <div className="space-y-2 max-h-64 overflow-y-auto pr-0.5">
                  {items.map((t, idx) => {
                    const tid = t.id || t.task_id || `${col.id}-${idx}`;
                    const msTitle =
                      t.milestone_title ||
                      milestoneTitleMap[String(t.milestone_id || '')] ||
                      '';
                    const isCompleted = col.id === 'Completed';
                    const isOverdue = Boolean(t.is_overdue) && !isCompleted;
                    const dueRaw = t.due_date || t.dueDate || t.deadline;

                    return (
                      <div
                        key={tid}
                        className={`rounded-lg border p-2.5 space-y-1.5 text-[11px] ${col.cardCls}`}
                      >
                        <div className="flex items-start justify-between gap-1.5">
                          <span className="font-medium text-white leading-snug">{t.title || 'Untitled Task'}</span>
                          {isOverdue && (
                            <span className="shrink-0 px-1.5 py-0.5 rounded bg-rose-500/20 border border-rose-400/35 text-rose-200 text-[9px] font-semibold inline-flex items-center gap-0.5">
                              <AlertTriangle className="w-2.5 h-2.5" />
                              Overdue
                            </span>
                          )}
                        </div>
                        {msTitle && (
                          <div className="text-[10px] text-sky-300/90 flex items-center gap-1 truncate">
                            <Milestone className="w-2.5 h-2.5 shrink-0" />
                            <span className="truncate">{msTitle}</span>
                          </div>
                        )}
                        <div className="flex flex-wrap items-center justify-between gap-1 text-[10px] text-[#94A3B8] font-mono-tabular">
                          {dueRaw ? (
                            <span className="inline-flex items-center gap-1">
                              <Clock className="w-2.5 h-2.5" />
                              Due {formatLocalShortDate(dueRaw)}
                            </span>
                          ) : (
                            <span>No due date</span>
                          )}
                          {isCompleted && t.completed_at && (
                            <span className="text-emerald-300/90">
                              Done {formatLocalShortDate(t.completed_at)}
                            </span>
                          )}
                          {isOverdue && Number(t.days_overdue || 0) > 0 && (
                            <span className="text-rose-300">{t.days_overdue}d late</span>
                          )}
                        </div>
                      </div>
                    );
                  })}
                </div>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
};
