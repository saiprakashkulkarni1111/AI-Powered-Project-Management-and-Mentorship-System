import React, { useEffect, useRef } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import { useApp } from '../../context/AppContext';
import {
  BookOpenCheck,
  LogOut,
  PencilLine,
  ShieldCheck
} from 'lucide-react';
import { Badge } from './Badge';
import { formatSemester } from './StudentProfileFields';

const accentClasses = {
  cyan: 'bg-[#00F2FE]/12 text-[#00F2FE] border-[#00F2FE]/45 ring-[#00F2FE]/20',
  emerald: 'bg-[#10B981]/12 text-[#10B981] border-[#10B981]/45 ring-[#10B981]/20',
  amber: 'bg-[#F59E0B]/12 text-[#F59E0B] border-[#F59E0B]/45 ring-[#F59E0B]/20',
  violet: 'bg-violet-400/12 text-violet-300 border-violet-400/45 ring-violet-400/20',
  pink: 'bg-[#FF007F]/12 text-[#FF4D9D] border-[#FF007F]/45 ring-[#FF007F]/20'
};

const roleLabels = {
  student: 'Student',
  mentor: 'Faculty & Mentor',
  admin: 'Administrator'
};

const accountIdFor = (user, role) => {
  if (role === 'student') return user.usn || user.role_number;
  if (role === 'mentor') return user.faculty_id;
  return user.admin_id;
};

export const ProfilePopover = ({ isOpen, onClose }) => {
  const {
    currentUser,
    role,
    activeProject,
    projects,
    logout,
    setActiveStudentView,
    setProfileEditOpen
  } = useApp();
  const popoverRef = useRef(null);
  const profile = currentUser.profile || {};
  const name = currentUser.name || currentUser.full_name || 'Aetheris user';
  const initials = name
    .trim()
    .split(/\s+/)
    .slice(0, 2)
    .map((part) => part[0])
    .join('')
    .toUpperCase();
  const accent = profile.avatar_accent || 'cyan';
  const accentClass = accentClasses[accent] || accentClasses.cyan;
  const accountId = accountIdFor(currentUser, role);
  const academicDetails =
    role === 'student'
      ? [
          profile.department,
          [
            profile.program,
            formatSemester(profile.semester || profile.academic_year)
          ]
            .filter(Boolean)
            .join(' · ')
        ]
      : role === 'mentor'
        ? [profile.department, profile.designation]
        : [profile.designation];
  const academicSummary = [
    profile.college_name || currentUser.college_name,
    ...academicDetails
  ]
    .filter(Boolean)
    .join(' · ');
  const roleVariant = role === 'admin' ? 'coral' : role === 'mentor' ? 'amber' : 'cyan';

  useEffect(() => {
    const handleClickOutside = (event) => {
      if (popoverRef.current && !popoverRef.current.contains(event.target)) onClose();
    };
    if (isOpen) document.addEventListener('mousedown', handleClickOutside);
    return () => document.removeEventListener('mousedown', handleClickOutside);
  }, [isOpen, onClose]);

  const handleLogout = () => {
    logout();
    onClose();
  };

  const openProfile = () => {
    setProfileEditOpen(true);
    onClose();
  };

  return (
    <AnimatePresence>
      {isOpen && (
        <motion.div
          ref={popoverRef}
          initial={{ opacity: 0, y: 8, scale: 0.98 }}
          animate={{ opacity: 1, y: 0, scale: 1 }}
          exit={{ opacity: 0, y: 8, scale: 0.98 }}
          transition={{ duration: 0.15, ease: 'easeOut' }}
          className="absolute right-0 top-12 z-50 w-80 overflow-hidden rounded-2xl glass-modal border border-white/[0.14] shadow-2xl"
        >
          <div className="border-b border-white/[0.08] bg-white/[0.02] p-4">
            <div className="flex items-center gap-3">
              {currentUser.avatar ? (
                <img
                  src={currentUser.avatar}
                  alt={name}
                  className={`h-11 w-11 rounded-xl border object-cover ring-2 ${accentClass}`}
                />
              ) : (
                <div
                  className={`flex h-11 w-11 items-center justify-center rounded-xl border text-sm font-bold ring-2 ${accentClass}`}
                  aria-label={`${name} initials`}
                >
                  {initials || '?'}
                </div>
              )}
              <div className="min-w-0 flex-1">
                <h4 className="truncate text-xs font-bold text-white">{name}</h4>
                <p className="mt-0.5 truncate text-[11px] font-mono-tabular text-[#CBD5E1]">
                  {currentUser.email}
                </p>
                <Badge variant={roleVariant} size="xs" className="mt-1.5">
                  {roleLabels[role] || currentUser.role}
                </Badge>
              </div>
            </div>

            {academicSummary && (
              <p className="mt-3 text-[10px] leading-relaxed text-[#94A3B8]">
                {academicSummary}
              </p>
            )}

            <div className="mt-3 flex items-center justify-between gap-2 border-t border-white/[0.05] pt-3 text-[10px] font-mono-tabular">
              <span className="flex min-w-0 items-center gap-1.5 text-[#14B8A6]">
                <span className="h-1.5 w-1.5 shrink-0 rounded-full bg-[#14B8A6] animate-pulse" />
                Active session
              </span>
              {accountId && (
                <span className="truncate text-[#94A3B8]" title={accountId}>
                  {role === 'student' ? 'USN' : 'ID'} {accountId}
                </span>
              )}
            </div>
          </div>

          {role === 'student' && (
            <div className="grid grid-cols-2 gap-2 border-b border-white/[0.07] p-3">
              <div className="rounded-xl bg-white/[0.025] px-3 py-2">
                <span className="block text-[9px] uppercase tracking-wider text-[#94A3B8]">
                  Active projects
                </span>
                <span className="mt-1 block font-mono-tabular text-xs font-semibold text-white">
                  {projects.length}
                </span>
              </div>
              <div className="rounded-xl bg-white/[0.025] px-3 py-2">
                <span className="block text-[9px] uppercase tracking-wider text-[#94A3B8]">
                  Latest AI tokens
                </span>
                <span className="mt-1 block font-mono-tabular text-xs font-semibold text-[#FF8533]">
                  {Number(activeProject?.token_usage?.total_tokens ?? 0).toLocaleString()}
                </span>
              </div>
            </div>
          )}

          <div className="space-y-1 p-2.5">
            <button
              type="button"
              onClick={openProfile}
              className="flex w-full items-center gap-2 rounded-xl px-3 py-2.5 text-left text-xs font-medium text-[#F1F5F9] hover:bg-white/[0.06] hover:text-[#00F2FE] transition-colors"
            >
              <PencilLine className="h-3.5 w-3.5" />
              <span>View / Edit Profile</span>
            </button>
            {role === 'student' && (
              <button
                type="button"
                onClick={() => {
                  setActiveStudentView('assessment');
                  onClose();
                }}
                className="flex w-full items-center gap-2 rounded-xl px-3 py-2.5 text-left text-xs font-medium text-[#CBD5E1] hover:bg-white/[0.06] hover:text-[#00F2FE] transition-colors"
              >
                <BookOpenCheck className="h-3.5 w-3.5" />
                <span>Skill Assessment</span>
              </button>
            )}
            <div className="flex items-center gap-2 px-3 py-2 text-[10px] text-[#94A3B8]">
              <ShieldCheck className="h-3.5 w-3.5 text-[#14B8A6]" />
              Profile details are scoped to your role.
            </div>
          </div>

          <div className="border-t border-white/[0.07] bg-white/[0.01] p-2.5">
            <button
              type="button"
              onClick={handleLogout}
              className="flex w-full items-center gap-2 rounded-xl px-3 py-2 text-xs font-medium text-[#FF2E93] hover:bg-[#FF007F]/10 transition-colors"
            >
              <LogOut className="h-3.5 w-3.5" strokeWidth={1.5} />
              <span>Log Out</span>
            </button>
          </div>
        </motion.div>
      )}
    </AnimatePresence>
  );
};
