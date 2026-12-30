import React, { useState } from 'react';
import { motion, AnimatePresence, useReducedMotion } from 'framer-motion';
import {
  ArrowRight,
  Award,
  CheckCircle2,
  Compass,
  FileCheck2,
  GraduationCap,
  LayoutDashboard,
  MessageCircle,
  MessageSquare,
  Mic,
  ShieldCheck,
  Sparkles,
  TrendingUp,
  Users,
  Volume2,
  ClipboardCheck,
} from 'lucide-react';
import { PublicNavbar } from './PublicNavbar';
import { PublicLink } from '../../context/RouterContext';
import { useApp } from '../../context/AppContext';
import { JOURNEY_STAGES, UNIVERSE_NODES } from '../auth/AuthUniverseStage';
import { AE_SPRING, AE_EASE } from '../ui/MotionPrimitives';

const PLATFORM_CAPABILITIES = [
  {
    id: 'skills',
    title: 'Skill Assessment',
    icon: Award,
    color: '#22D3EE',
    description:
      'Establish your starting skill profile through a guided onboarding assessment and receive tailored learning focus areas.',
  },
  {
    id: 'planning',
    title: 'Intelligent Project Planning',
    icon: Compass,
    color: '#818CF8',
    description:
      'Evaluate feasibility, refine your project scope, select suitable technologies, and structure realistic milestones.',
  },
  {
    id: 'mentor',
    title: 'AI Mentor Studio',
    icon: MessageSquare,
    color: '#A78BFA',
    description:
      'Work with a project-aware academic mentor using text or voice, guided check-ins, and structured action confirmations.',
  },
  {
    id: 'progress',
    title: 'Progress Tracking and Risk Assessment',
    icon: TrendingUp,
    color: '#10B981',
    description:
      'Track tasks, deadlines, and milestone progress while identifying schedule gaps, blockers, and technical risks early.',
  },
  {
    id: 'mentor_connect',
    title: 'Mentor Connect',
    icon: MessageCircle,
    color: '#38BDF8',
    description:
      'Communicate directly with assigned faculty advisors, share project documents, review feedback, and manage reminders.',
  },
  {
    id: 'documentation',
    title: 'Documentation Agent',
    icon: FileCheck2,
    color: '#F59E0B',
    description:
      'Generate structured academic reports and maintain organized project documentation aligned with your milestones.',
  },
];

const WORKFLOW_STEPS = [
  {
    step: '01',
    title: 'Create Account & Onboard',
    detail: 'Students start with a skill assessment; faculty and admins join using authorized invitations.',
  },
  {
    step: '02',
    title: 'Validate & Plan',
    detail: 'Run feasibility checks, define scope, choose a technology stack, and build your timeline.',
  },
  {
    step: '03',
    title: 'Build with AI Mentorship',
    detail: 'Track tasks, run daily or weekly check-ins, and review risk signals in Mentor Studio.',
  },
  {
    step: '04',
    title: 'Collaborate & Document',
    detail: 'Share deliverables with faculty via Mentor Connect and export academic documentation.',
  },
];

export const HomePage = () => {
  const { authUser } = useApp();
  const prefersReducedMotion = useReducedMotion();
  const [activeStageId, setActiveStageId] = useState('discover');
  const [activeNodeId, setActiveNodeId] = useState('skills');

  const activeStage = JOURNEY_STAGES.find((s) => s.id === activeStageId) || JOURNEY_STAGES[0];
  const activeNode = UNIVERSE_NODES.find((n) => n.id === activeNodeId) || UNIVERSE_NODES[0];
  const ActiveNodeIcon = activeNode.icon;

  const handleSelectStage = (stage) => {
    setActiveStageId(stage.id);
    setActiveNodeId(stage.linkedNode);
  };

  const handleSelectNode = (node) => {
    setActiveNodeId(node.id);
    setActiveStageId(node.stageId);
  };

  return (
    <div className="min-h-screen flex flex-col">
      <PublicNavbar activePath="/" authUser={authUser} />

      <main className="flex-1">
        {/* Hero Section */}
        <section className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 pt-12 pb-16 lg:pt-16 lg:pb-20">
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-10 lg:gap-12 items-center">
            {/* Left Copy */}
            <motion.div
              initial={prefersReducedMotion ? false : { opacity: 0, y: 12 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.35, ease: AE_EASE }}
              className="lg:col-span-7 space-y-5"
            >
              <div className="inline-flex items-center gap-2 px-3.5 py-1.5 rounded-full glass-pill text-[11px] font-mono-tabular text-[#00F2FE]">
                <Sparkles className="w-3.5 h-3.5" />
                <span>AI-Powered Project Management &amp; Mentorship</span>
              </div>

              <div className="space-y-2">
                <p className="text-xs sm:text-sm font-extrabold tracking-[0.22em] text-[#00F2FE] uppercase">
                  AETHERIS
                </p>
                <h1 className="text-4xl sm:text-5xl xl:text-[3.4rem] font-extrabold tracking-tight leading-[1.06] text-white">
                  Imagine. Plan.{' '}
                  <span className="bg-gradient-to-r from-[#22D3EE] via-[#818CF8] to-violet-400 bg-clip-text text-transparent">
                    Build. Achieve.
                  </span>
                </h1>
              </div>

              <p className="text-base sm:text-lg font-medium text-[#CBD5E1]">
                From your first idea to your final achievement.
              </p>

              <p className="text-sm text-[#94A3B8] max-w-2xl leading-relaxed">
                An intelligent academic workspace that helps students discover, plan, develop and
                complete their projects through personalized AI mentorship, intelligent project
                tracking and faculty collaboration.
              </p>

              {/* Primary CTAs */}
              <div className="flex flex-wrap items-center gap-3 pt-2">
                {authUser ? (
                  <PublicLink
                    to="/workspace"
                    className="px-6 py-3 rounded-xl text-sm font-bold btn-neon-cyan inline-flex items-center gap-2"
                  >
                    <LayoutDashboard className="w-4 h-4" />
                    <span>Open Workspace</span>
                    <ArrowRight className="w-4 h-4" />
                  </PublicLink>
                ) : (
                  <>
                    <PublicLink
                      to="/get-started"
                      className="px-6 py-3 rounded-xl text-sm font-bold btn-neon-cyan inline-flex items-center gap-2"
                    >
                      <span>Get Started</span>
                      <ArrowRight className="w-4 h-4" />
                    </PublicLink>
                    <PublicLink
                      to="/login"
                      className="px-6 py-3 rounded-xl text-sm font-semibold glass-panel hover:border-[#00F2FE]/45 text-white inline-flex items-center gap-2 transition-colors"
                    >
                      <span>Login</span>
                    </PublicLink>
                  </>
                )}
              </div>
            </motion.div>

            {/* Right Interactive AI Universe */}
            <motion.div
              initial={prefersReducedMotion ? false : { opacity: 0, scale: 0.96 }}
              animate={{ opacity: 1, scale: 1 }}
              transition={{ duration: 0.4, ease: AE_EASE }}
              className="lg:col-span-5 flex flex-col items-center gap-5"
            >
              <div className="relative w-[280px] h-[280px] sm:w-[330px] sm:h-[330px] flex items-center justify-center">
                <div className="absolute inset-4 rounded-full border border-indigo-400/20" />
                <div className="absolute inset-10 rounded-full border border-dashed border-[#22D3EE]/25 animate-orbit-slow motion-reduce:animate-none" />
                <div className="absolute inset-16 rounded-full border border-violet-400/20 animate-orbit-reverse motion-reduce:animate-none" />

                <svg
                  viewBox="0 0 320 320"
                  className="absolute inset-0 w-full h-full pointer-events-none"
                  aria-hidden="true"
                >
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

                <motion.div
                  animate={prefersReducedMotion ? undefined : { scale: [1, 1.045, 1] }}
                  transition={{ duration: 4.5, repeat: Infinity, ease: 'easeInOut' }}
                  className="relative w-24 h-24 rounded-full flex items-center justify-center p-1"
                  style={{
                    background: `radial-gradient(circle at 35% 30%, #FFFFFF 0%, ${activeNode.color} 40%, rgba(79,70,229,0.58) 74%, rgba(6,7,11,0.9) 100%)`,
                    boxShadow: `0 0 42px -4px ${activeNode.color}80, inset 0 2px 14px rgba(255,255,255,0.45)`,
                  }}
                >
                  <div className="w-[82px] h-[82px] rounded-full bg-[#090D1A]/85 backdrop-blur-md border border-white/25 flex flex-col items-center justify-center text-center ae-keep-white">
                    <Sparkles className="w-4 h-4 text-[#22D3EE] mb-0.5" />
                    <span className="text-[8.5px] font-mono-tabular font-bold tracking-widest text-white">
                      AETHERIS
                    </span>
                    <span className="text-[7.5px] font-mono-tabular text-sky-300">CORE</span>
                  </div>
                </motion.div>

                {UNIVERSE_NODES.map((node) => {
                  const NodeIcon = node.icon;
                  const isSelected = node.id === activeNodeId;
                  const rad = (node.angleDeg * Math.PI) / 180;
                  const left = `${50 + Math.cos(rad) * 39}%`;
                  const top = `${50 + Math.sin(rad) * 39}%`;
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
                      className={`absolute flex flex-col items-center gap-1 focus:outline-none focus:ring-2 focus:ring-[#22D3EE] rounded-2xl ${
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
                        className={`text-[9px] font-mono-tabular px-1.5 py-0.5 rounded-md whitespace-nowrap ${
                          isSelected
                            ? 'bg-[#202C42]/95 text-white border border-white/20 ae-keep-white'
                            : 'bg-white/[0.04] text-[#CBD5E1]'
                        }`}
                      >
                        {node.shortLabel}
                      </span>
                    </motion.button>
                  );
                })}
              </div>

              <div className="w-full max-w-sm glass-panel rounded-2xl p-4 border-white/[0.12]">
                <AnimatePresence mode="wait">
                  <motion.div
                    key={activeNode.id}
                    initial={prefersReducedMotion ? false : { opacity: 0, y: 4 }}
                    animate={{ opacity: 1, y: 0 }}
                    exit={prefersReducedMotion ? undefined : { opacity: 0, y: -4 }}
                    transition={{ duration: 0.16 }}
                    className="flex items-start gap-3"
                  >
                    <div
                      className="w-9 h-9 rounded-xl border flex items-center justify-center shrink-0"
                      style={{
                        backgroundColor: `${activeNode.color}20`,
                        borderColor: `${activeNode.color}50`,
                      }}
                    >
                      <ActiveNodeIcon className="w-4 h-4" style={{ color: activeNode.color }} />
                    </div>
                    <div className="min-w-0 space-y-0.5">
                      <span
                        className="text-[10px] font-mono-tabular uppercase tracking-wider font-semibold block"
                        style={{ color: activeNode.color }}
                      >
                        {activeNode.heading}
                      </span>
                      <h2 className="text-xs font-bold text-white">{activeNode.label}</h2>
                      <p className="text-[11px] text-[#94A3B8] leading-snug">{activeNode.summary}</p>
                    </div>
                  </motion.div>
                </AnimatePresence>
              </div>
            </motion.div>
          </div>
        </section>

        {/* Six Platform Capabilities */}
        <section
          aria-labelledby="capabilities-heading"
          className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-12 border-t border-white/[0.06]"
        >
          <div className="max-w-2xl mb-8 space-y-2">
            <span className="text-[11px] font-mono-tabular uppercase tracking-widest text-[#00F2FE]">
              Platform Capabilities
            </span>
            <h2
              id="capabilities-heading"
              className="text-2xl sm:text-3xl font-bold text-white tracking-tight"
            >
              Six Integrated Pillars for Academic Projects
            </h2>
            <p className="text-sm text-[#94A3B8]">
              Focused tools that guide a project from initial skill discovery to final documentation.
            </p>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
            {PLATFORM_CAPABILITIES.map((cap, idx) => {
              const CapIcon = cap.icon;
              return (
                <motion.article
                  key={cap.id}
                  initial={prefersReducedMotion ? false : { opacity: 0, y: 10 }}
                  animate={{ opacity: 1, y: 0 }}
                  transition={{ duration: 0.25, delay: idx * 0.04, ease: AE_EASE }}
                  className="glass-panel-interactive rounded-2xl p-5 space-y-3"
                >
                  <div
                    className="w-10 h-10 rounded-xl border flex items-center justify-center"
                    style={{
                      backgroundColor: `${cap.color}1A`,
                      borderColor: `${cap.color}4D`,
                    }}
                  >
                    <CapIcon className="w-5 h-5" style={{ color: cap.color }} strokeWidth={1.8} />
                  </div>
                  <h3 className="text-sm font-bold text-white">{cap.title}</h3>
                  <p className="text-xs text-[#94A3B8] leading-relaxed">{cap.description}</p>
                </motion.article>
              );
            })}
          </div>
        </section>

        {/* Interactive Academic Journey */}
        <section
          aria-labelledby="journey-heading"
          className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-12 border-t border-white/[0.06]"
        >
          <div className="glass-panel rounded-3xl p-6 sm:p-8 space-y-6">
            <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-3">
              <div className="space-y-1.5">
                <span className="text-[11px] font-mono-tabular uppercase tracking-widest text-[#22D3EE]">
                  Academic Journey
                </span>
                <h2
                  id="journey-heading"
                  className="text-xl sm:text-2xl font-bold text-white tracking-tight"
                >
                  Discover → Evaluate → Plan → Build → Achieve
                </h2>
              </div>
              <span className="text-xs font-mono-tabular text-[#94A3B8]">
                Select a stage to explore
              </span>
            </div>

            <div className="grid grid-cols-2 sm:grid-cols-5 gap-2.5">
              {JOURNEY_STAGES.map((stage, idx) => {
                const SIcon = stage.icon;
                const isCurrent = stage.id === activeStageId;
                return (
                  <button
                    key={stage.id}
                    type="button"
                    onClick={() => handleSelectStage(stage)}
                    aria-pressed={isCurrent}
                    className={`p-3.5 rounded-2xl border text-left transition-all focus:outline-none focus:ring-2 focus:ring-[#22D3EE] ${
                      isCurrent
                        ? 'bg-[#22D3EE]/12 border-[#22D3EE]/55 shadow-sm'
                        : 'bg-white/[0.03] border-white/[0.08] hover:bg-white/[0.06]'
                    }`}
                  >
                    <div className="flex items-center justify-between mb-2">
                      <SIcon
                        className={`w-4 h-4 ${isCurrent ? 'text-[#22D3EE]' : 'text-[#94A3B8]'}`}
                      />
                      <span className="text-[10px] font-mono-tabular text-[#64748B]">
                        0{idx + 1}
                      </span>
                    </div>
                    <span className={`text-xs font-bold block ${isCurrent ? 'text-white' : 'text-[#CBD5E1]'}`}>
                      {stage.label}
                    </span>
                  </button>
                );
              })}
            </div>

            <AnimatePresence mode="wait">
              <motion.div
                key={activeStage.id}
                initial={prefersReducedMotion ? false : { opacity: 0, y: 4 }}
                animate={{ opacity: 1, y: 0 }}
                exit={prefersReducedMotion ? undefined : { opacity: 0, y: -4 }}
                transition={{ duration: 0.16 }}
                data-testid="home-journey-detail"
                className="p-4 rounded-2xl bg-white/[0.03] border border-white/[0.08] flex flex-col sm:flex-row sm:items-center justify-between gap-3"
              >
                <p className="text-sm text-[#CBD5E1]">
                  <strong className="text-white">{activeStage.label}:</strong> {activeStage.detail}
                </p>
                <span className="text-[11px] font-mono-tabular text-[#22D3EE] shrink-0">
                  {activeNode.label}
                </span>
              </motion.div>
            </AnimatePresence>
          </div>
        </section>

        {/* AI Mentor Studio & Collaboration Split */}
        <section className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-12 border-t border-white/[0.06]">
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            {/* AI Mentor Studio Intro */}
            <div className="glass-panel rounded-3xl p-6 sm:p-8 space-y-4">
              <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-violet-500/12 border border-violet-400/30 text-[11px] font-mono-tabular text-violet-300">
                <MessageSquare className="w-3.5 h-3.5" />
                <span>AI Mentor Studio</span>
              </div>
              <h2 className="text-xl sm:text-2xl font-bold text-white tracking-tight">
                Context-Aware Guidance by Text or Voice
              </h2>
              <p className="text-xs sm:text-sm text-[#94A3B8] leading-relaxed">
                Ask questions grounded in your project milestones, run structured daily and weekly
                check-ins, and review every proposed action before anything changes in your workspace.
              </p>
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5 pt-1">
                <div className="p-3 rounded-xl bg-white/[0.03] border border-white/[0.08] space-y-1">
                  <Mic className="w-4 h-4 text-[#22D3EE]" />
                  <p className="text-xs font-semibold text-white">Voice Input</p>
                  <p className="text-[11px] text-[#94A3B8]">Speak naturally and edit before sending.</p>
                </div>
                <div className="p-3 rounded-xl bg-white/[0.03] border border-white/[0.08] space-y-1">
                  <Volume2 className="w-4 h-4 text-violet-400" />
                  <p className="text-xs font-semibold text-white">Spoken Replies</p>
                  <p className="text-[11px] text-[#94A3B8]">Switch between text, voice, or both.</p>
                </div>
                <div className="p-3 rounded-xl bg-white/[0.03] border border-white/[0.08] space-y-1">
                  <ClipboardCheck className="w-4 h-4 text-emerald-400" />
                  <p className="text-xs font-semibold text-white">Guided Check-ins</p>
                  <p className="text-[11px] text-[#94A3B8]">Stay aligned with daily and weekly reviews.</p>
                </div>
              </div>
            </div>

            {/* Student & Faculty Collaboration Intro */}
            <div className="glass-panel rounded-3xl p-6 sm:p-8 space-y-4">
              <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-sky-500/12 border border-sky-400/30 text-[11px] font-mono-tabular text-sky-300">
                <Users className="w-3.5 h-3.5" />
                <span>Collaboration &amp; Roles</span>
              </div>
              <h2 className="text-xl sm:text-2xl font-bold text-white tracking-tight">
                Built for Students, Faculty &amp; Administrators
              </h2>
              <p className="text-xs sm:text-sm text-[#94A3B8] leading-relaxed">
                Keep student work connected with real faculty oversight through role-verified
                sessions, document sharing, feedback threads, and structured summaries.
              </p>
              <div className="space-y-2.5 pt-1">
                <div className="p-3 rounded-xl bg-white/[0.03] border border-white/[0.08] flex items-start gap-3">
                  <GraduationCap className="w-4 h-4 text-[#22D3EE] shrink-0 mt-0.5" />
                  <div>
                    <p className="text-xs font-bold text-white">Students</p>
                    <p className="text-[11px] text-[#94A3B8]">
                      Open signup with guided skill onboarding, planning agents, task tracking, and Mentor Connect.
                    </p>
                  </div>
                </div>
                <div className="p-3 rounded-xl bg-white/[0.03] border border-white/[0.08] flex items-start gap-3">
                  <Users className="w-4 h-4 text-amber-400 shrink-0 mt-0.5" />
                  <div>
                    <p className="text-xs font-bold text-white">Faculty Advisors</p>
                    <p className="text-[11px] text-[#94A3B8]">
                      Invite-verified access to mentor summaries, milestone approvals, and direct student messaging.
                    </p>
                  </div>
                </div>
                <div className="p-3 rounded-xl bg-white/[0.03] border border-white/[0.08] flex items-start gap-3">
                  <ShieldCheck className="w-4 h-4 text-indigo-400 shrink-0 mt-0.5" />
                  <div>
                    <p className="text-xs font-bold text-white">Administrators</p>
                    <p className="text-[11px] text-[#94A3B8]">
                      Manage privileged invitations, faculty-to-project assignments, and role governance.
                    </p>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </section>

        {/* Short Workflow Section */}
        <section
          aria-labelledby="workflow-heading"
          className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-12 border-t border-white/[0.06]"
        >
          <div className="max-w-xl mb-6 space-y-1.5">
            <span className="text-[11px] font-mono-tabular uppercase tracking-widest text-emerald-400">
              Platform Workflow
            </span>
            <h2
              id="workflow-heading"
              className="text-xl sm:text-2xl font-bold text-white tracking-tight"
            >
              How AETHERIS Works
            </h2>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3.5">
            {WORKFLOW_STEPS.map((item) => (
              <div
                key={item.step}
                className="glass-panel rounded-2xl p-4 space-y-2"
              >
                <div className="flex items-center justify-between">
                  <span className="text-xs font-mono-tabular font-bold text-[#00F2FE]">
                    {item.step}
                  </span>
                  <CheckCircle2 className="w-3.5 h-3.5 text-emerald-400/80" />
                </div>
                <h3 className="text-xs font-bold text-white">{item.title}</h3>
                <p className="text-[11px] text-[#94A3B8] leading-relaxed">{item.detail}</p>
              </div>
            ))}
          </div>
        </section>

        {/* Bottom CTA */}
        <section className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 pt-6 pb-16">
          <div className="glass-panel rounded-3xl p-8 sm:p-10 text-center space-y-4 border border-[#00F2FE]/20">
            <h2 className="text-2xl sm:text-3xl font-bold text-white tracking-tight">
              Ready to Start Your Next Academic Project?
            </h2>
            <p className="text-sm text-[#94A3B8] max-w-xl mx-auto">
              Sign in to continue your active workspace or create an account to begin your onboarding.
            </p>
            <div className="flex flex-wrap items-center justify-center gap-3 pt-2">
              {authUser ? (
                <PublicLink
                  to="/workspace"
                  className="px-6 py-3 rounded-xl text-sm font-bold btn-neon-cyan inline-flex items-center gap-2"
                >
                  <LayoutDashboard className="w-4 h-4" />
                  <span>Go to Workspace</span>
                </PublicLink>
              ) : (
                <>
                  <PublicLink
                    to="/get-started"
                    className="px-6 py-3 rounded-xl text-sm font-bold btn-neon-cyan inline-flex items-center gap-2"
                  >
                    <span>Get Started</span>
                    <ArrowRight className="w-4 h-4" />
                  </PublicLink>
                  <PublicLink
                    to="/login"
                    className="px-6 py-3 rounded-xl text-sm font-semibold glass-panel hover:border-[#00F2FE]/45 text-white transition-colors"
                  >
                    Login
                  </PublicLink>
                </>
              )}
            </div>
          </div>
        </section>
      </main>

      {/* Footer */}
      <footer className="border-t border-white/[0.08] py-6 px-4 sm:px-6 lg:px-8">
        <div className="max-w-7xl mx-auto flex flex-col sm:flex-row items-center justify-between gap-2 text-[11px] font-mono-tabular text-[#94A3B8]">
          <span>AETHERIS • AI-Powered Project Management &amp; Mentorship</span>
          <span>Imagine. Plan. Build. Achieve.</span>
        </div>
      </footer>
    </div>
  );
};
