import React, { useEffect, useRef } from 'react';
import { motion, AnimatePresence, useReducedMotion } from 'framer-motion';
import {
  LayoutDashboard,
  Award,
  FolderGit2,
  ShieldCheck,
  ShieldAlert,
  Compass,
  Cpu,
  CalendarDays,
  Layers,
  FolderOpen,
  FileCheck2,
  BarChart3,
  MessageSquare,
  MessageCircle,
  TrendingUp,
  Sparkles,
  Users,
  X,
} from 'lucide-react';
import { useApp } from '../../context/AppContext';
import { BrandMark, AE_SPRING } from '../ui/MotionPrimitives';

export const STUDENT_SIDEBAR_GROUPS = [
  {
    id: 'overview',
    label: 'Overview',
    items: [
      { id: 'dashboard', label: 'Dashboard Overview', icon: LayoutDashboard },
      { id: 'skills', label: 'Skill Assessment', icon: Award },
      { id: 'discovery', label: 'Project Discovery', icon: FolderGit2 },
    ],
  },
  {
    id: 'planning',
    label: 'AI Planning Agents',
    items: [
      { id: 'feasibility', label: 'Feasibility Agent', icon: ShieldCheck },
      { id: 'scope', label: 'Scope Definition Agent', icon: Compass },
      { id: 'tech_stack', label: 'Technology Stack Agent', icon: Cpu },
      { id: 'milestones', label: 'Milestone & Timeline Agent', icon: CalendarDays, countKey: 'milestones' },
    ],
  },
  {
    id: 'execution',
    label: 'Execution & Insights',
    items: [
      { id: 'progress_tracker', label: 'Progress Tracker', icon: TrendingUp },
      { id: 'kanban', label: 'Kanban Task Board', icon: Layers, countKey: 'tasks' },
      { id: 'risks', label: 'Risk Assessment', icon: ShieldAlert },
      { id: 'documentation', label: 'Documentation Agent', icon: FileCheck2 },
      { id: 'documents', label: 'Document Library', icon: FolderOpen, countKey: 'documents' },
      { id: 'token_usage', label: 'AI Token Usage', icon: BarChart3 },
    ],
  },
  {
    id: 'mentorship',
    label: 'Mentorship & Collaboration',
    items: [
      { id: 'mentor', label: 'AETHERIS Mentor Studio', icon: MessageSquare },
      { id: 'mentor_connect', label: 'Mentor Connect', icon: MessageCircle },
    ],
  },
];

export const FACULTY_SIDEBAR_GROUPS = [
  {
    id: 'oversight',
    label: 'Faculty Oversight',
    items: [
      { id: 'summaries', label: 'Automated Mentor Summaries', icon: Sparkles },
      { id: 'teams', label: 'Multi-Team Health Grid', icon: Layers },
      { id: 'approvals', label: 'Milestone Approval Center', icon: Award },
    ],
  },
  {
    id: 'collab',
    label: 'Collaboration',
    items: [
      { id: 'connect', label: 'Mentor Connect', icon: MessageCircle },
    ],
  },
];

export const ADMIN_SIDEBAR_GROUPS = [
  {
    id: 'governance',
    label: 'Administration',
    items: [
      { id: 'matrix', label: 'RBAC Matrix', icon: ShieldCheck },
      { id: 'assignments', label: 'Faculty Assignments', icon: Users },
      { id: 'analytics', label: 'Platform Analytics', icon: BarChart3 },
    ],
  },
];

/**
 * Traditional slide-out hamburger navigation drawer.
 * Hidden by default on ALL viewports (desktop, laptop, tablet, mobile).
 * Never reserves permanent left-hand space.
 */
export const AppSidebar = ({ isOpen = false, onClose }) => {
  const prefersReducedMotion = useReducedMotion();
  const closeBtnRef = useRef(null);
  const {
    role,
    activeStudentView,
    setActiveStudentView,
    activeMentorView,
    setActiveMentorView,
    activeAdminView,
    setActiveAdminView,
    tasks = [],
    milestones = [],
    documents = [],
    dashboardSummary,
  } = useApp();

  const resolvedStudentView =
    activeStudentView === 'blueprint'
      ? 'feasibility'
      : activeStudentView === 'timeline'
      ? 'milestones'
      : activeStudentView || 'dashboard';

  const isFaculty = role === 'mentor' || role === 'faculty';
  const isAdmin = role === 'admin';

  const groups = isAdmin
    ? ADMIN_SIDEBAR_GROUPS
    : isFaculty
    ? FACULTY_SIDEBAR_GROUPS
    : STUDENT_SIDEBAR_GROUPS;

  const activeId = isAdmin
    ? activeAdminView || 'matrix'
    : isFaculty
    ? activeMentorView || 'summaries'
    : resolvedStudentView;

  const counts = {
    tasks: dashboardSummary?.task_counts?.total ?? tasks.length,
    milestones: dashboardSummary?.milestone_stats?.total ?? milestones.length,
    documents: documents.length,
  };

  const handleSelect = (id) => {
    if (isAdmin) setActiveAdminView(id);
    else if (isFaculty) setActiveMentorView(id);
    else setActiveStudentView(id);
    onClose?.();
  };

  useEffect(() => {
    if (!isOpen) return undefined;
    // Focus close button for keyboard accessibility when drawer opens
    const timer = setTimeout(() => closeBtnRef.current?.focus(), 40);
    const onKey = (e) => {
      if (e.key === 'Escape') {
        e.preventDefault();
        onClose?.();
      }
    };
    window.addEventListener('keydown', onKey);
    return () => {
      clearTimeout(timer);
      window.removeEventListener('keydown', onKey);
    };
  }, [isOpen, onClose]);

  const roleHeading = isAdmin
    ? 'Administrator Console'
    : isFaculty
    ? 'Faculty Workspace'
    : 'Student Workspace';

  return (
    <AnimatePresence>
      {isOpen && (
        <div
          className="fixed inset-0 z-50 flex"
          role="dialog"
          aria-modal="true"
          aria-label="Primary navigation drawer"
          data-testid="navigation-drawer"
        >
          {/* Subtle Backdrop */}
          <motion.div
            initial={prefersReducedMotion ? false : { opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={prefersReducedMotion ? undefined : { opacity: 0 }}
            transition={{ duration: 0.18 }}
            onClick={onClose}
            data-testid="navigation-drawer-backdrop"
            className="fixed inset-0 bg-slate-950/55 backdrop-blur-[2px]"
          />

          {/* Slide-Out Drawer */}
          <motion.aside
            initial={prefersReducedMotion ? false : { x: '-100%' }}
            animate={{ x: 0 }}
            exit={prefersReducedMotion ? undefined : { x: '-100%' }}
            transition={prefersReducedMotion ? { duration: 0 } : AE_SPRING}
            className="relative w-[290px] max-w-[86vw] h-full ae-sidebar flex flex-col z-10 overflow-hidden"
          >
            {/* Drawer Header */}
            <div
              className="min-h-16 px-4 py-3 flex items-center justify-between gap-2 shrink-0"
              style={{ borderBottom: '1px solid var(--ae-nav-border)' }}
            >
              <BrandMark size="sm" />
              <button
                ref={closeBtnRef}
                type="button"
                onClick={onClose}
                aria-label="Close navigation menu"
                data-testid="navigation-drawer-close"
                className="p-2 rounded-xl ae-nav-control shrink-0 focus:outline-none focus:ring-2 focus:ring-[#22D3EE]"
              >
                <X className="w-4 h-4" strokeWidth={1.8} />
              </button>
            </div>

            {/* Active Role Subtitle */}
            <div
              className="px-4 py-2.5 text-[11px] font-mono-tabular shrink-0 flex items-center justify-between"
              style={{
                borderBottom: '1px solid var(--ae-nav-border)',
                color: 'var(--ae-nav-text-secondary)',
              }}
            >
              <span>{roleHeading}</span>
              <span
                className="w-1.5 h-1.5 rounded-full"
                style={{ backgroundColor: 'var(--ae-nav-accent-2)' }}
              />
            </div>

            {/* Scrollable Grouped Navigation */}
            <nav
              aria-label={isAdmin ? 'Admin Workspaces' : isFaculty ? 'Faculty Workspaces' : 'Student Workspaces'}
              className="flex-1 overflow-y-auto px-3 py-3.5 space-y-5"
            >
              {groups.map((group) => (
                <div key={group.id} className="space-y-1">
                  <div className="px-2.5 pb-1 text-[10px] font-mono-tabular uppercase tracking-wider font-semibold ae-nav-group-label">
                    {group.label}
                  </div>
                  {group.items.map((item) => {
                    const Icon = item.icon;
                    const isActive = activeId === item.id;
                    const count = item.countKey ? counts[item.countKey] : 0;

                    return (
                      <button
                        key={item.id}
                        type="button"
                        onClick={() => handleSelect(item.id)}
                        aria-current={isActive ? 'page' : undefined}
                        className={`w-full flex items-center gap-2.5 px-3 py-2.5 rounded-xl text-xs font-medium text-left focus:outline-none focus:ring-2 focus:ring-[#22D3EE]/70 ${
                          isActive ? 'ae-nav-item-active font-semibold' : 'ae-nav-item'
                        }`}
                      >
                        <Icon
                          className={`w-4 h-4 shrink-0 ${isActive ? 'ae-nav-icon-active' : 'ae-nav-icon'}`}
                          strokeWidth={1.75}
                        />
                        <span className="truncate flex-1">{item.label}</span>
                        {count > 0 && (
                          <span
                            className="px-1.5 py-0.5 rounded-full text-[10px] font-mono-tabular"
                            style={{
                              backgroundColor: 'rgba(170, 187, 211, 0.16)',
                              color: 'var(--ae-nav-text)',
                            }}
                          >
                            {count}
                          </span>
                        )}
                      </button>
                    );
                  })}
                </div>
              ))}
            </nav>

            {/* Footer hint */}
            <div
              className="px-4 py-3 text-[10px] font-mono-tabular shrink-0 flex items-center justify-between"
              style={{
                borderTop: '1px solid var(--ae-nav-border)',
                color: 'var(--ae-nav-text-secondary)',
              }}
            >
              <span>AETHERIS Academic Workspace</span>
              <span>ESC to close</span>
            </div>
          </motion.aside>
        </div>
      )}
    </AnimatePresence>
  );
};
