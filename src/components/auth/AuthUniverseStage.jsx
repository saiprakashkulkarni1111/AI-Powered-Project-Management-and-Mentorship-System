import React, { useState, useRef } from 'react';
import { motion, AnimatePresence, useMotionValue, useSpring, useTransform, useReducedMotion } from 'framer-motion';
import {
  Award,
  Compass,
  MessageSquare,
  TrendingUp,
  MessageCircle,
  FileCheck2,
  Sparkles,
  Search,
  ShieldCheck,
  CalendarDays,
  Hammer,
  Trophy,
} from 'lucide-react';
import { AE_SPRING } from '../ui/MotionPrimitives';

export const UNIVERSE_NODES = [
  {
    id: 'skills',
    heading: 'Discover Your Potential',
    label: 'Skill Assessment',
    shortLabel: 'Skills',
    icon: Award,
    angleDeg: -90,
    color: '#22D3EE',
    summary: 'Identify your strengths and receive personalized learning recommendations.',
    stageId: 'discover',
    previewType: 'skills',
  },
  {
    id: 'planning',
    heading: 'Turn Ideas Into Reality',
    label: 'Intelligent Project Planning',
    shortLabel: 'Planning',
    icon: Compass,
    angleDeg: -30,
    color: '#818CF8',
    summary: 'Evaluate feasibility, define your scope and choose the right technologies.',
    stageId: 'evaluate',
    previewType: 'roadmap',
  },
  {
    id: 'mentor',
    heading: 'Your Intelligent AI Mentor',
    label: 'AETHERIS Mentor Studio',
    shortLabel: 'AI Mentor',
    icon: MessageSquare,
    angleDeg: 30,
    color: '#A78BFA',
    summary: 'Receive personalized academic guidance through text and voice.',
    stageId: 'build',
    previewType: 'chat',
  },
  {
    id: 'progress',
    heading: 'Make Every Milestone Count',
    label: 'Progress Tracking',
    shortLabel: 'Progress',
    icon: TrendingUp,
    angleDeg: 90,
    color: '#10B981',
    summary: 'Monitor tasks, deadlines, milestones and project risks.',
    stageId: 'build',
    previewType: 'ring',
  },
  {
    id: 'mentor_connect',
    heading: 'Connect Beyond the Classroom',
    label: 'Mentor Connect',
    shortLabel: 'Connect',
    icon: MessageCircle,
    angleDeg: 150,
    color: '#38BDF8',
    summary: 'Collaborate with faculty, share documents and receive feedback.',
    stageId: 'achieve',
    previewType: 'review',
  },
  {
    id: 'documentation',
    heading: 'Document Your Achievements',
    label: 'Documentation Agent',
    shortLabel: 'Docs',
    icon: FileCheck2,
    angleDeg: 210,
    color: '#F59E0B',
    summary: 'Generate academic reports and manage project documents.',
    stageId: 'achieve',
    previewType: 'doc',
  },
];

export const JOURNEY_STAGES = [
  {
    id: 'discover',
    label: 'Discover',
    icon: Search,
    detail: 'Assess your skills and explore academic project ideas.',
    linkedNode: 'skills',
  },
  {
    id: 'evaluate',
    label: 'Evaluate',
    icon: ShieldCheck,
    detail: 'Analyze feasibility and define a realistic project scope.',
    linkedNode: 'planning',
  },
  {
    id: 'plan',
    label: 'Plan',
    icon: CalendarDays,
    detail: 'Select technologies and organize milestones and timelines.',
    linkedNode: 'planning',
  },
  {
    id: 'build',
    label: 'Build',
    icon: Hammer,
    detail: 'Manage tasks, monitor progress, identify risks and receive mentorship.',
    linkedNode: 'progress',
  },
  {
    id: 'achieve',
    label: 'Achieve',
    icon: Trophy,
    detail: 'Generate academic reports, collaborate with faculty and complete your project.',
    linkedNode: 'mentor_connect',
  },
];

export const ROLE_INTROS = {
  student: {
    heading: 'Learn, Build and Achieve.',
    description: 'Plan academic projects, receive AI guidance, track progress and collaborate with faculty.',
    color: '#22D3EE',
  },
  faculty: {
    heading: 'Guide, Monitor and Inspire.',
    description: 'Monitor student projects, review academic work and provide meaningful guidance.',
    color: '#F59E0B',
  },
  admin: {
    heading: 'Manage, Coordinate and Empower.',
    description: 'Manage academic assignments, authorized access and platform operations.',
    color: '#818CF8',
  },
};

/** Miniature illustrative previews (decorative storytelling only — zero fake live stats) */
const FeatureMiniPreview = ({ type, color }) => {
  if (type === 'skills') {
    return (
      <div className="w-24 shrink-0 flex flex-col gap-1.5 pt-1" aria-hidden="true">
        {[82, 58, 70].map((w, i) => (
          <div key={i} className="h-1.5 w-full rounded-full bg-white/[0.08] overflow-hidden">
            <motion.div
              initial={{ width: 0 }}
              animate={{ width: `${w}%` }}
              transition={{ duration: 0.45, delay: i * 0.08 }}
              className="h-full rounded-full"
              style={{ backgroundColor: color }}
            />
          </div>
        ))}
        <span className="text-[8px] font-mono-tabular text-[#94A3B8] text-right">Skill map</span>
      </div>
    );
  }
  if (type === 'roadmap') {
    return (
      <div className="w-24 shrink-0 flex flex-col items-center justify-center gap-1 pt-1" aria-hidden="true">
        <div className="flex items-center gap-1">
          {[0, 1, 2, 3].map((dot) => (
            <React.Fragment key={dot}>
              <span
                className="w-2.5 h-2.5 rounded-full border border-white/30"
                style={{ backgroundColor: dot <= 2 ? color : 'transparent' }}
              />
              {dot < 3 && <span className="w-2.5 h-[1.5px] bg-white/25" />}
            </React.Fragment>
          ))}
        </div>
        <span className="text-[8px] font-mono-tabular text-[#94A3B8]">Idea → Stack</span>
      </div>
    );
  }
  if (type === 'chat') {
    return (
      <div className="w-24 shrink-0 flex flex-col gap-1 pt-0.5" aria-hidden="true">
        <div className="self-end w-14 h-3 rounded-lg bg-white/15" />
        <div className="self-start w-16 h-3.5 rounded-lg" style={{ backgroundColor: `${color}55` }} />
        <div className="self-start w-10 h-2.5 rounded-lg" style={{ backgroundColor: `${color}35` }} />
      </div>
    );
  }
  if (type === 'ring') {
    return (
      <div className="w-14 shrink-0 flex flex-col items-center justify-center" aria-hidden="true">
        <svg viewBox="0 0 36 36" className="w-11 h-11 -rotate-90">
          <circle cx="18" cy="18" r="14" stroke="rgba(255,255,255,0.12)" strokeWidth="3.5" fill="none" />
          <motion.circle
            cx="18"
            cy="18"
            r="14"
            stroke={color}
            strokeWidth="3.5"
            strokeLinecap="round"
            fill="none"
            strokeDasharray={88}
            initial={{ strokeDashoffset: 88 }}
            animate={{ strokeDashoffset: 26 }}
            transition={{ duration: 0.6 }}
          />
        </svg>
      </div>
    );
  }
  if (type === 'review') {
    return (
      <div className="w-24 shrink-0 p-1.5 rounded-lg bg-white/[0.05] border border-white/[0.1] space-y-1" aria-hidden="true">
        <div className="h-1.5 w-12 rounded bg-white/25" />
        <div className="h-1 w-16 rounded bg-white/15" />
        <div className="flex items-center gap-1 pt-0.5">
          <span className="w-2 h-2 rounded-full bg-emerald-400" />
          <span className="text-[7px] font-mono-tabular text-[#94A3B8]">Reviewed</span>
        </div>
      </div>
    );
  }
  return (
    <div className="w-20 shrink-0 p-1.5 rounded-lg bg-white/[0.05] border border-white/[0.1] space-y-1" aria-hidden="true">
      <div className="h-2 w-8 rounded" style={{ backgroundColor: `${color}70` }} />
      <div className="h-1 w-full rounded bg-white/20" />
      <div className="h-1 w-4/5 rounded bg-white/15" />
      <div className="h-1 w-3/5 rounded bg-white/15" />
    </div>
  );
};

export const AuthUniverseStage = ({ activeRole = 'student' }) => {
  const prefersReducedMotion = useReducedMotion();
  const stageRef = useRef(null);
  const [activeNodeId, setActiveNodeId] = useState('skills');
  const [activeStageId, setActiveStageId] = useState('discover');

  const pointerX = useMotionValue(0);
  const pointerY = useMotionValue(0);
  const smoothX = useSpring(pointerX, { stiffness: 120, damping: 20 });
  const smoothY = useSpring(pointerY, { stiffness: 120, damping: 20 });
  const rotateY = useTransform(smoothX, [-1, 1], [-7, 7]);
  const rotateX = useTransform(smoothY, [-1, 1], [5, -5]);
  const floatOffsetX = useTransform(smoothX, [-1, 1], [-8, 8]);
  const floatOffsetY = useTransform(smoothY, [-1, 1], [-6, 6]);

  const activeNode = UNIVERSE_NODES.find((n) => n.id === activeNodeId) || UNIVERSE_NODES[0];
  const activeStage = JOURNEY_STAGES.find((s) => s.id === activeStageId) || JOURNEY_STAGES[0];
  const roleIntro = ROLE_INTROS[activeRole] || ROLE_INTROS.student;
  const ActiveIcon = activeNode.icon;

  const handlePointerMove = (e) => {
    if (prefersReducedMotion || !stageRef.current) return;
    const rect = stageRef.current.getBoundingClientRect();
    const nx = ((e.clientX - rect.left) / rect.width) * 2 - 1;
    const ny = ((e.clientY - rect.top) / rect.height) * 2 - 1;
    pointerX.set(Math.max(-1, Math.min(1, nx)));
    pointerY.set(Math.max(-1, Math.min(1, ny)));
  };

  const handlePointerLeave = () => {
    pointerX.set(0);
    pointerY.set(0);
  };

  const handleSelectNode = (node) => {
    setActiveNodeId(node.id);
    setActiveStageId(node.stageId);
  };

  const handleSelectStage = (stage) => {
    setActiveStageId(stage.id);
    setActiveNodeId(stage.linkedNode);
  };

  return (
    <div
      ref={stageRef}
      onPointerMove={handlePointerMove}
      onPointerLeave={handlePointerLeave}
      className="flex flex-col justify-between space-y-5 select-none"
      data-testid="auth-universe-stage"
    >
      {/* Hero Brand Narrative */}
      <div className="space-y-2.5">
        <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full glass-pill text-[11px] font-mono-tabular text-[#00F2FE]">
          <Sparkles className="w-3.5 h-3.5" />
          <span>AI-Powered Project Management &amp; Mentorship</span>
        </div>

        <h1 className="text-3xl sm:text-4xl xl:text-[2.6rem] font-extrabold tracking-tight leading-[1.08] text-white">
          Imagine. Plan.{' '}
          <span className="bg-gradient-to-r from-[#22D3EE] via-[#818CF8] to-violet-400 bg-clip-text text-transparent">
            Build. Achieve.
          </span>
        </h1>

        <p className="text-sm font-medium text-[#CBD5E1]">
          From your first idea to your final achievement.
        </p>

        <p className="text-xs text-[#94A3B8] max-w-xl leading-relaxed">
          An intelligent academic workspace that helps you discover, plan, develop and complete your
          projects through personalized AI mentorship, intelligent project tracking and faculty
          collaboration.
        </p>

        {/* Compact Role-Based Intro */}
        <AnimatePresence mode="wait">
          <motion.div
            key={activeRole}
            initial={prefersReducedMotion ? false : { opacity: 0, y: 4 }}
            animate={{ opacity: 1, y: 0 }}
            exit={prefersReducedMotion ? undefined : { opacity: 0, y: -4 }}
            transition={{ duration: 0.18 }}
            data-testid="role-intro-banner"
            className="inline-flex items-center gap-2.5 px-3 py-2 rounded-xl bg-white/[0.04] border border-white/[0.09] text-xs max-w-xl"
          >
            <span
              className="w-2 h-2 rounded-full shrink-0"
              style={{ backgroundColor: roleIntro.color }}
            />
            <span className="text-[#CBD5E1] leading-snug">
              <strong className="text-white">{roleIntro.heading}</strong>{' '}
              {roleIntro.description}
            </span>
          </motion.div>
        </AnimatePresence>
      </div>

      {/* Central Interactive AI Universe */}
      <div className="relative flex flex-col items-center justify-center pt-2 pb-1" style={{ perspective: 900 }}>
        <motion.div
          style={prefersReducedMotion ? undefined : { rotateX, rotateY, transformStyle: 'preserve-3d' }}
          className="relative w-[278px] h-[278px] sm:w-[320px] sm:h-[320px] mb-7 sm:mb-9 flex items-center justify-center"
        >
          <div className="absolute inset-4 rounded-full border border-indigo-400/20" />
          <div className="absolute inset-9 rounded-full border border-dashed border-[#22D3EE]/25 animate-orbit-slow motion-reduce:animate-none" />
          <div className="absolute inset-16 rounded-full border border-violet-400/20 animate-orbit-reverse motion-reduce:animate-none" />

          {/* Radial SVG tethers */}
          <svg viewBox="0 0 320 320" className="absolute inset-0 w-full h-full pointer-events-none" aria-hidden="true">
            {UNIVERSE_NODES.map((node) => {
              const rad = (node.angleDeg * Math.PI) / 180;
              const r = 124;
              const x2 = 160 + Math.cos(rad) * r;
              const y2 = 160 + Math.sin(rad) * r;
              const isSelected = node.id === activeNodeId;
              return (
                <line
                  key={node.id}
                  x1="160"
                  y1="160"
                  x2={x2}
                  y2={y2}
                  stroke={isSelected ? node.color : 'rgba(148,163,184,0.18)'}
                  strokeWidth={isSelected ? 2 : 1}
                  strokeDasharray={isSelected ? '0' : '3 4'}
                  className="transition-all duration-300"
                />
              );
            })}
          </svg>

          {/* Animated AI Core */}
          <motion.div
            animate={prefersReducedMotion ? undefined : { scale: [1, 1.045, 1] }}
            transition={{ duration: 4.5, repeat: Infinity, ease: 'easeInOut' }}
            className="relative w-[88px] h-[88px] sm:w-24 sm:h-24 rounded-full flex items-center justify-center p-1"
            style={{
              background: `radial-gradient(circle at 35% 30%, #FFFFFF 0%, ${activeNode.color} 40%, rgba(79,70,229,0.58) 74%, rgba(6,7,11,0.9) 100%)`,
              boxShadow: `0 0 40px -4px ${activeNode.color}80, inset 0 2px 14px rgba(255,255,255,0.45)`,
            }}
          >
            <div className="w-[76px] h-[76px] sm:w-[82px] sm:h-[82px] rounded-full bg-[#090D1A]/85 backdrop-blur-md border border-white/25 flex flex-col items-center justify-center text-center ae-keep-white">
              <Sparkles className="w-4 h-4 text-[#22D3EE] mb-0.5" />
              <span className="text-[8.5px] font-mono-tabular font-bold tracking-widest text-white">
                AETHERIS
              </span>
              <span className="text-[7.5px] font-mono-tabular text-sky-300">CORE</span>
            </div>
          </motion.div>

          {/* Six Orbiting Platform Feature Nodes */}
          {UNIVERSE_NODES.map((node) => {
            const NodeIcon = node.icon;
            const isSelected = node.id === activeNodeId;
            const rad = (node.angleDeg * Math.PI) / 180;
            const radiusPct = 39;
            const left = `${50 + Math.cos(rad) * radiusPct}%`;
            const top = `${50 + Math.sin(rad) * radiusPct}%`;

            return (
              <motion.button
                key={node.id}
                type="button"
                onClick={() => handleSelectNode(node)}
                aria-label={`Inspect ${node.label}`}
                aria-pressed={isSelected}
                whileHover={prefersReducedMotion ? undefined : { scale: 1.09 }}
                whileTap={prefersReducedMotion ? undefined : { scale: 0.96 }}
                transition={AE_SPRING}
                style={{ left, top, x: '-50%', y: '-50%' }}
                className={`absolute flex flex-col items-center gap-1 focus:outline-none focus:ring-2 focus:ring-[#22D3EE] rounded-2xl group ${
                  isSelected ? 'z-20' : 'z-10'
                }`}
              >
                <span
                  className={`w-10 h-10 sm:w-11 sm:h-11 rounded-2xl border backdrop-blur-md flex items-center justify-center transition-all shadow-lg ${
                    isSelected
                      ? 'scale-110 ring-2 ring-white/40 bg-[#202C42]/95 border-white/40 ae-keep-white'
                      : 'glass-panel hover:border-[#22D3EE]/50'
                  }`}
                  style={isSelected ? { boxShadow: `0 0 20px -2px ${node.color}` } : undefined}
                >
                  <NodeIcon className="w-4 h-4" style={{ color: node.color }} strokeWidth={1.8} />
                </span>
                <span
                  className={`text-[9px] font-mono-tabular px-1.5 py-0.5 rounded-md whitespace-nowrap transition-colors ${
                    isSelected
                      ? 'bg-[#202C42]/95 text-white border border-white/20 ae-keep-white'
                      : 'bg-white/[0.04] text-[#CBD5E1] group-hover:text-white'
                  }`}
                >
                  {node.shortLabel}
                </span>
              </motion.button>
            );
          })}
        </motion.div>

        {/* Single Active Feature Description Card with Miniature Visual Preview */}
        <motion.div
          style={prefersReducedMotion ? undefined : { x: floatOffsetX, y: floatOffsetY }}
          className="w-full max-w-lg glass-panel rounded-2xl p-4 border-white/[0.12]"
          data-testid="feature-detail-card"
        >
          <AnimatePresence mode="wait">
            <motion.div
              key={activeNode.id}
              initial={prefersReducedMotion ? false : { opacity: 0, y: 6 }}
              animate={{ opacity: 1, y: 0 }}
              exit={prefersReducedMotion ? undefined : { opacity: 0, y: -6 }}
              transition={{ duration: 0.18 }}
              className="flex items-center gap-3.5"
            >
              <div
                className="w-10 h-10 rounded-xl border flex items-center justify-center shrink-0"
                style={{
                  backgroundColor: `${activeNode.color}20`,
                  borderColor: `${activeNode.color}50`,
                }}
              >
                <ActiveIcon className="w-5 h-5" style={{ color: activeNode.color }} />
              </div>

              <div className="min-w-0 flex-1 space-y-0.5">
                <span
                  className="text-[10px] font-mono-tabular uppercase tracking-wider font-semibold block"
                  style={{ color: activeNode.color }}
                >
                  {activeNode.heading}
                </span>
                <h3 className="text-xs font-bold text-white truncate">{activeNode.label}</h3>
                <p className="text-[11px] text-[#94A3B8] leading-snug">{activeNode.summary}</p>
              </div>

              <div className="hidden sm:block">
                <FeatureMiniPreview type={activeNode.previewType} color={activeNode.color} />
              </div>
            </motion.div>
          </AnimatePresence>
        </motion.div>
      </div>

      {/* 5-Stage Compact Interactive Academic Journey (Discover → Evaluate → Plan → Build → Achieve) */}
      <div className="space-y-2">
        <div className="flex items-center justify-between text-[11px] font-mono-tabular text-[#94A3B8]">
          <span>Interactive Academic Journey</span>
          <span className="text-[#22D3EE]">{activeStage.label}</span>
        </div>

        <div className="grid grid-cols-5 gap-1.5 sm:gap-2">
          {JOURNEY_STAGES.map((stage, idx) => {
            const SIcon = stage.icon;
            const isCurrent = stage.id === activeStageId;
            return (
              <button
                key={stage.id}
                type="button"
                onClick={() => handleSelectStage(stage)}
                aria-pressed={isCurrent}
                className={`p-2 rounded-xl border text-center transition-all focus:outline-none focus:ring-2 focus:ring-[#22D3EE] ${
                  isCurrent
                    ? 'bg-[#22D3EE]/12 border-[#22D3EE]/55 shadow-sm'
                    : 'bg-white/[0.03] border-white/[0.08] hover:bg-white/[0.06]'
                }`}
              >
                <SIcon
                  className={`w-3.5 h-3.5 mx-auto mb-1 ${isCurrent ? 'text-[#22D3EE]' : 'text-[#94A3B8]'}`}
                />
                <span className={`text-[10px] sm:text-[11px] font-bold block truncate ${isCurrent ? 'text-white' : 'text-[#CBD5E1]'}`}>
                  {stage.label}
                </span>
                <span className="hidden sm:block text-[8px] font-mono-tabular text-[#64748B]">
                  0{idx + 1}
                </span>
              </button>
            );
          })}
        </div>

        <AnimatePresence mode="wait">
          <motion.p
            key={activeStage.id}
            initial={prefersReducedMotion ? false : { opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={prefersReducedMotion ? undefined : { opacity: 0 }}
            transition={{ duration: 0.15 }}
            className="text-[11px] text-[#94A3B8] pl-0.5"
            data-testid="journey-stage-detail"
          >
            <strong className="text-white">{activeStage.label}:</strong> {activeStage.detail}
          </motion.p>
        </AnimatePresence>
      </div>
    </div>
  );
};
