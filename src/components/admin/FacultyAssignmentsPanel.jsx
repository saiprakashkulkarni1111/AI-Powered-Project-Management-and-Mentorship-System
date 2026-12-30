import React, { useState, useEffect, useCallback, useMemo } from 'react';
import { adminAuthApi, facultyMentorApi } from '../../services/api';
import { Badge } from '../common/Badge';
import {
  Users,
  FolderGit2,
  Link2,
  RefreshCw,
  AlertTriangle,
  CheckCircle2,
  Loader2,
  KeyRound,
  Copy,
  Trash2,
  Search,
  Save,
  UserCheck,
  Layers,
  X,
  Edit3,
} from 'lucide-react';

const toggleSelection = (list, id) =>
  list.includes(id) ? list.filter((item) => item !== id) : [...list, id];

export const FacultyAssignmentsPanel = () => {
  const [directory, setDirectory] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [saving, setSaving] = useState(false);

  const [activeSubTab, setActiveSubTab] = useState('assignments'); // 'assignments' | 'invitations'

  // Project-based selection state (students and teams derive automatically from selected projects)
  const [selectedFacultyId, setSelectedFacultyId] = useState('');
  const [draftProjectIds, setDraftProjectIds] = useState([]);

  // Search & filter controls
  const [facultySearch, setFacultySearch] = useState('');
  const [projectSearch, setProjectSearch] = useState('');
  const [overviewSearch, setOverviewSearch] = useState('');
  const [overviewFilter, setOverviewFilter] = useState('all'); // 'all' | 'assigned' | 'unassigned'

  // Invitations & role approvals
  const [invitations, setInvitations] = useState([]);
  const [roleRequests, setRoleRequests] = useState([]);
  const [inviteRole, setInviteRole] = useState('faculty');
  const [inviteEmail, setInviteEmail] = useState('');
  const [createdInviteCode, setCreatedInviteCode] = useState('');

  const loadDirectory = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const [res, invRes, reqRes] = await Promise.allSettled([
        facultyMentorApi.getAssignments(),
        adminAuthApi.listInvitations(),
        adminAuthApi.listRoleRequests(),
      ]);
      if (res.status === 'fulfilled' && res.value?.success && res.value?.data) {
        const data = res.value.data;
        setDirectory(data);
        setSelectedFacultyId((prev) => {
          if (prev && data.faculty_members?.some((f) => f.id === prev)) {
            return prev;
          }
          return data.faculty_members?.[0]?.id || '';
        });
      } else {
        const msg =
          res.status === 'rejected'
            ? res.reason?.message
            : res.value?.error || 'Unable to load faculty assignments directory.';
        throw new Error(msg);
      }
      if (invRes.status === 'fulfilled' && invRes.value?.success) {
        setInvitations(invRes.value.data || []);
      }
      if (reqRes.status === 'fulfilled' && reqRes.value?.success) {
        setRoleRequests(reqRes.value.data || []);
      }
    } catch (err) {
      setError(err.message || 'Administrator access is required to manage faculty assignments.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadDirectory();
  }, [loadDirectory]);

  const facultyList = useMemo(() => directory?.faculty_members || [], [directory]);
  const projects = useMemo(() => directory?.projects || [], [directory]);
  const assignments = useMemo(() => directory?.assignments || [], [directory]);

  const projectsById = useMemo(() => {
    const map = {};
    projects.forEach((p) => {
      map[p.project_id] = p;
    });
    return map;
  }, [projects]);

  const assignmentByFacultyId = useMemo(() => {
    const map = {};
    assignments.forEach((a) => {
      map[a.faculty_id] = a;
    });
    return map;
  }, [assignments]);

  const selectedFaculty = useMemo(
    () => facultyList.find((f) => f.id === selectedFacultyId) || null,
    [facultyList, selectedFacultyId]
  );

  // Sync draft selected projects when switching faculty or reloading directory
  useEffect(() => {
    if (!selectedFacultyId) {
      setDraftProjectIds([]);
      return;
    }
    const existing = assignmentByFacultyId[selectedFacultyId];
    const facMeta = facultyList.find((f) => f.id === selectedFacultyId);
    setDraftProjectIds(existing?.project_ids || facMeta?.project_ids || []);
  }, [selectedFacultyId, assignmentByFacultyId, facultyList]);

  const hasUnsavedChanges = useMemo(() => {
    if (!selectedFacultyId) return false;
    const existing = assignmentByFacultyId[selectedFacultyId];
    const facMeta = facultyList.find((f) => f.id === selectedFacultyId);
    const savedProjects = existing?.project_ids || facMeta?.project_ids || [];
    return (
      draftProjectIds.length !== savedProjects.length ||
      !draftProjectIds.every((id) => savedProjects.includes(id))
    );
  }, [selectedFacultyId, assignmentByFacultyId, facultyList, draftProjectIds]);

  // Live auto-derived students and teams from the currently checked project names (deduplicated)
  const derivedPreview = useMemo(() => {
    const studentsMap = new Map();
    const teamsMap = new Map();
    draftProjectIds.forEach((pid) => {
      const p = projectsById[pid];
      if (!p) return;
      (p.associated_students || []).forEach((st) => {
        const key = (st.email || st.student_id || st.name || '').toLowerCase();
        if (key && !studentsMap.has(key)) {
          studentsMap.set(key, st);
        }
      });
      if (p.is_team && p.team_id && !teamsMap.has(p.team_id)) {
        teamsMap.set(p.team_id, {
          team_id: p.team_id,
          team_name: p.team_name || p.project_title,
          member_count: p.team_size || (p.associated_students || []).length || 1,
        });
      }
    });
    return {
      students: Array.from(studentsMap.values()),
      teams: Array.from(teamsMap.values()),
    };
  }, [draftProjectIds, projectsById]);

  const filteredFaculty = useMemo(() => {
    const q = facultySearch.trim().toLowerCase();
    if (!q) return facultyList;
    return facultyList.filter(
      (f) =>
        (f.name || '').toLowerCase().includes(q) ||
        (f.email || '').toLowerCase().includes(q) ||
        (f.id || '').toLowerCase().includes(q)
    );
  }, [facultyList, facultySearch]);

  const filteredProjects = useMemo(() => {
    const q = projectSearch.trim().toLowerCase();
    if (!q) return projects;
    return projects.filter((p) => {
      const studentText = (p.associated_students || []).map((s) => s.name).join(' ');
      return (
        (p.project_title || '').toLowerCase().includes(q) ||
        (p.domain || '').toLowerCase().includes(q) ||
        (p.owner_name || '').toLowerCase().includes(q) ||
        (p.team_name || '').toLowerCase().includes(q) ||
        studentText.toLowerCase().includes(q)
      );
    });
  }, [projects, projectSearch]);

  const filteredOverviewRows = useMemo(() => {
    const q = overviewSearch.trim().toLowerCase();
    return facultyList
      .map((fac) => {
        const record = assignmentByFacultyId[fac.id];
        const projectCount = fac.assigned_projects_count || (record?.projects || []).length || 0;
        return { fac, record, projectCount };
      })
      .filter(({ fac, record, projectCount }) => {
        if (overviewFilter === 'assigned' && projectCount === 0) return false;
        if (overviewFilter === 'unassigned' && projectCount > 0) return false;
        if (!q) return true;
        const haystack = [
          fac.name,
          fac.email,
          fac.id,
          ...(record?.projects || []).map((p) => `${p.project_title} ${p.project_id}`),
          ...(record?.students || []).map((s) => `${s.name} ${s.student_id}`),
          ...(record?.teams || []).map((t) => `${t.team_name} ${t.team_id}`),
        ]
          .join(' ')
          .toLowerCase();
        return haystack.includes(q);
      });
  }, [facultyList, assignmentByFacultyId, overviewSearch, overviewFilter]);

  const pendingRoleRequestsCount = useMemo(
    () => roleRequests.filter((r) => r.status === 'pending').length,
    [roleRequests]
  );

  const handleSaveAssignment = async (e) => {
    e.preventDefault();
    if (!selectedFacultyId) {
      setError('Select a faculty member before saving project assignments.');
      return;
    }
    setSaving(true);
    setError('');
    setNotice('');
    try {
      await facultyMentorApi.updateFacultyAssignment(selectedFacultyId, {
        projectIds: draftProjectIds,
      });
      setNotice(
        `Saved ${draftProjectIds.length} project(s) for ${selectedFaculty?.name || selectedFacultyId} (${derivedPreview.students.length} associated student(s), ${derivedPreview.teams.length} team(s) auto-derived).`
      );
      await loadDirectory();
    } catch (err) {
      setError(err.message || 'Failed to save faculty project assignment.');
    } finally {
      setSaving(false);
    }
  };

  const handleRemoveAssignment = async ({ facultyId, projectIds = null, label = 'assignment' }) => {
    setSaving(true);
    setError('');
    setNotice('');
    try {
      await facultyMentorApi.deleteFacultyAssignment(facultyId, { projectIds });
      setNotice(`Removed ${label}.`);
      await loadDirectory();
    } catch (err) {
      setError(err.message || `Failed to remove ${label}.`);
    } finally {
      setSaving(false);
    }
  };

  const handleCreateInvitation = async (e) => {
    e.preventDefault();
    setSaving(true);
    setError('');
    setNotice('');
    setCreatedInviteCode('');
    try {
      const res = await adminAuthApi.createInvitation({
        targetRole: inviteRole,
        email: inviteEmail.trim(),
      });
      setCreatedInviteCode(res?.data?.invitation_code || '');
      setInviteEmail('');
      setNotice(`Created single-use ${inviteRole} invitation code.`);
      await loadDirectory();
    } catch (err) {
      setError(err.message || 'Failed to create invitation.');
    } finally {
      setSaving(false);
    }
  };

  const handleRevokeInvitation = async (inviteId) => {
    setSaving(true);
    setError('');
    try {
      await adminAuthApi.revokeInvitation(inviteId);
      setNotice('Invitation revoked.');
      await loadDirectory();
    } catch (err) {
      setError(err.message || 'Failed to revoke invitation.');
    } finally {
      setSaving(false);
    }
  };

  const handleDecideRoleRequest = async (requestId, decision) => {
    setSaving(true);
    setError('');
    try {
      await adminAuthApi.decideRoleRequest(requestId, decision);
      setNotice(`Role request ${decision}d.`);
      await loadDirectory();
    } catch (err) {
      setError(err.message || 'Failed to process role request.');
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="space-y-5">
      {/* Header Banner */}
      <div className="glass-panel rounded-2xl p-5 border-white/[0.08] flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h3 className="text-sm font-bold text-white flex items-center gap-2">
            <Link2 className="w-4 h-4 text-[#00F2FE]" />
            Faculty Project Assignments
          </h3>
          <p className="text-xs text-[#94A3B8] mt-0.5">
            Assign one or multiple projects to a faculty advisor. Associated students and teams are automatically derived from MongoDB project records and synchronized with Automated Mentor Summaries.
          </p>
        </div>
        <div className="flex items-center gap-2 shrink-0 flex-wrap">
          <button
            type="button"
            onClick={() => setActiveSubTab('assignments')}
            className={`px-3 py-1.5 rounded-xl text-xs font-medium border transition-colors ${
              activeSubTab === 'assignments'
                ? 'bg-[#00F2FE]/15 text-[#00F2FE] border-[#00F2FE]/40'
                : 'bg-white/[0.04] text-[#94A3B8] border-white/[0.08] hover:text-white'
            }`}
          >
            Project Assignments
          </button>
          <button
            type="button"
            onClick={() => setActiveSubTab('invitations')}
            className={`px-3 py-1.5 rounded-xl text-xs font-medium border transition-colors flex items-center gap-1.5 ${
              activeSubTab === 'invitations'
                ? 'bg-[#F59E0B]/15 text-[#FBBF24] border-[#F59E0B]/40'
                : 'bg-white/[0.04] text-[#94A3B8] border-white/[0.08] hover:text-white'
            }`}
          >
            <span>Role Invites &amp; Approvals</span>
            {pendingRoleRequestsCount > 0 && (
              <Badge variant="amber" size="xs">
                {pendingRoleRequestsCount}
              </Badge>
            )}
          </button>
          <button
            type="button"
            onClick={loadDirectory}
            disabled={loading}
            className="px-3 py-1.5 rounded-xl bg-white/[0.04] hover:bg-white/[0.08] text-xs font-medium text-[#CBD5E1] border border-white/[0.08] flex items-center gap-1.5"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} />
            <span>Refresh</span>
          </button>
        </div>
      </div>

      {error && (
        <div className="p-3.5 rounded-xl bg-[#F43F5E]/10 border border-[#F43F5E]/30 text-xs text-[#FDA4AF] flex items-center gap-2">
          <AlertTriangle className="w-4 h-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {notice && (
        <div className="p-3 rounded-xl bg-[#10B981]/10 border border-[#10B981]/30 text-xs text-[#6EE7B7] flex items-center gap-2">
          <CheckCircle2 className="w-4 h-4 shrink-0" />
          <span>{notice}</span>
        </div>
      )}

      {loading && !directory ? (
        <div className="glass-panel rounded-2xl p-10 text-center border-white/[0.08]">
          <Loader2 className="w-6 h-6 text-[#00F2FE] animate-spin mx-auto mb-2" />
          <p className="text-xs text-[#94A3B8]">Loading MongoDB faculty and project records...</p>
        </div>
      ) : directory && activeSubTab === 'assignments' ? (
        <>
          {/* Summary KPI Cards */}
          <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
            <div className="glass-panel rounded-2xl p-4 border-white/[0.08]">
              <span className="text-[11px] text-[#94A3B8] block">Registered Faculty</span>
              <span className="text-xl font-bold text-white font-mono-tabular mt-1 block">
                {facultyList.length}
              </span>
            </div>
            <div className="glass-panel rounded-2xl p-4 border-white/[0.08]">
              <span className="text-[11px] text-[#94A3B8] block">Available Projects</span>
              <span className="text-xl font-bold text-[#F59E0B] font-mono-tabular mt-1 block">
                {projects.length}
              </span>
            </div>
            <div className="glass-panel rounded-2xl p-4 border-white/[0.08]">
              <span className="text-[11px] text-[#94A3B8] block">Mapped Faculty</span>
              <span className="text-xl font-bold text-[#00F2FE] font-mono-tabular mt-1 block">
                {assignments.filter((a) => a.counts?.projects > 0).length}
              </span>
            </div>
            <div className="glass-panel rounded-2xl p-4 border-white/[0.08]">
              <span className="text-[11px] text-[#94A3B8] block">Registered Students</span>
              <span className="text-xl font-bold text-[#10B981] font-mono-tabular mt-1 block">
                {directory?.students?.length || 0}
              </span>
            </div>
          </div>

          {/* Faculty Selection + Project-Only Assignment Editor */}
          <div className="grid grid-cols-1 xl:grid-cols-12 gap-4">
            {/* Step 1: Select Faculty Member */}
            <div className="xl:col-span-4 glass-panel rounded-2xl p-4 border-white/[0.08] flex flex-col gap-3">
              <div className="flex items-center justify-between gap-2">
                <h4 className="text-xs font-bold text-white flex items-center gap-1.5">
                  <UserCheck className="w-4 h-4 text-[#00F2FE]" />
                  <span>1. Select Faculty Member</span>
                </h4>
                <span className="text-[11px] font-mono-tabular text-[#64748B]">
                  {filteredFaculty.length} shown
                </span>
              </div>

              <div className="relative">
                <Search className="w-3.5 h-3.5 text-[#64748B] absolute left-3 top-1/2 -translate-y-1/2" />
                <input
                  type="text"
                  value={facultySearch}
                  onChange={(e) => setFacultySearch(e.target.value)}
                  placeholder="Search faculty name or email..."
                  className="w-full pl-8 pr-3 py-1.5 rounded-xl bg-black/40 border border-white/[0.1] text-xs text-white placeholder-[#64748B]"
                />
              </div>

              <div className="space-y-2 max-h-[420px] overflow-y-auto pr-1">
                {filteredFaculty.length === 0 ? (
                  <p className="text-xs text-[#64748B] py-4 text-center">
                    No registered faculty members match your search.
                  </p>
                ) : (
                  filteredFaculty.map((fac) => {
                    const isSelected = fac.id === selectedFacultyId;
                    return (
                      <button
                        key={fac.id}
                        type="button"
                        onClick={() => setSelectedFacultyId(fac.id)}
                        className={`w-full text-left p-3 rounded-xl border transition-all ${
                          isSelected
                            ? 'bg-[#00F2FE]/10 border-[#00F2FE]/40'
                            : 'bg-white/[0.02] border-white/[0.06] hover:bg-white/[0.05]'
                        }`}
                      >
                        <div className="flex items-start justify-between gap-2">
                          <div className="min-w-0">
                            <span className="text-xs font-semibold text-white block truncate">
                              {fac.name}
                            </span>
                            <span className="text-[10px] text-[#94A3B8] block truncate">
                              {fac.email || fac.id}
                            </span>
                          </div>
                          <Badge variant={isSelected ? 'cyan' : 'slate'} size="xs">
                            {fac.role}
                          </Badge>
                        </div>
                        <div className="flex items-center gap-1.5 mt-2 flex-wrap font-mono-tabular text-[10px]">
                          <span className="px-1.5 py-0.5 rounded bg-black/30 text-[#FBBF24] border border-white/[0.06]">
                            {fac.assigned_projects_count} Projects
                          </span>
                          <span className="px-1.5 py-0.5 rounded bg-black/30 text-[#38BDF8] border border-white/[0.06]">
                            {fac.assigned_students_count} Students
                          </span>
                          <span className="px-1.5 py-0.5 rounded bg-black/30 text-[#10B981] border border-white/[0.06]">
                            {fac.assigned_teams_count} Teams
                          </span>
                        </div>
                      </button>
                    );
                  })
                )}
              </div>
            </div>

            {/* Step 2: Select Projects + Live Auto-Derived Students & Teams */}
            <form
              onSubmit={handleSaveAssignment}
              className="xl:col-span-8 glass-panel rounded-2xl p-4 border-white/[0.08] flex flex-col gap-4"
            >
              <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pb-3 border-b border-white/[0.08]">
                <div>
                  <h4 className="text-xs font-bold text-white flex items-center gap-2">
                    <FolderGit2 className="w-4 h-4 text-[#F59E0B]" />
                    <span>
                      2. Select Projects for:{' '}
                      <span className="text-[#00F2FE]">
                        {selectedFaculty ? selectedFaculty.name : 'Select Faculty'}
                      </span>
                    </span>
                    {hasUnsavedChanges && (
                      <Badge variant="amber" size="xs">
                        Unsaved changes
                      </Badge>
                    )}
                  </h4>
                  <p className="text-[11px] text-[#94A3B8] mt-0.5">
                    Selected {draftProjectIds.length} project(s) → Auto-derived {derivedPreview.students.length} student(s) &amp; {derivedPreview.teams.length} team(s)
                  </p>
                </div>

                <div className="flex items-center gap-2 flex-wrap">
                  {selectedFacultyId && (
                    <button
                      type="button"
                      disabled={saving}
                      onClick={() =>
                        handleRemoveAssignment({
                          facultyId: selectedFacultyId,
                          label: `all project assignments for ${selectedFaculty?.name || selectedFacultyId}`,
                        })
                      }
                      className="px-3 py-1.5 rounded-xl bg-white/[0.04] hover:bg-[#F43F5E]/15 text-xs text-[#FDA4AF] border border-white/[0.08] flex items-center gap-1 disabled:opacity-50"
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                      <span>Remove All</span>
                    </button>
                  )}
                  <button
                    type="submit"
                    disabled={saving || !selectedFacultyId}
                    className="px-4 py-1.5 rounded-xl bg-[#00F2FE] hover:bg-[#38BDF8] text-[#06070B] text-xs font-bold flex items-center gap-1.5 disabled:opacity-50"
                  >
                    {saving ? (
                      <Loader2 className="w-3.5 h-3.5 animate-spin" />
                    ) : (
                      <Save className="w-3.5 h-3.5" />
                    )}
                    <span>Save Project Assignment</span>
                  </button>
                </div>
              </div>

              {/* Project Names Search & Checklist */}
              <div className="space-y-2.5">
                <div className="flex items-center gap-2">
                  <div className="relative flex-1">
                    <Search className="w-3.5 h-3.5 text-[#64748B] absolute left-3 top-1/2 -translate-y-1/2" />
                    <input
                      type="text"
                      value={projectSearch}
                      onChange={(e) => setProjectSearch(e.target.value)}
                      placeholder="Search project names, domains, teams, or student names..."
                      className="w-full pl-8 pr-3 py-1.5 rounded-xl bg-black/40 border border-white/[0.1] text-xs text-white placeholder-[#64748B]"
                    />
                  </div>
                  <button
                    type="button"
                    onClick={() => setDraftProjectIds([])}
                    className="px-2.5 py-1.5 rounded-xl bg-white/[0.04] hover:bg-white/[0.08] text-[11px] text-[#CBD5E1] border border-white/[0.08]"
                  >
                    Clear Selection
                  </button>
                </div>

                <div className="grid grid-cols-1 md:grid-cols-2 gap-2 max-h-64 overflow-y-auto pr-1">
                  {filteredProjects.length === 0 ? (
                    <p className="text-xs text-[#64748B] py-6 text-center col-span-full">
                      No MongoDB projects match your search.
                    </p>
                  ) : (
                    filteredProjects.map((p) => {
                      const checked = draftProjectIds.includes(p.project_id);
                      const assocNames = (p.associated_students || []).map((s) => s.name).join(', ');
                      return (
                        <label
                          key={p.project_id}
                          className={`flex items-start gap-2.5 p-3 rounded-xl border cursor-pointer transition-colors ${
                            checked
                              ? 'bg-[#00F2FE]/10 border-[#00F2FE]/40 text-white'
                              : 'bg-black/25 border-white/[0.06] hover:bg-white/[0.04] text-[#CBD5E1]'
                          }`}
                        >
                          <input
                            type="checkbox"
                            checked={checked}
                            onChange={() =>
                              setDraftProjectIds((prev) => toggleSelection(prev, p.project_id))
                            }
                            className="mt-0.5 accent-[#00F2FE]"
                          />
                          <div className="min-w-0 flex-1 space-y-1">
                            <div className="flex items-center justify-between gap-1.5">
                              <span className="text-xs font-semibold text-white truncate">
                                {p.project_title}
                              </span>
                              {p.is_team && (
                                <Badge variant="emerald" size="xs">
                                  Team ({p.team_size})
                                </Badge>
                              )}
                            </div>
                            <span className="text-[11px] text-[#94A3B8] block truncate">
                              Students: {assocNames || p.owner_name}
                            </span>
                            {(p.team_name || p.domain) && (
                              <span className="text-[10px] font-mono-tabular text-[#64748B] block truncate">
                                {[p.team_name, p.domain].filter(Boolean).join(' • ')}
                              </span>
                            )}
                          </div>
                        </label>
                      );
                    })
                  )}
                </div>
              </div>

              {/* Live Auto-Derived Students & Teams Preview */}
              <div className="grid grid-cols-1 md:grid-cols-2 gap-3 pt-2 border-t border-white/[0.06]">
                <div className="p-3 rounded-xl bg-black/25 border border-white/[0.06] space-y-1.5">
                  <span className="text-[11px] font-semibold text-[#38BDF8] flex items-center gap-1.5">
                    <Users className="w-3.5 h-3.5" />
                    Auto-Derived Students ({derivedPreview.students.length})
                  </span>
                  {derivedPreview.students.length === 0 ? (
                    <p className="text-[11px] text-[#64748B]">
                      Select one or more projects above to automatically map their students.
                    </p>
                  ) : (
                    <div className="flex flex-wrap gap-1">
                      {derivedPreview.students.map((st) => (
                        <Badge key={st.student_id} variant="cyan" size="xs">
                          {st.name}
                        </Badge>
                      ))}
                    </div>
                  )}
                </div>

                <div className="p-3 rounded-xl bg-black/25 border border-white/[0.06] space-y-1.5">
                  <span className="text-[11px] font-semibold text-[#10B981] flex items-center gap-1.5">
                    <Layers className="w-3.5 h-3.5" />
                    Auto-Derived Teams ({derivedPreview.teams.length})
                  </span>
                  {derivedPreview.teams.length === 0 ? (
                    <p className="text-[11px] text-[#64748B]">
                      Multi-member teams from selected projects will appear here automatically.
                    </p>
                  ) : (
                    <div className="flex flex-wrap gap-1">
                      {derivedPreview.teams.map((tm) => (
                        <Badge key={tm.team_id} variant="emerald" size="xs">
                          {tm.team_name} ({tm.member_count})
                        </Badge>
                      ))}
                    </div>
                  )}
                </div>
              </div>
            </form>
          </div>

          {/* Existing Faculty Assignment Mappings Overview */}
          <div className="glass-panel rounded-2xl p-5 border-white/[0.08] space-y-4">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
              <div>
                <h4 className="text-xs font-bold text-white flex items-center gap-2">
                  <Link2 className="w-4 h-4 text-[#00F2FE]" />
                  Faculty Assignment Directory ({filteredOverviewRows.length})
                </h4>
                <p className="text-[11px] text-[#94A3B8] mt-0.5">
                  Review assigned project names and auto-derived student and team counts per faculty member.
                </p>
              </div>
              <div className="flex items-center gap-2 flex-wrap">
                <div className="relative">
                  <Search className="w-3.5 h-3.5 text-[#64748B] absolute left-2.5 top-1/2 -translate-y-1/2" />
                  <input
                    type="text"
                    value={overviewSearch}
                    onChange={(e) => setOverviewSearch(e.target.value)}
                    placeholder="Search faculty or project..."
                    className="pl-7 pr-3 py-1.5 rounded-xl bg-black/40 border border-white/[0.1] text-xs text-white placeholder-[#64748B]"
                  />
                </div>
                <select
                  value={overviewFilter}
                  onChange={(e) => setOverviewFilter(e.target.value)}
                  className="px-3 py-1.5 rounded-xl bg-black/40 border border-white/[0.1] text-xs text-white"
                >
                  <option value="all">All Faculty</option>
                  <option value="assigned">Assigned Only</option>
                  <option value="unassigned">Unassigned Only</option>
                </select>
              </div>
            </div>

            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead>
                  <tr className="text-[11px] text-[#94A3B8] border-b border-white/[0.08]">
                    <th className="py-2 pr-3">Faculty Member</th>
                    <th className="py-2 px-3">Assigned Project Names</th>
                    <th className="py-2 px-3">Associated Students</th>
                    <th className="py-2 px-3">Associated Teams</th>
                    <th className="py-2 pl-3 text-right">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-white/[0.05]">
                  {filteredOverviewRows.map(({ fac, record, projectCount }) => (
                    <tr key={fac.id} className="hover:bg-white/[0.02] align-top">
                      <td className="py-3 pr-3 min-w-[170px]">
                        <span className="font-semibold text-white block">{fac.name}</span>
                        <span className="text-[10px] text-[#64748B] block">{fac.email || fac.id}</span>
                      </td>

                      <td className="py-3 px-3 min-w-[220px]">
                        {(record?.projects || []).length === 0 ? (
                          <span className="text-[#64748B]">No projects assigned</span>
                        ) : (
                          <div className="flex flex-wrap gap-1.5">
                            {record.projects.map((pr) => (
                              <span
                                key={pr.project_id}
                                className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md bg-[#F59E0B]/10 border border-[#F59E0B]/25 text-[11px] text-[#FDE68A]"
                              >
                                <span>{pr.project_title}</span>
                                <button
                                  type="button"
                                  disabled={saving}
                                  title={`Unassign project ${pr.project_title}`}
                                  onClick={() =>
                                    handleRemoveAssignment({
                                      facultyId: fac.id,
                                      projectIds: [pr.project_id],
                                      label: `project ${pr.project_title} from ${fac.name}`,
                                    })
                                  }
                                  className="hover:text-white"
                                >
                                  <X className="w-3 h-3" />
                                </button>
                              </span>
                            ))}
                          </div>
                        )}
                      </td>

                      <td className="py-3 px-3 min-w-[180px]">
                        <span className="font-mono-tabular font-semibold text-[#38BDF8] block">
                          {fac.assigned_students_count || 0} student(s)
                        </span>
                        {(record?.students || []).length > 0 && (
                          <span className="text-[11px] text-[#94A3B8] block mt-0.5">
                            {record.students.map((s) => s.name).join(', ')}
                          </span>
                        )}
                      </td>

                      <td className="py-3 px-3 min-w-[160px]">
                        <span className="font-mono-tabular font-semibold text-[#10B981] block">
                          {fac.assigned_teams_count || 0} team(s)
                        </span>
                        {(record?.teams || []).length > 0 && (
                          <span className="text-[11px] text-[#94A3B8] block mt-0.5">
                            {record.teams.map((t) => t.team_name).join(', ')}
                          </span>
                        )}
                      </td>

                      <td className="py-3 pl-3 text-right whitespace-nowrap">
                        <div className="inline-flex items-center gap-1.5">
                          <button
                            type="button"
                            onClick={() => setSelectedFacultyId(fac.id)}
                            className="px-2.5 py-1 rounded-lg bg-white/[0.05] hover:bg-[#00F2FE]/15 text-[11px] text-[#00F2FE] border border-white/[0.08] inline-flex items-center gap-1"
                          >
                            <Edit3 className="w-3 h-3" />
                            <span>Edit</span>
                          </button>
                          {projectCount > 0 && (
                            <button
                              type="button"
                              disabled={saving}
                              onClick={() =>
                                handleRemoveAssignment({
                                  facultyId: fac.id,
                                  label: `all project assignments for ${fac.name}`,
                                })
                              }
                              className="px-2.5 py-1 rounded-lg bg-white/[0.05] hover:bg-[#F43F5E]/15 text-[11px] text-[#FDA4AF] border border-white/[0.08] inline-flex items-center gap-1"
                            >
                              <Trash2 className="w-3 h-3" />
                              <span>Remove</span>
                            </button>
                          )}
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </>
      ) : directory && activeSubTab === 'invitations' ? (
        /* Privileged Role Invitations & Approval Queue */
        <div className="glass-panel rounded-2xl p-5 border-white/[0.08] space-y-4">
          <div>
            <h4 className="text-xs font-bold text-white flex items-center gap-2">
              <KeyRound className="w-4 h-4 text-[#00F2FE]" />
              Privileged Role Invitations &amp; Approval Queue
            </h4>
            <p className="text-[11px] text-[#94A3B8] mt-0.5">
              Issue single-use invitation codes for Faculty/Mentor or Admin registration, or approve role requests.
            </p>
          </div>

          <form onSubmit={handleCreateInvitation} className="grid grid-cols-1 md:grid-cols-3 gap-3 items-end">
            <div>
              <label className="block text-[11px] text-[#94A3B8] mb-1">Target Role</label>
              <select
                value={inviteRole}
                onChange={(e) => setInviteRole(e.target.value)}
                className="w-full px-3 py-2 rounded-xl bg-black/40 border border-white/[0.1] text-xs text-white"
              >
                <option value="faculty">Faculty / Mentor</option>
                <option value="admin">Administrator</option>
              </select>
            </div>
            <div>
              <label className="block text-[11px] text-[#94A3B8] mb-1">Restrict to Email (Optional)</label>
              <input
                type="email"
                value={inviteEmail}
                onChange={(e) => setInviteEmail(e.target.value)}
                placeholder="faculty@university.edu"
                className="w-full px-3 py-2 rounded-xl bg-black/40 border border-white/[0.1] text-xs text-white"
              />
            </div>
            <button
              type="submit"
              disabled={saving}
              className="px-4 py-2 rounded-xl bg-[#F59E0B] hover:bg-[#FBBF24] text-[#06070B] text-xs font-bold flex items-center justify-center gap-1.5"
            >
              <KeyRound className="w-3.5 h-3.5" />
              <span>Generate Invite Code</span>
            </button>
          </form>

          {createdInviteCode && (
            <div className="p-3 rounded-xl bg-[#00F2FE]/10 border border-[#00F2FE]/40 flex items-center justify-between gap-2 text-xs">
              <span className="font-mono-tabular text-white">
                One-time Invite Code: <strong>{createdInviteCode}</strong>
              </span>
              <button
                type="button"
                onClick={() => navigator.clipboard?.writeText(createdInviteCode)}
                className="px-2.5 py-1 rounded-lg bg-white/[0.08] hover:bg-white/[0.15] text-[11px] text-white inline-flex items-center gap-1"
              >
                <Copy className="w-3 h-3" />
                <span>Copy</span>
              </button>
            </div>
          )}

          {invitations.length > 0 && (
            <div className="space-y-1.5">
              <span className="text-[11px] font-semibold text-[#CBD5E1] block">Issued Invitations</span>
              {invitations.slice(0, 8).map((inv) => (
                <div
                  key={inv.invite_id}
                  className="p-2.5 rounded-xl bg-black/25 border border-white/[0.06] flex items-center justify-between gap-2 text-xs"
                >
                  <div>
                    <span className="font-mono-tabular text-white">{inv.code_prefix}</span>
                    <span className="text-[#94A3B8] ml-2">
                      Role: <strong className="text-[#38BDF8]">{inv.target_role}</strong>
                      {inv.invited_email ? ` • ${inv.invited_email}` : ''}
                    </span>
                  </div>
                  <div className="flex items-center gap-2">
                    <Badge variant={inv.revoked ? 'coral' : inv.used ? 'slate' : 'emerald'} size="xs">
                      {inv.revoked ? 'Revoked' : inv.used ? 'Redeemed' : 'Active'}
                    </Badge>
                    {!inv.used && !inv.revoked && (
                      <button
                        type="button"
                        onClick={() => handleRevokeInvitation(inv.invite_id)}
                        className="p-1 rounded bg-white/[0.05] hover:bg-[#F43F5E]/20 text-[#FDA4AF]"
                        title="Revoke invitation"
                      >
                        <Trash2 className="w-3.5 h-3.5" />
                      </button>
                    )}
                  </div>
                </div>
              ))}
            </div>
          )}

          {roleRequests.length > 0 && (
            <div className="space-y-1.5 pt-2 border-t border-white/[0.06]">
              <span className="text-[11px] font-semibold text-[#CBD5E1] block">
                Pending Role Upgrade Requests
              </span>
              {roleRequests.map((req) => (
                <div
                  key={req.request_id}
                  className="p-2.5 rounded-xl bg-black/25 border border-white/[0.06] flex items-center justify-between gap-2 text-xs"
                >
                  <div>
                    <span className="font-semibold text-white">{req.name}</span>
                    <span className="text-[#94A3B8] ml-2">
                      ({req.email}) → Requested:{' '}
                      <strong className="text-[#F59E0B]">{req.requested_role}</strong>
                    </span>
                  </div>
                  <div className="flex items-center gap-2">
                    {req.status === 'pending' ? (
                      <>
                        <button
                          type="button"
                          onClick={() => handleDecideRoleRequest(req.request_id, 'approve')}
                          className="px-2.5 py-1 rounded bg-emerald-500/20 text-emerald-300 border border-emerald-500/30 text-[11px]"
                        >
                          Approve
                        </button>
                        <button
                          type="button"
                          onClick={() => handleDecideRoleRequest(req.request_id, 'reject')}
                          className="px-2.5 py-1 rounded bg-[#F43F5E]/15 text-[#FDA4AF] border border-[#F43F5E]/30 text-[11px]"
                        >
                          Reject
                        </button>
                      </>
                    ) : (
                      <Badge variant={req.status === 'approved' ? 'emerald' : 'coral'} size="xs">
                        {req.status}
                      </Badge>
                    )}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      ) : null}
    </div>
  );
};
