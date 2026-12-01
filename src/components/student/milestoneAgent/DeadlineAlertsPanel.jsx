import React, { useState } from 'react';
import {
  AlertTriangle,
  BellRing,
  Calendar,
  CalendarClock,
  Check,
  RefreshCw,
  Trash2,
  X,
} from 'lucide-react';
import { Badge } from '../../common/Badge';
import { getStatusBadgeVariant } from './statusTokens';

export const DeadlineAlertsPanel = ({
  deadlines,
  weeks,
  proposals = [],
  onSyncDeadlines,
  onAcknowledgeAlert,
  onRescheduleTask,
  onUpdateMilestone,
  onGenerateAdaptivePlan,
  onApproveProposal,
  onRejectProposal,
}) => {
  const [syncing, setSyncing] = useState(false);
  const [suggesting, setSuggesting] = useState(false);
  const [applyingId, setApplyingId] = useState('');
  const [rescheduleItem, setRescheduleItem] = useState(null); // { type: 'task'|'milestone', item }
  const [newStart, setNewStart] = useState('');
  const [newEnd, setNewEnd] = useState('');
  const [newWeek, setNewWeek] = useState('');
  const [saving, setSaving] = useState(false);
  const [statusMessage, setStatusMessage] = useState('');
  const [error, setError] = useState('');

  const overdueTasks = deadlines?.overdue_tasks || [];
  const approachingTasks = deadlines?.approaching_tasks || [];
  const overdueMilestones = deadlines?.overdue_milestones || [];
  const approachingMilestones = deadlines?.approaching_milestones || [];
  const alerts = deadlines?.alerts || [];
  const pendingAdaptive = (proposals || []).filter(
    (p) => p.status === 'pending_review' && p.proposal_type === 'adaptive_schedule'
  );

  const handleSuggestAdaptive = async () => {
    if (!onGenerateAdaptivePlan) return;
    setSuggesting(true);
    setError('');
    setStatusMessage('');
    try {
      const res = await onGenerateAdaptivePlan({});
      setStatusMessage(
        `${res?.message || 'Adaptive schedule suggestions staged below. Confirm to apply.'}${
          res?.model_used ? ` (Model: ${res.model_used})` : ''
        }`
      );
    } catch (err) {
      setError(err.message || 'Unable to generate schedule suggestions.');
    } finally {
      setSuggesting(false);
    }
  };

  const handleConfirmAdaptive = async (proposalId) => {
    if (!onApproveProposal) return;
    setApplyingId(proposalId);
    setError('');
    try {
      await onApproveProposal(proposalId, {});
      setStatusMessage('Confirmed schedule adjustments applied (completed tasks preserved).');
    } catch (err) {
      setError(err.message || 'Failed to apply schedule adjustments.');
    } finally {
      setApplyingId('');
    }
  };

  const handleDiscardAdaptive = async (proposalId) => {
    if (!onRejectProposal) return;
    setApplyingId(proposalId);
    setError('');
    try {
      await onRejectProposal(proposalId);
      setStatusMessage('Schedule suggestion discarded.');
    } catch (err) {
      setError(err.message || 'Failed to discard suggestion.');
    } finally {
      setApplyingId('');
    }
  };

  const handleSync = async () => {
    setSyncing(true);
    setError('');
    try {
      await onSyncDeadlines();
    } catch (err) {
      setError(err.message || 'Unable to synchronize deadlines.');
    } finally {
      setSyncing(false);
    }
  };

  const openReschedule = (type, item) => {
    setRescheduleItem({ type, item });
    setNewStart(item.start_date || '');
    setNewEnd(type === 'task' ? item.due_date || '' : item.deadline || '');
    setNewWeek(item.week_number || '');
    setError('');
  };

  const handleRescheduleSubmit = async (e) => {
    e.preventDefault();
    if (!rescheduleItem) return;
    setSaving(true);
    setError('');
    try {
      if (rescheduleItem.type === 'task') {
        await onRescheduleTask(rescheduleItem.item.id, {
          start_date: newStart,
          due_date: newEnd,
          ...(newWeek ? { week_number: Number(newWeek) } : {}),
        });
      } else {
        await onUpdateMilestone(rescheduleItem.item.id, {
          start_date: newStart,
          deadline: newEnd,
        });
      }
      setRescheduleItem(null);
    } catch (err) {
      setError(err.message || 'Failed to reschedule item.');
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="space-y-5">
      <div className="glass-panel rounded-2xl p-5 border-white/[0.08] flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h3 className="text-sm font-semibold text-white flex items-center gap-2">
            <BellRing className="w-4 h-4 text-[#F59E0B]" strokeWidth={1.5} />
            Deadline Management &amp; Overdue Detection
          </h3>
          <p className="text-xs text-[#94A3B8] mt-0.5">
            Automatically flags approaching deadlines, marks overdue incomplete items as Delayed, and lets you reschedule
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={handleSync}
            disabled={syncing || suggesting}
            className="px-3.5 py-2 rounded-xl bg-[#F59E0B]/15 hover:bg-[#F59E0B]/25 text-[#F59E0B] border border-[#F59E0B]/35 text-xs font-semibold flex items-center gap-1.5 w-fit"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${syncing ? 'animate-spin' : ''}`} />
            <span>{syncing ? 'Scanning...' : 'Scan Deadlines'}</span>
          </button>

          {onGenerateAdaptivePlan && (
            <button
              type="button"
              onClick={handleSuggestAdaptive}
              disabled={suggesting || syncing}
              className="px-3.5 py-2 rounded-xl bg-[#00F2FE]/15 hover:bg-[#00F2FE]/25 text-[#00F2FE] border border-[#00F2FE]/35 text-xs font-semibold flex items-center gap-1.5 w-fit"
            >
              <CalendarClock className={`w-3.5 h-3.5 ${suggesting ? 'animate-spin' : ''}`} />
              <span>{suggesting ? 'Analyzing Delays...' : 'Suggest Revised Schedule (AI)'}</span>
            </button>
          )}
        </div>
      </div>

      {statusMessage && (
        <div className="p-3 rounded-xl bg-[#10B981]/10 border border-[#10B981]/30 text-xs text-[#6EE7B7]">
          {statusMessage}
        </div>
      )}
      {error && (
        <div className="p-3 rounded-xl bg-[#F43F5E]/10 border border-[#F43F5E]/30 text-xs text-[#FDA4AF]">
          {error}
        </div>
      )}

      {/* Confirmation-Gated AI Schedule Revisions */}
      {pendingAdaptive.map((prop) => (
        <div
          key={prop.id}
          className="glass-panel rounded-2xl p-5 border border-[#00F2FE]/35 space-y-4"
        >
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pb-3 border-b border-white/[0.06]">
            <div>
              <div className="flex items-center gap-2">
                <Badge variant="glacier" size="xs">
                  Confirm Schedule Changes
                </Badge>
                {prop.model_used && (
                  <Badge variant={prop.fallback_used ? 'amber' : 'teal'} size="xs">
                    Model: {prop.model_used}
                  </Badge>
                )}
              </div>
              <p className="text-xs text-[#E2E8F0] mt-1.5">{prop.progress_assessment}</p>
            </div>
            <div className="flex items-center gap-2 shrink-0">
              <button
                type="button"
                disabled={Boolean(applyingId)}
                onClick={() => handleDiscardAdaptive(prop.id)}
                className="px-3 py-1.5 rounded-xl bg-white/[0.05] hover:bg-[#F43F5E]/20 text-xs text-[#FDA4AF] border border-white/[0.08] flex items-center gap-1"
              >
                <Trash2 className="w-3.5 h-3.5" /> Discard
              </button>
              <button
                type="button"
                disabled={Boolean(applyingId)}
                onClick={() => handleConfirmAdaptive(prop.id)}
                className="px-3.5 py-1.5 rounded-xl bg-[#10B981] hover:bg-[#34D399] text-[#06070B] text-xs font-bold flex items-center gap-1"
              >
                <Check className="w-3.5 h-3.5" />{' '}
                {applyingId === prop.id ? 'Applying...' : 'Confirm & Apply Revisions'}
              </button>
            </div>
          </div>

          {prop.schedule_changes?.length > 0 && (
            <div className="space-y-1.5">
              <p className="text-xs font-semibold text-white">
                Suggested Reschedules ({prop.schedule_changes.length}) — completed tasks preserved
              </p>
              {prop.schedule_changes.map((sc) => (
                <div
                  key={sc.task_id}
                  className="p-2.5 rounded-xl bg-black/25 border border-white/[0.08] text-xs space-y-0.5"
                >
                  <span className="font-semibold text-white">{sc.task_title}</span>
                  <p className="text-[11px] font-mono-tabular text-[#00F2FE]">
                    Week {sc.previous_week_number} ({sc.previous_due_date}) → Week{' '}
                    {sc.new_week_number} ({sc.new_start_date} to {sc.new_due_date})
                  </p>
                  <p className="text-[11px] text-[#94A3B8]">{sc.reason}</p>
                </div>
              ))}
            </div>
          )}

          {prop.task_redistributions?.length > 0 && (
            <div className="space-y-1.5">
              <p className="text-xs font-semibold text-white">
                Suggested Reassignments ({prop.task_redistributions.length})
              </p>
              {prop.task_redistributions.map((rd) => (
                <div
                  key={rd.task_id}
                  className="p-2.5 rounded-xl bg-black/25 border border-white/[0.08] text-xs space-y-0.5"
                >
                  <span className="font-semibold text-white">{rd.task_title}</span>
                  <p className="text-[11px] text-[#14B8A6]">
                    {rd.previous_assignee_name} → {rd.new_assignee_name}
                  </p>
                  <p className="text-[11px] text-[#94A3B8]">{rd.reason}</p>
                </div>
              ))}
            </div>
          )}
        </div>
      ))}

      {/* Overdue / Missed Deadlines */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <div className="glass-panel rounded-2xl p-5 border-[#F43F5E]/30 space-y-3">
          <div className="flex items-center justify-between pb-2 border-b border-white/[0.06]">
            <h4 className="text-xs font-semibold text-[#F43F5E] flex items-center gap-1.5">
              <AlertTriangle className="w-4 h-4" />
              Overdue &amp; Delayed Items ({overdueTasks.length + overdueMilestones.length})
            </h4>
            <Badge variant="coral" size="xs">Action Required</Badge>
          </div>

          {overdueTasks.length === 0 && overdueMilestones.length === 0 ? (
            <p className="text-xs text-[#94A3B8] py-4">No overdue tasks or milestones.</p>
          ) : (
            <div className="space-y-2.5">
              {overdueMilestones.map((m) => (
                <div
                  key={`m-${m.id}`}
                  className="p-3 rounded-xl bg-[#F43F5E]/[0.06] border border-[#F43F5E]/30 flex items-center justify-between gap-2"
                >
                  <div className="min-w-0">
                    <div className="flex items-center gap-2">
                      <Badge variant="coral" size="xs">Milestone</Badge>
                      <span className="text-xs font-semibold text-white truncate">{m.title}</span>
                    </div>
                    <p className="text-[11px] font-mono-tabular text-[#FDA4AF] mt-1">
                      Deadline: {m.deadline} ({Math.abs(m.days_remaining)} day(s) overdue)
                    </p>
                  </div>
                  <button
                    type="button"
                    onClick={() => openReschedule('milestone', m)}
                    className="px-2.5 py-1.5 rounded-lg bg-white/[0.08] hover:bg-white/[0.14] text-[11px] font-medium text-white shrink-0"
                  >
                    Reschedule
                  </button>
                </div>
              ))}

              {overdueTasks.map((t) => (
                <div
                  key={`t-${t.id}`}
                  className="p-3 rounded-xl bg-[#F43F5E]/[0.06] border border-[#F43F5E]/30 flex items-center justify-between gap-2"
                >
                  <div className="min-w-0">
                    <div className="flex items-center gap-2">
                      <Badge variant="coral" size="xs">Task</Badge>
                      <span className="text-xs font-semibold text-white truncate">{t.title}</span>
                    </div>
                    <p className="text-[11px] font-mono-tabular text-[#FDA4AF] mt-1">
                      Due: {t.due_date} ({Math.abs(t.days_remaining)} day(s) overdue) • {t.assigned_member?.name || 'Unassigned'}
                    </p>
                  </div>
                  <button
                    type="button"
                    onClick={() => openReschedule('task', t)}
                    className="px-2.5 py-1.5 rounded-lg bg-white/[0.08] hover:bg-white/[0.14] text-[11px] font-medium text-white shrink-0"
                  >
                    Reschedule
                  </button>
                </div>
              ))}
            </div>
          )}
        </div>

        {/* Approaching Deadlines */}
        <div className="glass-panel rounded-2xl p-5 border-[#F59E0B]/30 space-y-3">
          <div className="flex items-center justify-between pb-2 border-b border-white/[0.06]">
            <h4 className="text-xs font-semibold text-[#F59E0B] flex items-center gap-1.5">
              <Calendar className="w-4 h-4" />
              Approaching Deadlines ({approachingTasks.length + approachingMilestones.length})
            </h4>
            <Badge variant="amber" size="xs">Due Within 3 Days</Badge>
          </div>

          {approachingTasks.length === 0 && approachingMilestones.length === 0 ? (
            <p className="text-xs text-[#94A3B8] py-4">No imminent deadlines within the next 3 days.</p>
          ) : (
            <div className="space-y-2.5">
              {approachingMilestones.map((m) => (
                <div
                  key={`am-${m.id}`}
                  className="p-3 rounded-xl bg-[#F59E0B]/[0.06] border border-[#F59E0B]/30 flex items-center justify-between gap-2"
                >
                  <div className="min-w-0">
                    <div className="flex items-center gap-2">
                      <Badge variant={getStatusBadgeVariant(m.status)} size="xs">{m.status}</Badge>
                      <span className="text-xs font-semibold text-white truncate">{m.title}</span>
                    </div>
                    <p className="text-[11px] font-mono-tabular text-[#FCD34D] mt-1">
                      Milestone due {m.deadline} ({m.days_remaining} day(s) left)
                    </p>
                  </div>
                  <button
                    type="button"
                    onClick={() => openReschedule('milestone', m)}
                    className="px-2.5 py-1.5 rounded-lg bg-white/[0.08] hover:bg-white/[0.14] text-[11px] font-medium text-white shrink-0"
                  >
                    Reschedule
                  </button>
                </div>
              ))}

              {approachingTasks.map((t) => (
                <div
                  key={`at-${t.id}`}
                  className="p-3 rounded-xl bg-[#F59E0B]/[0.06] border border-[#F59E0B]/30 flex items-center justify-between gap-2"
                >
                  <div className="min-w-0">
                    <div className="flex items-center gap-2">
                      <Badge variant={getStatusBadgeVariant(t.status)} size="xs">{t.status}</Badge>
                      <span className="text-xs font-semibold text-white truncate">{t.title}</span>
                    </div>
                    <p className="text-[11px] font-mono-tabular text-[#FCD34D] mt-1">
                      Due {t.due_date} ({t.days_remaining} day(s) left) • {t.assigned_member?.name || 'Unassigned'}
                    </p>
                  </div>
                  <button
                    type="button"
                    onClick={() => openReschedule('task', t)}
                    className="px-2.5 py-1.5 rounded-lg bg-white/[0.08] hover:bg-white/[0.14] text-[11px] font-medium text-white shrink-0"
                  >
                    Reschedule
                  </button>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      {/* Persistent Active Alerts */}
      <div className="glass-panel rounded-2xl p-5 border-white/[0.08] space-y-3">
        <h4 className="text-xs font-semibold text-white">Active Deadline Notifications ({alerts.length})</h4>
        {alerts.length === 0 ? (
          <p className="text-xs text-[#94A3B8]">All deadline alerts are clear.</p>
        ) : (
          <div className="space-y-2">
            {alerts.map((alert) => (
              <div
                key={alert.id}
                className="flex items-center justify-between gap-3 p-3 rounded-xl bg-white/[0.03] border border-white/[0.06] text-xs"
              >
                <div className="flex items-center gap-2.5 min-w-0">
                  <Badge variant={alert.severity === 'overdue' ? 'coral' : 'amber'} size="xs">
                    {alert.severity}
                  </Badge>
                  <span className="text-[#E2E8F0] truncate">{alert.message}</span>
                </div>
                <button
                  type="button"
                  onClick={() => onAcknowledgeAlert(alert.id)}
                  className="px-2.5 py-1 rounded-lg bg-white/[0.05] hover:bg-white/[0.1] text-[11px] text-[#CBD5E1] flex items-center gap-1 shrink-0"
                >
                  <Check className="w-3 h-3 text-[#10B981]" />
                  Acknowledge
                </button>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Reschedule Modal */}
      {rescheduleItem && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-[#06070B]/80 backdrop-blur-md">
          <div className="w-full max-w-md rounded-2xl glass-modal border border-white/[0.14] overflow-hidden shadow-2xl">
            <div className="flex items-center justify-between px-6 py-4 border-b border-white/[0.08]">
              <h4 className="text-sm font-semibold text-white">
                Reschedule {rescheduleItem.type === 'task' ? 'Task' : 'Milestone'}
              </h4>
              <button
                type="button"
                onClick={() => setRescheduleItem(null)}
                className="p-1 rounded-lg text-[#94A3B8] hover:text-white"
              >
                <X className="w-4 h-4" />
              </button>
            </div>
            <form onSubmit={handleRescheduleSubmit} className="p-6 space-y-4">
              <p className="text-xs text-[#CBD5E1] font-medium">{rescheduleItem.item.title}</p>

              {rescheduleItem.type === 'task' && weeks?.length > 0 && (
                <div className="space-y-1">
                  <label className="text-xs text-[#94A3B8]">Target Week</label>
                  <select
                    value={newWeek}
                    onChange={(e) => {
                      const wkNum = Number(e.target.value);
                      const wkObj = weeks.find((w) => w.week_number === wkNum);
                      setNewWeek(wkNum);
                      if (wkObj) {
                        setNewStart(wkObj.start_date);
                        setNewEnd(wkObj.end_date);
                      }
                    }}
                    className="w-full text-xs px-3 py-2 rounded-lg glass-input"
                  >
                    <option value="" className="bg-[#11141C]">Keep current / match date</option>
                    {weeks.map((w) => (
                      <option key={w.week_number} value={w.week_number} className="bg-[#11141C]">
                        {w.label} ({w.start_date} → {w.end_date})
                      </option>
                    ))}
                  </select>
                </div>
              )}

              <div className="grid grid-cols-2 gap-3">
                <div className="space-y-1">
                  <label className="text-xs text-[#94A3B8]">New Start Date</label>
                  <input
                    type="date"
                    required
                    value={newStart}
                    onChange={(e) => setNewStart(e.target.value)}
                    className="w-full text-xs px-3 py-2 rounded-lg glass-input"
                  />
                </div>
                <div className="space-y-1">
                  <label className="text-xs text-[#94A3B8]">
                    {rescheduleItem.type === 'task' ? 'New Due Date' : 'New Deadline'}
                  </label>
                  <input
                    type="date"
                    required
                    value={newEnd}
                    onChange={(e) => setNewEnd(e.target.value)}
                    className="w-full text-xs px-3 py-2 rounded-lg glass-input"
                  />
                </div>
              </div>

              {error && <p className="text-xs text-[#F43F5E]">{error}</p>}

              <div className="flex justify-end gap-2 pt-2 border-t border-white/[0.08]">
                <button
                  type="button"
                  onClick={() => setRescheduleItem(null)}
                  className="px-4 py-2 rounded-lg text-xs text-[#CBD5E1]"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={saving}
                  className="px-4 py-2 rounded-xl bg-[#00F2FE] text-[#06070B] text-xs font-bold"
                >
                  {saving ? 'Updating...' : 'Save Reschedule'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
};
