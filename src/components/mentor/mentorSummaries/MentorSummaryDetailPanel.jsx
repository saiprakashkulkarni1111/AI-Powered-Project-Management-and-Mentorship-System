import React from 'react';
import { Badge } from '../../common/Badge';
import { FacultyKanbanBoard } from '../FacultyKanbanBoard';
import {
  X,
  Sparkles,
  AlertTriangle,
  CheckCircle2,
  Clock,
  Users,
  CalendarDays,
  ShieldAlert,
  Activity,
  FileText,
  RefreshCw,
  Loader2,
  MessageSquare,
  ListChecks,
  Flag,
} from 'lucide-react';
import { formatShortDate, formatTimestamp, getPriorityMeta } from './priorityUtils';

export const MentorSummaryDetailPanel = ({
  detail,
  detailType, // 'team' | 'student'
  loading,
  error,
  onClose,
  onGenerateSummary,
  generating,
  generateError,
}) => {
  if (!detail && !loading && !error) return null;

  // Normalize team bundle regardless of whether inspected via student or team endpoint
  const bundle = detailType === 'student' ? detail?.primary_project : detail;
  const studentInfo = detailType === 'student' ? detail : null;
  const pMeta = getPriorityMeta(bundle?.priority_level);
  const summary = bundle?.latest_summary;
  const summaryContent = summary?.content || null;

  const tasks = bundle?.tasks || [];
  const completedTasks = tasks.filter((t) => t.status === 'Completed');
  const overdueTasks = tasks.filter((t) => t.is_overdue);
  const pendingTasks = tasks.filter((t) => t.status !== 'Completed' && !t.is_overdue);

  const milestones = bundle?.milestones || [];
  const blockers = bundle?.blockers || [];
  const activities = bundle?.recent_activity || [];
  const prevReports = bundle?.previous_reports || [];
  const members = bundle?.members || [];
  const pva = bundle?.planned_vs_actual || {};

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-3 sm:p-5 bg-[#06070B]/85 backdrop-blur-md">
      <div className="relative w-full max-w-5xl max-h-[90vh] rounded-2xl glass-modal border border-white/[0.14] shadow-2xl flex flex-col overflow-hidden">
        {/* Top Modal Header */}
        <div className="flex items-start justify-between gap-4 px-5 py-4 border-b border-white/[0.08] bg-white/[0.02] shrink-0">
          <div className="space-y-1 min-w-0">
            <div className="flex items-center gap-2 flex-wrap">
              <Badge variant={pMeta.badgeVariant} size="xs">
                {pMeta.label}
              </Badge>
              {bundle?.is_team ? (
                <Badge variant="cyan" size="xs">
                  Team • {members.length} Member(s)
                </Badge>
              ) : (
                <Badge variant="slate" size="xs">
                  Individual Student
                </Badge>
              )}
              {bundle?.needs_consultation && (
                <Badge variant="amber" size="xs">
                  Needs Consultation
                </Badge>
              )}
              {bundle?.last_updated && (
                <span className="text-[11px] font-mono-tabular text-[#94A3B8]">
                  Updated {formatTimestamp(bundle.last_updated)}
                </span>
              )}
            </div>

            <h3 className="text-base sm:text-lg font-bold text-white truncate">
              {studentInfo
                ? `${studentInfo.student_name} (${studentInfo.student_id}) — ${bundle?.project_title || ''}`
                : `${bundle?.team_name || 'Team'} — ${bundle?.project_title || ''}`}
            </h3>
            {bundle?.project_description && (
              <p className="text-xs text-[#94A3B8] line-clamp-2">{bundle.project_description}</p>
            )}
          </div>

          <button
            type="button"
            onClick={onClose}
            aria-label="Close detailed view"
            className="p-1.5 rounded-lg text-[#94A3B8] hover:text-white hover:bg-white/[0.08] shrink-0"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* Scrollable Content */}
        <div className="p-5 overflow-y-auto space-y-5 text-xs">
          {loading && (
            <div className="py-16 text-center space-y-2 text-[#94A3B8]">
              <Loader2 className="w-6 h-6 text-[#00F2FE] animate-spin mx-auto" />
              <p>Loading detailed MongoDB progress records...</p>
            </div>
          )}

          {error && !loading && (
            <div className="p-4 rounded-xl bg-[#F43F5E]/10 border border-[#F43F5E]/30 text-[#FDA4AF] flex items-center gap-2">
              <AlertTriangle className="w-4 h-4 shrink-0" />
              <span>{error}</span>
            </div>
          )}

          {!bundle && !loading && !error && studentInfo && (
            <div className="p-5 rounded-xl bg-white/[0.03] border border-white/[0.08] space-y-2 text-[#CBD5E1]">
              <div className="flex items-center gap-2 text-white font-semibold text-sm">
                <AlertTriangle className="w-4 h-4 text-[#FBBF24]" />
                <span>No Project Created Yet</span>
              </div>
              <p className="text-xs text-[#94A3B8]">
                {studentInfo.student_name} ({studentInfo.student_id}) is assigned to you, but has not created or joined an active project in MongoDB yet. Insufficient data for assessment.
              </p>
              {studentInfo.student_email && (
                <p className="text-[11px] font-mono-tabular text-[#64748B]">
                  Student Email: {studentInfo.student_email}
                </p>
              )}
            </div>
          )}

          {bundle && !loading && (
            <>
              {/* Priority Classification Reasons & Recommended Faculty Actions */}
              <div className={`p-4 rounded-xl border ${pMeta.cardBorder} space-y-2.5`}>
                <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
                  <span className={`font-bold flex items-center gap-1.5 ${pMeta.textClass}`}>
                    <ShieldAlert className="w-4 h-4" />
                    Priority Assessment: {pMeta.label}
                  </span>
                  <div className="text-[11px] font-mono-tabular text-[#CBD5E1]">
                    Start: {formatShortDate(pva.start_date)} • Deadline: {formatShortDate(pva.deadline)}
                    {pva.remaining_days !== null && pva.remaining_days !== undefined && (
                      <span>
                        {' '}
                        ({pva.remaining_days < 0 ? `${Math.abs(pva.remaining_days)}d overdue` : `${pva.remaining_days}d left`})
                      </span>
                    )}
                  </div>
                </div>

                <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                  <div className="space-y-1">
                    <span className="text-[10px] uppercase font-mono-tabular text-[#94A3B8]">
                      Verified Priority Reasons
                    </span>
                    <ul className="space-y-1 text-[#E2E8F0]">
                      {(bundle.priority_reasons || []).map((r, i) => (
                        <li key={i} className="flex items-start gap-1.5">
                          <span className={`w-1.5 h-1.5 rounded-full mt-1.5 shrink-0 ${pMeta.dotClass}`} />
                          <span>{r}</span>
                        </li>
                      ))}
                    </ul>
                  </div>

                  <div className="space-y-1">
                    <span className="text-[10px] uppercase font-mono-tabular text-[#94A3B8]">
                      Recommended Faculty Actions
                    </span>
                    <ul className="space-y-1 text-[#CBD5E1]">
                      {(bundle.recommended_actions || []).map((act, i) => (
                        <li key={i} className="flex items-start gap-1.5">
                          <CheckCircle2 className="w-3.5 h-3.5 text-[#38BDF8] shrink-0 mt-0.5" />
                          <span>{act}</span>
                        </li>
                      ))}
                    </ul>
                  </div>
                </div>
              </div>

              {/* Progress KPIs */}
              <div className="grid grid-cols-2 sm:grid-cols-5 gap-3 font-mono-tabular">
                <div className="p-3 rounded-xl bg-white/[0.03] border border-white/[0.08]">
                  <span className="text-[10px] text-[#94A3B8] block">Completion</span>
                  <span className="text-lg font-bold text-white">{bundle.overall_progress}%</span>
                  <div className="w-full h-1.5 bg-white/[0.06] rounded-full mt-1.5 overflow-hidden">
                    <div className={`h-full ${pMeta.barClass}`} style={{ width: `${bundle.overall_progress}%` }} />
                  </div>
                </div>
                <div className="p-3 rounded-xl bg-white/[0.03] border border-white/[0.08]">
                  <span className="text-[10px] text-[#94A3B8] block">Completed Tasks</span>
                  <span className="text-lg font-bold text-[#10B981]">{completedTasks.length}</span>
                  <span className="text-[10px] text-[#64748B] block">of {tasks.length} total</span>
                </div>
                <div className="p-3 rounded-xl bg-white/[0.03] border border-white/[0.08]">
                  <span className="text-[10px] text-[#94A3B8] block">Pending Tasks</span>
                  <span className="text-lg font-bold text-[#FBBF24]">{pendingTasks.length}</span>
                  <span className="text-[10px] text-[#64748B] block">active / backlog</span>
                </div>
                <div className="p-3 rounded-xl bg-white/[0.03] border border-white/[0.08]">
                  <span className="text-[10px] text-[#94A3B8] block">Overdue Tasks</span>
                  <span className={`text-lg font-bold ${overdueTasks.length > 0 ? 'text-[#F43F5E]' : 'text-[#CBD5E1]'}`}>
                    {overdueTasks.length}
                  </span>
                  <span className="text-[10px] text-[#64748B] block">past due date</span>
                </div>
                <div className="p-3 rounded-xl bg-white/[0.03] border border-white/[0.08]">
                  <span className="text-[10px] text-[#94A3B8] block">Blockers / Delayed MS</span>
                  <span className={`text-lg font-bold ${blockers.length + bundle.delayed_milestones_count > 0 ? 'text-[#F43F5E]' : 'text-[#CBD5E1]'}`}>
                    {blockers.length} / {bundle.delayed_milestones_count}
                  </span>
                  <span className="text-[10px] text-[#64748B] block">active flags</span>
                </div>
              </div>

              {/* AI-Generated Mentor Summary Section */}
              <div className="p-4 rounded-xl bg-[#00F2FE]/[0.04] border border-[#00F2FE]/25 space-y-3">
                <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 pb-2 border-b border-white/[0.06]">
                  <div>
                    <h4 className="text-sm font-bold text-white flex items-center gap-1.5">
                      <Sparkles className="w-4 h-4 text-[#00F2FE]" />
                      AI-Generated Faculty Mentor Summary
                    </h4>
                    <p className="text-[11px] text-[#94A3B8]">
                      {summary
                        ? `Last generated ${formatTimestamp(summary.generated_at)} • Model: ${summary.model_used || 'AETHERIS AI'}${bundle.summary_is_stale ? ' (Source data updated — refresh recommended)' : ''}`
                        : 'On-demand summary grounded in verified MongoDB project records.'}
                    </p>
                  </div>

                  <button
                    type="button"
                    onClick={() => onGenerateSummary(bundle.project_id, bundle.team_id, Boolean(summary))}
                    disabled={generating}
                    className="px-3 py-1.5 rounded-lg bg-[#00F2FE] hover:bg-[#38BDF8] text-[#06070B] font-bold text-xs flex items-center gap-1.5 shrink-0 disabled:opacity-50"
                  >
                    {generating ? (
                      <>
                        <Loader2 className="w-3.5 h-3.5 animate-spin" />
                        <span>Generating...</span>
                      </>
                    ) : (
                      <>
                        <RefreshCw className="w-3.5 h-3.5" />
                        <span>{summary ? 'Refresh AI Summary' : 'Generate AI Summary'}</span>
                      </>
                    )}
                  </button>
                </div>

                {generateError && (
                  <div className="p-2.5 rounded-lg bg-[#F43F5E]/10 border border-[#F43F5E]/30 text-[#FDA4AF] text-[11px] flex items-center gap-2">
                    <AlertTriangle className="w-3.5 h-3.5 shrink-0" />
                    <span>{generateError}</span>
                  </div>
                )}

                {!summaryContent ? (
                  <div className="py-5 text-center text-[#94A3B8] text-xs space-y-1">
                    {!bundle.has_sufficient_data ? (
                      <p className="text-[#FBBF24] font-medium">
                        Insufficient data for assessment. Click Generate AI Summary to record an initial baseline notice.
                      </p>
                    ) : (
                      <p>No AI mentor summary cached yet. Click "Generate AI Summary" to create a structured briefing.</p>
                    )}
                  </div>
                ) : (
                  <div className="space-y-3">
                    {summaryContent.executive_summary && (
                      <div className="p-3 rounded-lg bg-black/30 border border-white/[0.06]">
                        <span className="text-[10px] font-mono-tabular uppercase text-[#00F2FE] block mb-1">
                          Overall Progress &amp; Executive Brief
                        </span>
                        <p className="text-[#F1F5F9] leading-relaxed">
                          {summaryContent.overall_project_progress || summaryContent.executive_summary}
                        </p>
                      </div>
                    )}

                    <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                      <div className="p-3 rounded-lg bg-black/25 border border-white/[0.05] space-y-1.5">
                        <span className="text-[10px] font-mono-tabular uppercase text-[#10B981] block">
                          Recently Completed Work
                        </span>
                        {summaryContent.recently_completed_work?.length ? (
                          <ul className="list-disc list-inside space-y-1 text-[#CBD5E1]">
                            {summaryContent.recently_completed_work.map((item, i) => <li key={i}>{item}</li>)}
                          </ul>
                        ) : (
                          <p className="text-[#64748B]">None recorded.</p>
                        )}
                      </div>

                      <div className="p-3 rounded-lg bg-black/25 border border-white/[0.05] space-y-1.5">
                        <span className="text-[10px] font-mono-tabular uppercase text-[#FBBF24] block">
                          Pending Work
                        </span>
                        {summaryContent.pending_work?.length ? (
                          <ul className="list-disc list-inside space-y-1 text-[#CBD5E1]">
                            {summaryContent.pending_work.map((item, i) => <li key={i}>{item}</li>)}
                          </ul>
                        ) : (
                          <p className="text-[#64748B]">No pending tasks recorded.</p>
                        )}
                      </div>

                      <div className="p-3 rounded-lg bg-black/25 border border-white/[0.05] space-y-1.5">
                        <span className="text-[10px] font-mono-tabular uppercase text-[#FDA4AF] block">
                          Identified Risks &amp; Reported Blockers
                        </span>
                        {[...(summaryContent.identified_risks || []), ...(summaryContent.reported_blockers || [])].length ? (
                          <ul className="list-disc list-inside space-y-1 text-[#CBD5E1]">
                            {[...(summaryContent.identified_risks || []), ...(summaryContent.reported_blockers || [])].map((item, i) => (
                              <li key={i}>{item}</li>
                            ))}
                          </ul>
                        ) : (
                          <p className="text-[#64748B]">No active risks or blockers recorded.</p>
                        )}
                      </div>

                      <div className="p-3 rounded-lg bg-black/25 border border-white/[0.05] space-y-1.5">
                        <span className="text-[10px] font-mono-tabular uppercase text-[#38BDF8] block">
                          Recommended Faculty Actions &amp; Consultation Points
                        </span>
                        <p className="text-[11px] text-[#E2E8F0] font-medium mb-1">
                          {summaryContent.attention_assessment}
                        </p>
                        <ul className="list-disc list-inside space-y-1 text-[#CBD5E1]">
                          {(summaryContent.recommended_faculty_actions || []).map((a, i) => (
                            <li key={`act-${i}`}>{a}</li>
                          ))}
                          {(summaryContent.suggested_consultation_points || []).map((pt, i) => (
                            <li key={`pt-${i}`} className="text-[#7DD3FC]">Discussion: {pt}</li>
                          ))}
                        </ul>
                      </div>
                    </div>
                  </div>
                )}
              </div>

              {/* Team Members & Honest Contribution Breakdown */}
              <div className="p-4 rounded-xl bg-white/[0.02] border border-white/[0.08] space-y-2.5">
                <h4 className="font-semibold text-white flex items-center gap-1.5">
                  <Users className="w-4 h-4 text-[#38BDF8]" />
                  Students &amp; Team Member Contributions ({members.length})
                </h4>
                {members.length === 0 ? (
                  <p className="text-[#64748B]">No team member profiles linked to this project yet.</p>
                ) : (
                  <div className="grid grid-cols-1 md:grid-cols-2 gap-2.5">
                    {members.map((m) => (
                      <div key={m.id} className="p-3 rounded-lg bg-black/30 border border-white/[0.06] space-y-1">
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-semibold text-white">{m.name}</span>
                          <Badge variant="slate" size="xs">{m.role || 'Member'}</Badge>
                        </div>
                        <div className="text-[11px] font-mono-tabular text-[#CBD5E1]">
                          Assigned: {m.assigned_tasks} • Completed: {m.completed_tasks} • Overdue: {m.overdue_tasks}
                        </div>
                        <p className="text-[10px] text-[#94A3B8] italic">{m.contribution_note}</p>
                      </div>
                    ))}
                  </div>
                )}
              </div>

              {/* Milestones & Task Breakdown */}
              <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
                <div className="p-4 rounded-xl bg-white/[0.02] border border-white/[0.08] space-y-2.5">
                  <h4 className="font-semibold text-white flex items-center gap-1.5">
                    <Flag className="w-4 h-4 text-[#14B8A6]" />
                    Milestone Completion Status ({milestones.length})
                  </h4>
                  {milestones.length === 0 ? (
                    <p className="text-[#64748B]">Insufficient data: no milestones defined yet.</p>
                  ) : (
                    <div className="space-y-2 max-h-56 overflow-y-auto pr-1">
                      {milestones.map((ms) => (
                        <div key={ms.id} className="p-2.5 rounded-lg bg-black/25 border border-white/[0.05] space-y-1">
                          <div className="flex items-center justify-between gap-2">
                            <span className="font-medium text-white truncate">{ms.title}</span>
                            <Badge
                              variant={ms.status === 'Completed' ? 'green' : ms.is_overdue || ms.status === 'Delayed' ? 'coral' : 'cyan'}
                              size="xs"
                            >
                              {ms.status}
                            </Badge>
                          </div>
                          <div className="flex items-center justify-between text-[10px] font-mono-tabular text-[#94A3B8]">
                            <span>Due: {formatShortDate(ms.deadline)}</span>
                            <span>{ms.progress_pct}% ({ms.completed_tasks}/{ms.total_tasks} tasks)</span>
                          </div>
                        </div>
                      ))}
                    </div>
                  )}
                </div>

                <div className="p-4 rounded-xl bg-white/[0.02] border border-white/[0.08] space-y-2.5">
                  <h4 className="font-semibold text-white flex items-center gap-1.5">
                    <ListChecks className="w-4 h-4 text-[#FBBF24]" />
                    Tasks &amp; Blockers Breakdown ({tasks.length} Tasks, {blockers.length} Blockers)
                  </h4>
                  {tasks.length === 0 && blockers.length === 0 ? (
                    <p className="text-[#64748B]">No tasks or blockers recorded for this project yet.</p>
                  ) : (
                    <div className="space-y-1.5 max-h-56 overflow-y-auto pr-1">
                      {blockers.map((b) => (
                        <div key={b.blocker_id} className="p-2 rounded-lg bg-[#F43F5E]/10 border border-[#F43F5E]/25 flex items-center justify-between gap-2">
                          <span className="text-[#FDA4AF] font-medium truncate">Blocker: {b.title}</span>
                          <Badge variant="coral" size="xs">{b.severity || 'open'}</Badge>
                        </div>
                      ))}
                      {overdueTasks.map((t) => (
                        <div key={t.id} className="p-2 rounded-lg bg-[#F43F5E]/[0.06] border border-[#F43F5E]/20 flex items-center justify-between gap-2">
                          <span className="text-white truncate">{t.title}</span>
                          <span className="text-[10px] font-mono-tabular text-[#FDA4AF] shrink-0">
                            {t.days_overdue}d overdue
                          </span>
                        </div>
                      ))}
                      {pendingTasks.slice(0, 8).map((t) => (
                        <div key={t.id} className="p-2 rounded-lg bg-black/25 border border-white/[0.05] flex items-center justify-between gap-2">
                          <span className="text-[#CBD5E1] truncate">{t.title}</span>
                          <Badge variant="slate" size="xs">{t.status}</Badge>
                        </div>
                      ))}
                      {completedTasks.slice(0, 5).map((t) => (
                        <div key={t.id} className="p-2 rounded-lg bg-[#10B981]/[0.05] border border-[#10B981]/20 flex items-center justify-between gap-2">
                          <span className="text-[#A7F3D0] truncate">{t.title}</span>
                          <Badge variant="green" size="xs">Completed</Badge>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              </div>

              {/* Read-Only Faculty Kanban Task Board */}
              <div className="p-4 rounded-xl bg-white/[0.02] border border-white/[0.08]">
                <FacultyKanbanBoard
                  tasks={tasks}
                  milestones={milestones}
                  title="Project Task Board (Live Student Status)"
                />
              </div>

              {/* Recent Activities & Previous Progress Reports */}
              <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
                <div className="p-4 rounded-xl bg-white/[0.02] border border-white/[0.08] space-y-2">
                  <h4 className="font-semibold text-white flex items-center gap-1.5">
                    <Activity className="w-4 h-4 text-[#38BDF8]" />
                    Recent Project Activities ({activities.length})
                  </h4>
                  {activities.length === 0 ? (
                    <p className="text-[#64748B]">No recent project activities recorded.</p>
                  ) : (
                    <div className="space-y-1.5 max-h-44 overflow-y-auto pr-1">
                      {activities.map((ev) => (
                        <div key={ev.id} className="p-2 rounded-lg bg-black/25 flex items-start justify-between gap-2">
                          <div className="min-w-0">
                            <span className="text-white font-medium block truncate">{ev.title}</span>
                            <span className="text-[11px] text-[#94A3B8] block truncate">{ev.detail}</span>
                          </div>
                          <span className="text-[10px] font-mono-tabular text-[#64748B] shrink-0">
                            {formatShortDate(ev.timestamp)}
                          </span>
                        </div>
                      ))}
                    </div>
                  )}
                </div>

                <div className="p-4 rounded-xl bg-white/[0.02] border border-white/[0.08] space-y-2">
                  <h4 className="font-semibold text-white flex items-center gap-1.5">
                    <FileText className="w-4 h-4 text-[#14B8A6]" />
                    Previous Progress Reports ({prevReports.length})
                  </h4>
                  {prevReports.length === 0 ? (
                    <p className="text-[#64748B]">No previous progress reports generated yet.</p>
                  ) : (
                    <div className="space-y-1.5 max-h-44 overflow-y-auto pr-1">
                      {prevReports.map((rep) => (
                        <div key={rep.report_id} className="p-2.5 rounded-lg bg-black/25 border border-white/[0.05] space-y-1">
                          <div className="flex items-center justify-between gap-2">
                            <span className="font-medium text-white uppercase text-[11px]">
                              {rep.report_type || 'progress'} report
                            </span>
                            <Badge variant={rep.project_health === 'On Track' ? 'green' : 'amber'} size="xs">
                              {rep.overall_completion_pct ?? 0}% • {rep.project_health}
                            </Badge>
                          </div>
                          <span className="text-[10px] font-mono-tabular text-[#64748B] block">
                            {formatTimestamp(rep.created_at)}
                          </span>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  );
};
