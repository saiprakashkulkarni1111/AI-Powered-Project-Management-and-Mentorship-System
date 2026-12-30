import React, { useRef, useEffect } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import { useApp } from '../../context/AppContext';
import { 
  GraduationCap, 
  Users, 
  ShieldCheck, 
  LogOut, 
  Key, 
  Check, 
  Shield,
  Layers,
  Sparkles
} from 'lucide-react';
import { Badge } from './Badge';

export const ProfilePopover = ({ isOpen, onClose }) => {
  const { 
    currentUser, 
    role, 
    logout, 
  } = useApp();

  const popoverRef = useRef(null);

  // Close when clicking outside
  useEffect(() => {
    const handleClickOutside = (e) => {
      if (popoverRef.current && !popoverRef.current.contains(e.target)) {
        onClose();
      }
    };
    if (isOpen) {
      document.addEventListener('mousedown', handleClickOutside);
    }
    return () => document.removeEventListener('mousedown', handleClickOutside);
  }, [isOpen, onClose]);

  const roleMeta = role === 'admin'
    ? { label: 'Department Admin Console', icon: ShieldCheck, accent: 'coral', badge: 'Administrator' }
    : (role === 'mentor' || role === 'faculty')
    ? { label: 'Faculty Advisory & Oversight', icon: Users, accent: 'amber', badge: 'Faculty / Mentor' }
    : { label: 'Student Capstone Workspace', icon: GraduationCap, accent: 'glacier', badge: 'Student Researcher' };
  const RoleIcon = roleMeta.icon;

  const handleLogout = () => {
    logout();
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
          className="absolute right-0 top-12 w-80 rounded-2xl glass-modal z-50 overflow-hidden shadow-2xl border border-white/[0.14]"
        >
          {/* User Profile Header */}
          <div className="p-4 border-b border-white/[0.08] bg-white/[0.02]">
            <div className="flex items-center gap-3">
              <img
                src={currentUser?.avatar || "https://images.unsplash.com/photo-1534528741775-53994a69daeb?w=150&auto=format&fit=crop&q=80"}
                alt={currentUser?.name || "User"}
                className="w-10 h-10 rounded-xl object-cover ring-2 ring-[#00F2FE] border border-[#00F2FE]/50 shadow-sm shadow-[#00F2FE]/30"
              />
              <div className="flex-1 min-w-0">
                <div className="flex items-center gap-1.5">
                  <h4 className="text-xs font-bold text-white truncate">
                    {currentUser?.name || 'User'}
                  </h4>
                  <Badge variant="cyan" size="xs">
                    {currentUser?.badge || 'Member'}
                  </Badge>
                </div>
                <p className="text-[11px] text-[#CBD5E1] font-mono-tabular truncate mt-0.5">
                  {currentUser?.email || ''}
                </p>
              </div>
            </div>

            <div className="flex items-center justify-between text-[10px] font-mono-tabular text-[#CBD5E1] pt-3 mt-3 border-t border-white/[0.04]">
              <span className="flex items-center gap-1 text-[#14B8A6]">
                <span className="w-1.5 h-1.5 rounded-full bg-[#14B8A6] animate-pulse" />
                HTTP-Only Flask Session
              </span>
              <span>MongoDB Verified</span>
            </div>
          </div>

          {/* Verified MongoDB Role Summary (Strict RBAC — no client-side escalation) */}
          <div className="p-3 space-y-2 border-b border-white/[0.06]">
            <span className="text-[10px] font-mono-tabular text-[#CBD5E1] uppercase px-1 block">
              Verified Access Level
            </span>
            <div className="w-full flex items-center justify-between p-2.5 rounded-xl bg-white/[0.05] border border-[#00F2FE]/30 text-xs">
              <div className="flex items-center gap-2.5">
                <div className={`p-1.5 rounded-lg ${
                  roleMeta.accent === 'amber' ? 'bg-[#FF6B00]/15 text-[#FF8533]' :
                  roleMeta.accent === 'coral' ? 'bg-[#FF007F]/15 text-[#FF2E93]' :
                  'bg-[#00F2FE]/15 text-[#00F2FE]'
                }`}>
                  <RoleIcon className="w-3.5 h-3.5" strokeWidth={1.5} />
                </div>
                <div>
                  <span className="font-semibold text-xs block leading-tight text-white">
                    {roleMeta.label}
                  </span>
                  <span className="text-[10px] text-[#CBD5E1] font-mono-tabular">
                    Role stored in MongoDB: {String(role || 'student')}
                  </span>
                </div>
              </div>
              <Check className="w-3.5 h-3.5 text-[#00F2FE] shrink-0" strokeWidth={2} />
            </div>
          </div>

          {/* Sign Out Button */}
          <div className="p-2.5 bg-white/[0.01]">
            <button
              onClick={handleLogout}
              className="w-full flex items-center gap-2 px-3 py-2 rounded-xl text-xs font-medium text-[#FF2E93] hover:bg-[#FF007F]/10 transition-colors"
            >
              <LogOut className="w-3.5 h-3.5" strokeWidth={1.5} />
              <span>Log Out to Login Gateway</span>
            </button>
          </div>
        </motion.div>
      )}
    </AnimatePresence>
  );
};
