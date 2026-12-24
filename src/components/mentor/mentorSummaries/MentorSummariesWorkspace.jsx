import React, { useState, useEffect, useMemo, useCallback } from 'react';
import { facultyMentorApi } from '../../../services/api';
import { Badge } from '../../common/Badge';
import { MentorSummaryDetailPanel } from './MentorSummaryDetailPanel';
import { formatTimestamp, getPriorityMeta } from './priorityUtils';
import {
  Users,
  FolderGit2,
  AlertTriangle,
  MessageSquare,
  CheckCircle2,
  Sparkles,
  Search,
  RefreshCw,
  Loader2,
  ArrowUpRight,
  Clock,
  ShieldAlert,
  CalendarClock,
  SlidersHorizontal,
} from 'lucide-react';

const FILTER_OPTIONS = [
  { id: 'all', label: 'All' },
  { id: 'high', label: 'High Priority' },
  { id: 'medium', label: 'Medium Priority' },
  { id: 'low', label: 'Low Priority' },
  { id: 'needs_consultation', label: 'Needs Consultation' },
  { id: 'on_track', label: 'On Track' },
];

export const MentorSummariesWorkspace = () => {
  const [overview, setOverview] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [statusNotice, setStatusNotice] = useState('');

  // Filters, view mode & sorting
  const [viewMode, setViewMode] = useState('students'); // 'students' | 'teams'
  const [activeFilter, setActiveFilter] = useState('all');
  const [searchQuery, setSearchQuery] = useState('');
  const [sortBy, setSortBy] = useState('priority'); // 'priority' | 'progress_asc' | 'progress_desc' | 'activity'

  // AI generation & detail state
  const [bulkGenerating, setBulkGenerating] = useState(false);
  const [detailModal, setDetailModal] = useState({
    open: false,
    type: 'team',
    id: '',
    data: null,
    loading: false,
    error: '',
  });
  const [detailGenerating, setDetailGenerating] = useState(false);
  const [detailGenError, setDetailGenError] = useState('');

  const fetchOverview = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const res = await facultyMentorApi.getSummaries();
      if (res?.success && res?.data) {
        setOverview(res.data);
      } else {
        throw new Error(res?.error || 'Failed to load Automated Mentor Summaries.');
      }
    } catch (err) {
      setError(err.message || 'Unable to load faculty mentor summaries.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchOverview();
  }, [fetchOverview]);

  const openTeamDetail = async (teamOrProjectId) => {
    if (!teamOrProjectId) return;
    setDetailGenError('');
    setDetailModal({
      open: true,
      type: 'team',
      id: teamOrProjectId,
      data: null,
      loading: true,
      error: '',
    });
    try {
      const res = await facultyMentorApi.getTeamDetail(teamOrProjectId);
      setDetailModal((prev) => ({
        ...prev,
        data: res?.data || null,
        loading: false,
      }));
    } catch (err) {
      setDetailModal((prev) => ({
        ...prev,
        loading: false,
        error: err.message || 'Failed to load team details.',
      }));
    }
  };

  const openStudentDetail = async (studentId) => {
    if (!studentId) return;
    setDetailGenError('');
    setDetailModal({
      open: true,
      type: 'student',
      id: studentId,
      data: null,
      loading: true,
      error: '',
    });
    try {
      const res = await facultyMentorApi.getStudentDetail(studentId);
      setDetailModal((prev) => ({
        ...prev,
        data: res?.data || null,
        loading: false,
      }));
    } catch (err) {
      setDetailModal((prev) => ({
        ...prev,
        loading: false,
        error: err.message || 'Failed to load student details.',
      }));
    }
  };

  const handleBulkGenerate = async (force = false) => {
    setBulkGenerating(true);
    setError('');
    setStatusNotice('');
    try {
      const res = await facultyMentorApi.generateSummaries({ force });
      const d = res?.data || {};
      const errCount = (d.errors || []).length;
      setStatusNotice(
        `AI Mentor Summaries updated: ${d.generated_count || 0} generated, ${d.cached_count || 0} cached (unchanged)${errCount ? `, ${errCount} error(s)` : ''}.`
      );
      if (errCount && (d.generated_count || 0) === 0 && (d.cached_count || 0) === 0) {
        setError(d.errors[0]?.error || 'AI summary generation failed.');
      }
      await fetchOverview();
    } catch (err) {
      setError(err.message || 'Failed to generate AI mentor summaries.');
    } finally {
      setBulkGenerating(false);
    }
  };

  const handleGenerateInDetail = async (projectId, teamId, force = false) => {
    setDetailGenerating(true);
    setDetailGenError('');
    try {
      await facultyMentorApi.generateSummaries({ projectId, teamId, force });
      // Refresh both detail modal and main overview
      if (detailModal.type === 'student' && detailModal.id) {
        const refRes = await facultyMentorApi.getStudentDetail(detailModal.id);
        setDetailModal((prev) => ({ ...prev, data: refRes?.data || prev.data }));
      } else if (detailModal.id) {
        const refRes = await facultyMentorApi.getTeamDetail(detailModal.id);
        setDetailModal((prev) => ({ ...prev, data: refRes?.data || prev.data }));
      }
      await fetchOverview();
    } catch (err) {
      setDetailGenError(err.message || 'AI mentor summary generation failed.');
    } finally {
      setDetailGenerating(false);
    }
  };

  const cards = overview?.overview_cards || {
    total_assigned_students: 0,
    total_project_teams: 0,
    high_priority_count: 0,
    needs_consultation_count: 0,
    on_track_count: 0,
  };

  const teamsAttention = overview?.teams_requiring_attention || [];
  const consultationList = overview?.needs_consultation || [];

  const filteredItems = useMemo(() => {
    const sourceList = viewMode === 'teams' ? overview?.teams || [] : overview?.students || [];
    const q = searchQuery.trim().toLowerCase();

    const filtered = sourceList.filter((item) => {
      if (activeFilter === 'high' && item.priority_level !== 'high') return false;
      if (activeFilter === 'medium' && item.priority_level !== 'medium') return false;
      if (activeFilter === 'low' && item.priority_level !== 'low') return false;
      if (activeFilter === 'needs_consultation' && !item.needs_consultation) return false;
      if (activeFilter === 'on_track' && item.priority_level !== 'low') return false;

      if (q) {
        const membersStr = (item.team_members || item.member_names || []).join(' ');
        const hay = `${item.student_name || ''} ${item.student_id || ''} ${item.project_title || ''} ${item.team_name || ''} ${membersStr}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });

    return [...filtered].sort((a, b) => {
      if (sortBy === 'progress_asc') return a.overall_progress - b.overall_progress;
      if (sortBy === 'progress_desc') return b.overall_progress - a.overall_progress;
      if (sortBy === 'activity') {
        const ta = String(a.last_activity || a.last_activity_at || '');
        const tb = String(b.last_activity || b.last_activity_at || '');
        return tb.localeCompare(ta);
      }
      return (b.priority_score || 0) - (a.priority_score || 0) || a.overall_progress - b.overall_progress;
    });
  }, [overview, viewMode, activeFilter, searchQuery, sortBy]);

  return (
    <div className="space-y-6">
      {/* Header Control Bar */}
      <div className="glass-panel rounded-2xl p-5 border-white/[0.08] flex flex-col lg:flex-row lg:items-center justify-between gap-4">
        <div className="space-y-1">
          <div className="flex items-center gap-2 flex-wrap">
            <Sparkles className="w-5 h-5 text-[#00F2FE]" />
            <h2 className="text-lg font-bold text-white">Automated Mentor Summaries</h2>
            <Badge variant="cyan" size="xs">MongoDB &amp; Rule-Backed Priority</Badge>
          </div>
          <p className="text-xs text-[#94A3B8]">
            Monitor assigned students and project teams, prioritize consultations using verified delays and blockers, and generate structured AI mentorship briefings.
          </p>
          {overview?.last_generated_at && (
            <span className="text-[11px] font-mono-tabular text-[#64748B] flex items-center gap-1 pt-0.5">
              <Clock className="w-3 h-3" />
              Last AI summary generated: {formatTimestamp(overview.last_generated_at)}
            </span>
          )}
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={fetchOverview}
            disabled={loading}
            className="px-3 py-2 rounded-xl bg-white/[0.04] hover:bg-white/[0.08] text-xs font-medium text-[#CBD5E1] border border-white/[0.08] flex items-center gap-1.5"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} />
            <span>Refresh Data</span>
          </button>

          <button
            type="button"
            onClick={() => handleBulkGenerate(false)}
            disabled={bulkGenerating || loading || cards.total_project_teams === 0}
            className="px-3.5 py-2 rounded-xl bg-[#00F2FE] hover:bg-[#38BDF8] text-[#06070B] text-xs font-bold flex items-center gap-1.5 disabled:opacity-50"
          >
            {bulkGenerating ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Sparkles className="w-3.5 h-3.5" />}
            <span>{bulkGenerating ? 'Generating Summaries...' : 'Generate / Sync AI Summaries'}</span>
          </button>
        </div>
      </div>

      {error && (
        <div className="p-3.5 rounded-xl bg-[#F43F5E]/10 border border-[#F43F5E]/30 text-xs text-[#FDA4AF] flex items-center justify-between gap-3">
          <span className="flex items-center gap-2">
            <AlertTriangle className="w-4 h-4 shrink-0" />
            {error}
          </span>
          <button
            type="button"
            onClick={fetchOverview}
            className="px-2.5 py-1 rounded-lg bg-white/[0.08] hover:bg-white/[0.14] text-white font-medium shrink-0"
          >
            Retry
          </button>
        </div>
      )}

      {statusNotice && (
        <div className="p-3 rounded-xl bg-[#10B981]/10 border border-[#10B981]/30 text-xs text-[#6EE7B7] flex items-center gap-2">
          <CheckCircle2 className="w-4 h-4 shrink-0" />
          <span>{statusNotice}</span>
        </div>
      )}

      {/* 5 Faculty Summary Cards */}
      <div className="grid grid-cols-2 md:grid-cols-5 gap-3">
        <div className="glass-panel rounded-2xl p-4 border-white/[0.08]">
          <div className="flex items-center justify-between text-[#94A3B8] text-[11px]">
            <span>Assigned Students</span>
            <Users className="w-4 h-4 text-[#38BDF8]" />
          </div>
          <span className="text-2xl font-bold font-mono-tabular text-white block mt-1.5">
            {cards.total_assigned_students}
          </span>
        </div>

        <div className="glass-panel rounded-2xl p-4 border-white/[0.08]">
          <div className="flex items-center justify-between text-[#94A3B8] text-[11px]">
            <span>Project Teams</span>
            <FolderGit2 className="w-4 h-4 text-[#00F2FE]" />
          </div>
          <span className="text-2xl font-bold font-mono-tabular text-white block mt-1.5">
            {cards.total_project_teams}
          </span>
        </div>

        <div className="glass-panel rounded-2xl p-4 border border-[#F43F5E]/30 bg-[#F43F5E]/[0.04]">
          <div className="flex items-center justify-between text-[#FDA4AF] text-[11px]">
            <span>High Priority</span>
            <ShieldAlert className="w-4 h-4 text-[#F43F5E]" />
          </div>
          <span className="text-2xl font-bold font-mono-tabular text-[#F43F5E] block mt-1.5">
            {cards.high_priority_count}
          </span>
        </div>

        <div className="glass-panel rounded-2xl p-4 border border-[#F59E0B]/30 bg-[#F59E0B]/[0.04]">
          <div className="flex items-center justify-between text-[#FBBF24] text-[11px]">
            <span>Needs Consultation</span>
            <CalendarClock className="w-4 h-4 text-[#F59E0B]" />
          </div>
          <span className="text-2xl font-bold font-mono-tabular text-[#F59E0B] block mt-1.5">
            {cards.needs_consultation_count}
          </span>
        </div>

        <div className="glass-panel rounded-2xl p-4 border border-[#10B981]/30 bg-[#10B981]/[0.04] col-span-2 md:col-span-1">
          <div className="flex items-center justify-between text-[#6EE7B7] text-[11px]">
            <span>On Track</span>
            <CheckCircle2 className="w-4 h-4 text-[#10B981]" />
          </div>
          <span className="text-2xl font-bold font-mono-tabular text-[#10B981] block mt-1.5">
            {cards.on_track_count}
          </span>
        </div>
      </div>

      {loading && !overview ? (
        <div className="glass-panel rounded-2xl p-12 text-center border-white/[0.08] space-y-2">
          <Loader2 className="w-7 h-7 text-[#00F2FE] animate-spin mx-auto" />
          <p className="text-xs text-[#94A3B8]">
            Evaluating assigned students, teams, milestones, blockers, and persisted summaries from MongoDB Atlas...
          </p>
        </div>
      ) : cards.total_project_teams === 0 && cards.total_assigned_students === 0 ? (
        <div className="glass-panel rounded-2xl p-10 text-center border-white/[0.08] space-y-2">
          <Users className="w-10 h-10 text-white/20 mx-auto" />
          <h3 className="text-sm font-semibold text-white">No Students or Teams Assigned Yet</h3>
          <p className="text-xs text-[#94A3B8] max-w-lg mx-auto">
            No student projects or teams in MongoDB Atlas are currently assigned to your faculty account ({overview?.faculty_profile?.email || overview?.faculty_profile?.id}). Only explicitly assigned projects are visible here.
          </p>
        </div>
      ) : (
        <>
          {/* Dedicated Priority Sections: Teams Requiring Attention & Needs Consultation */}
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
            {/* Teams Requiring Attention (7 cols) */}
            <section className="lg:col-span-7 glass-panel rounded-2xl p-5 border-white/[0.08] space-y-3.5">
              <div className="flex items-center justify-between">
                <div>
                  <h3 className="text-sm font-bold text-white flex items-center gap-2">
                    <AlertTriangle className="w-4 h-4 text-[#F43F5E]" />
                    Teams Requiring Attention
                  </h3>
                  <p className="text-[11px] text-[#94A3B8]">
                    Sorted in descending priority based on verified delays, blockers, and schedule lag.
                  </p>
                </div>
                <Badge variant={teamsAttention.length > 0 ? 'coral' : 'green'} size="xs">
                  {teamsAttention.length} Flagged
                </Badge>
              </div>

              {teamsAttention.length === 0 ? (
                <div className="p-6 rounded-xl bg-[#10B981]/[0.04] border border-[#10B981]/20 text-center text-xs text-[#6EE7B7]">
                  All assigned teams are currently on track with no flagged delays or blockers.
                </div>
              ) : (
                <div className="space-y-2.5 max-h-[380px] overflow-y-auto pr-1">
                  {teamsAttention.map((tm) => {
                    const pm = getPriorityMeta(tm.priority_level);
                    return (
                      <div
                        key={tm.team_id}
                        className={`p-3.5 rounded-xl border ${pm.cardBorder} space-y-2`}
                      >
                        <div className="flex items-start justify-between gap-2">
                          <div className="min-w-0">
                            <div className="flex items-center gap-2 flex-wrap">
                              <span className="text-xs font-bold text-white">{tm.team_name}</span>
                              <Badge variant={pm.badgeVariant} size="xs">{pm.label}</Badge>
                            </div>
                            <p className="text-[11px] text-[#CBD5E1] font-medium truncate mt-0.5">
                              {tm.project_title}
                            </p>
                            <p className="text-[10px] text-[#94A3B8]">
                              Students: {tm.student_names?.length ? tm.student_names.join(', ') : 'Assigned student'}
                            </p>
                          </div>

                          <div className="text-right shrink-0 font-mono-tabular">
                            <span className="text-sm font-bold text-white">{tm.progress_pct}%</span>
                            <span className="text-[10px] text-[#64748B] block">
                              {formatTimestamp(tm.last_updated)}
                            </span>
                          </div>
                        </div>

                        <div className="text-[11px] text-[#E2E8F0] bg-black/25 rounded-lg p-2 border border-white/[0.05] space-y-1">
                          <div>
                            <span className="text-[#94A3B8]">Main Issue: </span>
                            <span className={pm.textClass}>{tm.main_issue}</span>
                          </div>
                          <div>
                            <span className="text-[#94A3B8]">Recommended Action: </span>
                            <span className="text-[#38BDF8]">{tm.recommended_action}</span>
                          </div>
                        </div>

                        <div className="flex items-center justify-end">
                          <button
                            type="button"
                            onClick={() => openTeamDetail(tm.team_id)}
                            className="px-3 py-1 rounded-lg bg-white/[0.06] hover:bg-white/[0.12] text-white border border-white/[0.1] text-[11px] font-medium flex items-center gap-1"
                          >
                            <span>Open Team Monitoring</span>
                            <ArrowUpRight className="w-3.5 h-3.5" />
                          </button>
                        </div>
                      </div>
                    );
                  })}
                </div>
              )}
            </section>

            {/* Needs Consultation Section (5 cols) */}
            <section className="lg:col-span-5 glass-panel rounded-2xl p-5 border-white/[0.08] space-y-3.5">
              <div className="flex items-center justify-between">
                <div>
                  <h3 className="text-sm font-bold text-white flex items-center gap-2">
                    <MessageSquare className="w-4 h-4 text-[#F59E0B]" />
                    Needs Consultation
                  </h3>
                  <p className="text-[11px] text-[#94A3B8]">
                    Students &amp; teams recommended for direct faculty follow-up.
                  </p>
                </div>
                <Badge variant={consultationList.length > 0 ? 'amber' : 'green'} size="xs">
                  {consultationList.length} To Contact
                </Badge>
              </div>

              {consultationList.length === 0 ? (
                <div className="p-6 rounded-xl bg-white/[0.02] border border-white/[0.05] text-center text-xs text-[#94A3B8]">
                  No urgent consultations flagged at this time.
                </div>
              ) : (
                <div className="space-y-2.5 max-h-[380px] overflow-y-auto pr-1">
                  {consultationList.map((item) => {
                    const pm = getPriorityMeta(item.priority_level);
                    return (
                      <div
                        key={`${item.team_id}_${item.project_id}`}
                        className="p-3 rounded-xl bg-white/[0.03] border border-white/[0.08] hover:border-white/[0.16] transition-all space-y-1.5"
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="text-xs font-semibold text-white truncate">
                            {item.is_team || item.entity_type === 'team' ? item.team_name : item.student_names?.[0] || item.team_name}
                          </span>
                          <Badge variant={pm.badgeVariant} size="xs">{pm.label}</Badge>
                        </div>
                        <p className="text-[11px] text-[#94A3B8] truncate">{item.project_title}</p>
                        <p className="text-[11px] text-[#FBBF24] leading-snug">{item.consultation_reason}</p>
                        <div className="flex items-center justify-between pt-1">
                          <span className="text-[10px] font-mono-tabular text-[#64748B]">
                            {item.progress_pct}% complete
                          </span>
                          <button
                            type="button"
                            onClick={() => openTeamDetail(item.team_id)}
                            className="text-[11px] text-[#00F2FE] hover:underline flex items-center gap-0.5 font-medium"
                          >
                            Inspect &amp; Discuss <ArrowUpRight className="w-3 h-3" />
                          </button>
                        </div>
                      </div>
                    );
                  })}
                </div>
              )}
            </section>
          </div>

          {/* All Assigned Students & Teams Monitoring Table */}
          <section className="glass-panel rounded-2xl border-white/[0.08] overflow-hidden">
            <div className="p-4 sm:p-5 border-b border-white/[0.06] space-y-3.5">
              <div className="flex flex-col md:flex-row md:items-center justify-between gap-3">
                <div>
                  <h3 className="text-sm font-bold text-white">
                    Assigned Students &amp; Teams Progress Matrix
                  </h3>
                  <p className="text-[11px] text-[#94A3B8]">
                    Inspect individual student accountability or deduplicated team progress. Click any row for full monitoring details &amp; AI briefing.
                  </p>
                </div>

                {/* Individual Students vs Teams Switcher */}
                <div className="flex items-center p-1 rounded-xl bg-white/[0.03] border border-white/[0.08] w-fit text-xs">
                  {[
                    { id: 'students', label: `All Students (${(overview?.students || []).length})` },
                    { id: 'teams', label: `All Teams (${(overview?.teams || []).length})` },
                  ].map((m) => (
                    <button
                      key={m.id}
                      type="button"
                      onClick={() => setViewMode(m.id)}
                      className={`px-3 py-1.5 rounded-lg font-medium transition-all ${
                        viewMode === m.id
                          ? 'bg-[#00F2FE]/15 text-[#00F2FE] border border-[#00F2FE]/35'
                          : 'text-[#94A3B8] hover:text-white'
                      }`}
                    >
                      {m.label}
                    </button>
                  ))}
                </div>
              </div>

              {/* Search, Priority Filters & Sort Controls */}
              <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-3">
                <div className="flex flex-wrap items-center gap-1.5">
                  {FILTER_OPTIONS.map((f) => (
                    <button
                      key={f.id}
                      type="button"
                      onClick={() => setActiveFilter(f.id)}
                      className={`px-2.5 py-1 rounded-lg text-[11px] font-medium border transition-colors ${
                        activeFilter === f.id
                          ? 'bg-[#00F2FE]/15 text-[#00F2FE] border-[#00F2FE]/40'
                          : 'bg-white/[0.02] text-[#94A3B8] border-white/[0.08] hover:text-white'
                      }`}
                    >
                      {f.label}
                    </button>
                  ))}
                </div>

                <div className="flex flex-wrap items-center gap-2">
                  <div className="relative">
                    <Search className="w-3.5 h-3.5 text-[#94A3B8] absolute left-2.5 top-2.5" />
                    <input
                      type="text"
                      value={searchQuery}
                      onChange={(e) => setSearchQuery(e.target.value)}
                      placeholder="Search student, ID, team, project..."
                      className="text-xs pl-8 pr-3 py-1.5 rounded-lg bg-[#0B0D12] text-white border border-white/[0.12] focus:border-[#00F2FE] focus:outline-none w-60"
                    />
                  </div>

                  <div className="flex items-center gap-1.5 text-xs">
                    <SlidersHorizontal className="w-3.5 h-3.5 text-[#94A3B8]" />
                    <select
                      aria-label="Sort monitoring list"
                      value={sortBy}
                      onChange={(e) => setSortBy(e.target.value)}
                      className="text-xs px-2.5 py-1.5 rounded-lg bg-[#0B0D12] text-white border border-white/[0.12] focus:border-[#00F2FE] focus:outline-none"
                    >
                      <option value="priority">Sort: Priority (High → Low)</option>
                      <option value="progress_asc">Sort: Progress (Low → High)</option>
                      <option value="progress_desc">Sort: Progress (High → Low)</option>
                      <option value="activity">Sort: Recent Activity</option>
                    </select>
                  </div>
                </div>
              </div>
            </div>

            {filteredItems.length === 0 ? (
              <div className="p-10 text-center text-xs text-[#94A3B8]">
                No assigned students or teams match your current search or filter criteria.
              </div>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="bg-white/[0.02] text-[#94A3B8] border-b border-white/[0.06] font-mono-tabular">
                    <tr>
                      <th className="py-3 px-4 font-medium">
                        {viewMode === 'students' ? 'Student' : 'Team'}
                      </th>
                      <th className="py-3 px-4 font-medium">Project &amp; Team Members</th>
                      <th className="py-3 px-4 font-medium">Progress</th>
                      <th className="py-3 px-4 font-medium">Current Milestone</th>
                      <th className="py-3 px-4 font-medium">Pending / Overdue</th>
                      <th className="py-3 px-4 font-medium">Last Activity</th>
                      <th className="py-3 px-4 font-medium">AI Priority &amp; Reason</th>
                      <th className="py-3 px-4 font-medium text-right">Details</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-white/[0.04]">
                    {filteredItems.map((row) => {
                      const pm = getPriorityMeta(row.priority_level);
                      const isStudent = viewMode === 'students';
                      const key = isStudent ? `${row.student_id}_${row.project_id}` : `${row.team_id}_${row.project_id}`;
                      const membersList = isStudent ? row.team_members || [] : row.member_names || [];
                      const pending = isStudent ? row.pending_tasks : row.pending_tasks_count;
                      const overdue = isStudent ? row.overdue_tasks : row.overdue_tasks_count;
                      const lastAct = isStudent ? row.last_activity : row.last_activity_at;

                      return (
                        <tr
                          key={key}
                          className="hover:bg-white/[0.03] transition-colors cursor-pointer"
                          onClick={() => (isStudent ? openStudentDetail(row.student_id) : openTeamDetail(row.team_id))}
                        >
                          <td className="py-3.5 px-4 align-top">
                            <div className="font-semibold text-white">
                              {isStudent ? row.student_name : row.team_name}
                            </div>
                            <span className="text-[10px] font-mono-tabular text-[#64748B] block">
                              {isStudent ? `ID: ${row.student_id}` : `${membersList.length} member(s)`}
                            </span>
                            {isStudent && (
                              <span className="text-[10px] text-[#38BDF8] block mt-0.5">
                                {row.team_name}
                              </span>
                            )}
                          </td>

                          <td className="py-3.5 px-4 align-top max-w-[220px]">
                            <div className="font-medium text-[#F1F5F9] truncate">{row.project_title}</div>
                            <div className="text-[10px] text-[#94A3B8] truncate mt-0.5">
                              Members: {membersList.length ? membersList.join(', ') : 'None listed'}
                            </div>
                          </td>

                          <td className="py-3.5 px-4 align-top min-w-[110px]">
                            <div className="flex items-center justify-between font-mono-tabular text-[11px] mb-1">
                              <span className="font-bold text-white">{row.overall_progress}%</span>
                            </div>
                            <div className="w-24 h-1.5 bg-white/[0.08] rounded-full overflow-hidden">
                              <div className={`h-full ${pm.barClass}`} style={{ width: `${row.overall_progress}%` }} />
                            </div>
                          </td>

                          <td className="py-3.5 px-4 align-top max-w-[170px]">
                            <span className="text-[#CBD5E1] block truncate">
                              {row.current_milestone || 'No milestone set'}
                            </span>
                          </td>

                          <td className="py-3.5 px-4 align-top font-mono-tabular">
                            <span className="text-[#FBBF24]">{pending} pending</span>
                            <span className={`block text-[10px] ${overdue > 0 ? 'text-[#F43F5E] font-bold' : 'text-[#64748B]'}`}>
                              {overdue} overdue
                            </span>
                          </td>

                          <td className="py-3.5 px-4 align-top font-mono-tabular text-[11px] text-[#94A3B8]">
                            {formatTimestamp(lastAct)}
                          </td>

                          <td className="py-3.5 px-4 align-top max-w-[240px]">
                            <Badge variant={pm.badgeVariant} size="xs">{pm.label}</Badge>
                            <p className="text-[11px] text-[#94A3B8] mt-1 line-clamp-2">
                              {row.main_issue || row.priority_reasons?.[0] || ''}
                            </p>
                          </td>

                          <td className="py-3.5 px-4 align-top text-right">
                            <button
                              type="button"
                              onClick={(e) => {
                                e.stopPropagation();
                                isStudent ? openStudentDetail(row.student_id) : openTeamDetail(row.team_id);
                              }}
                              className="px-2.5 py-1 rounded-lg bg-white/[0.05] hover:bg-[#00F2FE]/15 text-[#CBD5E1] hover:text-[#00F2FE] border border-white/[0.08] text-[11px] font-medium inline-flex items-center gap-1"
                            >
                              <span>Inspect</span>
                              <ArrowUpRight className="w-3 h-3" />
                            </button>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        </>
      )}

      {/* Detailed Student / Team Monitoring & AI Briefing Modal */}
      {detailModal.open && (
        <MentorSummaryDetailPanel
          detail={detailModal.data}
          detailType={detailModal.type}
          loading={detailModal.loading}
          error={detailModal.error}
          onClose={() => setDetailModal({ open: false, type: 'team', id: '', data: null, loading: false, error: '' })}
          onGenerateSummary={handleGenerateInDetail}
          generating={detailGenerating}
          generateError={detailGenError}
        />
      )}
    </div>
  );
};
