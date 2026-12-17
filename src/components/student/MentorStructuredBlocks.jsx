import React from 'react';
import { Badge } from '../common/Badge';
import {
  AlertTriangle,
  CalendarClock,
  Check,
  CheckCircle2,
  ClipboardCheck,
  Clock,
  FileText,
  ListChecks,
  ShieldAlert,
  Target,
  X,
} from 'lucide-react';

const statusBadgeVariant = (status) => {
  const s = String(status || '').toLowerCase();
  if (s === 'completed') return 'emerald';
  if (s === 'in progress' || s === 'ongoing') return 'glacier';
  if (s === 'blocked' || s === 'delayed' || s === 'overdue') return 'coral';
  if (s === 'at risk') return 'amber';
  return 'slate';
};

const severityBadgeVariant = (severity) => {
  const s = String(severity || '').toLowerCase();
  if (s === 'critical' || s === 'high') return 'coral';
  if (s === 'medium') return 'amber';
  return 'slate';
};

const ProgressSummaryBlock = ({ item, isLight }) => {
  const pct = Number(item.overall_completion_pct ?? 0);
  const healthStatus = item.health?.status || 'On Track';
  const stats = item.task_stats || {};
  const mStats = item.milestone_stats || {};

  return (
    <div
      className={`rounded-xl p-3 border space-y-2.5 ${
        isLight
          ? 'bg-slate-50 border-slate-200'
          : 'bg-black/30 border-white/[0.08]'
      }`}
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span
          className={`text-xs font-semibold flex items-center gap-1.5 ${
            isLight ? 'text-slate-900' : 'text-white'
          }`}
        >
          <Target className="w-3.5 h-3.5 text-[#00F2FE]" />
          Project Completion Snapshot
        </span>
        <div className="flex items-center gap-2">
          <span
            className={`text-xs font-mono-tabular font-bold ${
              isLight ? 'text-sky-700' : 'text-[#00F2FE]'
            }`}
          >
            {pct}%
          </span>
          <Badge variant={statusBadgeVariant(healthStatus)} size="xs">
            {healthStatus}
          </Badge>
        </div>
      </div>

      <div
        className={`w-full h-2 rounded-full overflow-hidden ${
          isLight ? 'bg-slate-200' : 'bg-white/[0.08]'
        }`}
      >
        <div
          className="h-full bg-[#00F2FE] transition-all duration-300"
          style={{ width: `${Math.min(100, Math.max(0, pct))}%` }}
        />
      </div>

      <div className="grid grid-cols-2 sm:grid-cols-5 gap-2 text-[11px]">
        {[
          { label: 'Total', val: stats.total ?? 0 },
          { label: 'Completed', val: stats.completed ?? 0 },
          { label: 'In Progress', val: stats.in_progress ?? stats.ongoing ?? 0 },
          { label: 'Pending', val: stats.pending ?? 0 },
          { label: 'Overdue', val: stats.overdue ?? 0 },
        ].map((metric) => (
          <div
            key={metric.label}
            className={`px-2 py-1.5 rounded-lg border ${
              isLight
                ? 'bg-white border-slate-200 text-slate-700'
                : 'bg-white/[0.03] border-white/[0.06] text-[#CBD5E1]'
            }`}
          >
            <div className={isLight ? 'text-slate-500 text-[10px]' : 'text-[#94A3B8] text-[10px]'}>
              {metric.label}
            </div>
            <div className={`font-mono-tabular font-semibold ${isLight ? 'text-slate-900' : 'text-white'}`}>
              {metric.val}
            </div>
          </div>
        ))}
      </div>

      {typeof mStats.total === 'number' && (
        <div className={`text-[11px] flex flex-wrap gap-3 ${isLight ? 'text-slate-600' : 'text-[#94A3B8]'}`}>
          <span>
            Milestones: <strong className={isLight ? 'text-slate-900' : 'text-white'}>{mStats.completed ?? 0}/{mStats.total}</strong> completed
          </span>
          {item.forecast?.estimated_completion_date && (
            <span>
              Forecast: <strong className={isLight ? 'text-slate-900' : 'text-white'}>{item.forecast.estimated_completion_date}</strong>
            </span>
          )}
        </div>
      )}
    </div>
  );
};

const TasksListBlock = ({ item, isLight }) => {
  const tasks = item.tasks || [];
  const label = item.type === 'recommended_tasks'
    ? 'Recommended Next Tasks'
    : item.filter_status
    ? `${item.filter_status} Tasks`
    : 'Project Tasks';

  return (
    <div
      className={`rounded-xl border overflow-hidden ${
        isLight
          ? 'bg-slate-50 border-slate-200'
          : 'bg-black/30 border-white/[0.08]'
      }`}
    >
      <div
        className={`px-3 py-2 flex items-center justify-between border-b text-xs ${
          isLight
            ? 'bg-slate-100 border-slate-200 text-slate-800'
            : 'bg-white/[0.04] border-white/[0.08] text-white'
        }`}
      >
        <span className="font-semibold flex items-center gap-1.5">
          <ListChecks className="w-3.5 h-3.5 text-[#00F2FE]" />
          {label}
        </span>
        <span className={`text-[11px] font-mono-tabular ${isLight ? 'text-slate-500' : 'text-[#94A3B8]'}`}>
          {item.count ?? tasks.length} task{(item.count ?? tasks.length) === 1 ? '' : 's'}
        </span>
      </div>

      {tasks.length === 0 ? (
        <p className={`px-3 py-2.5 text-[11px] ${isLight ? 'text-slate-600' : 'text-[#94A3B8]'}`}>
          No tasks found matching this filter.
        </p>
      ) : (
        <div className="overflow-x-auto">
          <table className="min-w-full text-left text-[11px] border-collapse">
            <thead
              className={
                isLight
                  ? 'bg-slate-100/80 text-slate-600 border-b border-slate-200'
                  : 'bg-white/[0.02] text-[#94A3B8] border-b border-white/[0.06]'
              }
            >
              <tr>
                <th className="px-3 py-1.5 font-medium">Task</th>
                <th className="px-3 py-1.5 font-medium">Status</th>
                <th className="px-3 py-1.5 font-medium">Priority</th>
                <th className="px-3 py-1.5 font-medium">Due Date</th>
              </tr>
            </thead>
            <tbody className={isLight ? 'divide-y divide-slate-200' : 'divide-y divide-white/[0.06]'}>
              {tasks.map((task, idx) => (
                <tr key={task.id || idx}>
                  <td className={`px-3 py-2 font-medium ${isLight ? 'text-slate-900' : 'text-white'}`}>
                    <div>{task.title}</div>
                    {task.recommendation_reason && (
                      <div className={`text-[10px] mt-0.5 ${isLight ? 'text-slate-500' : 'text-[#94A3B8]'}`}>
                        {task.recommendation_reason}
                      </div>
                    )}
                  </td>
                  <td className="px-3 py-2 whitespace-nowrap">
                    <div className="flex items-center gap-1">
                      <Badge variant={statusBadgeVariant(task.status)} size="xs">
                        {task.status || 'Pending'}
                      </Badge>
                      {task.is_overdue && (
                        <Badge variant="coral" size="xs">Overdue</Badge>
                      )}
                    </div>
                  </td>
                  <td className={`px-3 py-2 whitespace-nowrap ${isLight ? 'text-slate-700' : 'text-[#CBD5E1]'}`}>
                    {task.priority || 'Medium'}
                  </td>
                  <td className={`px-3 py-2 whitespace-nowrap font-mono-tabular ${isLight ? 'text-slate-600' : 'text-[#94A3B8]'}`}>
                    {task.due_date || '—'}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
};

const MilestonesSummaryBlock = ({ item, isLight }) => {
  const milestones = item.milestones || [];
  return (
    <div
      className={`rounded-xl p-3 border space-y-2 ${
        isLight
          ? 'bg-slate-50 border-slate-200'
          : 'bg-black/30 border-white/[0.08]'
      }`}
    >
      <div className="flex items-center justify-between text-xs">
        <span className={`font-semibold ${isLight ? 'text-slate-900' : 'text-white'}`}>
          Milestone Progress ({item.count ?? milestones.length})
        </span>
      </div>
      {milestones.length === 0 ? (
        <p className={`text-[11px] ${isLight ? 'text-slate-600' : 'text-[#94A3B8]'}`}>
          No milestones recorded for this project yet.
        </p>
      ) : (
        <div className="space-y-2">
          {milestones.map((ms, idx) => {
            const pct = Number(ms.progress_pct ?? 0);
            return (
              <div
                key={ms.id || idx}
                className={`p-2 rounded-lg border space-y-1.5 ${
                  isLight ? 'bg-white border-slate-200' : 'bg-white/[0.03] border-white/[0.06]'
                }`}
              >
                <div className="flex items-center justify-between gap-2 text-[11px]">
                  <span className={`font-medium truncate ${isLight ? 'text-slate-900' : 'text-white'}`}>
                    {ms.title}
                  </span>
                  <div className="flex items-center gap-2 shrink-0">
                    <span className="font-mono-tabular text-[#00F2FE]">{pct}%</span>
                    <Badge variant={statusBadgeVariant(ms.status)} size="xs">{ms.status}</Badge>
                  </div>
                </div>
                <div className={`w-full h-1.5 rounded-full overflow-hidden ${isLight ? 'bg-slate-200' : 'bg-white/[0.08]'}`}>
                  <div className="h-full bg-[#14B8A6]" style={{ width: `${Math.min(100, Math.max(0, pct))}%` }} />
                </div>
                <div className={`flex justify-between text-[10px] font-mono-tabular ${isLight ? 'text-slate-500' : 'text-[#94A3B8]'}`}>
                  <span>{ms.completed_tasks ?? 0}/{ms.total_tasks ?? 0} tasks</span>
                  <span>Due: {ms.deadline || '—'}</span>
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
};

const DeadlinesBlock = ({ item, isLight }) => {
  const overdue = item.overdue_tasks || [];
  const upcoming = item.upcoming_tasks || [];

  return (
    <div
      className={`rounded-xl p-3 border space-y-2.5 ${
        isLight
          ? 'bg-slate-50 border-slate-200'
          : 'bg-black/30 border-white/[0.08]'
      }`}
    >
      <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
        <span className={`font-semibold flex items-center gap-1.5 ${isLight ? 'text-slate-900' : 'text-white'}`}>
          <Clock className="w-3.5 h-3.5 text-[#F59E0B]" />
          Deadlines &amp; Schedule Status
        </span>
        {typeof item.remaining_days === 'number' && (
          <Badge variant={item.remaining_days < 0 ? 'coral' : 'glacier'} size="xs">
            {item.remaining_days} days remaining
          </Badge>
        )}
      </div>

      {overdue.length > 0 && (
        <div className="p-2 rounded-lg bg-rose-500/10 border border-rose-500/25 space-y-1">
          <div className="text-[11px] font-semibold text-rose-300">
            Overdue Tasks ({overdue.length})
          </div>
          {overdue.slice(0, 5).map((t, idx) => (
            <div key={t.id || idx} className="flex justify-between text-[11px] text-rose-200 gap-2">
              <span className="truncate">{t.title}</span>
              <span className="font-mono-tabular shrink-0">{t.due_date || '—'}</span>
            </div>
          ))}
        </div>
      )}

      {upcoming.length > 0 && (
        <div className="space-y-1">
          <div className={`text-[11px] font-semibold ${isLight ? 'text-slate-700' : 'text-[#CBD5E1]'}`}>
            Upcoming Task Deadlines
          </div>
          {upcoming.slice(0, 5).map((t, idx) => (
            <div
              key={t.id || idx}
              className={`flex items-center justify-between text-[11px] px-2 py-1 rounded ${
                isLight ? 'bg-white border border-slate-200 text-slate-800' : 'bg-white/[0.03] text-[#E2E8F0]'
              }`}
            >
              <span className="truncate">{t.title}</span>
              <span className="font-mono-tabular text-[#00F2FE] shrink-0 ml-2">{t.due_date || '—'}</span>
            </div>
          ))}
        </div>
      )}

      {overdue.length === 0 && upcoming.length === 0 && (
        <p className={`text-[11px] ${isLight ? 'text-slate-600' : 'text-[#94A3B8]'}`}>
          No overdue or pending dated tasks found.
        </p>
      )}
    </div>
  );
};

const CheckinBlock = ({ item, isLight }) => {
  const chk = item.checkin || {};
  const isWeekly = item.checkin_type === 'weekly';
  return (
    <div
      className={`rounded-xl p-3 border space-y-2 text-[11px] ${
        isLight
          ? 'bg-emerald-50/70 border-emerald-200 text-slate-800'
          : 'bg-emerald-500/10 border-emerald-500/25 text-[#E2E8F0]'
      }`}
    >
      <div className="flex items-center justify-between gap-2">
        <span className="font-semibold flex items-center gap-1.5 text-emerald-400">
          <ClipboardCheck className="w-3.5 h-3.5" />
          {isWeekly ? 'Weekly Check-in Record' : 'Daily Check-in Record'}
        </span>
        <Badge variant="emerald" size="xs">
          {chk.period_key || item.status}
        </Badge>
      </div>
      {!isWeekly ? (
        <div className="space-y-1">
          {chk.completed_today?.length > 0 && (
            <div><strong>Completed today:</strong> {chk.completed_today.join(', ')}</div>
          )}
          {chk.in_progress?.length > 0 && (
            <div><strong>In progress:</strong> {chk.in_progress.join(', ')}</div>
          )}
          {chk.planned_tomorrow?.length > 0 && (
            <div><strong>Planned next:</strong> {chk.planned_tomorrow.join(', ')}</div>
          )}
        </div>
      ) : (
        <div className="space-y-1">
          {chk.accomplishments?.length > 0 && (
            <div><strong>Accomplishments:</strong> {chk.accomplishments.join(', ')}</div>
          )}
          {chk.next_week_goals?.length > 0 && (
            <div><strong>Next week goals:</strong> {chk.next_week_goals.join(', ')}</div>
          )}
        </div>
      )}
    </div>
  );
};

const BlockersBlock = ({ item, isLight }) => {
  const blockers = item.blockers || [];
  return (
    <div
      className={`rounded-xl p-3 border space-y-2 text-[11px] ${
        isLight
          ? 'bg-slate-50 border-slate-200'
          : 'bg-black/30 border-white/[0.08]'
      }`}
    >
      <div className="flex items-center justify-between">
        <span className={`font-semibold flex items-center gap-1.5 ${isLight ? 'text-slate-900' : 'text-white'}`}>
          <ShieldAlert className="w-3.5 h-3.5 text-[#F59E0B]" />
          Project Blockers ({item.count ?? blockers.length})
        </span>
      </div>
      {blockers.length === 0 ? (
        <p className={isLight ? 'text-slate-600' : 'text-[#94A3B8]'}>No unresolved blockers.</p>
      ) : (
        <div className="space-y-1.5">
          {blockers.map((b, idx) => (
            <div
              key={b.blocker_id || idx}
              className={`p-2 rounded-lg border space-y-1 ${
                isLight ? 'bg-white border-slate-200' : 'bg-white/[0.03] border-white/[0.06]'
              }`}
            >
              <div className="flex items-center justify-between gap-2">
                <span className={`font-semibold ${isLight ? 'text-slate-900' : 'text-white'}`}>{b.title}</span>
                <div className="flex items-center gap-1 shrink-0">
                  <Badge variant={severityBadgeVariant(b.severity)} size="xs">{b.severity || 'medium'}</Badge>
                  <Badge variant={b.status === 'resolved' ? 'emerald' : 'amber'} size="xs">{b.status || 'unresolved'}</Badge>
                </div>
              </div>
              {b.description && (
                <p className={isLight ? 'text-slate-600' : 'text-[#CBD5E1]'}>{b.description}</p>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
};

const ReportSummaryBlock = ({ item, isLight }) => {
  const rep = item.report || {};
  return (
    <div
      className={`rounded-xl p-3 border space-y-2 text-[11px] ${
        isLight
          ? 'bg-slate-50 border-slate-200 text-slate-800'
          : 'bg-black/30 border-white/[0.08] text-[#E2E8F0]'
      }`}
    >
      <div className="flex items-center justify-between gap-2">
        <span className={`font-semibold flex items-center gap-1.5 ${isLight ? 'text-slate-900' : 'text-white'}`}>
          <FileText className="w-3.5 h-3.5 text-[#14B8A6]" />
          {rep.title || 'Generated Progress Summary'}
        </span>
        {rep.project_health && (
          <Badge variant={statusBadgeVariant(rep.project_health)} size="xs">{rep.project_health}</Badge>
        )}
      </div>
      {typeof rep.overall_completion_pct === 'number' && (
        <div>Overall Completion: <strong className="font-mono-tabular">{rep.overall_completion_pct}%</strong></div>
      )}
      {rep.recommended_next_steps?.length > 0 && (
        <ul className="list-disc pl-4 space-y-0.5">
          {rep.recommended_next_steps.map((step, i) => <li key={i}>{step}</li>)}
        </ul>
      )}
    </div>
  );
};

export const MentorStructuredBlocks = ({
  structuredResults = [],
  pendingConfirmations = [],
  timelineProposals = [],
  resolvedConfirmations = {},
  resolvedProposals = {},
  actionBusyId = '',
  onConfirmAction,
  onCancelAction,
  onApproveProposal,
  onRejectProposal,
  theme = 'dark',
}) => {
  const isLight = theme === 'light';

  // Deduplicate structured entries by (type + tool + filter_status) keeping latest output in that turn
  const dedupedResults = [];
  const seenKeys = new Set();
  for (let i = structuredResults.length - 1; i >= 0; i--) {
    const item = structuredResults[i];
    if (!item || !item.type) continue;
    const key = `${item.type}:${item.filter_status || ''}`;
    if (seenKeys.has(key)) continue;
    seenKeys.add(key);
    dedupedResults.unshift(item);
  }

  const hasContent =
    dedupedResults.length > 0 ||
    pendingConfirmations.length > 0 ||
    timelineProposals.length > 0;

  if (!hasContent) return null;

  return (
    <div className="space-y-2.5 pt-1">
      {dedupedResults.map((item, idx) => {
        if (item.type === 'project_progress') {
          return <ProgressSummaryBlock key={idx} item={item} isLight={isLight} />;
        }
        if (item.type === 'tasks' || item.type === 'recommended_tasks') {
          return <TasksListBlock key={idx} item={item} isLight={isLight} />;
        }
        if (item.type === 'milestones') {
          return <MilestonesSummaryBlock key={idx} item={item} isLight={isLight} />;
        }
        if (item.type === 'deadlines') {
          return <DeadlinesBlock key={idx} item={item} isLight={isLight} />;
        }
        if (item.type === 'checkin') {
          return <CheckinBlock key={idx} item={item} isLight={isLight} />;
        }
        if (item.type === 'blockers') {
          return <BlockersBlock key={idx} item={item} isLight={isLight} />;
        }
        if (item.type === 'report_summary') {
          return <ReportSummaryBlock key={idx} item={item} isLight={isLight} />;
        }
        return null;
      })}

      {/* Task / Milestone / Blocker Confirmation Cards */}
      {pendingConfirmations.map((conf) => {
        const localState = resolvedConfirmations[conf.confirmation_id] || conf.status;
        const isPending = localState === 'pending';
        return (
          <div
            key={conf.confirmation_id}
            className={`p-3.5 rounded-xl border space-y-2 ${
              isLight
                ? 'bg-sky-50 border-sky-200'
                : 'bg-black/35 border-[#00F2FE]/35'
            }`}
          >
            <div className="flex items-center justify-between gap-2">
              <span className={`text-xs font-semibold flex items-center gap-1.5 ${isLight ? 'text-slate-900' : 'text-white'}`}>
                <CheckCircle2 className="w-3.5 h-3.5 text-[#00F2FE]" />
                {conf.title}
              </span>
              <Badge variant={isPending ? 'amber' : localState === 'confirmed' ? 'emerald' : 'slate'} size="xs">
                {localState}
              </Badge>
            </div>
            <p className={`text-[11px] ${isLight ? 'text-slate-700' : 'text-[#CBD5E1]'}`}>{conf.summary}</p>
            {conf.preview && (conf.preview.previous_status || conf.preview.proposed_status) && (
              <div className={`text-[11px] font-mono-tabular flex items-center gap-2 ${isLight ? 'text-slate-600' : 'text-[#94A3B8]'}`}>
                <span>{conf.preview.previous_status || '—'}</span>
                <span>→</span>
                <span className={isLight ? 'text-sky-700 font-semibold' : 'text-[#00F2FE] font-semibold'}>
                  {conf.preview.proposed_status || '—'}
                </span>
              </div>
            )}
            {isPending && (
              <div className="flex items-center gap-2 pt-1">
                <button
                  type="button"
                  disabled={actionBusyId === conf.confirmation_id}
                  onClick={() => onConfirmAction?.(conf)}
                  className="px-3 py-1.5 rounded-lg bg-[#10B981] hover:bg-[#34D399] text-[#06070B] text-[11px] font-bold flex items-center gap-1 disabled:opacity-50"
                >
                  <Check className="w-3 h-3" />
                  <span>{actionBusyId === conf.confirmation_id ? 'Applying...' : 'Confirm Change'}</span>
                </button>
                <button
                  type="button"
                  disabled={actionBusyId === conf.confirmation_id}
                  onClick={() => onCancelAction?.(conf)}
                  className={`px-3 py-1.5 rounded-lg text-[11px] flex items-center gap-1 ${
                    isLight
                      ? 'bg-slate-200 hover:bg-rose-100 text-slate-700 hover:text-rose-700'
                      : 'bg-white/[0.06] hover:bg-rose-500/20 text-[#CBD5E1] hover:text-rose-300'
                  }`}
                >
                  <X className="w-3 h-3" />
                  <span>Cancel</span>
                </button>
              </div>
            )}
          </div>
        );
      })}

      {/* Timeline Adjustment Proposal Cards */}
      {timelineProposals.map((prop) => {
        const pState = resolvedProposals[prop.adjustment_id] || prop.status;
        const isPending = pState === 'pending_approval';
        const items = prop.proposed_timeline?.items || [];
        return (
          <div
            key={prop.adjustment_id}
            className={`p-3.5 rounded-xl border space-y-2.5 ${
              isLight
                ? 'bg-amber-50/70 border-amber-200'
                : 'bg-black/35 border-[#FF6B00]/35'
            }`}
          >
            <div className="flex items-center justify-between gap-2">
              <span className={`text-xs font-semibold flex items-center gap-1.5 ${isLight ? 'text-slate-900' : 'text-white'}`}>
                <CalendarClock className="w-3.5 h-3.5 text-[#FF8533]" />
                Proposed Timeline Adjustment
              </span>
              <Badge variant={isPending ? 'amber' : 'emerald'} size="xs">{pState}</Badge>
            </div>
            <p className={`text-[11px] ${isLight ? 'text-slate-700' : 'text-[#CBD5E1]'}`}>{prop.reason}</p>

            {items.length > 0 && (
              <div className={`overflow-x-auto rounded-lg border ${isLight ? 'border-amber-200 bg-white' : 'border-white/[0.08] bg-white/[0.02]'}`}>
                <table className="min-w-full text-left text-[11px] border-collapse">
                  <thead className={isLight ? 'bg-amber-50 text-slate-600' : 'bg-white/[0.03] text-[#94A3B8]'}>
                    <tr>
                      <th className="px-2.5 py-1.5 font-medium">Item</th>
                      <th className="px-2.5 py-1.5 font-medium">Original</th>
                      <th className="px-2.5 py-1.5 font-medium">Proposed</th>
                    </tr>
                  </thead>
                  <tbody className={isLight ? 'divide-y divide-amber-100' : 'divide-y divide-white/[0.06]'}>
                    {items.slice(0, 6).map((it, iIdx) => (
                      <tr key={iIdx}>
                        <td className={`px-2.5 py-1.5 font-medium ${isLight ? 'text-slate-900' : 'text-white'}`}>{it.title}</td>
                        <td className={`px-2.5 py-1.5 font-mono-tabular ${isLight ? 'text-slate-500' : 'text-[#94A3B8]'}`}>
                          {it.original_due_date || it.original_deadline || '—'}
                        </td>
                        <td className={`px-2.5 py-1.5 font-mono-tabular font-semibold ${isLight ? 'text-sky-700' : 'text-[#00F2FE]'}`}>
                          {it.proposed_due_date || it.proposed_deadline || '—'}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}

            {isPending && (
              <div className="flex items-center gap-2 pt-1">
                <button
                  type="button"
                  disabled={actionBusyId === prop.adjustment_id}
                  onClick={() => onApproveProposal?.(prop)}
                  className="px-3 py-1.5 rounded-lg bg-[#10B981] hover:bg-[#34D399] text-[#06070B] text-[11px] font-bold disabled:opacity-50"
                >
                  Approve Timeline
                </button>
                <button
                  type="button"
                  disabled={actionBusyId === prop.adjustment_id}
                  onClick={() => onRejectProposal?.(prop)}
                  className={`px-3 py-1.5 rounded-lg text-[11px] ${
                    isLight
                      ? 'bg-slate-200 hover:bg-slate-300 text-slate-700'
                      : 'bg-white/[0.06] hover:bg-white/[0.12] text-[#CBD5E1]'
                  }`}
                >
                  Reject
                </button>
              </div>
            )}
          </div>
        );
      })}
    </div>
  );
};
