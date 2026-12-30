import React, { useState, useEffect, useRef } from 'react';
import { motion, AnimatePresence, useReducedMotion } from 'framer-motion';
import { useApp } from '../../context/AppContext';
import {
  GraduationCap,
  Users,
  ShieldCheck,
  Lock,
  Mail,
  User,
  Eye,
  EyeOff,
  ArrowRight,
  AlertCircle,
  KeyRound,
} from 'lucide-react';
import { Badge } from '../common/Badge';
import { PublicNavbar } from '../public/PublicNavbar';
import { PublicLink, useRouter } from '../../context/RouterContext';
import { AE_SPRING } from '../ui/MotionPrimitives';
import { AuthUniverseStage } from './AuthUniverseStage';
import { StudentOnboardingWizard } from './StudentOnboardingWizard';

const REGISTRATION_ROLES = [
  {
    id: 'student',
    label: 'Student',
    icon: GraduationCap,
    badge: 'Student Researcher',
    requiresInvite: false,
    accent: 'from-cyan-500/20 to-indigo-500/15',
    description: 'Submit project ideas, track milestones, and collaborate with your advisor.',
  },
  {
    id: 'faculty',
    label: 'Faculty / Mentor',
    icon: Users,
    badge: 'Faculty Advisor',
    requiresInvite: true,
    accent: 'from-amber-500/20 to-orange-500/15',
    description: 'Monitor assigned students & teams, review documents, and send reminders.',
  },
  {
    id: 'admin',
    label: 'Administrator',
    icon: ShieldCheck,
    badge: 'Administrator',
    requiresInvite: true,
    accent: 'from-rose-500/20 to-purple-500/15',
    description: 'Manage invitations, role approvals, and faculty-to-project assignments.',
  },
];

export const LoginPage = ({ initialMode = 'login', activePath = null } = {}) => {
  const { login, register } = useApp();
  const { navigate } = useRouter();
  const prefersReducedMotion = useReducedMotion();

  const [authMode, setAuthMode] = useState(initialMode === 'register' ? 'register' : 'login'); // 'login' | 'register'
  const [selectedRole, setSelectedRole] = useState('student');
  const [invitationCode, setInvitationCode] = useState('');
  const [name, setName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [error, setError] = useState('');
  const [studentWizardOpen, setStudentWizardOpen] = useState(false);
  const registrationAttemptIdRef = useRef('');

  useEffect(() => {
    setAuthMode(initialMode === 'register' ? 'register' : 'login');
    setError('');
    setStudentWizardOpen(false);
  }, [initialMode]);

  useEffect(() => {
    registrationAttemptIdRef.current = '';
  }, [authMode, selectedRole, email, password]);

  const resolvedActivePath = activePath || (authMode === 'register' ? '/get-started' : '/login');

  const switchAuthMode = (nextMode) => {
    const mode = nextMode === 'register' ? 'register' : 'login';
    setAuthMode(mode);
    setError('');
    navigate(mode === 'register' ? '/get-started' : '/login');
  };

  const activeRoleMeta =
    REGISTRATION_ROLES.find((r) => r.id === selectedRole) || REGISTRATION_ROLES[0];

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (isSubmitting) return;
    setError('');
    setIsSubmitting(true);

    try {
      if (authMode === 'register') {
        if (!name.trim()) throw new Error('Please enter your full name.');
        if (!email.trim() || !email.includes('@') || !email.includes('.')) {
          throw new Error('Please enter a valid academic or personal email address.');
        }
        if (password.length < 8) {
          throw new Error('Password must contain at least 8 characters.');
        }
        if (password !== confirmPassword) {
          throw new Error('Passwords do not match. Please re-enter your password.');
        }
        if (activeRoleMeta.requiresInvite && !invitationCode.trim()) {
          throw new Error(
            `An administrator invitation or approval code is required to register as ${activeRoleMeta.label}.`
          );
        }

        if (!registrationAttemptIdRef.current) {
          registrationAttemptIdRef.current =
            typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function'
              ? crypto.randomUUID()
              : `reg_${Date.now()}_${Math.random().toString(36).slice(2, 10)}`;
        }

        await register(name.trim(), email.trim(), password, {
          role: selectedRole,
          invitationCode: invitationCode.trim(),
          registrationRequestId: registrationAttemptIdRef.current,
        });
      } else {
        if (!email.trim()) throw new Error('Please enter your email address.');
        if (!password) throw new Error('Please enter your password.');

        await login(email.trim(), password);
      }
    } catch (err) {
      const msg = err?.message || 'Authentication failed. Please verify your credentials.';
      if (authMode === 'register' && msg.toLowerCase().includes('timed out')) {
        setError(
          `${msg} If your account was already created on the server, click Create Account again or Sign In — Aetheris will prevent duplicate account creation.`
        );
      } else {
        setError(msg);
      }
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleQuickFill = (type) => {
    setError('');
    setAuthMode('login');
    if (type === 'student') {
      setEmail('student@academic.edu');
      setPassword('CapstonePass2026!');
    } else if (type === 'mentor') {
      setEmail('elena.vance@mit.edu');
      setPassword('CapstonePass2026!');
    }
  };

  if (authMode === 'register' && selectedRole === 'student' && studentWizardOpen) {
    return (
      <StudentOnboardingWizard
        initialStep={1}
        isAuthenticated={false}
        onCancelToLogin={() => {
          setStudentWizardOpen(false);
          setAuthMode('login');
          setError('');
        }}
      />
    );
  }

  return (
    <div className="relative min-h-screen w-full flex flex-col justify-between">
      {/* Consistent Public Navigation Bar */}
      <PublicNavbar activePath={resolvedActivePath} />

      {/* Main Split Grid: Interactive AI Universe + Auth Form Card */}
      <main className="max-w-7xl w-full mx-auto my-auto px-4 sm:px-6 lg:px-8 py-6 lg:py-8">
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-8 xl:gap-12 items-center">
          {/* Left Stage: AI Intelligence Core + Academic Journey */}
          <div className="lg:col-span-7 order-2 lg:order-1">
            <AuthUniverseStage activeRole={selectedRole} />
          </div>

          {/* Right Card: Animated Sign In / Create Account */}
          <div className="lg:col-span-5 order-1 lg:order-2 w-full">
            <motion.div
              initial={prefersReducedMotion ? false : { opacity: 0, y: 12 }}
              animate={{ opacity: 1, y: 0 }}
              transition={AE_SPRING}
              className="glass-modal rounded-3xl p-6 sm:p-8 border border-white/[0.12] relative overflow-hidden"
            >
              <div
                className="absolute -top-24 -right-24 w-64 h-64 rounded-full blur-[90px] pointer-events-none opacity-20"
                style={{ backgroundColor: '#00F2FE' }}
              />

              <div className="relative space-y-5">
                {/* Heading */}
                <div className="space-y-1.5">
                  <div className="flex items-center gap-2 flex-wrap">
                    <Badge variant="glacier" size="xs">
                      {authMode === 'register' ? activeRoleMeta.badge : 'Unified Sign In'}
                    </Badge>
                    <span className="text-[11px] text-[#94A3B8] font-mono-tabular">
                      MongoDB RBAC
                    </span>
                  </div>
                  <h2 className="text-xl sm:text-2xl font-bold text-white tracking-tight">
                    {authMode === 'register' ? 'Create Your Account' : 'Welcome Back'}
                  </h2>
                  <p className="text-xs text-[#94A3B8] leading-relaxed">
                    {authMode === 'register'
                      ? 'Choose your role to get started. Faculty and Admin accounts require an administrator invitation code.'
                      : 'Sign in with your email and password. Your workspace opens automatically from your verified account role.'}
                  </p>
                </div>

                {/* Animated Mode Switcher */}
                <div className="relative grid grid-cols-2 p-1 rounded-xl bg-white/[0.04] border border-white/[0.08]">
                  {[
                    { id: 'login', label: 'Sign In' },
                    { id: 'register', label: 'Create Account' },
                  ].map((tab) => {
                    const active = authMode === tab.id;
                    return (
                      <button
                        key={tab.id}
                        type="button"
                        onClick={() => switchAuthMode(tab.id)}
                        className={`relative z-10 py-2 rounded-lg text-xs font-semibold transition-colors ${
                          active ? 'text-[#06070B]' : 'text-[#94A3B8] hover:text-white'
                        }`}
                      >
                        {active && (
                          <motion.span
                            layoutId="ae-auth-mode-pill"
                            transition={AE_SPRING}
                            className="absolute inset-0 -z-10 rounded-lg bg-[#00F2FE] shadow-sm"
                          />
                        )}
                        <span className={active ? 'font-bold' : ''}>{tab.label}</span>
                      </button>
                    );
                  })}
                </div>

                {/* Error Banner */}
                <AnimatePresence>
                  {error && (
                    <motion.div
                      initial={{ opacity: 0, y: -4 }}
                      animate={{ opacity: 1, y: 0 }}
                      exit={{ opacity: 0, y: -4 }}
                      className="p-3 rounded-xl bg-[#F43F5E]/10 border border-[#F43F5E]/35 text-xs text-white flex items-start gap-2.5"
                    >
                      <AlertCircle className="w-4 h-4 text-[#F43F5E] shrink-0 mt-0.5" />
                      <span className="leading-relaxed">{error}</span>
                    </motion.div>
                  )}
                </AnimatePresence>

                <AnimatePresence mode="wait">
                  <motion.form
                    key={authMode}
                    initial={prefersReducedMotion ? false : { opacity: 0, x: authMode === 'login' ? -8 : 8 }}
                    animate={{ opacity: 1, x: 0 }}
                    exit={prefersReducedMotion ? undefined : { opacity: 0, x: authMode === 'login' ? 8 : -8 }}
                    transition={{ duration: 0.18 }}
                    onSubmit={handleSubmit}
                    className="space-y-3.5"
                  >
                    {/* Animated Role Cards (Registration Only) */}
                    {authMode === 'register' && (
                      <div className="space-y-2">
                        <label className="text-xs font-medium text-[#94A3B8] block">
                          Select Your Role *
                        </label>
                        <div className="grid grid-cols-1 gap-2">
                          {REGISTRATION_ROLES.map((r) => {
                            const RIcon = r.icon;
                            const isSelected = selectedRole === r.id;
                            return (
                              <motion.button
                                key={r.id}
                                type="button"
                                whileTap={prefersReducedMotion ? undefined : { scale: 0.99 }}
                                onClick={() => {
                                  setSelectedRole(r.id);
                                  setInvitationCode('');
                                  setError('');
                                }}
                                className={`p-3 rounded-xl border text-left transition-all flex items-start gap-3 ${
                                  isSelected
                                    ? `bg-gradient-to-r ${r.accent} border-[#00F2FE]/60`
                                    : 'bg-white/[0.02] border-white/[0.08] hover:bg-white/[0.05]'
                                }`}
                              >
                                <div
                                  className={`w-8 h-8 rounded-lg flex items-center justify-center shrink-0 ${
                                    isSelected
                                      ? 'bg-[#00F2FE]/20 text-[#00F2FE]'
                                      : 'bg-white/[0.06] text-[#94A3B8]'
                                  }`}
                                >
                                  <RIcon className="w-4 h-4" />
                                </div>
                                <div className="min-w-0 flex-1">
                                  <div className="flex items-center justify-between gap-2">
                                    <span className="text-xs font-bold text-white">{r.label}</span>
                                    <span
                                      className={`text-[9px] font-mono-tabular px-1.5 py-0.5 rounded-full border ${
                                        r.requiresInvite
                                          ? 'bg-amber-500/15 text-amber-300 border-amber-400/30'
                                          : 'bg-emerald-500/15 text-emerald-300 border-emerald-400/30'
                                      }`}
                                    >
                                      {r.requiresInvite ? 'Invite Required' : 'Open Signup'}
                                    </span>
                                  </div>
                                  <p className="text-[11px] text-[#94A3B8] mt-0.5 leading-snug">
                                    {r.description}
                                  </p>
                                </div>
                              </motion.button>
                            );
                          })}
                        </div>

                        {selectedRole === 'student' && (
                          <div className="flex items-center justify-between gap-2 pt-0.5 text-[11px] text-[#94A3B8]">
                            <span>New students complete a guided skill onboarding after signup.</span>
                            <button
                              type="button"
                              onClick={() => setStudentWizardOpen(true)}
                              className="shrink-0 font-semibold text-[#00F2FE] hover:underline"
                            >
                              Guided Wizard →
                            </button>
                          </div>
                        )}
                      </div>
                    )}

                    {/* Full Name (Register) */}
                    {authMode === 'register' && (
                      <div className="space-y-1">
                        <label htmlFor="auth-name" className="text-xs font-medium text-[#94A3B8]">
                          Full Name *
                        </label>
                        <div className="relative">
                          <User className="w-4 h-4 text-[#94A3B8] absolute left-3 top-3" strokeWidth={1.5} />
                          <input
                            id="auth-name"
                            type="text"
                            required
                            value={name}
                            onChange={(e) => setName(e.target.value)}
                            placeholder="e.g. Sai Prakash"
                            className="w-full text-xs pl-9 pr-3 py-2.5 rounded-xl glass-input"
                          />
                        </div>
                      </div>
                    )}

                    {/* Email */}
                    <div className="space-y-1">
                      <label htmlFor="auth-email" className="text-xs font-medium text-[#94A3B8]">
                        Email Address *
                      </label>
                      <div className="relative">
                        <Mail className="w-4 h-4 text-[#94A3B8] absolute left-3 top-3" strokeWidth={1.5} />
                        <input
                          id="auth-email"
                          type="email"
                          required
                          value={email}
                          onChange={(e) => setEmail(e.target.value)}
                          placeholder="yourname@university.edu"
                          className="w-full text-xs pl-9 pr-3 py-2.5 rounded-xl glass-input font-mono-tabular"
                        />
                      </div>
                    </div>

                    {/* Invitation Code */}
                    {authMode === 'register' && activeRoleMeta.requiresInvite && (
                      <div className="space-y-1.5 p-3 rounded-xl bg-[#F59E0B]/[0.06] border border-[#F59E0B]/30">
                        <label htmlFor="auth-invite" className="text-xs font-medium text-[#FBBF24] block">
                          Administrator Invitation / Approval Code *
                        </label>
                        <div className="relative">
                          <KeyRound className="w-4 h-4 text-[#F59E0B] absolute left-3 top-3" strokeWidth={1.5} />
                          <input
                            id="auth-invite"
                            type="text"
                            required
                            value={invitationCode}
                            onChange={(e) => setInvitationCode(e.target.value)}
                            placeholder="e.g. AETH-FAC-XXXXXXXX"
                            className="w-full text-xs pl-9 pr-3 py-2.5 rounded-xl glass-input font-mono-tabular"
                          />
                        </div>
                      </div>
                    )}

                    {/* Password */}
                    <div className="space-y-1">
                      <label htmlFor="auth-password" className="text-xs font-medium text-[#94A3B8]">
                        Password {authMode === 'register' && '(Min 8 chars)'} *
                      </label>
                      <div className="relative">
                        <Lock className="w-4 h-4 text-[#94A3B8] absolute left-3 top-3" strokeWidth={1.5} />
                        <input
                          id="auth-password"
                          type={showPassword ? 'text' : 'password'}
                          required
                          value={password}
                          onChange={(e) => setPassword(e.target.value)}
                          placeholder="Enter secure password"
                          className="w-full text-xs pl-9 pr-10 py-2.5 rounded-xl glass-input font-mono-tabular"
                        />
                        <button
                          type="button"
                          onClick={() => setShowPassword(!showPassword)}
                          aria-label={showPassword ? 'Hide password' : 'Show password'}
                          className="absolute right-3 top-3 text-[#94A3B8] hover:text-white"
                        >
                          {showPassword ? <EyeOff className="w-4 h-4" strokeWidth={1.5} /> : <Eye className="w-4 h-4" strokeWidth={1.5} />}
                        </button>
                      </div>
                    </div>

                    {/* Confirm Password */}
                    {authMode === 'register' && (
                      <div className="space-y-1">
                        <label htmlFor="auth-confirm-password" className="text-xs font-medium text-[#94A3B8]">
                          Confirm Password *
                        </label>
                        <div className="relative">
                          <Lock className="w-4 h-4 text-[#94A3B8] absolute left-3 top-3" strokeWidth={1.5} />
                          <input
                            id="auth-confirm-password"
                            type={showPassword ? 'text' : 'password'}
                            required
                            value={confirmPassword}
                            onChange={(e) => setConfirmPassword(e.target.value)}
                            placeholder="Re-enter your password"
                            className="w-full text-xs pl-9 pr-3 py-2.5 rounded-xl glass-input font-mono-tabular"
                          />
                        </div>
                      </div>
                    )}

                    <button
                      type="submit"
                      disabled={isSubmitting}
                      className="w-full py-3 px-4 rounded-xl text-xs font-bold btn-neon-cyan flex items-center justify-center gap-2 disabled:opacity-60"
                    >
                      {isSubmitting ? (
                        <span className="flex items-center gap-2">
                          <span className="w-3.5 h-3.5 border-2 border-current border-t-transparent rounded-full animate-spin" />
                          {authMode === 'register' ? 'Creating Account...' : 'Authenticating...'}
                        </span>
                      ) : (
                        <>
                          <span>
                            {authMode === 'register'
                              ? `Create ${activeRoleMeta.label} Account`
                              : 'Sign In to AETHERIS'}
                          </span>
                          <ArrowRight className="w-4 h-4" strokeWidth={2.5} />
                        </>
                      )}
                    </button>
                  </motion.form>
                </AnimatePresence>

                {/* Subtle Demo Quick Fill (Sign In only; role verified by backend) */}
                {authMode === 'login' && (
                  <div className="pt-3 border-t border-white/[0.08] flex items-center justify-between gap-2 text-[11px] text-[#94A3B8]">
                    <span>Quick fill:</span>
                    <div className="flex items-center gap-2.5">
                      <button
                        type="button"
                        onClick={() => handleQuickFill('student')}
                        className="hover:text-[#00F2FE] underline"
                      >
                        Student
                      </button>
                      <span>•</span>
                      <button
                        type="button"
                        onClick={() => handleQuickFill('mentor')}
                        className="hover:text-amber-400 underline"
                      >
                        Faculty
                      </button>
                    </div>
                  </div>
                )}

                {/* Navigation Links (Home / Get Started / Sign In) */}
                <div className="pt-3 border-t border-white/[0.08] flex flex-wrap items-center justify-between gap-2 text-[11px] text-[#94A3B8]">
                  <PublicLink to="/" className="hover:text-[#00F2FE] transition-colors">
                    ← Back to Home
                  </PublicLink>
                  {authMode === 'login' ? (
                    <span>
                      New to AETHERIS?{' '}
                      <PublicLink
                        to="/get-started"
                        className="font-semibold text-[#00F2FE] hover:underline"
                      >
                        Get Started
                      </PublicLink>
                    </span>
                  ) : (
                    <span>
                      Already have an account?{' '}
                      <PublicLink
                        to="/login"
                        className="font-semibold text-[#00F2FE] hover:underline"
                      >
                        Sign In
                      </PublicLink>
                    </span>
                  )}
                </div>
              </div>
            </motion.div>
          </div>
        </div>
      </main>

      {/* Footer */}
      <footer className="max-w-7xl w-full mx-auto px-4 sm:px-6 lg:px-8 pb-6 flex flex-col sm:flex-row items-center justify-between gap-2 text-[11px] font-mono-tabular text-[#94A3B8] pt-2">
        <span>AETHERIS • AI-Powered Project Management &amp; Mentorship</span>
        <span className="flex items-center gap-1.5 text-emerald-400">
          <span className="w-1.5 h-1.5 rounded-full bg-emerald-400" />
          HTTP-Only Flask Session • MongoDB Atlas
        </span>
      </footer>
    </div>
  );
};
