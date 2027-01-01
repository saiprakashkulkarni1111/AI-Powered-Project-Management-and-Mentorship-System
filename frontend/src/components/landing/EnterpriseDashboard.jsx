import React, { useEffect, useState } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import {
  Activity,
  AlertTriangle,
  ArrowRight,
  Award,
  Bot,
  CalendarRange,
  CheckCircle2,
  Cpu,
  Database,
  FileDown,
  FileText,
  GraduationCap,
  KeyRound,
  Layers,
  Lock,
  MessageSquare,
  Mic,
  Play,
  RotateCcw,
  Scale,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
  Target,
  Terminal,
  Users,
  Zap
} from 'lucide-react';
import { Badge } from '../common/Badge';

const fadeUp = {
  initial: { opacity: 0, y: 18 },
  whileInView: { opacity: 1, y: 0 },
  viewport: { once: true, amount: 0.15 },
  transition: { duration: 0.42, ease: 'easeOut' }
};

/* -------------------------------------------------------------------------- */
/*  Data anchored to the Institutional Deployment Brief & live platform       */
/* -------------------------------------------------------------------------- */

const capabilities = [
  {
    icon: Bot,
    title: 'Multi-Agent Blueprint Engine',
    description:
      'Turn any rough student idea into a feasibility score, scope boundary, tech stack rationale, week-wise milestones, and risk register.',
    accent: 'text-[#FF8533]',
    iconBg: 'border-[#FF6B00]/30 bg-[#FF6B00]/10',
    badge: 'Solar AI',
    badgeVariant: 'amber',
    span: 'lg:col-span-6'
  },
  {
    icon: Layers,
    title: 'Role-Based Institutional Workspaces',
    description:
      'Isolated portals for Students, Faculty / Mentors, and Administrators—each tailored to execution, oversight, or governance.',
    accent: 'text-[#00F2FE]',
    iconBg: 'border-[#00F2FE]/30 bg-[#00F2FE]/10',
    badge: '3 Portals',
    badgeVariant: 'cyan',
    span: 'lg:col-span-6'
  },
  {
    icon: FileDown,
    title: 'On-Demand Documentation & PDF Studio',
    description:
      'Generate Synopsis, Methodology, and Progress Reports grounded in live milestones and check-ins. Export to Markdown or formatted A4 PDF.',
    accent: 'text-[#10B981]',
    iconBg: 'border-[#10B981]/30 bg-[#10B981]/10',
    badge: 'PDF & .md',
    badgeVariant: 'green',
    span: 'lg:col-span-4'
  },
  {
    icon: Mic,
    title: 'Voice Mentorship & Auto-Replanning',
    description:
      'Record weekly updates with automatic backend transcription and spoken mentor replies. Delays trigger smart replanning while preserving completed work.',
    accent: 'text-[#14B8A6]',
    iconBg: 'border-[#14B8A6]/30 bg-[#14B8A6]/10',
    badge: 'Voice AI',
    badgeVariant: 'teal',
    span: 'lg:col-span-4'
  },
  {
    icon: Award,
    title: 'AI Skill Assessment Engine',
    description:
      'Generate adaptive 10-question MCQs per skill (up to 5 skills) with server-side grading and persisted student performance history.',
    accent: 'text-[#60A5FA]',
    iconBg: 'border-[#3B82F6]/30 bg-[#3B82F6]/10',
    badge: 'MCQ Studio',
    badgeVariant: 'p2',
    span: 'lg:col-span-4'
  },
  {
    icon: Zap,
    title: 'Token Telemetry & Faculty Oversight',
    description:
      'Monitor per-project and aggregate AI token consumption alongside student academic profiles, USN, skills, interests, and privacy-scoped resumes.',
    accent: 'text-[#FF4D9D]',
    iconBg: 'border-[#FF007F]/30 bg-[#FF007F]/10',
    badge: 'Live Sync',
    badgeVariant: 'coral',
    span: 'lg:col-span-12'
  }
];

const traditionalVsAi = [
  {
    step: '01',
    area: 'Initial Planning',
    traditional: 'Months of iterative back-and-forth over vague proposals.',
    ai: 'Instant, autonomous blueprint generation from 2–3 lines of an idea.',
    icon: Target
  },
  {
    step: '02',
    area: 'Guidance',
    traditional: 'Sporadic, brief weekly meetings leaving blockers unresolved.',
    ai: '24/7 personalized conversational & voice AI mentoring.',
    icon: MessageSquare
  },
  {
    step: '03',
    area: 'Faculty Role',
    traditional: 'Stressed micromanager tracking spreadsheets and timelines.',
    ai: 'Strategic academic advisor focusing on high-level outcomes.',
    icon: Users
  },
  {
    step: '04',
    area: 'Documentation',
    traditional: 'Rushed and incomplete synopsis and reports at the deadline.',
    ai: 'Auto-generated on demand (Synopsis, Methodology, Progress Report PDF).',
    icon: FileText
  }
];

const demoIdeas = [
  {
    id: 'energy',
    label: 'Campus Energy Forecasting',
    domain: 'Sustainable Computing',
    score: '86 / 100',
    verdict: 'Highly Feasible',
    scope: 'Time-series meter forecasting + anomaly alerts dashboard',
    stack: ['Python', 'Flask', 'MongoDB', 'React', 'Scikit-Learn'],
    weeks: '8 weeks · 8 structured milestones',
    risk: 'Missing sensor intervals -> automated imputation fallback'
  },
  {
    id: 'assistant',
    label: 'Accessible Course Assistant',
    domain: 'Applied AI',
    score: '82 / 100',
    verdict: 'Feasible with Scope',
    scope: 'Citation-backed retrieval assistant with TTS accessibility',
    stack: ['Google GenAI', 'Pydantic', 'Flask', 'React', 'MongoDB'],
    weeks: '12 weeks · 12 structured milestones',
    risk: 'PDF parsing variance -> OCR & plain-text fallback pipeline'
  },
  {
    id: 'traffic',
    label: 'Traffic Safety Dashboard',
    domain: 'Civic Technology',
    score: '88 / 100',
    verdict: 'Highly Feasible',
    scope: 'Incident hotspot summaries with transparent data caveats',
    stack: ['Pandas', 'FastAPI/Flask', 'React', 'Tailwind', 'GeoJSON'],
    weeks: '10 weeks · 10 structured milestones',
    risk: 'Incomplete public records -> explicit coverage indicators'
  }
];

const pipelineStages = [
  { step: '01', name: 'Feasibility', desc: 'Instant viability & resource score', icon: Target },
  { step: '02', name: 'Scope', desc: 'Clear in & out-of-scope boundaries', icon: CheckCircle2 },
  { step: '03', name: 'Tech Stack', desc: 'Tool choices with reasoning', icon: Cpu },
  { step: '04', name: 'Milestones', desc: 'Strict week-by-week timeline', icon: Activity },
  { step: '05', name: 'Risk & Fallback', desc: 'Early warnings & mitigations', icon: ShieldAlert }
];

const studentChatScript = [
  {
    role: 'student',
    text: "I'm stuck implementing the DB migration for Milestone 2. Should I use Alembic or manual scripts?"
  },
  {
    role: 'mentor',
    text: 'Recommend Alembic—it auto-generates migrations from models. Based on your Python skills profile, setup takes ~20 mins.'
  },
  {
    role: 'student',
    text: 'Got it working! Now hitting a connection timeout inside the test container.'
  },
  {
    role: 'mentor',
    text: 'Check your DB_HOST env variable. Adjusting Milestone 2 (+2 days) and rescheduling downstream tasks automatically.',
    triggersAdjust: true
  }
];

const facultyPortfolioDemo = [
  {
    id: 'grp1',
    name: 'Group 01: Autonomous Drone Fleet',
    status: 'ACTIVE',
    variant: 'green',
    progress: 72,
    next: 'Milestone 3',
    risk: 'Low',
    tokens: '18,420',
    summary:
      'Team synchronized API endpoints ahead of schedule. Milestone 2 completed 1 day early. Advisor intervention unneeded.'
  },
  {
    id: 'grp2',
    name: 'Group 02: AI Medical Diagnostics',
    status: 'WARNING',
    variant: 'amber',
    progress: 54,
    next: 'Milestone 2 · Data pipeline',
    risk: 'Medium',
    tokens: '29,150',
    summary:
      'DB migration delayed by 48 hrs. AI recommended Alembic; student resolved container timeout. Review pending.'
  },
  {
    id: 'grp3',
    name: 'Group 03: Decentralized Grid Storage',
    status: 'ACTIVE',
    variant: 'green',
    progress: 81,
    next: 'Milestone 4',
    risk: 'Low',
    tokens: '14,880',
    summary:
      'Milestone 3 passed with high velocity. Continuous conversational engagement and clean test coverage.'
  },
  {
    id: 'grp4',
    name: 'Group 04: Smart Logistics Optimization',
    status: 'CRITICAL',
    variant: 'coral',
    progress: 28,
    next: 'Milestone 1 · Blocked',
    risk: 'High',
    tokens: '8,310',
    summary:
      'CRITICAL: Team inactive 4 days. AI attempt to unblock rejected due to scope mismatch. Flagged for faculty intervention.'
  }
];

const implementationPhases = [
  {
    weeks: 'Weeks 1–2',
    phase: 'Phase 01: Architecture',
    desc: 'System setup, secure data models, authentication, and student onboarding/skill assessment.',
    start: 0,
    span: 25,
    color: 'from-[#F59E0B] to-[#FF6B00]'
  },
  {
    weeks: 'Weeks 3–4',
    phase: 'Phase 02: The Engine Room',
    desc: 'Activation of Feasibility, Scope, Tech Stack, and Milestone planning agents.',
    start: 22,
    span: 28,
    color: 'from-[#3B82F6] to-[#00F2FE]'
  },
  {
    weeks: 'Weeks 5–6',
    phase: 'Phase 03: Interactive Layer',
    desc: 'Risk Mitigation, conversational voice check-ins, and on-demand PDF documentation.',
    start: 47,
    span: 28,
    color: 'from-[#14B8A6] to-[#10B981]'
  },
  {
    weeks: 'Weeks 7–8',
    phase: 'Phase 04: Institutional Control',
    desc: 'Faculty monitoring dashboard, token telemetry, stress testing & production optimization.',
    start: 72,
    span: 28,
    color: 'from-[#00F2FE] to-[#14B8A6]'
  }
];

const valuePillars = [
  {
    id: 'student',
    title: 'Student Success',
    desc: 'Transforms raw student ambition into structured, guided, measurable execution.',
    accent: '#00F2FE'
  },
  {
    id: 'faculty',
    title: 'Faculty Retention',
    desc: 'Eliminates administrative burnout, letting faculty focus on deep academic inquiry.',
    accent: '#FF8533'
  },
  {
    id: 'institution',
    title: 'Institutional Prestige',
    desc: 'Scales mentorship capacity across cohorts for consistent, high-tier project quality.',
    accent: '#10B981'
  }
];

const portalCards = [
  {
    id: 'student',
    title: 'Student Workspace',
    description:
      'Build your structured profile, generate complete AI blueprints, track Kanban milestones, submit voice check-ins, and export PDF reports.',
    action: 'Enter Student Portal',
    highlights: ['AI Project Blueprint', 'Kanban & Timeline', 'PDF Export & Assessments'],
    icon: GraduationCap,
    color: '#00F2FE',
    glow: 'rgba(0, 242, 254, 0.12)',
    badgeClass: 'border-[#00F2FE]/30 bg-[#00F2FE]/10 text-[#00F2FE]',
    buttonClass: 'bg-[#00F2FE] text-[#06070B] shadow-[0_0_24px_rgba(0,242,254,0.28)] hover:bg-[#58F5FC]'
  },
  {
    id: 'mentor',
    title: 'Faculty & Mentor Hub',
    description:
      'Monitor cohort health, inspect full student profiles with resume privacy controls, track AI token usage, and approve milestone progress.',
    action: 'Enter Faculty Hub',
    highlights: ['Multi-Team Health Grid', 'Student Profile Modal', 'Token & Risk Oversight'],
    icon: Users,
    color: '#F59E0B',
    glow: 'rgba(245, 158, 11, 0.12)',
    badgeClass: 'border-[#F59E0B]/30 bg-[#F59E0B]/10 text-[#FBBF24]',
    buttonClass: 'bg-[#F59E0B] text-[#160C02] shadow-[0_0_24px_rgba(245,158,11,0.22)] hover:bg-[#FFB52E]'
  },
  {
    id: 'admin',
    title: 'Administrative Dashboard',
    description:
      'Oversee institutional metrics, manage the project registry, provision faculty accounts, review domain analytics, and inspect audit trails.',
    action: 'Enter Admin Console',
    highlights: ['Faculty Provisioning', 'Institution Analytics', 'Audit Logs & Registry'],
    icon: ShieldCheck,
    color: '#F43F5E',
    glow: 'rgba(244, 63, 94, 0.12)',
    badgeClass: 'border-[#F43F5E]/30 bg-[#F43F5E]/10 text-[#FB7185]',
    buttonClass: 'bg-[#F43F5E] text-white shadow-[0_0_24px_rgba(244,63,94,0.22)] hover:bg-[#FF5B78]'
  }
];

const securityPillars = [
  { icon: KeyRound, label: 'Encrypted Sessions', detail: 'Secure, revocable authentication with immediate sign-out protection across portals' },
  { icon: Lock, label: 'Role-Based Access Control', detail: 'Strict permission boundaries isolating Student, Faculty, and Administrator workflows' },
  { icon: ShieldCheck, label: 'Student Privacy Controls', detail: 'Granular visibility settings keep personal resumes and academic records protected' },
  { icon: Database, label: 'Resilient Cloud Storage', detail: 'Reliable data persistence with safe deletion and full record lifecycle control' },
  { icon: Terminal, label: 'Comprehensive Audit Trail', detail: 'Timestamped activity history across project creation, reviews, check-ins, and updates' },
  { icon: FileText, label: 'Validated AI Outputs', detail: 'Every AI response is verified for structure, consistency, and reliability before display' }
];

/* -------------------------------------------------------------------------- */
/*  Interactive Slide-Inspired Demonstration Widgets                          */
/* -------------------------------------------------------------------------- */

const ChallengeVisualizer = () => {
  const [solved, setSolved] = useState(false);
  const [balanced, setBalanced] = useState(false);

  return (
    <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
      {/* Slide 2: Root Cause Pillars */}
      <div className="glass-panel rounded-3xl border border-white/[0.08] p-6 flex flex-col justify-between space-y-5">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <Badge variant={solved ? 'teal' : 'coral'} size="xs">
              {solved ? 'REINFORCED WITH AI' : 'THE ROOT CAUSE'}
            </Badge>
            <h3 className="mt-2 text-lg font-bold text-white">
              Why Academic Projects Fail
            </h3>
            <p className="mt-1 text-xs text-[#94A3B8] max-w-md leading-relaxed">
              Projects rarely fail from lack of effort—they fail from cracked planning, unclear objectives, unrealistic timelines, and poor tech choices.
            </p>
          </div>
          <button
            type="button"
            onClick={() => setSolved((v) => !v)}
            className={`shrink-0 rounded-xl border px-3 py-1.5 text-[11px] font-semibold transition-all ${
              solved
                ? 'border-[#14B8A6]/45 bg-[#14B8A6]/15 text-[#14B8A6]'
                : 'border-[#00F2FE]/40 bg-[#00F2FE]/10 text-[#00F2FE] hover:bg-[#00F2FE]/20'
            }`}
          >
            {solved ? 'Show Problem' : 'Apply Aetheris'}
          </button>
        </div>

        {/* Animated 3 Pillars Diagram */}
        <div className="rounded-2xl border border-white/[0.07] bg-black/30 p-5 pt-7 overflow-hidden">
          <div className="flex items-end justify-around gap-3 h-36 px-2">
            {[
              { label: 'Raw Ideas', tilt: solved ? 0 : -4, y: solved ? 0 : 2 },
              { label: 'Student Effort', tilt: solved ? 0 : 7, y: solved ? 0 : 6 },
              { label: 'Technical Skill', tilt: solved ? 0 : 12, y: solved ? 0 : 10 }
            ].map((pillar, idx) => (
              <motion.div
                key={pillar.label}
                animate={{ rotate: pillar.tilt, y: pillar.y }}
                transition={{ type: 'spring', stiffness: 150, damping: 14, delay: idx * 0.05 }}
                style={{ transformOrigin: 'bottom center' }}
                className="flex flex-col items-center w-24"
              >
                <div
                  className={`h-2.5 w-full rounded-t-md border transition-colors ${
                    solved
                      ? 'border-[#00F2FE]/50 bg-[#00F2FE]/20'
                      : 'border-white/20 bg-white/10'
                  }`}
                />
                <div
                  className={`flex h-24 w-16 items-center justify-center border-x px-1 text-center text-[10px] font-semibold leading-tight transition-colors ${
                    solved
                      ? 'border-[#00F2FE]/40 bg-[#00F2FE]/[0.08] text-white'
                      : 'border-white/15 bg-white/[0.05] text-[#CBD5E1]'
                  }`}
                >
                  {pillar.label}
                </div>
                <div
                  className={`h-2.5 w-full rounded-b-sm border transition-colors ${
                    solved
                      ? 'border-[#14B8A6]/50 bg-[#14B8A6]/25'
                      : 'border-[#FF007F]/40 bg-[#FF007F]/15'
                  }`}
                />
              </motion.div>
            ))}
          </div>

          {/* Foundation Bar */}
          <motion.div
            animate={{
              borderColor: solved ? 'rgba(20, 184, 166, 0.55)' : 'rgba(255, 0, 127, 0.5)',
              backgroundColor: solved ? 'rgba(20, 184, 166, 0.14)' : 'rgba(255, 0, 127, 0.12)'
            }}
            transition={{ duration: 0.35 }}
            className="mt-1 rounded-xl border py-2.5 px-3 text-center relative overflow-hidden"
          >
            <span className="font-mono-tabular text-[11px] font-bold tracking-wider uppercase text-white">
              {solved
                ? 'AI Planning & Structured Mentorship Foundation'
                : 'Cracked Planning & Mentorship Foundation'}
            </span>
          </motion.div>
        </div>
      </div>

      {/* Slide 3: Mentorship Capacity Bottleneck Seesaw */}
      <div className="glass-panel rounded-3xl border border-white/[0.08] p-6 flex flex-col justify-between space-y-5">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <Badge variant={balanced ? 'teal' : 'amber'} size="xs">
              {balanced ? 'BALANCED AT SCALE' : 'CAPACITY BOTTLENECK'}
            </Badge>
            <h3 className="mt-2 text-lg font-bold text-white flex items-center gap-2">
              <Scale className="h-4 w-4 text-[#FF8533]" />
              Mentorship Load Imbalance
            </h3>
            <p className="mt-1 text-xs text-[#94A3B8] max-w-md leading-relaxed">
              One faculty advisor supervising 30+ diverse teams manually leads to reactive troubleshooting and burnout.
            </p>
          </div>
          <button
            type="button"
            onClick={() => setBalanced((v) => !v)}
            className={`shrink-0 rounded-xl border px-3 py-1.5 text-[11px] font-semibold transition-all ${
              balanced
                ? 'border-[#14B8A6]/45 bg-[#14B8A6]/15 text-[#14B8A6]'
                : 'border-[#FF6B00]/45 bg-[#FF6B00]/15 text-[#FF8533] hover:bg-[#FF6B00]/25'
            }`}
          >
            {balanced ? 'Manual Load' : 'Scale with AI'}
          </button>
        </div>

        {/* Animated Balance Lever */}
        <div className="rounded-2xl border border-white/[0.07] bg-black/30 p-5 flex flex-col items-center justify-end h-[212px] overflow-hidden">
          <motion.div
            animate={{ rotate: balanced ? 0 : -11 }}
            transition={{ type: 'spring', stiffness: 120, damping: 14 }}
            className="relative w-full max-w-sm flex items-end justify-between pb-1"
          >
            {/* Left Load: Student Teams */}
            <div className="flex flex-col items-center">
              <div className="grid grid-cols-3 gap-1 mb-1">
                {Array.from({ length: 6 }).map((_, i) => (
                  <motion.div
                    key={i}
                    animate={{
                      opacity: balanced ? 0.85 : 1,
                      backgroundColor: balanced
                        ? 'rgba(0, 242, 254, 0.28)'
                        : 'rgba(255, 0, 127, 0.28)'
                    }}
                    className="h-3.5 w-6 rounded-sm border border-white/15"
                  />
                ))}
              </div>
              <span className="font-mono-tabular text-[10px] font-semibold text-white">
                30+ Student Teams
              </span>
            </div>

            {/* Right Load: Faculty + AI */}
            <div className="flex flex-col items-center">
              <motion.div
                animate={{
                  scale: balanced ? 1 : 0.92,
                  borderColor: balanced ? 'rgba(20, 184, 166, 0.6)' : 'rgba(255, 107, 0, 0.55)',
                  backgroundColor: balanced ? 'rgba(20, 184, 166, 0.16)' : 'rgba(255, 107, 0, 0.16)'
                }}
                className="mb-1 rounded-lg border px-2.5 py-2 text-center"
              >
                <span className="block text-[10px] font-bold text-white">
                  {balanced ? 'Faculty + AI Engine' : '1 Faculty Member'}
                </span>
                <span className="block font-mono-tabular text-[9px] text-[#CBD5E1]">
                  {balanced ? 'Passive oversight' : 'Overloaded'}
                </span>
              </motion.div>
            </div>

            {/* Beam */}
            <div
              className={`absolute bottom-0 left-0 right-0 h-1.5 rounded-full transition-colors ${
                balanced
                  ? 'bg-gradient-to-r from-[#00F2FE] via-[#14B8A6] to-[#10B981]'
                  : 'bg-gradient-to-r from-[#FF007F] via-[#FF6B00] to-[#F59E0B]'
              }`}
            />
          </motion.div>

          {/* Fulcrum Triangle */}
          <div
            className="w-0 h-0 mt-0.5"
            style={{
              borderLeft: '22px solid transparent',
              borderRight: '22px solid transparent',
              borderBottom: '30px solid rgba(255, 255, 255, 0.14)'
            }}
          />
          <div className="mt-2 flex w-full max-w-sm justify-between text-[10px] text-[#94A3B8]">
            <span>{balanced ? 'Routine Q&A automated' : 'Reactive troubleshooting'}</span>
            <span>{balanced ? 'High-leverage advising' : 'Inefficient oversight'}</span>
          </div>
        </div>
      </div>
    </div>
  );
};

const MultiAgentDemo = () => {
  const [selectedIdeaId, setSelectedIdeaId] = useState(demoIdeas[0].id);
  const [activeStage, setActiveStage] = useState(4);
  const [running, setRunning] = useState(false);
  const idea = demoIdeas.find((item) => item.id === selectedIdeaId) || demoIdeas[0];

  useEffect(() => {
    if (!running) return undefined;
    let stage = 0;
    setActiveStage(0);
    const id = window.setInterval(() => {
      stage += 1;
      if (stage >= pipelineStages.length) {
        window.clearInterval(id);
        setActiveStage(pipelineStages.length - 1);
        setRunning(false);
      } else {
        setActiveStage(stage);
      }
    }, 650);
    return () => window.clearInterval(id);
  }, [running, selectedIdeaId]);

  const startDemo = (ideaId = selectedIdeaId) => {
    setSelectedIdeaId(ideaId);
    setRunning(false);
    window.setTimeout(() => setRunning(true), 20);
  };

  return (
    <div className="glass-panel rounded-3xl border border-white/[0.08] p-6 sm:p-8 space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div className="space-y-2">
          <div className="flex flex-wrap items-center gap-2">
            <Badge variant="amber" size="xs">AUTONOMOUS MULTI-AGENT ENGINE</Badge>
            <Badge variant="neutral" size="xs">Interactive Preview</Badge>
          </div>
          <h2 className="text-2xl font-bold tracking-tight text-white">
            From 2–3 lines of an idea to a complete blueprint
          </h2>
          <p className="text-xs sm:text-sm text-[#94A3B8] max-w-2xl">
            Zero faculty prompting required. Pick a sample student idea below to watch all 5 structured AI agents run sequentially.
          </p>
        </div>

        <button
          type="button"
          onClick={() => startDemo(selectedIdeaId)}
          disabled={running}
          className="inline-flex items-center gap-2 rounded-xl border border-[#FF6B00]/45 bg-[#FF6B00]/15 hover:bg-[#FF6B00]/25 px-4 py-2 text-xs font-bold text-[#FF8533] transition-colors disabled:opacity-60"
        >
          {running ? (
            <RotateCcw className="h-3.5 w-3.5 animate-spin" />
          ) : (
            <Play className="h-3.5 w-3.5" />
          )}
          {running ? 'Running Pipeline…' : 'Simulate Pipeline'}
        </button>
      </div>

      {/* Idea Picker Chips */}
      <div className="flex flex-wrap gap-2">
        {demoIdeas.map((item) => {
          const isSelected = item.id === selectedIdeaId;
          return (
            <button
              key={item.id}
              type="button"
              onClick={() => startDemo(item.id)}
              className={`rounded-xl border px-3.5 py-2 text-xs font-medium transition-all ${
                isSelected
                  ? 'border-[#00F2FE]/50 bg-[#00F2FE]/12 text-[#00F2FE] shadow-[0_0_18px_rgba(0,242,254,0.16)]'
                  : 'border-white/[0.08] bg-white/[0.03] text-[#CBD5E1] hover:border-white/[0.2]'
              }`}
            >
              {item.label}
            </button>
          );
        })}
      </div>

      {/* Animated 5-Stage Pipeline */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3">
        {pipelineStages.map((stage, idx) => {
          const Icon = stage.icon;
          const isDone = idx <= activeStage && !running;
          const isCurrent = running && idx === activeStage;
          const isPassed = running && idx < activeStage;

          return (
            <motion.div
              key={stage.step}
              animate={{
                borderColor: isCurrent
                  ? 'rgba(255, 107, 0, 0.7)'
                  : isDone || isPassed
                    ? 'rgba(0, 242, 254, 0.35)'
                    : 'rgba(255, 255, 255, 0.07)',
                scale: isCurrent ? 1.02 : 1
              }}
              transition={{ duration: 0.25 }}
              className="relative rounded-2xl border bg-black/30 p-4 space-y-2.5 overflow-hidden"
            >
              {isCurrent && (
                <motion.span
                  initial={{ x: '-100%' }}
                  animate={{ x: '200%' }}
                  transition={{ duration: 0.85, repeat: Infinity, ease: 'linear' }}
                  className="pointer-events-none absolute inset-y-0 left-0 w-1/2 bg-gradient-to-r from-transparent via-[#FF6B00]/15 to-transparent"
                />
              )}
              <div className="flex items-center justify-between">
                <span
                  className={`font-mono-tabular text-[10px] font-bold ${
                    isCurrent ? 'text-[#FF8533]' : isDone || isPassed ? 'text-[#00F2FE]' : 'text-[#64748B]'
                  }`}
                >
                  STAGE {stage.step}
                </span>
                {isDone || isPassed ? (
                  <CheckCircle2 className="h-4 w-4 text-[#10B981]" />
                ) : (
                  <Icon className={`h-4 w-4 ${isCurrent ? 'text-[#FF8533]' : 'text-[#64748B]'}`} />
                )}
              </div>
              <h3 className="text-sm font-semibold text-white">{stage.name}</h3>
              <p className="text-[11px] leading-relaxed text-[#94A3B8]">{stage.desc}</p>
            </motion.div>
          );
        })}
      </div>

      {/* Animated Output Blueprint Preview */}
      <AnimatePresence mode="wait">
        <motion.div
          key={idea.id}
          initial={{ opacity: 0, y: 10 }}
          animate={{ opacity: running ? 0.55 : 1, y: 0 }}
          exit={{ opacity: 0, y: -6 }}
          transition={{ duration: 0.25 }}
          className="grid grid-cols-1 md:grid-cols-4 gap-3 rounded-2xl border border-[#00F2FE]/20 bg-[#00F2FE]/[0.03] p-4"
        >
          <div className="space-y-1">
            <span className="text-[10px] font-mono-tabular uppercase text-[#94A3B8]">
              Feasibility Score
            </span>
            <p className="font-mono-tabular text-xl font-bold text-[#10B981]">
              {idea.score}
            </p>
            <span className="text-[11px] text-[#14B8A6]">{idea.verdict}</span>
          </div>
          <div className="space-y-1">
            <span className="text-[10px] font-mono-tabular uppercase text-[#94A3B8]">
              Scope &amp; Timeline
            </span>
            <p className="text-xs font-medium text-white leading-snug">{idea.scope}</p>
            <span className="block font-mono-tabular text-[10px] text-[#00F2FE]">{idea.weeks}</span>
          </div>
          <div className="space-y-1.5">
            <span className="text-[10px] font-mono-tabular uppercase text-[#94A3B8]">
              Recommended Stack
            </span>
            <div className="flex flex-wrap gap-1">
              {idea.stack.map((tech) => (
                <span
                  key={tech}
                  className="rounded border border-white/[0.1] bg-white/[0.05] px-1.5 py-0.5 font-mono-tabular text-[10px] text-[#F1F5F9]"
                >
                  {tech}
                </span>
              ))}
            </div>
          </div>
          <div className="space-y-1">
            <span className="text-[10px] font-mono-tabular uppercase text-[#94A3B8]">
              Risk &amp; Fallback
            </span>
            <p className="text-xs text-[#CBD5E1] leading-snug">{idea.risk}</p>
            <span className="block font-mono-tabular text-[10px] text-[#FF8533]">
              Domain: {idea.domain}
            </span>
          </div>
        </motion.div>
      </AnimatePresence>
    </div>
  );
};

const StudentExperienceDemo = () => {
  const [visibleCount, setVisibleCount] = useState(4);
  const [playing, setPlaying] = useState(false);

  useEffect(() => {
    if (!playing) return undefined;
    let count = 1;
    setVisibleCount(1);
    const id = window.setInterval(() => {
      count += 1;
      setVisibleCount(count);
      if (count >= studentChatScript.length) {
        window.clearInterval(id);
        setPlaying(false);
      }
    }, 1150);
    return () => window.clearInterval(id);
  }, [playing]);

  const adjusted = visibleCount >= studentChatScript.length;

  return (
    <div className="glass-panel rounded-3xl border border-white/[0.08] p-6 sm:p-8 space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <Badge variant="teal" size="xs">THE STUDENT EXPERIENCE</Badge>
          <h2 className="mt-2 text-2xl font-bold tracking-tight text-white">
            Continuous unblocking &amp; dynamic schedule adjustments
          </h2>
          <p className="mt-1 text-xs sm:text-sm text-[#94A3B8] max-w-2xl">
            Weekly check-ins tailor advice to each student&apos;s skills baseline and automatically reschedule downstream milestones when blockers appear.
          </p>
        </div>
        <button
          type="button"
          onClick={() => {
            setPlaying(false);
            window.setTimeout(() => setPlaying(true), 20);
          }}
          disabled={playing}
          className="inline-flex items-center gap-1.5 rounded-xl border border-[#14B8A6]/40 bg-[#14B8A6]/12 hover:bg-[#14B8A6]/22 px-3.5 py-2 text-xs font-semibold text-[#14B8A6] transition-colors disabled:opacity-60"
        >
          <Play className="h-3.5 w-3.5" />
          {playing ? 'Replaying…' : 'Replay Demo'}
        </button>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
        {/* Conversational Mentoring Replay */}
        <div className="lg:col-span-6 rounded-2xl border border-white/[0.07] bg-black/30 p-4 space-y-3">
          <div className="flex items-center justify-between pb-2.5 border-b border-white/[0.06]">
            <span className="inline-flex items-center gap-2 text-xs font-semibold text-white">
              <MessageSquare className="h-4 w-4 text-[#00F2FE]" />
              Ongoing Conversational Mentoring
            </span>
            <Badge variant="neutral" size="xs">Preview</Badge>
          </div>

          <div className="space-y-2.5 min-h-[210px]">
            <AnimatePresence initial={false}>
              {studentChatScript.slice(0, visibleCount).map((msg, idx) => (
                <motion.div
                  key={idx}
                  initial={{ opacity: 0, y: 10, scale: 0.98 }}
                  animate={{ opacity: 1, y: 0, scale: 1 }}
                  transition={{ duration: 0.28 }}
                  className={`flex ${msg.role === 'student' ? 'justify-end' : 'justify-start'}`}
                >
                  <div
                    className={`max-w-[88%] rounded-2xl px-3.5 py-2.5 text-xs leading-relaxed border ${
                      msg.role === 'student'
                        ? 'bg-white/[0.06] border-white/[0.1] text-[#F1F5F9]'
                        : 'bg-[#FF6B00]/[0.09] border-[#FF6B00]/30 text-[#FFE4CC]'
                    }`}
                  >
                    <span className="block text-[9px] font-mono-tabular uppercase tracking-wider mb-1 text-[#94A3B8]">
                      {msg.role === 'student' ? 'Student' : 'Aetheris AI Mentor'}
                    </span>
                    {msg.text}
                  </div>
                </motion.div>
              ))}
            </AnimatePresence>
          </div>
        </div>

        {/* Dynamic Adjustments Gantt */}
        <div className="lg:col-span-6 rounded-2xl border border-white/[0.07] bg-black/30 p-4 space-y-4">
          <div className="flex items-center justify-between pb-2.5 border-b border-white/[0.06]">
            <span className="inline-flex items-center gap-2 text-xs font-semibold text-white">
              <CalendarRange className="h-4 w-4 text-[#14B8A6]" />
              Dynamic Timeline Adjustments
            </span>
            <Badge variant={adjusted ? 'amber' : 'teal'} size="xs">
              {adjusted ? 'Auto-Adjusted (+2d)' : 'Original Plan'}
            </Badge>
          </div>

          {/* Week Header */}
          <div className="grid grid-cols-12 text-[10px] font-mono-tabular text-[#64748B]">
            <span className="col-span-4">Phase</span>
            <div className="col-span-8 grid grid-cols-6 text-center">
              {['W1', 'W2', 'W3', 'W4', 'W5', 'W6'].map((w) => (
                <span key={w}>{w}</span>
              ))}
            </div>
          </div>

          <div className="space-y-3.5">
            {[
              { name: 'Phase 1: Foundation', left: '0%', width: '28%', shift: '0%', color: 'bg-[#10B981]/60 border-[#10B981]/70', note: 'Preserved' },
              { name: 'M2: Database Setup', left: '24%', width: '22%', shift: '0%', expand: adjusted ? '34%' : '22%', color: adjusted ? 'bg-[#FF6B00]/55 border-[#FF6B00]/75' : 'bg-[#00F2FE]/45 border-[#00F2FE]/70', note: adjusted ? '+2 days' : '' },
              { name: 'M3: API Integration', left: '46%', width: '26%', shift: adjusted ? '12%' : '0%', color: 'bg-[#3B82F6]/45 border-[#3B82F6]/70', note: adjusted ? 'Shifted' : '' },
              { name: 'M4: Deployment', left: '72%', width: '24%', shift: adjusted ? '4%' : '0%', color: 'bg-[#14B8A6]/45 border-[#14B8A6]/70', note: adjusted ? 'Synced' : '' }
            ].map((row) => (
              <div key={row.name} className="grid grid-cols-12 items-center gap-2">
                <span className="col-span-4 truncate text-[11px] text-[#CBD5E1]">
                  {row.name}
                </span>
                <div className="col-span-8 relative h-6 rounded-lg bg-white/[0.04] border border-white/[0.05] overflow-hidden">
                  <motion.div
                    animate={{
                      left: row.left,
                      width: row.expand || row.width,
                      x: row.shift
                    }}
                    transition={{ type: 'spring', stiffness: 120, damping: 16 }}
                    className={`absolute top-1 bottom-1 rounded border ${row.color} flex items-center justify-end pr-1.5`}
                  >
                    {row.note && (
                      <span className="font-mono-tabular text-[9px] font-bold text-white whitespace-nowrap">
                        {row.note}
                      </span>
                    )}
                  </motion.div>
                </div>
              </div>
            ))}
          </div>

          <p className="pt-2 border-t border-white/[0.06] text-[11px] text-[#94A3B8]">
            Completed milestones stay locked while downstream tasks reschedule automatically through the agent pipeline.
          </p>
        </div>
      </div>
    </div>
  );
};

const FacultyPortfolioDemo = () => {
  const [selectedId, setSelectedId] = useState('grp4');
  const selected =
    facultyPortfolioDemo.find((group) => group.id === selectedId) || facultyPortfolioDemo[0];

  return (
    <div className="glass-panel rounded-3xl border border-white/[0.08] p-6 sm:p-8 space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <div className="flex items-center gap-2">
            <Badge variant="amber" size="xs">THE FACULTY EXPERIENCE</Badge>
            <Badge variant="neutral" size="xs">Illustrative Cohort</Badge>
          </div>
          <h2 className="mt-2 text-2xl font-bold tracking-tight text-white">
            Total visibility, zero administrative overhead
          </h2>
          <p className="mt-1 text-xs sm:text-sm text-[#94A3B8] max-w-2xl">
            Click any project group below to inspect its auto-generated mentor summary. Faculty only need to step in when the system flags a critical, unresolvable risk.
          </p>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
        {/* Portfolio Rows */}
        <div className="lg:col-span-8 space-y-2.5">
          {facultyPortfolioDemo.map((group) => {
            const isSelected = group.id === selectedId;
            return (
              <button
                key={group.id}
                type="button"
                onClick={() => setSelectedId(group.id)}
                className={`w-full text-left rounded-2xl border p-4 transition-all ${
                  isSelected
                    ? group.status === 'CRITICAL'
                      ? 'border-[#FF007F]/55 bg-[#FF007F]/[0.07]'
                      : 'border-[#00F2FE]/50 bg-[#00F2FE]/[0.06]'
                    : 'border-white/[0.07] bg-black/25 hover:border-white/[0.2]'
                }`}
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2.5 min-w-0">
                    <span className="truncate text-xs sm:text-sm font-semibold text-white">
                      {group.name}
                    </span>
                    <Badge variant={group.variant} size="xs">
                      {group.status}
                    </Badge>
                  </div>
                  <div className="flex items-center gap-3 font-mono-tabular text-[11px]">
                    <span className="text-[#FF8533]">{group.tokens} tok</span>
                    <span className="text-[#00F2FE]">{group.progress}%</span>
                  </div>
                </div>
                <div className="mt-2.5 h-1.5 w-full rounded-full bg-white/[0.06] overflow-hidden">
                  <motion.div
                    initial={{ width: 0 }}
                    whileInView={{ width: `${group.progress}%` }}
                    viewport={{ once: true }}
                    transition={{ duration: 0.7, ease: 'easeOut' }}
                    className={`h-full rounded-full ${
                      group.status === 'CRITICAL'
                        ? 'bg-[#FF007F]'
                        : group.status === 'WARNING'
                          ? 'bg-[#FF6B00]'
                          : 'bg-[#10B981]'
                    }`}
                  />
                </div>
                <div className="mt-2 flex items-center justify-between text-[11px] text-[#94A3B8]">
                  <span>Next: {group.next}</span>
                  <span>Weekly Risk: {group.risk}</span>
                </div>
              </button>
            );
          })}
        </div>

        {/* Auto-Generated Summary Inspector */}
        <div className="lg:col-span-4 rounded-2xl border border-white/[0.1] bg-black/35 p-5 flex flex-col justify-between">
          <AnimatePresence mode="wait">
            <motion.div
              key={selected.id}
              initial={{ opacity: 0, y: 8 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -6 }}
              transition={{ duration: 0.22 }}
              className="space-y-4"
            >
              <div className="flex items-center justify-between gap-2 pb-3 border-b border-white/[0.07]">
                <span className="inline-flex items-center gap-1.5 text-xs font-semibold text-white">
                  <Sparkles className="h-3.5 w-3.5 text-[#FF6B00]" />
                  Auto-Generated Summary
                </span>
                <Badge variant={selected.variant} size="xs">
                  {selected.status}
                </Badge>
              </div>
              <div>
                <h3 className="text-sm font-bold text-white">{selected.name}</h3>
                <p className="mt-2 text-xs leading-relaxed text-[#CBD5E1]">
                  {selected.summary}
                </p>
              </div>
              <div className="grid grid-cols-2 gap-2.5 pt-2">
                <div className="rounded-xl border border-white/[0.07] bg-white/[0.03] p-2.5">
                  <span className="block text-[9px] font-mono-tabular uppercase text-[#94A3B8]">
                    Progress
                  </span>
                  <span className="font-mono-tabular text-sm font-bold text-[#00F2FE]">
                    {selected.progress}%
                  </span>
                </div>
                <div className="rounded-xl border border-white/[0.07] bg-white/[0.03] p-2.5">
                  <span className="block text-[9px] font-mono-tabular uppercase text-[#94A3B8]">
                    AI Tokens
                  </span>
                  <span className="font-mono-tabular text-sm font-bold text-[#FF6B00]">
                    {selected.tokens}
                  </span>
                </div>
              </div>
            </motion.div>
          </AnimatePresence>

          <div
            className={`mt-5 rounded-xl border px-3 py-2.5 text-[11px] flex items-center gap-2 ${
              selected.status === 'CRITICAL'
                ? 'border-[#FF007F]/35 bg-[#FF007F]/10 text-[#FF9FC7]'
                : 'border-[#14B8A6]/30 bg-[#14B8A6]/10 text-[#99F6E4]'
            }`}
          >
            {selected.status === 'CRITICAL' ? (
              <AlertTriangle className="h-3.5 w-3.5 shrink-0" />
            ) : (
              <CheckCircle2 className="h-3.5 w-3.5 shrink-0" />
            )}
            <span>
              {selected.status === 'CRITICAL'
                ? 'Recommended: Faculty intervention'
                : 'Status: Monitored passively by AI'}
            </span>
          </div>
        </div>
      </div>
    </div>
  );
};

/* -------------------------------------------------------------------------- */
/*  Main Enterprise Get Started Dashboard                                     */
/* -------------------------------------------------------------------------- */

export const EnterpriseDashboard = ({ onGetStarted, onSelectPortal }) => {
  const [activeVenn, setActiveVenn] = useState('student');

  const scrollTo = (id) => {
    const el = document.getElementById(id);
    if (el) el.scrollIntoView({ behavior: 'smooth', block: 'start' });
  };

  return (
    <div className="relative min-h-screen flex flex-col">
      {/* Sticky Enterprise Navigation */}
      <header className="sticky top-0 z-40 h-16 border-b border-white/[0.08] bg-[#06070B]/75 backdrop-blur-xl">
        <div className="max-w-7xl mx-auto h-full px-4 sm:px-6 flex items-center justify-between gap-4">
          <div className="flex items-center gap-3 shrink-0">
            <div className="relative flex h-9 w-9 items-center justify-center rounded-xl border border-[#00F2FE]/30 bg-[#00F2FE]/10 shadow-[0_0_20px_rgba(0,242,254,0.18)]">
              <Layers className="h-4 w-4 text-[#00F2FE]" strokeWidth={1.7} />
            </div>
            <div className="leading-tight">
              <div className="flex items-center gap-2">
                <span className="font-mono-tabular text-sm font-bold tracking-wider text-white">
                  Aetheris OS
                </span>
                <span className="rounded bg-white/[0.06] px-1.5 py-0.5 font-mono-tabular text-[10px] text-[#CBD5E1] border border-white/[0.08]">
                  v2.4
                </span>
              </div>
              <span className="hidden sm:block text-[10px] tracking-[0.12em] uppercase text-[#94A3B8]">
                AI Academic Project Mentor
              </span>
            </div>
          </div>

          <nav className="hidden md:flex items-center gap-6 text-xs font-medium text-[#CBD5E1]">
            {[
              ['why', 'Why Aetheris'],
              ['demo', 'Live Demo'],
              ['roadmap', 'Roadmap'],
              ['portals', 'Portals'],
              ['security', 'Security']
            ].map(([id, label]) => (
              <button
                key={id}
                type="button"
                onClick={() => scrollTo(id)}
                className="hover:text-[#00F2FE] transition-colors rounded-md px-1 py-0.5 focus:outline-none focus-visible:ring-2 focus-visible:ring-[#00F2FE]/50"
              >
                {label}
              </button>
            ))}
          </nav>

          <div className="flex items-center gap-2.5 shrink-0">
            <button
              type="button"
              onClick={onGetStarted}
              className="hidden sm:inline-flex items-center px-3.5 py-2 rounded-xl border border-white/[0.1] bg-white/[0.03] hover:bg-white/[0.08] text-xs font-medium text-[#F1F5F9] transition-colors"
            >
              Sign In
            </button>
            <button
              type="button"
              onClick={() => onSelectPortal('student', 'register')}
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-[#00F2FE] text-[#06070B] text-xs font-bold shadow-[0_0_24px_rgba(0,242,254,0.35)] hover:bg-[#58F5FC] transition-all"
            >
              <span>Get Started</span>
              <ArrowRight className="h-3.5 w-3.5" strokeWidth={2.2} />
            </button>
          </div>
        </div>
      </header>

      <main className="flex-1">
        {/* Slide 1: Hero */}
        <section className="max-w-7xl mx-auto px-4 sm:px-6 pt-12 sm:pt-16 pb-14">
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-8 items-center">
            <motion.div
              initial={{ opacity: 0, y: 14 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.4, ease: 'easeOut' }}
              className="lg:col-span-7 space-y-6"
            >
              <span className="inline-flex items-center gap-2 rounded-full border border-[#00F2FE]/35 bg-[#00F2FE]/[0.06] px-3.5 py-1.5 text-[10px] font-semibold tracking-[0.16em] text-[#A5F3FC] shadow-[0_0_24px_rgba(0,242,254,0.12)]">
                <span className="h-1.5 w-1.5 rounded-full bg-[#00F2FE] animate-pulse" />
                INSTITUTIONAL DEPLOYMENT BRIEF
              </span>

              <h1 className="text-4xl sm:text-5xl lg:text-[3.4rem] font-bold tracking-[-0.04em] leading-[1.06] text-white">
                Scaling Excellence: Transform Student Ideas into{' '}
                <span className="bg-gradient-to-r from-[#00F2FE] via-[#14B8A6] to-[#10B981] bg-clip-text text-transparent">
                  Actionable Blueprints.
                </span>
              </h1>

              <p className="max-w-2xl text-sm sm:text-base leading-relaxed text-[#A8B4C7]">
                An intelligent, agentic platform that guides students through the complete academic project lifecycle—scaling institutional mentorship, eliminating planning failures, and giving faculty total visibility without overhead.
              </p>

              <div className="flex flex-wrap items-center gap-3 pt-1">
                <button
                  type="button"
                  onClick={onGetStarted}
                  className="inline-flex items-center gap-2 rounded-xl bg-[#00F2FE] px-5 py-3 text-sm font-bold text-[#06070B] shadow-[0_0_28px_rgba(0,242,254,0.4)] hover:bg-[#58F5FC] transition-all"
                >
                  <span>Launch Workspace</span>
                  <ArrowRight className="h-4 w-4" strokeWidth={2.2} />
                </button>
                <button
                  type="button"
                  onClick={() => scrollTo('demo')}
                  className="inline-flex items-center gap-2 rounded-xl border border-[#FF6B00]/40 bg-[#FF6B00]/10 hover:bg-[#FF6B00]/20 px-5 py-3 text-sm font-medium text-[#FF8533] transition-colors"
                >
                  <Play className="h-4 w-4" />
                  <span>Watch Interactive Demo</span>
                </button>
              </div>

              <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 pt-4 border-t border-white/[0.07]">
                {[
                  { value: '5 Agents', label: 'Planning Pipeline', color: 'text-[#FF8533]' },
                  { value: '3 Portals', label: 'Role-Isolated UX', color: 'text-[#00F2FE]' },
                  { value: 'A4 PDF', label: 'Report Export', color: 'text-[#10B981]' },
                  { value: 'Voice AI', label: 'Check-ins & TTS', color: 'text-[#14B8A6]' }
                ].map((stat) => (
                  <div key={stat.label}>
                    <span className={`block font-mono-tabular text-lg font-bold ${stat.color}`}>
                      {stat.value}
                    </span>
                    <span className="block text-[11px] text-[#94A3B8]">{stat.label}</span>
                  </div>
                ))}
              </div>
            </motion.div>

            {/* Right Animated Command Center Card */}
            <motion.div
              initial={{ opacity: 0, y: 20, scale: 0.98 }}
              animate={{ opacity: 1, y: 0, scale: 1 }}
              transition={{ duration: 0.45, delay: 0.08, ease: 'easeOut' }}
              className="lg:col-span-5"
            >
              <div className="glass-panel rounded-3xl border border-white/[0.12] p-5 sm:p-6 space-y-5 shadow-2xl">
                <div className="flex items-center justify-between gap-2 pb-3 border-b border-white/[0.07]">
                  <div className="flex items-center gap-2">
                    <Sparkles className="h-4 w-4 text-[#FF6B00]" />
                    <span className="text-xs font-semibold text-white">
                      Agentic Solution Architecture
                    </span>
                  </div>
                  <Badge variant="teal" size="xs">
                    Live System
                  </Badge>
                </div>

                {/* Slide 4: Input Funnel -> AI Mentor Engine -> Faculty Terminal */}
                <div className="space-y-2.5">
                  {[
                    { label: 'Automated Blueprints', meta: 'Roadmaps, milestones & specs', color: 'bg-[#00F2FE]', delay: 0 },
                    { label: 'Conversational Mentoring', meta: '24/7 guidance & voice input', color: 'bg-[#FF6B00]', delay: 0.4 },
                    { label: 'On-Demand Documentation', meta: 'Synopsis, Methodology & PDF', color: 'bg-[#10B981]', delay: 0.8 },
                    { label: 'Passive Faculty Monitoring', meta: 'Alerts, summaries & tokens', color: 'bg-[#14B8A6]', delay: 1.2 }
                  ].map((item) => (
                    <motion.div
                      key={item.label}
                      initial={{ opacity: 0, x: -8 }}
                      animate={{ opacity: 1, x: 0 }}
                      transition={{ duration: 0.35, delay: item.delay * 0.25 }}
                      className="flex items-center justify-between gap-3 rounded-xl border border-white/[0.06] bg-black/25 px-3.5 py-2.5"
                    >
                      <div className="flex items-center gap-2.5 min-w-0">
                        <motion.span
                          animate={{ opacity: [0.45, 1, 0.45] }}
                          transition={{ duration: 2.2, repeat: Infinity, delay: item.delay }}
                          className={`h-2.5 w-2.5 shrink-0 rounded-full ${item.color}`}
                        />
                        <div className="min-w-0">
                          <span className="block truncate text-xs font-medium text-[#F1F5F9]">
                            {item.label}
                          </span>
                          <span className="block font-mono-tabular text-[10px] text-[#94A3B8]">
                            {item.meta}
                          </span>
                        </div>
                      </div>
                      <span className="shrink-0 rounded-md border border-[#14B8A6]/30 bg-[#14B8A6]/10 px-2 py-0.5 font-mono-tabular text-[10px] text-[#14B8A6]">
                        Active
                      </span>
                    </motion.div>
                  ))}
                </div>

                <div className="rounded-2xl border border-[#FF6B00]/25 bg-[#FF6B00]/[0.05] p-3.5 flex items-center justify-between gap-3">
                  <div className="min-w-0">
                    <span className="block text-[10px] font-mono-tabular uppercase tracking-wider text-[#FF8533]">
                      Departmental Pilot Ready
                    </span>
                    <span className="block text-xs font-medium text-white mt-0.5">
                      Empower your students. Liberate your faculty.
                    </span>
                  </div>
                  <button
                    type="button"
                    onClick={() => scrollTo('portals')}
                    className="shrink-0 rounded-xl border border-[#FF6B00]/40 bg-[#FF6B00]/15 hover:bg-[#FF6B00]/25 px-3 py-2 text-xs font-semibold text-[#FF8533] transition-colors"
                  >
                    Portals
                  </button>
                </div>
              </div>
            </motion.div>
          </div>
        </section>

        {/* Slides 2 & 3: Problem & Capacity Bottleneck Visualizers */}
        <section id="why" className="max-w-7xl mx-auto px-4 sm:px-6 pb-16 scroll-mt-20">
          <motion.div {...fadeUp} className="space-y-6">
            <div className="space-y-2">
              <Badge variant="coral" size="xs">PROBLEM &amp; SOLUTION</Badge>
              <h2 className="text-2xl sm:text-3xl font-bold tracking-tight text-white">
                Great student potential shouldn&apos;t be lost to planning bottlenecks
              </h2>
              <p className="max-w-2xl text-sm text-[#94A3B8]">
                Toggle both interactive diagrams below to see how Aetheris OS stabilizes project foundations and balances mentorship capacity.
              </p>
            </div>
            <ChallengeVisualizer />
          </motion.div>
        </section>

        {/* Slide 5: Traditional vs AI-Empowered Workflow Comparison */}
        <section className="max-w-7xl mx-auto px-4 sm:px-6 pb-16">
          <motion.div {...fadeUp} className="glass-panel rounded-3xl border border-white/[0.08] p-6 sm:p-8 space-y-6">
            <div className="space-y-2">
              <Badge variant="cyan" size="xs">INSTITUTIONAL IMPACT</Badge>
              <h2 className="text-2xl font-bold tracking-tight text-white">
                Redefining academic project workflows
              </h2>
            </div>

            <div className="space-y-3">
              {traditionalVsAi.map((row, idx) => {
                const Icon = row.icon;
                return (
                  <motion.div
                    key={row.step}
                    initial={{ opacity: 0, y: 12 }}
                    whileInView={{ opacity: 1, y: 0 }}
                    viewport={{ once: true, amount: 0.2 }}
                    transition={{ duration: 0.35, delay: idx * 0.06 }}
                    className="grid grid-cols-1 md:grid-cols-12 gap-3 items-stretch"
                  >
                    <div className="md:col-span-6 rounded-2xl border border-white/[0.06] bg-black/25 px-4 py-3.5 flex flex-col justify-center">
                      <span className="font-mono-tabular text-[10px] uppercase tracking-wider text-[#94A3B8]">
                        {row.step} / {row.area} — Traditional
                      </span>
                      <p className="mt-1 text-xs sm:text-[13px] text-[#A8B4C7]">
                        {row.traditional}
                      </p>
                    </div>
                    <div className="md:col-span-6 rounded-2xl border border-[#00F2FE]/25 bg-[#00F2FE]/[0.06] px-4 py-3.5 flex items-center gap-3">
                      <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl border border-[#00F2FE]/35 bg-[#00F2FE]/12 text-[#00F2FE]">
                        <Icon className="h-4 w-4" strokeWidth={1.6} />
                      </span>
                      <div>
                        <span className="block font-mono-tabular text-[10px] uppercase tracking-wider text-[#00F2FE]">
                          AI-Empowered
                        </span>
                        <p className="mt-0.5 text-xs sm:text-[13px] font-medium text-white">
                          {row.ai}
                        </p>
                      </div>
                    </div>
                  </motion.div>
                );
              })}
            </div>
          </motion.div>
        </section>

        {/* Slides 6, 7 & 8: Interactive Live Project Demonstrations */}
        <section id="demo" className="max-w-7xl mx-auto px-4 sm:px-6 pb-16 space-y-6 scroll-mt-20">
          <motion.div {...fadeUp}>
            <MultiAgentDemo />
          </motion.div>
          <motion.div {...fadeUp}>
            <StudentExperienceDemo />
          </motion.div>
          <motion.div {...fadeUp}>
            <FacultyPortfolioDemo />
          </motion.div>
        </section>

        {/* Core Platform Capabilities Bento Grid */}
        <section id="platform" className="max-w-7xl mx-auto px-4 sm:px-6 pb-16 scroll-mt-20">
          <motion.div {...fadeUp} className="mb-8 space-y-2">
            <Badge variant="amber" size="xs">PLATFORM CAPABILITIES</Badge>
            <h2 className="text-2xl sm:text-3xl font-bold tracking-tight text-white">
              Everything your institution needs in one OS
            </h2>
          </motion.div>

          <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
            {capabilities.map((item) => {
              const Icon = item.icon;
              return (
                <motion.div
                  key={item.title}
                  {...fadeUp}
                  className={`${item.span} glass-panel-interactive rounded-2xl border border-white/[0.08] p-6 space-y-3`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className={`flex h-10 w-10 items-center justify-center rounded-xl border ${item.iconBg}`}>
                      <Icon className={`h-5 w-5 ${item.accent}`} strokeWidth={1.6} />
                    </span>
                    <Badge variant={item.badgeVariant} size="xs">
                      {item.badge}
                    </Badge>
                  </div>
                  <h3 className="text-base font-semibold text-white">{item.title}</h3>
                  <p className="text-xs sm:text-[13px] leading-relaxed text-[#A8B4C7]">
                    {item.description}
                  </p>
                </motion.div>
              );
            })}
          </div>
        </section>

        {/* Slide 9: 8-Week Implementation Roadmap */}
        <section id="roadmap" className="max-w-7xl mx-auto px-4 sm:px-6 pb-16 scroll-mt-20">
          <motion.div {...fadeUp} className="glass-panel rounded-3xl border border-white/[0.08] p-6 sm:p-8 space-y-6">
            <div className="space-y-2">
              <Badge variant="cyan" size="xs">TIME-TO-VALUE</Badge>
              <h2 className="text-2xl font-bold tracking-tight text-white">
                8-Week Implementation Roadmap
              </h2>
              <p className="text-xs sm:text-sm text-[#94A3B8] max-w-2xl">
                Phased rollout from data modeling and core multi-agent pipelines to full faculty monitoring and institutional optimization.
              </p>
            </div>

            <div className="space-y-4">
              {implementationPhases.map((item, idx) => (
                <div key={item.phase} className="space-y-1.5">
                  <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                    <span className="font-semibold text-white">{item.phase}</span>
                    <span className="font-mono-tabular text-[11px] text-[#00F2FE]">
                      {item.weeks}
                    </span>
                  </div>
                  <div className="relative h-5 rounded-lg bg-white/[0.04] border border-white/[0.06] overflow-hidden">
                    <motion.div
                      initial={{ width: 0 }}
                      whileInView={{ width: `${item.span}%` }}
                      viewport={{ once: true, amount: 0.2 }}
                      transition={{ duration: 0.75, delay: idx * 0.1, ease: 'easeOut' }}
                      style={{ left: `${item.start}%` }}
                      className={`absolute top-0.5 bottom-0.5 rounded-md bg-gradient-to-r ${item.color} opacity-85`}
                    />
                  </div>
                  <p className="text-[11px] text-[#94A3B8]">{item.desc}</p>
                </div>
              ))}
            </div>
          </motion.div>
        </section>

        {/* Slide 10: Elevating the Academic Standard (Animated Venn Value Triad) */}
        <section className="max-w-7xl mx-auto px-4 sm:px-6 pb-16">
          <motion.div {...fadeUp} className="glass-panel rounded-3xl border border-white/[0.08] p-6 sm:p-8">
            <div className="text-center space-y-2 mb-8">
              <Badge variant="amber" size="xs">STRATEGIC OUTCOMES</Badge>
              <h2 className="text-2xl sm:text-3xl font-bold tracking-tight text-white">
                Elevating the Academic Standard
              </h2>
            </div>

            <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-center">
              {/* Animated SVG Venn */}
              <div className="lg:col-span-5 flex justify-center">
                <svg viewBox="0 0 320 280" className="w-full max-w-[320px] h-auto" role="img" aria-label="Student Success, Faculty Retention, and Institutional Prestige converging on AI Project Mentor">
                  <motion.circle
                    cx="120"
                    cy="115"
                    r="82"
                    fill={activeVenn === 'student' ? 'rgba(0,242,254,0.18)' : 'rgba(0,242,254,0.08)'}
                    stroke="#00F2FE"
                    strokeWidth={activeVenn === 'student' ? 2.5 : 1.5}
                    animate={{ scale: activeVenn === 'student' ? 1.03 : 1 }}
                    style={{ transformOrigin: '120px 115px', cursor: 'pointer' }}
                    onMouseEnter={() => setActiveVenn('student')}
                    onClick={() => setActiveVenn('student')}
                  />
                  <motion.circle
                    cx="200"
                    cy="115"
                    r="82"
                    fill={activeVenn === 'faculty' ? 'rgba(255,107,0,0.18)' : 'rgba(255,107,0,0.08)'}
                    stroke="#FF8533"
                    strokeWidth={activeVenn === 'faculty' ? 2.5 : 1.5}
                    animate={{ scale: activeVenn === 'faculty' ? 1.03 : 1 }}
                    style={{ transformOrigin: '200px 115px', cursor: 'pointer' }}
                    onMouseEnter={() => setActiveVenn('faculty')}
                    onClick={() => setActiveVenn('faculty')}
                  />
                  <motion.circle
                    cx="160"
                    cy="185"
                    r="82"
                    fill={activeVenn === 'institution' ? 'rgba(16,185,129,0.18)' : 'rgba(16,185,129,0.08)'}
                    stroke="#10B981"
                    strokeWidth={activeVenn === 'institution' ? 2.5 : 1.5}
                    animate={{ scale: activeVenn === 'institution' ? 1.03 : 1 }}
                    style={{ transformOrigin: '160px 185px', cursor: 'pointer' }}
                    onMouseEnter={() => setActiveVenn('institution')}
                    onClick={() => setActiveVenn('institution')}
                  />
                  <text x="88" y="96" fill="#E2E8F0" fontSize="11" fontWeight="600" textAnchor="middle">Student</text>
                  <text x="88" y="110" fill="#E2E8F0" fontSize="11" fontWeight="600" textAnchor="middle">Success</text>
                  <text x="232" y="96" fill="#E2E8F0" fontSize="11" fontWeight="600" textAnchor="middle">Faculty</text>
                  <text x="232" y="110" fill="#E2E8F0" fontSize="11" fontWeight="600" textAnchor="middle">Retention</text>
                  <text x="160" y="226" fill="#E2E8F0" fontSize="11" fontWeight="600" textAnchor="middle">Institutional</text>
                  <text x="160" y="240" fill="#E2E8F0" fontSize="11" fontWeight="600" textAnchor="middle">Prestige</text>
                  <circle cx="160" cy="142" r="30" fill="rgba(255,107,0,0.28)" stroke="#FF8533" strokeWidth="1.5" />
                  <text x="160" y="139" fill="#FFFFFF" fontSize="10" fontWeight="700" textAnchor="middle">AI Project</text>
                  <text x="160" y="152" fill="#FFFFFF" fontSize="10" fontWeight="700" textAnchor="middle">Mentor</text>
                </svg>
              </div>

              {/* 3 Interactive Pillar Cards */}
              <div className="lg:col-span-7 grid grid-cols-1 gap-3">
                {valuePillars.map((pillar) => {
                  const isActive = activeVenn === pillar.id;
                  return (
                    <button
                      key={pillar.id}
                      type="button"
                      onMouseEnter={() => setActiveVenn(pillar.id)}
                      onClick={() => setActiveVenn(pillar.id)}
                      className={`text-left rounded-2xl border p-4 transition-all ${
                        isActive
                          ? 'bg-white/[0.06] border-white/[0.22]'
                          : 'bg-black/20 border-white/[0.07] hover:border-white/[0.15]'
                      }`}
                    >
                      <span
                        className="font-mono-tabular text-[11px] font-bold uppercase tracking-wider"
                        style={{ color: pillar.accent }}
                      >
                        {pillar.title}
                      </span>
                      <p className="mt-1 text-xs sm:text-[13px] text-[#CBD5E1] leading-relaxed">
                        {pillar.desc}
                      </p>
                    </button>
                  );
                })}
              </div>
            </div>
          </motion.div>
        </section>

        {/* Role-Based Portals Launchpad */}
        <section id="portals" className="max-w-7xl mx-auto px-4 sm:px-6 pb-16 scroll-mt-20">
          <motion.div {...fadeUp} className="mb-8 space-y-2 text-center">
            <Badge variant="cyan" size="xs">ROLE-BASED ACCESS</Badge>
            <h2 className="text-2xl sm:text-3xl font-bold tracking-tight text-white">
              Choose your portal to get started
            </h2>
            <p className="mx-auto max-w-xl text-sm text-[#94A3B8]">
              Each portal provides dedicated workflows isolated by authenticated role.
            </p>
          </motion.div>

          <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
            {portalCards.map((portal) => {
              const Icon = portal.icon;
              return (
                <motion.div
                  key={portal.id}
                  {...fadeUp}
                  className="glass-panel-interactive flex flex-col rounded-3xl border border-white/[0.1] p-6 sm:p-7"
                  style={{ boxShadow: `0 12px 34px rgba(0,0,0,0.34), 0 0 24px ${portal.glow}` }}
                >
                  <span className={`mb-5 flex h-12 w-12 items-center justify-center rounded-2xl border ${portal.badgeClass}`}>
                    <Icon className="h-5 w-5" strokeWidth={1.6} />
                  </span>
                  <h3 className="text-lg font-semibold text-white">{portal.title}</h3>
                  <p className="mt-2 text-xs leading-relaxed text-[#A8B4C7]">
                    {portal.description}
                  </p>
                  <ul className="mt-5 mb-6 space-y-2 text-xs text-[#CBD5E1]">
                    {portal.highlights.map((point) => (
                      <li key={point} className="flex items-center gap-2">
                        <CheckCircle2 className="h-3.5 w-3.5 shrink-0" style={{ color: portal.color }} />
                        <span>{point}</span>
                      </li>
                    ))}
                  </ul>
                  <button
                    type="button"
                    onClick={() => onSelectPortal(portal.id, 'login')}
                    className={`mt-auto inline-flex w-full items-center justify-between rounded-xl px-4 py-3 text-xs font-bold transition-colors ${portal.buttonClass}`}
                  >
                    <span>{portal.action}</span>
                    <ArrowRight className="h-4 w-4" />
                  </button>
                </motion.div>
              );
            })}
          </div>
        </section>

        {/* Enterprise Governance & Security Strip */}
        <section id="security" className="max-w-7xl mx-auto px-4 sm:px-6 pb-16 scroll-mt-20">
          <motion.div {...fadeUp} className="glass-panel rounded-3xl border border-white/[0.08] p-6 sm:p-8 space-y-6">
            <div className="flex flex-wrap items-end justify-between gap-4 pb-4 border-b border-white/[0.06]">
              <div>
                <Badge variant="teal" size="xs">SECURITY &amp; RELIABILITY</Badge>
                <h2 className="mt-2 text-xl sm:text-2xl font-bold tracking-tight text-white">
                  Built for institutional trust &amp; speed
                </h2>
              </div>
              <span className="font-mono-tabular text-[11px] text-[#94A3B8]">
                Enterprise-Grade Protection
              </span>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
              {securityPillars.map((pillar) => {
                const Icon = pillar.icon;
                return (
                  <div
                    key={pillar.label}
                    className="flex items-start gap-3 rounded-2xl border border-white/[0.06] bg-black/20 p-4"
                  >
                    <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border border-[#14B8A6]/30 bg-[#14B8A6]/10 text-[#14B8A6]">
                      <Icon className="h-4 w-4" strokeWidth={1.6} />
                    </span>
                    <div>
                      <h3 className="text-xs font-semibold text-white">{pillar.label}</h3>
                      <p className="mt-1 text-[11px] leading-relaxed text-[#94A3B8]">
                        {pillar.detail}
                      </p>
                    </div>
                  </div>
                );
              })}
            </div>
          </motion.div>
        </section>

        {/* Slide 11: Prove the Impact — Departmental Pilot CTA */}
        <section className="max-w-7xl mx-auto px-4 sm:px-6 pb-16">
          <motion.div
            {...fadeUp}
            className="glass-panel rounded-3xl border border-[#00F2FE]/25 bg-[#00F2FE]/[0.04] p-8 sm:p-10 text-center space-y-5"
          >
            <Badge variant="cyan" size="xs">DEPARTMENTAL PILOT</Badge>
            <h2 className="text-2xl sm:text-3xl font-bold tracking-tight text-white">
              Prove the Impact: Launch a Cohort Pilot
            </h2>
            <p className="mx-auto max-w-xl text-sm text-[#A8B4C7]">
              Deploy Aetheris OS for a single cohort to demonstrate immediate relief in faculty workload and a measurable lift in project quality.
            </p>
            <p className="font-mono-tabular text-xs font-semibold tracking-wide text-[#00F2FE]">
              Empower your students. Liberate your faculty.
            </p>
            <div className="flex flex-wrap items-center justify-center gap-3 pt-1">
              <button
                type="button"
                onClick={() => onSelectPortal('student', 'register')}
                className="inline-flex items-center gap-2 rounded-xl bg-[#00F2FE] px-6 py-3 text-sm font-bold text-[#06070B] shadow-[0_0_28px_rgba(0,242,254,0.4)] hover:bg-[#58F5FC] transition-all"
              >
                <span>Create Student Account</span>
                <ArrowRight className="h-4 w-4" />
              </button>
              <button
                type="button"
                onClick={onGetStarted}
                className="inline-flex items-center gap-2 rounded-xl border border-white/[0.12] bg-white/[0.04] hover:bg-white/[0.08] px-6 py-3 text-sm font-medium text-white transition-colors"
              >
                <span>Sign In to Portal</span>
              </button>
            </div>
          </motion.div>
        </section>
      </main>

      {/* Footer */}
      <footer className="border-t border-white/[0.07] bg-[#06070B]/70 backdrop-blur-xl">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 py-6 flex flex-wrap items-center justify-between gap-4 text-xs text-[#94A3B8]">
          <div className="flex items-center gap-2.5">
            <Layers className="h-4 w-4 text-[#00F2FE]" strokeWidth={1.6} />
            <span className="font-semibold text-white">Aetheris OS</span>
            <span>·</span>
            <span>AI Powered Project Management &amp; Mentorship System</span>
          </div>
          <div className="flex items-center gap-5">
            <button
              type="button"
              onClick={() => scrollTo('demo')}
              className="hover:text-[#00F2FE] transition-colors"
            >
              Demo
            </button>
            <button
              type="button"
              onClick={() => scrollTo('portals')}
              className="hover:text-[#00F2FE] transition-colors"
            >
              Portals
            </button>
            <button
              type="button"
              onClick={onGetStarted}
              className="hover:text-[#00F2FE] transition-colors"
            >
              Sign In
            </button>
            <span className="font-mono-tabular text-[11px] text-[#64748B]">
              MIT License
            </span>
          </div>
        </div>
      </footer>
    </div>
  );
};
