import React from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import { useApp } from '../../context/AppContext';
import {
  X,
  Key,
  ShieldCheck,
  GraduationCap,
  Users,
  Check,
  Database,
} from 'lucide-react';
import { Badge } from '../common/Badge';

export const AuthModal = () => {
  const { authModalOpen, setAuthModalOpen, role, currentUser } = useApp();

  if (!authModalOpen) return null;

  const isFaculty = role === 'mentor' || role === 'faculty';
  const isAdmin = role === 'admin';
  const Icon = isAdmin ? ShieldCheck : isFaculty ? Users : GraduationCap;
  const roleLabel = isAdmin
    ? 'Administrator Console'
    : isFaculty
    ? 'Faculty / Mentor Dashboard'
    : 'Student Capstone Workspace';

  return (
    <AnimatePresence>
      <div className="fixed inset-0 z-50 flex items-center justify-center p-4">
        <motion.div
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          exit={{ opacity: 0 }}
          onClick={() => setAuthModalOpen(false)}
          className="fixed inset-0 bg-[#0B0D12]/80 backdrop-blur-md"
        />

        <motion.div
          initial={{ opacity: 0, scale: 0.96, y: 10 }}
          animate={{ opacity: 1, scale: 1, y: 0 }}
          exit={{ opacity: 0, scale: 0.96, y: 10 }}
          className="relative w-full max-w-md rounded-2xl glass-modal z-10 overflow-hidden shadow-2xl border border-white/[0.14]"
        >
          <div className="flex items-center justify-between px-6 py-4 border-b border-white/[0.08] bg-white/[0.02]">
            <div className="flex items-center gap-2">
              <Key className="w-5 h-5 text-[#38BDF8]" strokeWidth={1.5} />
              <div>
                <h3 className="text-sm font-semibold text-[#F1F5F9]">
                  Verified Session &amp; Role Status
                </h3>
                <p className="text-[10px] font-mono-tabular text-[#94A3B8]">
                  MongoDB Atlas RBAC Enforcement
                </p>
              </div>
            </div>
            <button
              onClick={() => setAuthModalOpen(false)}
              className="p-1.5 rounded-lg text-[#94A3B8] hover:text-[#F1F5F9] hover:bg-white/[0.06] transition-colors"
            >
              <X className="w-4 h-4" strokeWidth={1.5} />
            </button>
          </div>

          <div className="p-6 space-y-4">
            <p className="text-xs text-[#94A3B8]">
              Your active workspace and API permissions are governed strictly by the verified role stored in your MongoDB account.
            </p>

            <div className="p-4 rounded-xl bg-white/[0.06] border border-[#38BDF8]/40 flex items-center justify-between gap-3">
              <div className="flex items-center gap-3">
                <div className="p-2.5 rounded-xl bg-[#38BDF8]/15 text-[#38BDF8]">
                  <Icon className="w-5 h-5" strokeWidth={1.5} />
                </div>
                <div>
                  <div className="flex items-center gap-2">
                    <span className="text-xs font-semibold text-[#F1F5F9]">
                      {currentUser?.name || 'Authenticated User'}
                    </span>
                    <Badge variant="glacier" size="xs">
                      {String(role || 'student').toUpperCase()}
                    </Badge>
                  </div>
                  <p className="text-[11px] text-[#94A3B8] mt-0.5">
                    {roleLabel} • {currentUser?.email || ''}
                  </p>
                </div>
              </div>
              <Check className="w-4 h-4 text-[#38BDF8] shrink-0" strokeWidth={2} />
            </div>

            <div className="p-3.5 rounded-xl bg-black/30 border border-white/[0.06] space-y-1.5 font-mono-tabular">
              <div className="flex items-center justify-between text-[10px] text-[#94A3B8]">
                <span className="flex items-center gap-1.5 text-emerald-400">
                  <Database className="w-3 h-3" />
                  Flask Session &amp; MongoDB Role Guard
                </span>
                <span className="text-xs text-white">ACTIVE</span>
              </div>
            </div>
          </div>
        </motion.div>
      </div>
    </AnimatePresence>
  );
};
