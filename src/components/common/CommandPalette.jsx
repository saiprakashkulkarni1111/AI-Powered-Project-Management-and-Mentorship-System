import React, { useState, useEffect, useMemo } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import { useApp } from '../../context/AppContext';
import { useTheme } from '../../context/ThemeContext';
import {
  Search,
  Sparkles,
  FileText,
  CheckSquare,
  Users,
  ShieldCheck,
  Calendar,
  Layers,
  ArrowRight,
  X,
  Cpu,
  MessageCircle,
  TrendingUp,
  Sun,
  Moon,
  BarChart3,
  Award,
  FolderGit2,
  Compass,
  FileCheck2,
} from 'lucide-react';

export const CommandPalette = () => {
  const {
    role,
    commandPaletteOpen,
    setCommandPaletteOpen,
    tasks = [],
    documents = [],
    setActiveStudentView,
    setActiveMentorView,
    setActiveAdminView,
    setSelectedDocument,
    setCreateTaskModalOpen,
  } = useApp();
  const { isDark, toggleTheme } = useTheme();

  const [query, setQuery] = useState('');
  const [selectedIndex, setSelectedIndex] = useState(0);

  useEffect(() => {
    if (commandPaletteOpen) {
      setQuery('');
      setSelectedIndex(0);
    }
  }, [commandPaletteOpen]);

  const commands = useMemo(() => {
    const list = [];

    if (role === 'student') {
      list.push(
        { id: 'cmd-dash', title: 'Dashboard Overview (Mission Control)', category: 'Navigation', icon: Layers, accent: 'glacier', action: () => setActiveStudentView('dashboard') },
        { id: 'cmd-discovery', title: 'Project Discovery: Create or Select Project', category: 'Workspaces', icon: FolderGit2, accent: 'glacier', action: () => setActiveStudentView('discovery') },
        { id: 'cmd-skills', title: 'Skill Assessment: Evaluate Verified Skills', category: 'Workspaces', icon: Award, accent: 'glacier', action: () => setActiveStudentView('skills') },
        { id: 'cmd-ai-feasibility', title: 'Feasibility Agent: Run Viability Analysis', category: 'AI Agents', icon: ShieldCheck, accent: 'glacier', action: () => setActiveStudentView('feasibility') },
        { id: 'cmd-ai-scope', title: 'Scope Definition Agent: Boundaries & Deliverables', category: 'AI Agents', icon: Compass, accent: 'glacier', action: () => setActiveStudentView('scope') },
        { id: 'cmd-ai-techstack', title: 'Technology Stack Agent: Recommendations & Catalog', category: 'AI Agents', icon: Cpu, accent: 'amber', action: () => setActiveStudentView('tech_stack') },
        { id: 'cmd-ai-milestones', title: 'Milestone & Timeline Agent: Schedule Planner', category: 'AI Agents', icon: Calendar, accent: 'glacier', action: () => setActiveStudentView('milestones') },
        { id: 'cmd-ai-progress', title: 'Progress Tracker: Health, Forecast & Blockers', category: 'Execution', icon: TrendingUp, accent: 'glacier', action: () => setActiveStudentView('progress_tracker') },
        { id: 'cmd-kanban', title: 'Kanban Task Board', category: 'Execution', icon: CheckSquare, accent: 'glacier', action: () => setActiveStudentView('kanban') },
        { id: 'cmd-ai-risks-agent', title: 'Risk Assessment Agent: Score & Mitigate Risks', category: 'AI Agents', icon: ShieldCheck, accent: 'amber', action: () => setActiveStudentView('risks') },
        { id: 'cmd-ai-documentation', title: 'Documentation Agent: Synopsis & Reports', category: 'AI Agents', icon: FileCheck2, accent: 'glacier', action: () => setActiveStudentView('documentation') },
        { id: 'cmd-documents', title: 'Document Library: Uploads & Exports', category: 'Workspaces', icon: FileText, accent: 'glacier', action: () => setActiveStudentView('documents') },
        { id: 'cmd-ai-mentor', title: 'AETHERIS Mentor Studio (AI Mentorship)', category: 'Mentorship', icon: Sparkles, accent: 'glacier', action: () => setActiveStudentView('mentor') },
        { id: 'cmd-mentor-connect', title: 'Mentor Connect (Private Faculty Chat & PDFs)', category: 'Mentorship', icon: MessageCircle, accent: 'glacier', action: () => setActiveStudentView('mentor_connect') },
        { id: 'cmd-tokens', title: 'AI Token Usage Analytics', category: 'Execution', icon: BarChart3, accent: 'amber', action: () => setActiveStudentView('token_usage') },
        { id: 'cmd-new-task', title: 'Create New Task', category: 'Actions', icon: CheckSquare, accent: 'glacier', action: () => setCreateTaskModalOpen(true) }
      );

      tasks.forEach((t) => {
        list.push({
          id: `task-${t.id}`,
          title: `${t.id}: ${t.title}`,
          category: 'Tasks',
          icon: CheckSquare,
          accent: t.priority === 'P0' ? 'coral' : 'glacier',
          action: () => setActiveStudentView('kanban'),
        });
      });

      documents.forEach((d) => {
        list.push({
          id: `doc-${d.id}`,
          title: `${d.name} (${d.version || 'v1'})`,
          category: 'Documents',
          icon: FileText,
          accent: 'slate',
          action: () => {
            setSelectedDocument(d);
            setActiveStudentView('documents');
          },
        });
      });
    } else if (role === 'mentor' || role === 'faculty') {
      list.push(
        { id: 'fac-summaries', title: 'Automated Mentor Summaries', category: 'Faculty', icon: Sparkles, accent: 'glacier', action: () => setActiveMentorView('summaries') },
        { id: 'fac-teams', title: 'Multi-Team Health Grid', category: 'Faculty', icon: Layers, accent: 'glacier', action: () => setActiveMentorView('teams') },
        { id: 'fac-approvals', title: 'Milestone Approval Center', category: 'Faculty', icon: Award, accent: 'amber', action: () => setActiveMentorView('approvals') },
        { id: 'fac-connect', title: 'Mentor Connect (Private Student Threads)', category: 'Faculty', icon: MessageCircle, accent: 'glacier', action: () => setActiveMentorView('connect') }
      );
    } else if (role === 'admin') {
      list.push(
        { id: 'adm-matrix', title: 'RBAC Permission Matrix', category: 'Admin', icon: ShieldCheck, accent: 'glacier', action: () => setActiveAdminView('matrix') },
        { id: 'adm-assign', title: 'Faculty Assignments', category: 'Admin', icon: Users, accent: 'glacier', action: () => setActiveAdminView('assignments') },
        { id: 'adm-analytics', title: 'Platform Analytics', category: 'Admin', icon: BarChart3, accent: 'amber', action: () => setActiveAdminView('analytics') }
      );
    }

    // Global theme action
    list.push({
      id: 'cmd-theme',
      title: isDark ? 'Switch to Light Theme' : 'Switch to Dark Theme',
      category: 'Appearance',
      icon: isDark ? Sun : Moon,
      accent: 'amber',
      action: () => toggleTheme(),
    });

    if (!query.trim()) return list;
    const q = query.toLowerCase();
    return list.filter(
      (item) => item.title.toLowerCase().includes(q) || item.category.toLowerCase().includes(q)
    );
  }, [
    role,
    query,
    tasks,
    documents,
    isDark,
    toggleTheme,
    setActiveStudentView,
    setActiveMentorView,
    setActiveAdminView,
    setSelectedDocument,
    setCreateTaskModalOpen,
  ]);

  useEffect(() => {
    const handleKeyDown = (e) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        setCommandPaletteOpen((prev) => !prev);
        return;
      }
      if (!commandPaletteOpen) return;

      if (e.key === 'Escape') {
        e.preventDefault();
        setCommandPaletteOpen(false);
      } else if (e.key === 'ArrowDown') {
        e.preventDefault();
        setSelectedIndex((prev) => (prev + 1) % (commands.length || 1));
      } else if (e.key === 'ArrowUp') {
        e.preventDefault();
        setSelectedIndex((prev) => (prev - 1 + commands.length) % (commands.length || 1));
      } else if (e.key === 'Enter') {
        e.preventDefault();
        if (commands[selectedIndex]) {
          commands[selectedIndex].action();
          setCommandPaletteOpen(false);
        }
      }
    };

    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [commandPaletteOpen, commands, selectedIndex, setCommandPaletteOpen]);

  return (
    <AnimatePresence>
      {commandPaletteOpen && (
        <div className="fixed inset-0 z-50 flex items-start justify-center pt-20 px-4">
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            onClick={() => setCommandPaletteOpen(false)}
            className="fixed inset-0 bg-black/60 backdrop-blur-md"
          />

          <motion.div
            initial={{ opacity: 0, scale: 0.96, y: -10 }}
            animate={{ opacity: 1, scale: 1, y: 0 }}
            exit={{ opacity: 0, scale: 0.96, y: -10 }}
            transition={{ duration: 0.16, ease: 'easeOut' }}
            className="relative w-full max-w-2xl rounded-2xl glass-modal overflow-hidden z-10 border border-white/[0.14]"
            role="dialog"
            aria-label="Command Palette"
          >
            <div className="flex items-center gap-3 px-4 py-3.5 border-b border-white/[0.08]">
              <Search className="w-5 h-5 text-[#38BDF8] shrink-0" strokeWidth={1.6} />
              <input
                autoFocus
                type="text"
                placeholder="Jump to workspace, task, document, or theme..."
                value={query}
                onChange={(e) => {
                  setQuery(e.target.value);
                  setSelectedIndex(0);
                }}
                className="w-full bg-transparent text-sm text-white placeholder-[#94A3B8] focus:outline-none"
              />
              <button
                type="button"
                onClick={() => setCommandPaletteOpen(false)}
                aria-label="Close command palette"
                className="p-1 rounded-md text-[#94A3B8] hover:text-white hover:bg-white/[0.06]"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            <div className="max-h-[380px] overflow-y-auto p-2">
              {commands.length === 0 ? (
                <div className="py-12 text-center text-xs text-[#94A3B8]">
                  No matching commands found for &ldquo;{query}&rdquo;
                </div>
              ) : (
                commands.map((cmd, idx) => {
                  const Icon = cmd.icon;
                  const isSelected = idx === selectedIndex;
                  return (
                    <button
                      type="button"
                      key={cmd.id}
                      onClick={() => {
                        cmd.action();
                        setCommandPaletteOpen(false);
                      }}
                      onMouseEnter={() => setSelectedIndex(idx)}
                      className={`w-full flex items-center justify-between gap-3 px-3 py-2.5 rounded-xl text-xs text-left transition-all ${
                        isSelected
                          ? 'bg-white/[0.08] text-white border border-white/[0.12]'
                          : 'text-[#94A3B8] hover:text-white hover:bg-white/[0.04] border border-transparent'
                      }`}
                    >
                      <div className="flex items-center gap-2.5 min-w-0">
                        <div
                          className={`p-1.5 rounded-lg shrink-0 ${
                            cmd.accent === 'amber'
                              ? 'bg-[#F59E0B]/15 text-[#F59E0B]'
                              : cmd.accent === 'coral'
                              ? 'bg-[#F43F5E]/15 text-[#F43F5E]'
                              : 'bg-white/[0.06] text-[#38BDF8]'
                          }`}
                        >
                          <Icon className="w-4 h-4" strokeWidth={1.6} />
                        </div>
                        <span className="font-medium text-white truncate">{cmd.title}</span>
                      </div>

                      <div className="flex items-center gap-2 shrink-0">
                        <span className="text-[10px] font-mono-tabular px-1.5 py-0.5 rounded bg-white/[0.05] text-[#94A3B8] border border-white/[0.08]">
                          {cmd.category}
                        </span>
                        {isSelected && <ArrowRight className="w-3.5 h-3.5 text-[#38BDF8]" />}
                      </div>
                    </button>
                  );
                })
              )}
            </div>

            <div className="flex items-center justify-between px-4 py-2 border-t border-white/[0.08] text-[11px] font-mono-tabular text-[#94A3B8]">
              <div className="flex items-center gap-3">
                <span>↑↓ Navigate</span>
                <span>↵ Select</span>
                <span>ESC Dismiss</span>
              </div>
              <span className="text-[#38BDF8]">AETHERIS Command Palette</span>
            </div>
          </motion.div>
        </div>
      )}
    </AnimatePresence>
  );
};
