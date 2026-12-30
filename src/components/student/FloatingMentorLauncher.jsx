import React, { useEffect, useState } from 'react';
import { Bot, Maximize2, Minus, X, Sparkles } from 'lucide-react';
import { useApp } from '../../context/AppContext';
import { MentorWorkspace } from './MentorWorkspace';

const ASSISTANT_STATE_META = {
  idle: { ring: 'from-indigo-500 via-violet-500 to-sky-500', dot: 'bg-emerald-400', label: 'Ask AETHERIS' },
  listening: { ring: 'from-cyan-500 via-sky-500 to-indigo-500', dot: 'bg-[#00F2FE] animate-ping', label: 'Listening...' },
  processing: { ring: 'from-amber-500 via-orange-500 to-indigo-500', dot: 'bg-amber-400 animate-pulse', label: 'Thinking...' },
  speaking: { ring: 'from-emerald-500 via-teal-500 to-cyan-500', dot: 'bg-emerald-400 animate-pulse', label: 'Speaking...' },
  error: { ring: 'from-rose-500 via-pink-500 to-indigo-600', dot: 'bg-rose-400', label: 'Attention needed' },
};

const WORKSPACE_CONTEXT_LABELS = {
  dashboard: 'Dashboard Overview',
  skills: 'Skill Assessment (learning guidance only — no answers revealed)',
  discovery: 'Project Discovery',
  feasibility: 'Feasibility Agent',
  scope: 'Scope Definition Agent',
  tech_stack: 'Technology Stack Agent',
  milestones: 'Milestone & Timeline Agent',
  progress_tracker: 'Progress Tracker',
  risks: 'Risk Assessment',
  kanban: 'Kanban Task Board',
  documentation: 'Documentation Agent',
  documents: 'Document Library',
  mentor_connect: 'Mentor Connect',
  token_usage: 'AI Token Usage',
};

export const FloatingMentorLauncher = () => {
  const {
    role,
    authUser,
    activeStudentView,
    setActiveStudentView,
    mentorStudioOpen,
    setMentorStudioOpen,
    mentorStudioMinimized,
    setMentorStudioMinimized,
  } = useApp();

  const [assistantState, setAssistantState] = useState('idle');

  useEffect(() => {
    const onState = (evt) => {
      const next = evt?.detail?.state;
      if (next && ASSISTANT_STATE_META[next]) {
        setAssistantState(next);
      }
    };
    window.addEventListener('aetheris:assistant-state', onState);
    return () => window.removeEventListener('aetheris:assistant-state', onState);
  }, []);

  const stateMeta = ASSISTANT_STATE_META[assistantState] || ASSISTANT_STATE_META.idle;

  // Only show for authenticated students who have completed mandatory onboarding
  const isStudent = role === 'student' && Boolean(authUser);
  const onboardingBlocked =
    authUser?.onboardingRequired && !authUser?.onboardingCompleted;
  if (!isStudent || onboardingBlocked) return null;

  // Hide floating launcher when full-screen AETHERIS Mentor Studio is already active (prevent duplicates)
  if (activeStudentView === 'mentor') return null;

  const contextLabel =
    WORKSPACE_CONTEXT_LABELS[activeStudentView] || 'Student Workspace';

  const handleOpen = () => {
    setMentorStudioOpen(true);
    setMentorStudioMinimized(false);
  };

  const handleExpandFull = () => {
    setMentorStudioOpen(false);
    setMentorStudioMinimized(false);
    setActiveStudentView('mentor');
  };

  return (
    <>
      {/* Minimized floating restore pill */}
      {mentorStudioOpen && mentorStudioMinimized && (
        <div className="fixed bottom-5 right-5 z-50 flex items-center gap-2 px-3.5 py-2 rounded-full bg-gradient-to-r from-indigo-600 to-violet-600 text-white shadow-xl shadow-indigo-900/40 border border-indigo-300/30">
          <button
            type="button"
            onClick={() => setMentorStudioMinimized(false)}
            className="flex items-center gap-2 text-xs font-semibold"
            aria-label="Restore AETHERIS Mentor Studio"
          >
            <Bot className="w-4 h-4" />
            <span>AETHERIS Studio</span>
          </button>
          <button
            type="button"
            onClick={handleExpandFull}
            title="Expand to full Mentor Studio"
            aria-label="Expand to full Mentor Studio"
            className="p-1 rounded-full hover:bg-white/20"
          >
            <Maximize2 className="w-3.5 h-3.5" />
          </button>
          <button
            type="button"
            onClick={() => {
              setMentorStudioOpen(false);
              setMentorStudioMinimized(false);
            }}
            title="Close assistant"
            aria-label="Close AETHERIS assistant"
            className="p-1 rounded-full hover:bg-white/20"
          >
            <X className="w-3.5 h-3.5" />
          </button>
        </div>
      )}

      {/* Default circular launcher button */}
      {!mentorStudioOpen && (
        <button
          type="button"
          onClick={handleOpen}
          title="Ask AETHERIS"
          aria-label="Ask AETHERIS"
          data-testid="floating-mentor-launcher"
          data-assistant-state={assistantState}
          className={`fixed bottom-5 right-5 z-40 group flex items-center justify-center w-14 h-14 rounded-full bg-gradient-to-br ${stateMeta.ring} text-white shadow-2xl shadow-indigo-900/50 border border-white/25 hover:scale-105 active:scale-95 transition-transform motion-reduce:transition-none focus:outline-none focus:ring-2 focus:ring-indigo-300`}
        >
          <span className="absolute -inset-1 rounded-full bg-indigo-400/25 blur-md opacity-70 group-hover:opacity-100 transition-opacity motion-reduce:transition-none pointer-events-none" />
          <Bot className="w-6 h-6 relative" strokeWidth={1.75} />
          <span
            className={`absolute top-1.5 right-1.5 w-2.5 h-2.5 rounded-full border border-[#0B0F1E] ${stateMeta.dot}`}
            aria-hidden="true"
          />
          <span className="sr-only">{stateMeta.label}</span>
          {/* Hover tooltip */}
          <span className="pointer-events-none absolute right-16 whitespace-nowrap px-2.5 py-1 rounded-lg bg-slate-900/95 text-white text-[11px] font-semibold border border-indigo-400/30 shadow-lg opacity-0 translate-x-1 group-hover:opacity-100 group-hover:translate-x-0 transition-all motion-reduce:transition-none ae-keep-white">
            {stateMeta.label}
          </span>
        </button>
      )}

      {/* Compact side-panel Mentor Studio drawer (preserves underlying page & unsaved form state!) */}
      {mentorStudioOpen && !mentorStudioMinimized && (
        <div
          role="dialog"
          aria-label="AETHERIS Mentor Studio Assistant"
          data-testid="floating-mentor-drawer"
          className="fixed bottom-4 right-4 z-50 w-[calc(100vw-2rem)] sm:w-[480px] lg:w-[540px] max-h-[82vh] flex flex-col rounded-2xl border border-indigo-400/30 bg-[#0A0F1F]/95 backdrop-blur-xl shadow-2xl shadow-black/60 overflow-hidden"
        >
          <div className="px-4 py-2.5 border-b border-white/[0.08] bg-gradient-to-r from-indigo-950/70 to-violet-950/60 flex items-center justify-between gap-2 shrink-0">
            <div className="flex items-center gap-2 min-w-0">
              <div className="w-7 h-7 rounded-lg bg-gradient-to-br from-indigo-500 to-violet-500 flex items-center justify-center text-white shrink-0">
                <Sparkles className="w-3.5 h-3.5" />
              </div>
              <div className="min-w-0">
                <span className="text-xs font-bold text-white block truncate">AETHERIS Mentor Studio</span>
                <span className="text-[10px] text-indigo-300 block truncate">Context: {contextLabel}</span>
              </div>
            </div>
            <div className="flex items-center gap-1 shrink-0">
              <button
                type="button"
                onClick={handleExpandFull}
                title="Expand to full Mentor Studio"
                aria-label="Expand to full Mentor Studio"
                className="p-1.5 rounded-lg text-slate-300 hover:text-white hover:bg-white/10"
              >
                <Maximize2 className="w-3.5 h-3.5" />
              </button>
              <button
                type="button"
                onClick={() => setMentorStudioMinimized(true)}
                title="Minimize"
                aria-label="Minimize AETHERIS assistant"
                className="p-1.5 rounded-lg text-slate-300 hover:text-white hover:bg-white/10"
              >
                <Minus className="w-3.5 h-3.5" />
              </button>
              <button
                type="button"
                onClick={() => {
                  setMentorStudioOpen(false);
                  setMentorStudioMinimized(false);
                }}
                title="Close"
                aria-label="Close AETHERIS assistant"
                className="p-1.5 rounded-lg text-slate-300 hover:text-rose-300 hover:bg-white/10"
              >
                <X className="w-3.5 h-3.5" />
              </button>
            </div>
          </div>

          <div className="flex-1 overflow-y-auto p-2">
            <MentorWorkspace compact workspaceContext={activeStudentView} />
          </div>
        </div>
      )}
    </>
  );
};
