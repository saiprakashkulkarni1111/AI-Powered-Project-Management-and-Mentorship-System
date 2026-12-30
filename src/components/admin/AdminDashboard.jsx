import React, { useEffect, useState } from 'react';
import { useApp } from '../../context/AppContext';
import { facultyMentorApi } from '../../services/api';
import { RBACMatrix } from './RBACMatrix';
import { SystemAnalytics } from './SystemAnalytics';
import { FacultyAssignmentsPanel } from './FacultyAssignmentsPanel';
import { Server } from 'lucide-react';
import { Badge } from '../common/Badge';

export const AdminDashboard = () => {
  const { activeAdminView } = useApp();
  const [liveStatus, setLiveStatus] = useState({
    state: 'checking', // 'checking' | 'connected' | 'unavailable'
    studentsCount: null,
    facultyCount: null,
    projectsCount: null,
  });

  useEffect(() => {
    let cancelled = false;
    const probeBackend = async () => {
      try {
        const [stuRes, facRes, projRes] = await Promise.allSettled([
          facultyMentorApi.getAdminStudents(),
          facultyMentorApi.getAdminFacultyMembers(),
          facultyMentorApi.getAdminTeamsProjects(),
        ]);
        if (cancelled) return;
        const ok =
          (stuRes.status === 'fulfilled' && stuRes.value?.success) ||
          (facRes.status === 'fulfilled' && facRes.value?.success) ||
          (projRes.status === 'fulfilled' && projRes.value?.success);
        const stuList =
          stuRes.status === 'fulfilled' && stuRes.value?.success
            ? stuRes.value.data?.students || stuRes.value.data
            : null;
        const facList =
          facRes.status === 'fulfilled' && facRes.value?.success
            ? facRes.value.data?.faculty_members || facRes.value.data
            : null;
        const projList =
          projRes.status === 'fulfilled' && projRes.value?.success
            ? projRes.value.data?.projects || projRes.value.data
            : null;
        setLiveStatus({
          state: ok ? 'connected' : 'unavailable',
          studentsCount: Array.isArray(stuList) ? stuList.length : null,
          facultyCount: Array.isArray(facList) ? facList.length : null,
          projectsCount: Array.isArray(projList) ? projList.length : null,
        });
      } catch {
        if (!cancelled) {
          setLiveStatus({
            state: 'unavailable',
            studentsCount: null,
            facultyCount: null,
            projectsCount: null,
          });
        }
      }
    };
    probeBackend();
    return () => {
      cancelled = true;
    };
  }, []);

  const dbLabel =
    liveStatus.state === 'connected'
      ? 'Connected'
      : liveStatus.state === 'checking'
      ? 'Checking...'
      : 'Unavailable';

  const dbColor =
    liveStatus.state === 'connected'
      ? 'text-emerald-400'
      : liveStatus.state === 'checking'
      ? 'text-[#94A3B8]'
      : 'text-[#F43F5E]';

  return (
    <div className="space-y-6">
      {/* Admin Bento Header (duplicate horizontal primary tabs removed — use Hamburger Drawer) */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
        <div className="lg:col-span-8 p-6 rounded-2xl glass-panel relative overflow-hidden flex flex-col justify-between">
          <div className="space-y-2">
            <div className="flex items-center gap-2 flex-wrap">
              <Badge variant="coral" size="xs">
                GOVERNANCE &amp; SYSTEM SECURITY CONSOLE
              </Badge>
              <span className="text-xs text-[#94A3B8]">
                Administrator Workspace
              </span>
            </div>
            <h1 className="text-xl sm:text-2xl font-bold text-[#F1F5F9] tracking-tight">
              Academic Security &amp; RBAC Governance Operations
            </h1>
            <p className="text-xs text-[#94A3B8] max-w-2xl leading-relaxed">
              Manage server-enforced role access, faculty-to-project supervision mappings, and administrator invitations. Use the menu button to switch between RBAC Matrix, Faculty Assignments, and Platform Analytics.
            </p>
          </div>

          <div className="grid grid-cols-2 sm:grid-cols-3 gap-3 pt-5 mt-5 border-t border-white/[0.06] text-xs font-mono-tabular">
            <div>
              <span className="text-[10px] text-[#94A3B8] block">Students (Live)</span>
              <span className="font-semibold text-[#F1F5F9]">
                {liveStatus.studentsCount !== null ? liveStatus.studentsCount : '—'}
              </span>
            </div>
            <div>
              <span className="text-[10px] text-[#94A3B8] block">Faculty (Live)</span>
              <span className="font-semibold text-[#F1F5F9]">
                {liveStatus.facultyCount !== null ? liveStatus.facultyCount : '—'}
              </span>
            </div>
            <div>
              <span className="text-[10px] text-[#94A3B8] block">Projects (Live)</span>
              <span className="font-semibold text-[#38BDF8]">
                {liveStatus.projectsCount !== null ? liveStatus.projectsCount : '—'}
              </span>
            </div>
          </div>
        </div>

        <div className="lg:col-span-4 p-6 rounded-2xl glass-panel flex flex-col justify-between">
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold text-[#F1F5F9] flex items-center gap-1.5">
              <Server className="w-4 h-4 text-[#38BDF8]" strokeWidth={1.5} />
              Backend Connectivity
            </span>
            <Badge
              variant={liveStatus.state === 'connected' ? 'emerald' : liveStatus.state === 'checking' ? 'slate' : 'coral'}
              size="xs"
            >
              {dbLabel}
            </Badge>
          </div>

          <div className="p-3.5 rounded-xl bg-black/20 border border-white/[0.04] space-y-2 text-xs font-mono-tabular my-2">
            <div className="flex justify-between">
              <span className="text-[#94A3B8]">RBAC Roles:</span>
              <span className="text-[#F1F5F9]">Student • Faculty • Admin</span>
            </div>
            <div className="flex justify-between">
              <span className="text-[#94A3B8]">Auth Check:</span>
              <span className="text-[#F1F5F9]">Flask Session (Server)</span>
            </div>
            <div className="flex justify-between">
              <span className="text-[#94A3B8]">MongoDB Atlas:</span>
              <span className={dbColor}>{dbLabel}</span>
            </div>
          </div>

          <div className="text-[11px] font-mono-tabular text-[#94A3B8] text-center pt-1">
            Verified via authenticated admin API probe
          </div>
        </div>
      </div>

      {/* Render Active Admin View (selected from Hamburger Drawer / Command Palette) */}
      {activeAdminView === 'assignments' ? (
        <FacultyAssignmentsPanel />
      ) : activeAdminView === 'analytics' ? (
        <SystemAnalytics />
      ) : (
        <RBACMatrix />
      )}
    </div>
  );
};
