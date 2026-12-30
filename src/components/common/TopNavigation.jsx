import React, { useState, useMemo } from 'react';
import {
  Search,
  Bell,
  ChevronDown,
  Menu,
} from 'lucide-react';
import { useApp } from '../../context/AppContext';
import { NotificationPopover } from './NotificationPopover';
import { ProfilePopover } from './ProfilePopover';
import { ThemeToggle } from './ThemeToggle';
import { BrandMark } from '../ui/MotionPrimitives';

const STUDENT_VIEW_TITLES = {
  dashboard: 'Dashboard Overview',
  skills: 'Skill Assessment',
  discovery: 'Project Discovery',
  feasibility: 'Feasibility Agent',
  blueprint: 'Feasibility Agent',
  scope: 'Scope Definition Agent',
  tech_stack: 'Technology Stack Agent',
  milestones: 'Milestone & Timeline Agent',
  timeline: 'Milestone & Timeline Agent',
  progress_tracker: 'Progress Tracker',
  risks: 'Risk Assessment',
  mentor: 'AETHERIS Mentor Studio',
  mentor_connect: 'Mentor Connect',
  kanban: 'Kanban Task Board',
  documentation: 'Documentation Agent',
  documents: 'Document Library',
  token_usage: 'AI Token Usage',
};

const FACULTY_VIEW_TITLES = {
  summaries: 'Automated Mentor Summaries',
  teams: 'Multi-Team Health Grid',
  approvals: 'Milestone Approval Center',
  connect: 'Mentor Connect',
};

const ADMIN_VIEW_TITLES = {
  matrix: 'RBAC Matrix',
  assignments: 'Faculty Assignments',
  analytics: 'Platform Analytics',
};

function getShortcutLabel() {
  if (typeof navigator !== 'undefined') {
    const plat = `${navigator.userAgentData?.platform || navigator.platform || navigator.userAgent || ''}`;
    if (/mac|iphone|ipad|ipod/i.test(plat)) return '⌘K';
  }
  return 'Ctrl+K';
}

export const TopNavigation = ({ isNavOpen = false, onToggleNav = null }) => {
  const {
    role,
    currentUser,
    notifications = [],
    setCommandPaletteOpen,
    activeStudentView,
    activeMentorView,
    activeAdminView,
  } = useApp();

  const [notificationsOpen, setNotificationsOpen] = useState(false);
  const [profileOpen, setProfileOpen] = useState(false);
  const unreadCount = notifications.filter((n) => n.unread).length;
  const shortcutLabel = useMemo(() => getShortcutLabel(), []);

  const pageTitle =
    role === 'admin'
      ? ADMIN_VIEW_TITLES[activeAdminView] || 'RBAC Matrix'
      : role === 'mentor' || role === 'faculty'
      ? FACULTY_VIEW_TITLES[activeMentorView] || 'Automated Mentor Summaries'
      : STUDENT_VIEW_TITLES[activeStudentView] || 'Dashboard Overview';

  return (
    <header className="sticky top-0 z-30 w-full min-h-16 py-2 ae-topbar transition-all">
      <div className="max-w-[1600px] mx-auto h-full px-3 sm:px-6 flex items-center justify-between gap-3">
        {/* Left: Traditional 3-Line Hamburger + AETHERIS Branding + Active Title */}
        <div className="flex items-center gap-3 min-w-0">
          <button
            type="button"
            onClick={() => onToggleNav?.()}
            aria-label={isNavOpen ? 'Close navigation menu' : 'Open navigation menu'}
            aria-expanded={isNavOpen}
            data-testid="hamburger-menu-button"
            className="inline-flex items-center justify-center w-10 h-10 rounded-xl ae-nav-control shrink-0 focus:outline-none focus:ring-2 focus:ring-[#22D3EE]"
          >
            <Menu className="w-5 h-5" strokeWidth={2} />
          </button>

          <BrandMark size="sm" showTagline compactTagline />

          <div
            className="hidden md:flex items-center gap-2 pl-3 ml-1 min-w-0"
            style={{ borderLeft: '1px solid var(--ae-nav-border)' }}
          >
            <span
              className="w-1.5 h-1.5 rounded-full shrink-0"
              style={{ backgroundColor: 'var(--ae-nav-accent-2)' }}
            />
            <span
              className="text-sm font-semibold truncate"
              style={{ color: 'var(--ae-nav-text)' }}
              data-testid="topbar-page-title"
            >
              {pageTitle}
            </span>
          </div>
        </div>

        {/* Right Action Suite */}
        <div className="flex items-center gap-2 shrink-0">
          <button
            type="button"
            onClick={() => setCommandPaletteOpen(true)}
            aria-label={`Search (${shortcutLabel})`}
            className="hidden sm:flex items-center gap-2 px-3 py-1.5 rounded-xl ae-nav-control text-xs"
            title={`Search or jump to workspace (${shortcutLabel})`}
          >
            <Search className="w-3.5 h-3.5" style={{ color: 'var(--ae-nav-text-secondary)' }} strokeWidth={1.7} />
            <span className="hidden lg:inline" style={{ color: 'var(--ae-nav-text-secondary)' }}>
              Search...
            </span>
            <kbd
              className="inline-flex items-center px-1.5 py-0.5 rounded text-[10px] font-mono-tabular"
              style={{
                backgroundColor: 'rgba(170, 187, 211, 0.14)',
                color: 'var(--ae-nav-text)',
                border: '1px solid var(--ae-nav-border)',
              }}
            >
              {shortcutLabel}
            </kbd>
          </button>

          <ThemeToggle compact className="ae-nav-control !border-[color:var(--ae-nav-border)]" />

          <div className="relative">
            <button
              type="button"
              onClick={() => setNotificationsOpen(!notificationsOpen)}
              aria-label="Notifications"
              title="Notifications"
              className="relative p-2 rounded-xl ae-nav-control"
            >
              <Bell className="w-4 h-4" strokeWidth={1.7} />
              {unreadCount > 0 && (
                <span className="absolute -top-1 -right-1 w-4 h-4 rounded-full bg-[#22D3EE] text-[#0F172A] text-[10px] font-mono-tabular font-bold flex items-center justify-center ae-keep-white">
                  {unreadCount}
                </span>
              )}
            </button>
            <NotificationPopover
              isOpen={notificationsOpen}
              onClose={() => setNotificationsOpen(false)}
            />
          </div>

          <div className="relative">
            <button
              type="button"
              onClick={() => setProfileOpen(!profileOpen)}
              aria-label="Account menu"
              className="flex items-center gap-2 p-1 pl-2 rounded-xl ae-nav-control text-left"
            >
              <div className="hidden lg:block text-right">
                <div
                  className="text-xs font-semibold leading-tight truncate max-w-[130px]"
                  style={{ color: 'var(--ae-nav-text)' }}
                >
                  {currentUser?.name || 'User'}
                </div>
                <div
                  className="text-[10px] font-mono-tabular leading-none mt-0.5"
                  style={{ color: 'var(--ae-nav-accent-2)' }}
                >
                  {currentUser?.badge || 'Member'}
                </div>
              </div>
              <img
                src={
                  currentUser?.avatar ||
                  'https://images.unsplash.com/photo-1534528741775-53994a69daeb?w=150&auto=format&fit=crop&q=80'
                }
                alt={currentUser?.name || 'User'}
                className="w-7 h-7 rounded-lg object-cover ring-1 ring-[#22D3EE]/70"
              />
              <ChevronDown
                className={`w-3.5 h-3.5 transition-transform duration-200 ${profileOpen ? 'rotate-180' : ''}`}
                style={{ color: 'var(--ae-nav-text-secondary)' }}
                strokeWidth={1.7}
              />
            </button>

            <ProfilePopover
              isOpen={profileOpen}
              onClose={() => setProfileOpen(false)}
            />
          </div>
        </div>
      </div>
    </header>
  );
};
