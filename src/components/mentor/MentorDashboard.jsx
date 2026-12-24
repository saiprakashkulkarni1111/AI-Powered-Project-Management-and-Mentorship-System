import React, { useState, useEffect, useCallback, useMemo } from 'react';
import { useApp } from '../../context/AppContext';
import { facultyMentorApi } from '../../services/api';
import { MilestoneApprovalCenter } from './MilestoneApprovalCenter';
import { MentorSummariesWorkspace } from './mentorSummaries/MentorSummariesWorkspace';
import { formatTimestamp } from './mentorSummaries/priorityUtils';
import {
  Users,
  AlertTriangle,
  CheckCircle2,
  ShieldAlert,
  Sparkles,
  Layers,
  Award,
  RefreshCw,
  Loader2,
  FolderGit2,
} from 'lucide-react';
import { Badge } from '../common/Badge';

const mapPriorityToFilterBucket = (priorityLevel) => {
  if (priorityLevel === 'high') return 'high_risk';
  if (priorityLevel === 'medium') return 'in_review';
  return 'on_track';
};

export const MentorDashboard = () => {
  const {
    activeMentorView,
    setActiveMentorView,
    milestones,
  } = useApp();

  const [filter, setFilter] = useState('all'); // 'all' | 'high_risk' | 'in_review' | 'on_track'
  const [myAssignments, setMyAssignments] = useState(null);
  const [overview, setOverview] = useState(null);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState('');

  const loadFacultyWorkspace = useCallback(async () => {
    setLoading(true);
    setLoadError('');
    try {
      const [assignRes, ovRes] = await Promise.allSettled([
        facultyMentorApi.getMyAssignments(),
        facultyMentorApi.getSummaries(),
      ]);
      if (assignRes.status === 'fulfilled' && assignRes.value?.success) {
        setMyAssignments(assignRes.value.data);
      }
      if (ovRes.status === 'fulfilled' && ovRes.value?.success) {
        setOverview(ovRes.value.data);
      } else if (ovRes.status === 'rejected') {
        throw ovRes.reason;
      }
    } catch (err) {
      setLoadError(err?.message || 'Unable to load assigned faculty cohort from MongoDB.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadFacultyWorkspace();
  }, [loadFacultyWorkspace]);

  const assignedTeams = useMemo(() => overview?.teams || [], [overview]);
  const assignedStudents = useMemo(() => overview?.students || [], [overview]);
  const cards = overview?.overview_cards || {};
  const counts = myAssignments?.counts || {
    students: assignedStudents.length,
    teams: assignedTeams.filter((t) => t.is_team).length,
    projects: assignedTeams.length,
  };

  const totalPendingTasks = useMemo(
    () => assignedTeams.reduce((acc, t) => acc + (t.pending_tasks_count || 0), 0),
    [assignedTeams]
  );

  const urgentAttention = (overview?.teams_requiring_attention || [])[0] || null;

  const filteredTeams = useMemo(() => {
    return assignedTeams.filter((tm) => {
      if (filter === 'all') return true;
      return mapPriorityToFilterBucket(tm.priority_level) === filter;
    });
  }, [assignedTeams, filter]);

  const unstartedAssignedStudents = useMemo(
    () => assignedStudents.filter((s) => !s.project_id),
    [assignedStudents]
  );

  const pendingApprovalsCount = useMemo(
    () => (milestones || []).filter((m) => m.status === 'pending_approval').length,
    [milestones]
  );

  return (
    <div className="space-y-6">
      {/* Mentor Overview Bento Header */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
        {/* Left Bento: Faculty Supervisory Cohort Summary (8 cols) */}
        <div className="lg:col-span-8 p-6 rounded-2xl glass-panel relative overflow-hidden flex flex-col justify-between border-white/[0.08]">
          <div className="space-y-2">
            <div className="flex items-center justify-between gap-2 flex-wrap">
              <div className="flex items-center gap-2 flex-wrap">
                <Badge variant="glacier" size="xs">
                  FACULTY SUPERVISORY WORKSPACE
                </Badge>
                {overview?.faculty_profile?.name && (
                  <span className="text-xs text-[#CBD5E1] font-medium">
                    {overview.faculty_profile.name}
                  </span>
                )}
              </div>

              <button
                type="button"
                onClick={loadFacultyWorkspace}
                disabled={loading}
                className="px-2.5 py-1 rounded-lg bg-white/[0.04] hover:bg-white/[0.08] text-[11px] text-[#CBD5E1] border border-white/[0.08] flex items-center gap-1.5"
              >
                <RefreshCw className={`w-3 h-3 ${loading ? 'animate-spin' : ''}`} />
                <span>Sync Assignments</span>
              </button>
            </div>

            <h1 className="text-xl sm:text-2xl font-bold text-[#F1F5F9] tracking-tight">
              Assigned Cohort Oversight &amp; Multi-Team Health Matrix
            </h1>
            <p className="text-xs text-[#94A3B8] max-w-2xl leading-relaxed">
              Showing only students, teams, and projects explicitly mapped to your faculty account in MongoDB{' '}
              <code className="text-[#38BDF8]">faculty_assignments</code>.
            </p>
          </div>

          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 pt-5 mt-5 border-t border-white/[0.06] text-xs font-mono-tabular">
            <div>
              <span className="text-[10px] text-[#94A3B8] block">Assigned Students</span>
              <span className="font-semibold text-[#F1F5F9]">
                {cards.total_assigned_students ?? counts.students ?? 0} Student(s)
              </span>
            </div>
            <div>
              <span className="text-[10px] text-[#94A3B8] block">Assigned Teams / Projects</span>
              <span className="font-semibold text-[#38BDF8]">
                {counts.teams ?? 0} Team(s) / {cards.total_project_teams ?? counts.projects ?? 0} Proj
              </span>
            </div>
            <div>
              <span className="text-[10px] text-[#94A3B8] block">High Priority / At Risk</span>
              <span
                className={`font-semibold flex items-center gap-1 ${
                  (cards.high_priority_count || 0) > 0 ? 'text-[#F43F5E]' : 'text-emerald-400'
                }`}
              >
                <AlertTriangle className="w-3.5 h-3.5" />
                {cards.high_priority_count ?? 0} High Priority
              </span>
            </div>
            <div>
              <span className="text-[10px] text-[#94A3B8] block">Pending Tasks</span>
              <span className="font-semibold text-[#F59E0B]">
                {totalPendingTasks} Pending
              </span>
            </div>
          </div>
        </div>

        {/* Right Bento: Assigned Priority Supervision Callout (4 cols) */}
        <div className="lg:col-span-4 p-6 rounded-2xl glass-panel flex flex-col justify-between border-white/[0.08]">
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold text-[#F1F5F9] flex items-center gap-1.5">
              <ShieldAlert className="w-4 h-4 text-[#F43F5E]" strokeWidth={1.5} />
              Priority Supervision Alert
            </span>
            <Badge
              variant={
                urgentAttention?.priority_level === 'high'
                  ? 'coral'
                  : urgentAttention
                  ? 'amber'
                  : 'emerald'
              }
              size="xs"
            >
              {urgentAttention ? urgentAttention.priority_label || 'Attention' : 'Clear'}
            </Badge>
          </div>

          {loading && !overview ? (
            <div className="p-3 rounded-xl bg-white/[0.03] border border-white/[0.08] text-xs text-[#94A3B8] flex items-center gap-2 my-2">
              <Loader2 className="w-4 h-4 text-[#00F2FE] animate-spin shrink-0" />
              <span>Checking assigned teams...</span>
            </div>
          ) : urgentAttention ? (
            <div className="p-3 rounded-xl bg-[#F43F5E]/10 border border-[#F43F5E]/20 text-xs text-[#F1F5F9] space-y-1.5 my-2">
              <span className="font-bold text-[#FDA4AF] block truncate">
                {urgentAttention.team_name}: {urgentAttention.project_title}
              </span>
              <p className="text-[11px] text-[#CBD5E1] leading-relaxed line-clamp-2">
                {urgentAttention.main_issue}
              </p>
              <span className="text-[10px] font-mono-tabular text-[#94A3B8] block">
                Progress: {urgentAttention.progress_pct}% • Students:{' '}
                {(urgentAttention.student_names || []).join(', ') || 'Unlisted'}
              </span>
            </div>
          ) : (
            <div className="p-3 rounded-xl bg-emerald-500/10 border border-emerald-500/20 text-xs text-[#CBD5E1] space-y-1 my-2">
              <span className="font-semibold text-emerald-300 flex items-center gap-1.5">
                <CheckCircle2 className="w-3.5 h-3.5" />
                {assignedTeams.length === 0 && assignedStudents.length === 0
                  ? 'No Assigned Cohort Yet'
                  : 'No Urgent Blockers'}
              </span>
              <p className="text-[11px] text-[#94A3B8] leading-relaxed">
                {assignedTeams.length === 0 && assignedStudents.length === 0
                  ? 'Ask an Administrator to map students, teams, or projects to your faculty account.'
                  : 'All currently assigned students and teams are progressing without high-risk flags.'}
              </p>
            </div>
          )}

          <button
            type="button"
            onClick={() => setActiveMentorView('summaries')}
            className="w-full py-2 px-3 rounded-xl bg-[#00F2FE]/10 hover:bg-[#00F2FE]/20 text-[#00F2FE] border border-[#00F2FE]/25 text-xs font-medium flex items-center justify-center gap-2 transition-all shadow-sm"
          >
            <Sparkles className="w-3.5 h-3.5" strokeWidth={1.5} />
            <span>Open Automated Mentor Summaries</span>
          </button>
        </div>
      </div>

      {loadError && (
        <div className="p-3.5 rounded-xl bg-[#F43F5E]/10 border border-[#F43F5E]/30 text-xs text-[#FDA4AF] flex items-center gap-2">
          <AlertTriangle className="w-4 h-4 shrink-0" />
          <span>{loadError}</span>
        </div>
      )}

      {/* Navigation Switcher between Automated Mentor Summaries, Multi-Team Grid and Approval Center */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pb-1 border-b border-white/[0.06]">
        <div className="flex flex-wrap items-center gap-1.5 p-1 rounded-xl bg-white/[0.03] border border-white/[0.08] w-fit">
          {[
            { id: 'summaries', label: 'Automated Mentor Summaries', icon: Sparkles },
            { id: 'teams', label: `Multi-Team Health Grid (${assignedTeams.length})`, icon: Layers },
            {
              id: 'approvals',
              label:
                pendingApprovalsCount > 0
                  ? `Milestone Approval Center (${pendingApprovalsCount})`
                  : 'Milestone Approval Center',
              icon: Award,
            },
          ].map((tab) => {
            const Icon = tab.icon;
            const isActive = activeMentorView === tab.id;
            return (
              <button
                key={tab.id}
                type="button"
                onClick={() => setActiveMentorView(tab.id)}
                className={`flex items-center gap-2 px-3.5 py-1.5 rounded-lg text-xs font-medium transition-all ${
                  isActive
                    ? 'bg-white/[0.08] text-[#F1F5F9] border border-white/[0.12] shadow-sm'
                    : 'text-[#94A3B8] hover:text-[#F1F5F9] hover:bg-white/[0.02]'
                }`}
              >
                <Icon className={`w-3.5 h-3.5 ${isActive ? 'text-[#38BDF8]' : 'text-[#94A3B8]'}`} strokeWidth={1.5} />
                <span>{tab.label}</span>
              </button>
            );
          })}
        </div>

        {activeMentorView === 'teams' && (
          <div className="flex items-center gap-1.5 text-xs font-mono-tabular flex-wrap">
            <span className="text-[#94A3B8] text-[11px]">Filter:</span>
            {[
              { id: 'all', label: 'All Assigned' },
              { id: 'high_risk', label: 'High Priority' },
              { id: 'in_review', label: 'Medium Priority' },
              { id: 'on_track', label: 'On Track' },
            ].map((f) => (
              <button
                key={f.id}
                type="button"
                onClick={() => setFilter(f.id)}
                className={`px-2.5 py-1 rounded-lg text-xs transition-colors ${
                  filter === f.id
                    ? 'bg-white/[0.1] text-[#F1F5F9] border border-white/[0.15]'
                    : 'text-[#94A3B8] hover:text-[#F1F5F9]'
                }`}
              >
                {f.label}
              </button>
            ))}
          </div>
        )}
      </div>

      {/* Render Selected View */}
      {activeMentorView === 'summaries' ? (
        <MentorSummariesWorkspace />
      ) : activeMentorView === 'approvals' ? (
        <MilestoneApprovalCenter />
      ) : (
        /* Multi-Team Health Grid scoped strictly to Admin-assigned teams, projects, and students */
        <div className="space-y-4">
          {loading && !overview ? (
            <div className="glass-panel rounded-2xl p-10 text-center border-white/[0.08]">
              <Loader2 className="w-6 h-6 text-[#00F2FE] animate-spin mx-auto mb-2" />
              <p className="text-xs text-[#94A3B8]">Loading assigned teams and project metrics...</p>
            </div>
          ) : filteredTeams.length === 0 && unstartedAssignedStudents.length === 0 ? (
            <div className="glass-panel rounded-2xl p-10 text-center border-white/[0.08] space-y-2">
              <Users className="w-7 h-7 text-[#64748B] mx-auto" />
              <p className="text-sm font-semibold text-white">No matching assigned teams or projects</p>
              <p className="text-xs text-[#94A3B8] max-w-md mx-auto">
                Only students, teams, and projects assigned to your faculty account by an Administrator are shown here.
              </p>
            </div>
          ) : (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              {filteredTeams.map((tm) => {
                const bucket = mapPriorityToFilterBucket(tm.priority_level);
                const isHighRisk = bucket === 'high_risk';
                const isOnTrack = bucket === 'on_track';

                return (
                  <div
                    key={tm.team_id || tm.project_id}
                    className={`glass-panel-interactive rounded-2xl p-5 space-y-4 border ${
                      isHighRisk
                        ? 'border-[#F43F5E]/30 bg-[#F43F5E]/[0.02]'
                        : 'border-white/[0.08]'
                    }`}
                  >
                    {/* Team Header */}
                    <div className="flex items-start justify-between gap-3">
                      <div className="min-w-0">
                        <div className="flex items-center gap-2 flex-wrap">
                          <h3 className="text-sm font-semibold text-[#F1F5F9] truncate">
                            {tm.team_name}
                          </h3>
                          <Badge variant={tm.is_team ? 'cyan' : 'slate'} size="xs">
                            {tm.is_team ? `${(tm.members || []).length} Members` : 'Individual'}
                          </Badge>
                        </div>
                        <p className="text-xs text-[#38BDF8] font-medium truncate mt-0.5 flex items-center gap-1">
                          <FolderGit2 className="w-3.5 h-3.5 shrink-0" />
                          <span>{tm.project_title}</span>
                        </p>
                        <span className="text-[11px] text-[#94A3B8] block truncate mt-0.5">
                          Students: {(tm.member_names || []).join(', ') || tm.owner_student_id || 'Unlisted'}
                        </span>
                      </div>

                      <Badge
                        variant={isHighRisk ? 'coral' : isOnTrack ? 'emerald' : 'amber'}
                        size="xs"
                      >
                        {tm.priority_label || (isHighRisk ? 'High Priority' : isOnTrack ? 'On Track' : 'Medium')}
                      </Badge>
                    </div>

                    {/* Health Metrics Row */}
                    <div className="grid grid-cols-4 gap-2 p-3 rounded-xl bg-black/20 border border-white/[0.04] text-xs font-mono-tabular text-center">
                      <div>
                        <span className="text-[10px] text-[#94A3B8] block">Progress</span>
                        <span className="text-sm font-bold text-white">{tm.overall_progress ?? 0}%</span>
                      </div>
                      <div>
                        <span className="text-[10px] text-[#94A3B8] block">Completed</span>
                        <span className="text-sm font-bold text-emerald-400">
                          {tm.completed_tasks_count ?? 0}
                        </span>
                      </div>
                      <div>
                        <span className="text-[10px] text-[#94A3B8] block">Pending</span>
                        <span
                          className={`text-sm font-bold ${
                            (tm.pending_tasks_count || 0) > 0 ? 'text-[#F59E0B]' : 'text-[#94A3B8]'
                          }`}
                        >
                          {tm.pending_tasks_count ?? 0}
                        </span>
                      </div>
                      <div>
                        <span className="text-[10px] text-[#94A3B8] block">Overdue</span>
                        <span
                          className={`text-sm font-bold ${
                            (tm.overdue_tasks_count || 0) > 0 ? 'text-[#F43F5E]' : 'text-[#94A3B8]'
                          }`}
                        >
                          {tm.overdue_tasks_count ?? 0}
                        </span>
                      </div>
                    </div>

                    {/* Milestone & Progress Bar */}
                    <div className="space-y-1.5">
                      <div className="flex items-center justify-between text-xs">
                        <span className="text-[#94A3B8] text-[11px] truncate">
                          Current Milestone: {tm.current_milestone?.title || 'None scheduled'}
                        </span>
                        <span className="font-mono-tabular text-[#38BDF8] text-xs">
                          {tm.overall_progress ?? 0}%
                        </span>
                      </div>
                      <div className="w-full h-1.5 bg-white/[0.06] rounded-full overflow-hidden">
                        <div
                          className={`h-full ${
                            isHighRisk ? 'bg-[#F43F5E]' : isOnTrack ? 'bg-[#10B981]' : 'bg-[#F59E0B]'
                          }`}
                          style={{ width: `${tm.overall_progress ?? 0}%` }}
                        />
                      </div>
                    </div>

                    {/* Verified Reason / Latest Summary */}
                    <div className="p-3 rounded-xl bg-[#38BDF8]/[0.04] border border-[#38BDF8]/15 space-y-1">
                      <span className="text-[10px] font-mono-tabular text-[#38BDF8] uppercase block">
                        Monitoring Summary
                      </span>
                      <p className="text-[11px] text-[#CBD5E1] leading-relaxed">
                        {tm.latest_summary?.content?.executive_summary || tm.main_issue}
                      </p>
                    </div>

                    {/* Footer */}
                    <div className="flex items-center justify-between pt-2 border-t border-white/[0.06]">
                      <span className="text-[10px] font-mono-tabular text-[#94A3B8]">
                        Last activity: {tm.last_activity_at ? formatTimestamp(tm.last_activity_at) : 'No recorded activity'}
                      </span>

                      <button
                        type="button"
                        onClick={() => setActiveMentorView('summaries')}
                        className="px-3 py-1.5 rounded-lg bg-white/[0.04] hover:bg-white/[0.08] text-xs font-medium text-[#F1F5F9] hover:text-[#38BDF8] border border-white/[0.08] flex items-center gap-1.5 transition-colors"
                      >
                        <Sparkles className="w-3.5 h-3.5" strokeWidth={1.5} />
                        <span>Inspect Details</span>
                      </button>
                    </div>
                  </div>
                );
              })}

              {filter === 'all' &&
                unstartedAssignedStudents.map((st) => (
                  <div
                    key={st.student_id}
                    className="glass-panel rounded-2xl p-5 space-y-3 border border-white/[0.08]"
                  >
                    <div className="flex items-start justify-between gap-2">
                      <div>
                        <h3 className="text-sm font-semibold text-white">{st.student_name}</h3>
                        <span className="text-[11px] text-[#94A3B8] block">
                          {st.student_email || st.student_id}
                        </span>
                      </div>
                      <Badge variant="amber" size="xs">
                        {st.priority_label || 'Onboarding'}
                      </Badge>
                    </div>
                    <p className="text-xs text-[#CBD5E1]">
                      Assigned student has not created or joined an active project in MongoDB yet.
                    </p>
                    <button
                      type="button"
                      onClick={() => setActiveMentorView('summaries')}
                      className="px-3 py-1.5 rounded-lg bg-white/[0.04] hover:bg-white/[0.08] text-xs text-[#38BDF8] border border-white/[0.08] inline-flex items-center gap-1.5"
                    >
                      <Sparkles className="w-3.5 h-3.5" />
                      <span>View in Mentor Summaries</span>
                    </button>
                  </div>
                ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
};
