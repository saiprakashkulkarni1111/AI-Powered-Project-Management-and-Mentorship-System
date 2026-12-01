import React from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import { useApp } from '../../context/AppContext';
import { X, Key, LogOut, ShieldCheck } from 'lucide-react';
import { Badge } from '../common/Badge';

export const AuthModal = () => {
  const { authModalOpen, setAuthModalOpen, currentUser, logout } = useApp();

  if (!authModalOpen) return null;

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
                  Authenticated Session
                </h3>
                <p className="text-[10px] font-mono-tabular text-[#94A3B8]">
                  MongoDB Atlas • Flask Session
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
            <div className="p-4 rounded-xl bg-white/[0.04] border border-white/[0.08] space-y-2">
              <div className="flex items-center justify-between">
                <span className="text-sm font-semibold text-white">{currentUser.name}</span>
                <Badge variant="glacier" size="xs">{currentUser.badge}</Badge>
              </div>
              <p className="text-xs font-mono-tabular text-[#94A3B8]">{currentUser.email}</p>
              <div className="flex items-center gap-1.5 text-[11px] text-emerald-400 pt-1">
                <ShieldCheck className="w-3.5 h-3.5" />
                <span>Role-based session active</span>
              </div>
            </div>

            <button
              type="button"
              onClick={() => {
                setAuthModalOpen(false);
                logout();
              }}
              className="w-full py-2.5 px-4 rounded-xl bg-[#F43F5E]/15 hover:bg-[#F43F5E]/25 text-[#FDA4AF] border border-[#F43F5E]/30 text-xs font-semibold flex items-center justify-center gap-2"
            >
              <LogOut className="w-4 h-4" />
              <span>Sign Out</span>
            </button>
          </div>
        </motion.div>
      </div>
    </AnimatePresence>
  );
};
