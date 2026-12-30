import React, { useEffect, useState } from 'react';
import { ShieldCheck, Check, X, Lock } from 'lucide-react';
import { Badge } from '../common/Badge';
import { facultyMentorApi } from '../../services/api';

/**
 * Authoritative roles enforced by Flask backend (`app.py`, `auth.py`, `mentor_connect.py`).
 * Read-only matrix so the UI never implies unbacked client-side RBAC mutation.
 */
const AUTHORITATIVE_ROLES = [
  {
    id: 'student',
    name: 'Student',
    dbRole: 'student',
    description: 'Owns projects, completes onboarding skill assessment, manages tasks/milestones, uses AI Mentor Studio, and communicates privately with assigned advisor in Mentor Connect.',
    permissions: {
      ownProjects: true,
      aiAgents: true,
      mentorStudio: true,
      mentorConnect: true,
      documentReview: false,
      facultyOversight: false,
      adminAssignments: false,
      adminInvitations: false,
    },
  },
  {
    id: 'faculty',
    name: 'Faculty / Mentor',
    dbRole: 'faculty | mentor',
    description: 'Monitors exclusively assigned student projects, reviews shared Mentor Connect documents, sends deadline reminders, and views automated mentor summaries.',
    permissions: {
      ownProjects: false,
      aiAgents: false,
      mentorStudio: false,
      mentorConnect: true,
      documentReview: true,
      facultyOversight: true,
      adminAssignments: false,
      adminInvitations: false,
    },
  },
  {
    id: 'admin',
    name: 'Administrator',
    dbRole: 'admin',
    description: 'Manages faculty-to-project assignments, issues single-use invitations, and approves role requests. Does NOT automatically access private Mentor Connect conversations.',
    permissions: {
      ownProjects: false,
      aiAgents: false,
      mentorStudio: false,
      mentorConnect: false,
      documentReview: false,
      facultyOversight: true,
      adminAssignments: true,
      adminInvitations: true,
    },
  },
];

const PERMISSIONS_LIST = [
  { key: 'ownProjects', label: 'Own Projects & Tasks', desc: 'Create and update own projects, tasks, and milestones' },
  { key: 'aiAgents', label: 'AI Planning Agents', desc: 'Feasibility, Scope, Tech Stack, Milestones, Risk, Docs' },
  { key: 'mentorStudio', label: 'AI Mentor Studio', desc: 'Conversational AI mentor with text, voice, and tool confirmation' },
  { key: 'mentorConnect', label: 'Private Mentor Connect', desc: 'Direct student–assigned faculty messaging and file sharing' },
  { key: 'documentReview', label: 'Document Review', desc: 'Submit formal reviews & reminders on assigned submissions' },
  { key: 'facultyOversight', label: 'Assigned Oversight', desc: 'View summaries and health metrics for assigned cohorts' },
  { key: 'adminAssignments', label: 'Faculty Assignments', desc: 'Map faculty advisors to student projects in MongoDB' },
  { key: 'adminInvitations', label: 'Invites & Approvals', desc: 'Issue single-use invitations and decide role requests' },
];

export const RBACMatrix = () => {
  const [counts, setCounts] = useState({
    loading: true,
    student: null,
    faculty: null,
    error: false,
  });

  useEffect(() => {
    let cancelled = false;
    const loadCounts = async () => {
      try {
        const [stuRes, facRes] = await Promise.allSettled([
          facultyMentorApi.getAdminStudents(),
          facultyMentorApi.getAdminFacultyMembers(),
        ]);
        if (cancelled) return;
        const stuList =
          stuRes.status === 'fulfilled' && stuRes.value?.success
            ? stuRes.value.data?.students || stuRes.value.data || null
            : null;
        const facList =
          facRes.status === 'fulfilled' && facRes.value?.success
            ? facRes.value.data?.faculty_members || facRes.value.data || null
            : null;
        setCounts({
          loading: false,
          student: Array.isArray(stuList) ? stuList.length : null,
          faculty: Array.isArray(facList) ? facList.length : null,
          error: stuList === null && facList === null,
        });
      } catch {
        if (!cancelled) setCounts({ loading: false, student: null, faculty: null, error: true });
      }
    };
    loadCounts();
    return () => {
      cancelled = true;
    };
  }, []);

  const renderCountPill = (roleId) => {
    if (roleId === 'admin') {
      return (
        <span className="text-[10px] font-mono-tabular px-2 py-0.5 rounded bg-white/[0.05] text-[#94A3B8] border border-white/[0.08]">
          Count restricted
        </span>
      );
    }
    if (counts.loading) {
      return (
        <span className="text-[10px] font-mono-tabular px-2 py-0.5 rounded bg-white/[0.05] text-[#94A3B8]">
          Loading...
        </span>
      );
    }
    const val = counts[roleId];
    if (typeof val === 'number') {
      return (
        <span className="text-[10px] font-mono-tabular px-2 py-0.5 rounded bg-emerald-500/15 text-emerald-300 border border-emerald-400/30">
          {val} live
        </span>
      );
    }
    return (
      <span className="text-[10px] font-mono-tabular px-2 py-0.5 rounded bg-amber-500/10 text-amber-300 border border-amber-400/25">
        Unavailable
      </span>
    );
  };

  return (
    <div className="glass-panel rounded-2xl overflow-hidden p-6 space-y-5">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pb-4 border-b border-white/[0.06]">
        <div>
          <h3 className="text-sm font-semibold text-[#F1F5F9] flex items-center gap-2">
            <ShieldCheck className="w-4 h-4 text-[#38BDF8]" strokeWidth={1.6} />
            Role-Based Access Control (RBAC) Matrix
          </h3>
          <p className="text-xs text-[#94A3B8] mt-0.5">
            Reflects the 3 authoritative roles enforced server-side by Flask REST endpoints and MongoDB <code className="text-[#38BDF8]">users.role</code>
          </p>
        </div>
        <Badge variant="emerald" size="xs">
          <Lock className="w-3 h-3" /> Read-Only • Server Enforced
        </Badge>
      </div>

      <div className="overflow-x-auto rounded-xl border border-white/[0.08] bg-black/20">
        <table className="w-full text-left text-xs">
          <thead className="bg-white/[0.03] text-[#94A3B8] border-b border-white/[0.08] font-mono-tabular">
            <tr>
              <th scope="col" className="py-3 px-4 font-semibold text-[#F1F5F9] min-w-[240px]">
                Backend Role
              </th>
              {PERMISSIONS_LIST.map((perm) => (
                <th
                  key={perm.key}
                  scope="col"
                  className="py-3 px-3 font-medium text-center"
                  title={perm.desc}
                >
                  <span className="block text-[11px] whitespace-nowrap">{perm.label}</span>
                </th>
              ))}
            </tr>
          </thead>
          <tbody className="divide-y divide-white/[0.05]">
            {AUTHORITATIVE_ROLES.map((role) => (
              <tr key={role.id} className="hover:bg-white/[0.02] transition-colors">
                <td className="py-4 px-4 align-top">
                  <div className="flex items-center gap-2 flex-wrap">
                    <span className="font-semibold text-[#F1F5F9] text-xs">{role.name}</span>
                    {renderCountPill(role.id)}
                  </div>
                  <code className="text-[10px] font-mono-tabular text-[#38BDF8] block mt-0.5">
                    {role.dbRole}
                  </code>
                  <span className="text-[11px] text-[#94A3B8] block mt-1 leading-relaxed max-w-xs">
                    {role.description}
                  </span>
                </td>

                {PERMISSIONS_LIST.map((perm) => {
                  const isGranted = role.permissions[perm.key];
                  return (
                    <td key={perm.key} className="py-4 px-3 text-center align-middle">
                      <span
                        title={`${role.name}: ${perm.label} — ${isGranted ? 'Allowed' : 'Denied'} (server enforced)`}
                        aria-label={`${perm.label}: ${isGranted ? 'Allowed' : 'Denied'}`}
                        className={`w-7 h-7 rounded-lg inline-flex items-center justify-center ${
                          isGranted
                            ? 'bg-emerald-500/15 text-emerald-400 border border-emerald-500/30'
                            : 'bg-white/[0.03] text-[#94A3B8]/50 border border-white/[0.06]'
                        }`}
                      >
                        {isGranted ? (
                          <Check className="w-3.5 h-3.5" strokeWidth={2.5} />
                        ) : (
                          <X className="w-3.5 h-3.5" strokeWidth={2} />
                        )}
                      </span>
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 text-[11px] font-mono-tabular text-[#94A3B8]">
        <span className="flex items-center gap-1.5">
          <span className="w-2 h-2 rounded-full bg-[#38BDF8]" />
          Policies cannot be altered client-side; changes require backend RBAC updates.
        </span>
        <span>3 Authoritative Roles • {PERMISSIONS_LIST.length} Capabilities</span>
      </div>
    </div>
  );
};
