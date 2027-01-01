import React, { useState } from 'react';
import { motion } from 'framer-motion';
import {
  ArrowLeft,
  ArrowRight,
  CheckCircle2,
  ChevronDown,
  Eye,
  EyeOff,
  FileText,
  GraduationCap,
  Layers,
  LockKeyhole,
  Mail,
  MapPin,
  ShieldCheck,
  Sparkles,
  UserPlus,
  Users
} from 'lucide-react';
import { useApp } from '../../context/AppContext';
import { Badge } from '../common/Badge';
import {
  ResumeVisibilitySelector,
  SEMESTER_OPTIONS,
  TagChipInput,
  formatSemester
} from '../common/StudentProfileFields';

const portals = [
  {
    id: 'student',
    title: 'Student Workspace',
    eyebrow: 'Self-Registration',
    description: 'Plan and manage your project from idea to final report. Resolve doubts instantly with AI or escalate to mentors when needed.',
    highlights: ['AI Project Blueprint', 'Kanban & Timeline', 'PDF Export & Assessments'],
    action: 'Enter Student Portal',
    icon: GraduationCap,
    accent: {
      color: '#00F2FE',
      glow: 'rgba(0, 242, 254, 0.14)',
      panelBg: 'rgba(0, 242, 254, 0.05)',
      topLine: 'from-transparent via-[#00F2FE]/60 to-transparent',
      badge: 'border-[#00F2FE]/30 bg-[#00F2FE]/10 text-[#00F2FE]',
      pill: 'border-[#00F2FE]/30 bg-[#00F2FE]/[0.08] text-[#A5F3FC]',
      button: 'bg-[#00F2FE] text-[#06070B] shadow-[0_0_24px_rgba(0,242,254,0.28)] hover:bg-[#58F5FC]'
    },
    accountCreation: true
  },
  {
    id: 'mentor',
    title: 'Faculty & Mentor Hub',
    eyebrow: 'Provisioned Access',
    description: 'Monitor student team progress, inspect profiles and AI token usage, review milestones, and provide structured feedback.',
    highlights: ['Multi-Team Health Grid', 'Student Profile Modal', 'Token & Risk Oversight'],
    action: 'Enter Faculty Hub',
    icon: Users,
    accent: {
      color: '#F59E0B',
      glow: 'rgba(245, 158, 11, 0.14)',
      panelBg: 'rgba(245, 158, 11, 0.05)',
      topLine: 'from-transparent via-[#F59E0B]/60 to-transparent',
      badge: 'border-[#F59E0B]/30 bg-[#F59E0B]/10 text-[#FBBF24]',
      pill: 'border-[#F59E0B]/30 bg-[#F59E0B]/[0.08] text-[#FDE68A]',
      button: 'bg-[#F59E0B] text-[#160C02] shadow-[0_0_24px_rgba(245,158,11,0.22)] hover:bg-[#FFB52E]'
    },
    accountCreation: false
  },
  {
    id: 'admin',
    title: 'Administrative Dashboard',
    eyebrow: 'Institution Code',
    description: 'Manage platform access, provision faculty accounts, oversee institutional metrics, and inspect audit trails.',
    highlights: ['Faculty Provisioning', 'Institution Analytics', 'Audit Logs & Registry'],
    action: 'Enter Admin Console',
    icon: ShieldCheck,
    accent: {
      color: '#F43F5E',
      glow: 'rgba(244, 63, 94, 0.14)',
      panelBg: 'rgba(244, 63, 94, 0.05)',
      topLine: 'from-transparent via-[#F43F5E]/60 to-transparent',
      badge: 'border-[#F43F5E]/30 bg-[#F43F5E]/10 text-[#FB7185]',
      pill: 'border-[#F43F5E]/30 bg-[#F43F5E]/[0.08] text-[#FECDD3]',
      button: 'bg-[#F43F5E] text-white shadow-[0_0_24px_rgba(244,63,94,0.22)] hover:bg-[#FF5B78]'
    },
    accountCreation: true
  }
];

const initialAccount = {
  fullName: '',
  email: '',
  roleNumber: '',
  collegeName: '',
  department: '',
  program: '',
  semester: '',
  address: '',
  country: '',
  state: '',
  city: '',
  phone: '',
  bio: '',
  skills: [],
  interests: [],
  linkedinUrl: '',
  githubUrl: '',
  portfolioUrl: '',
  resumeVisibility: 'faculty_only',
  resumeUrl: '',
  collegeCode: '',
  collegeAddress: '',
  managerName: '',
  managerEmail: '',
  managerPhone: '',
  password: '',
  confirmPassword: ''
};

const RegisterSection = ({ icon: Icon, title, subtitle, isOpen, onToggle, children, badge }) => (
  <div className="glass-panel rounded-2xl border border-white/[0.08] overflow-hidden">
    <button
      type="button"
      onClick={onToggle}
      aria-expanded={isOpen}
      className="w-full flex items-center justify-between gap-3 px-4 py-3 text-left hover:bg-white/[0.02] transition-colors"
    >
      <div className="flex items-center gap-2.5 min-w-0">
        <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-lg border border-[#00F2FE]/25 bg-[#00F2FE]/10 text-[#00F2FE]">
          <Icon className="h-3.5 w-3.5" strokeWidth={1.6} />
        </span>
        <div className="min-w-0">
          <div className="flex items-center gap-2">
            <span className="text-xs font-semibold text-white">{title}</span>
            {badge && (
              <span className="rounded px-1.5 py-0.5 font-mono-tabular text-[9px] uppercase tracking-wider bg-white/[0.06] text-[#94A3B8]">
                {badge}
              </span>
            )}
          </div>
          {subtitle && (
            <span className="block text-[10px] text-[#94A3B8] truncate">{subtitle}</span>
          )}
        </div>
      </div>
      <ChevronDown
        className={`h-4 w-4 shrink-0 text-[#94A3B8] transition-transform duration-200 ${
          isOpen ? 'rotate-180 text-[#00F2FE]' : ''
        }`}
      />
    </button>
    {isOpen && (
      <div className="space-y-3 border-t border-white/[0.06] px-4 py-4">
        {children}
      </div>
    )}
  </div>
);

const inputClass = 'w-full text-sm px-3.5 py-2.5 rounded-xl glass-input';

const roleForApi = (portal) => (portal === 'mentor' ? 'faculty' : portal === 'admin' ? 'administrator' : 'student');

export const LoginPage = ({ initialPortal = null, initialMode = 'login', onBack = null }) => {
  const { login, register, requestLoginOtp } = useApp();
  const [selectedPortal, setSelectedPortal] = useState(initialPortal);
  const [mode, setMode] = useState(initialMode);
  const [identifier, setIdentifier] = useState('');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [showRegisterPassword, setShowRegisterPassword] = useState(false);
  const [otp, setOtp] = useState('');
  const [authMethod, setAuthMethod] = useState('password');
  const [account, setAccount] = useState(initialAccount);
  const [openSections, setOpenSections] = useState({
    academic: true,
    location: true,
    additional: true,
    documents: true
  });
  const [rememberMe, setRememberMe] = useState(true);
  const [otpSent, setOtpSent] = useState(false);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [error, setError] = useState('');
  const [accountNotFound, setAccountNotFound] = useState(false);
  const [notice, setNotice] = useState('');

  const selectedPortalConfig = portals.find((portal) => portal.id === selectedPortal);

  const choosePortal = (portal) => {
    setSelectedPortal(portal);
    setMode('login');
    setAuthMethod('password');
    setOtpSent(false);
    setIdentifier('');
    setPassword('');
    setShowPassword(false);
    setShowRegisterPassword(false);
    setOtp('');
    setError('');
    setAccountNotFound(false);
    setNotice('');
  };

  const updateAccount = (field, value) => {
    setAccount((current) => ({ ...current, [field]: value }));
  };

  const toggleSection = (key) => {
    setOpenSections((current) => ({ ...current, [key]: !current[key] }));
  };

  const handleLogin = async (event) => {
    event.preventDefault();
    setError('');
    setAccountNotFound(false);
    setNotice('');

    if (!identifier.trim() || (authMethod === 'password' && !password) || (authMethod === 'otp' && !otp.trim())) {
      setError(authMethod === 'otp' ? 'Enter your account ID and the verification code.' : 'Enter your account ID and password.');
      return;
    }

    setIsSubmitting(true);
    try {
      await login({
        identifier: identifier.trim(),
        password: authMethod === 'password' ? password : undefined,
        otp: authMethod === 'otp' ? otp.trim() : undefined,
        role: roleForApi(selectedPortal),
        rememberMe
      });
    } catch (loginError) {
      if (loginError.data?.code === 'ACCOUNT_NOT_FOUND') {
        setAccountNotFound(true);
        setError('');
      } else if (loginError.data?.code === 'INVALID_CREDENTIALS') {
        setAccountNotFound(false);
        setError('Invalid email or password.');
      } else {
        setAccountNotFound(false);
        setError(loginError.message || 'Unable to sign in. Check your details and try again.');
      }
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleRequestOtp = async () => {
    setError('');
    setNotice('');
    if (!identifier.trim()) {
      setError('Enter your administrator email or ID before requesting a code.');
      return;
    }

    setIsSubmitting(true);
    try {
      const response = await requestLoginOtp({
        identifier: identifier.trim(),
        role: roleForApi(selectedPortal)
      });
      setOtpSent(true);
      setNotice(response.message || 'If this administrator account is eligible, a sign-in code has been sent to its registered email.');
    } catch (otpError) {
      setError(otpError.message || 'Unable to request a sign-in code.');
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleRegister = async (event) => {
    event.preventDefault();
    setError('');
    setNotice('');

    if (account.password.length < 8) {
      setError('Use a password with at least 8 characters.');
      return;
    }
    if (account.password !== account.confirmPassword) {
      setError('The passwords do not match.');
      return;
    }
    if (selectedPortal === 'student' && account.skills.length === 0) {
      setOpenSections((current) => ({ ...current, additional: true }));
      setError('Add at least one skill in Additional Info.');
      return;
    }
    if (
      selectedPortal === 'student' &&
      (!account.fullName.trim() ||
        !account.email.trim() ||
        !account.roleNumber.trim() ||
        !account.collegeName.trim() ||
        !account.department.trim() ||
        !account.program.trim() ||
        !account.semester)
    ) {
      setOpenSections((current) => ({ ...current, academic: true }));
      setError('Complete all required Academic Details fields.');
      return;
    }

    const registration = selectedPortal === 'student'
      ? {
          role: 'student',
          full_name: account.fullName.trim(),
          email: account.email.trim(),
          role_number: account.roleNumber.trim(),
          usn: account.roleNumber.trim(),
          college_name: account.collegeName.trim(),
          department: account.department.trim(),
          program: account.program.trim(),
          semester: account.semester,
          academic_year: account.semester,
          address: account.address.trim(),
          country: account.country.trim(),
          state: account.state.trim(),
          city: account.city.trim(),
          phone: account.phone.trim(),
          bio: account.bio.trim(),
          skills: account.skills,
          interests: account.interests,
          linkedin_url: account.linkedinUrl.trim(),
          github_url: account.githubUrl.trim(),
          portfolio_url: account.portfolioUrl.trim(),
          resume_visibility: account.resumeVisibility,
          resume_url: account.resumeUrl.trim(),
          password: account.password
        }
      : {
          role: 'administrator',
          college_name: account.collegeName.trim(),
          college_code: account.collegeCode.trim(),
          college_address: account.collegeAddress.trim(),
          manager_name: account.managerName.trim(),
          manager_email: account.managerEmail.trim(),
          manager_phone: account.managerPhone.trim(),
          password: account.password
        };

    setIsSubmitting(true);
    try {
      const response = await register(registration, rememberMe);
      setAccount(initialAccount);
      if (!response.authenticated) {
        setMode('login');
        setIdentifier(selectedPortal === 'student' ? registration.email : registration.manager_email);
        setPassword('');
        setNotice(response.message || 'Account request submitted. Check your institutional email for verification before signing in.');
      }
    } catch (registrationError) {
      setError(registrationError.message || 'Unable to create the account. Check your details and try again.');
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleCreateAccountFromError = () => {
    const trimmedIdentifier = identifier.trim();
    if (trimmedIdentifier.includes('@')) {
      setAccount((current) => ({
        ...current,
        ...(selectedPortal === 'admin'
          ? { managerEmail: trimmedIdentifier }
          : { email: trimmedIdentifier })
      }));
    }
    setAccountNotFound(false);
    setError('');
    setNotice('');
    setMode('register');
  };

  const renderMessages = () => (
    <>
      {accountNotFound && (
        <div
          role="alert"
          className="rounded-xl border border-[#00F2FE]/25 bg-[#00F2FE]/[0.06] px-4 py-3 text-xs flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3"
        >
          <div className="space-y-0.5 min-w-0">
            <p className="font-semibold text-white">No account found</p>
            <p className="text-[#A8B4C7] leading-relaxed">
              {selectedPortalConfig?.accountCreation
                ? "You can register to get started."
                : "Contact your institution administrator for access."}
            </p>
          </div>
          {selectedPortalConfig?.accountCreation && (
            <button
              type="button"
              onClick={handleCreateAccountFromError}
              className="shrink-0 inline-flex items-center justify-center gap-1.5 rounded-xl bg-[#00F2FE] px-3.5 py-2 text-xs font-bold text-[#06070B] shadow-[0_0_20px_rgba(0,242,254,0.28)] hover:bg-[#58F5FC] transition-colors"
            >
              <UserPlus className="h-3.5 w-3.5" strokeWidth={2} />
              Create New Account
            </button>
          )}
        </div>
      )}
      {error && (
        <div role="alert" className="rounded-xl border border-[#F43F5E]/25 bg-[#F43F5E]/10 px-3.5 py-2.5 text-xs text-[#FDA4AF]">
          {error}
        </div>
      )}
      {notice && (
        <div role="status" className="rounded-xl border border-emerald-500/25 bg-emerald-500/10 px-3.5 py-2.5 text-xs text-emerald-300">
          {notice}
        </div>
      )}
    </>
  );

  return (
    <div className="relative min-h-screen flex flex-col">
      {/* Clean Top Bar (prevents clipping on all viewports) */}
      <header className="sticky top-0 z-30 h-16 border-b border-white/[0.07] bg-[#06070B]/70 backdrop-blur-xl">
        <div className="max-w-6xl mx-auto h-full px-4 sm:px-6 flex items-center justify-between gap-4">
          <button
            type="button"
            onClick={() => (onBack ? onBack() : choosePortal(null))}
            className="flex items-center gap-3 text-left focus:outline-none focus-visible:ring-2 focus-visible:ring-[#00F2FE]/50 rounded-xl"
          >
            <div className="relative flex h-9 w-9 items-center justify-center rounded-xl border border-[#00F2FE]/30 bg-[#00F2FE]/10 shadow-[0_0_20px_rgba(0,242,254,0.18)]">
              <Layers className="h-4 w-4 text-[#00F2FE]" strokeWidth={1.7} />
            </div>
            <div className="leading-tight">
              <p className="font-mono-tabular text-sm font-bold tracking-wider text-white">Aetheris OS</p>
              <p className="font-mono-tabular text-[9px] tracking-[0.14em] text-[#94A3B8]">AI ACADEMIC PROJECT MENTOR</p>
            </div>
          </button>

          {onBack && (
            <button
              type="button"
              onClick={onBack}
              className="inline-flex items-center gap-1.5 rounded-xl border border-white/[0.1] bg-white/[0.04] hover:bg-white/[0.08] px-3.5 py-2 text-xs font-medium text-[#CBD5E1] hover:text-white transition-colors"
            >
              <ArrowLeft className="h-3.5 w-3.5" />
              Back to Overview
            </button>
          )}
        </div>
      </header>

      <main className="flex-1 flex items-center justify-center px-4 sm:px-6 py-10">
        <motion.div
          initial={{ opacity: 0, y: 12 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.35, ease: 'easeOut' }}
          className="w-full max-w-6xl"
        >
          {!selectedPortal ? (
            <section aria-labelledby="portal-selection-heading" className="w-full">
              <div className="text-center mb-10">
                <span className="inline-flex items-center gap-2 rounded-full border border-[#00F2FE]/35 bg-[#00F2FE]/[0.06] px-3.5 py-1.5 text-[10px] font-semibold tracking-[0.16em] text-[#A5F3FC] shadow-[0_0_24px_rgba(0,242,254,0.12)]">
                  <span aria-hidden="true" className="h-1.5 w-1.5 rounded-full bg-[#00F2FE] shadow-[0_0_10px_rgba(0,242,254,0.9)] animate-pulse" />
                  ROLE-BASED ACADEMIC WORKSPACE
                </span>
                <h1 id="portal-selection-heading" className="mt-5 bg-gradient-to-r from-white via-white to-[#8CECF2] bg-clip-text text-3xl font-bold tracking-[-0.04em] text-transparent sm:text-4xl lg:text-5xl">
                  Welcome to Aetheris OS
                </h1>
                <p className="mt-3 text-sm text-[#A8B4C7] sm:text-base max-w-xl mx-auto">
                  Select your institutional portal to sign in or create your workspace account.
                </p>
              </div>
              <div className="grid grid-cols-1 gap-5 lg:grid-cols-3">
                {portals.map((portal, index) => {
                  const Icon = portal.icon;
                  return (
                    <motion.button
                      key={portal.id}
                      type="button"
                      initial={{ opacity: 0, y: 16 }}
                      animate={{ opacity: 1, y: 0 }}
                      transition={{ duration: 0.35, delay: index * 0.06 }}
                      onClick={() => choosePortal(portal.id)}
                      aria-label={`${portal.action} for ${portal.title}`}
                      className="glass-panel-interactive group relative flex flex-col overflow-hidden rounded-3xl border border-white/[0.1] p-6 sm:p-7 text-left focus:outline-none focus-visible:ring-2 focus-visible:ring-white/70"
                      style={{
                        background: 'rgba(12, 15, 23, 0.48)',
                        backdropFilter: 'blur(36px) saturate(150%)',
                        WebkitBackdropFilter: 'blur(36px) saturate(150%)',
                        boxShadow: `inset 0 1px 0 rgba(255,255,255,0.14), 0 14px 36px rgba(0,0,0,0.38), 0 0 28px ${portal.accent.glow}`
                      }}
                    >
                      {/* Top Hairline Accent */}
                      <span
                        aria-hidden="true"
                        className={`pointer-events-none absolute top-0 left-6 right-6 h-px bg-gradient-to-r ${portal.accent.topLine} opacity-60 group-hover:opacity-100 transition-opacity`}
                      />
                      <div className="flex items-center justify-between gap-2 mb-5">
                        <span className={`flex h-12 w-12 items-center justify-center rounded-2xl border shadow-[inset_0_1px_0_rgba(255,255,255,0.16)] ${portal.accent.badge}`}>
                          <Icon className="h-5 w-5" strokeWidth={1.6} />
                        </span>
                        <span className={`rounded-full border px-2.5 py-1 font-mono-tabular text-[9px] font-semibold uppercase tracking-[0.12em] ${portal.accent.pill}`}>
                          {portal.eyebrow}
                        </span>
                      </div>

                      <span className="text-lg font-semibold tracking-[-0.025em] text-white">
                        {portal.title}
                      </span>
                      <span className="mt-2 text-xs leading-relaxed text-[#A8B4C7]">
                        {portal.description}
                      </span>

                      <ul className="mt-5 mb-6 space-y-2 text-xs text-[#CBD5E1]">
                        {portal.highlights.map((point) => (
                          <li key={point} className="flex items-center gap-2">
                            <CheckCircle2 className="h-3.5 w-3.5 shrink-0" style={{ color: portal.accent.color }} />
                            <span>{point}</span>
                          </li>
                        ))}
                      </ul>

                      <span className={`mt-auto inline-flex w-full items-center justify-between rounded-xl px-4 py-3 text-xs font-bold transition-colors ${portal.accent.button}`}>
                        {portal.action}
                        <ArrowRight aria-hidden="true" className="h-4 w-4 transition-transform group-hover:translate-x-0.5" />
                      </span>
                    </motion.button>
                  );
                })}
              </div>
            </section>
          ) : (
            <section className="glass-modal relative overflow-hidden rounded-3xl border border-white/[0.12] shadow-2xl">
              <span
                aria-hidden="true"
                className={`pointer-events-none absolute top-0 left-0 right-0 h-px bg-gradient-to-r ${selectedPortalConfig.accent.topLine}`}
              />

              {mode === 'login' ? (
                <div className="grid grid-cols-1 lg:grid-cols-12">
                  {/* Left Branded Portal Panel */}
                  <div
                    className="lg:col-span-5 relative p-6 sm:p-8 flex flex-col justify-between border-b lg:border-b-0 lg:border-r border-white/[0.08]"
                    style={{ background: selectedPortalConfig.accent.panelBg }}
                  >
                    <div className="space-y-5">
                      <button
                        type="button"
                        onClick={() => choosePortal(null)}
                        className="inline-flex items-center gap-1.5 text-xs text-[#CBD5E1] hover:text-white transition-colors"
                      >
                        <ArrowLeft className="w-3.5 h-3.5" /> All portals
                      </button>

                      <div className="flex items-center gap-3 pt-1">
                        <span className={`flex h-12 w-12 items-center justify-center rounded-2xl border ${selectedPortalConfig.accent.badge}`}>
                          <selectedPortalConfig.icon className="h-5 w-5" strokeWidth={1.6} />
                        </span>
                        <div>
                          <span className={`inline-block rounded-full border px-2 py-0.5 font-mono-tabular text-[9px] uppercase tracking-wider ${selectedPortalConfig.accent.pill}`}>
                            {selectedPortalConfig.eyebrow}
                          </span>
                          <h2 className="mt-1 text-lg font-bold text-white">
                            {selectedPortalConfig.title}
                          </h2>
                        </div>
                      </div>

                      <p className="text-xs sm:text-[13px] leading-relaxed text-[#CBD5E1]">
                        {selectedPortalConfig.description}
                      </p>

                      <ul className="space-y-2.5 pt-1 text-xs text-[#E2E8F0]">
                        {selectedPortalConfig.highlights.map((point) => (
                          <li key={point} className="flex items-center gap-2.5">
                            <CheckCircle2
                              className="h-4 w-4 shrink-0"
                              style={{ color: selectedPortalConfig.accent.color }}
                            />
                            <span>{point}</span>
                          </li>
                        ))}
                      </ul>
                    </div>

                    <div className="mt-8 pt-4 border-t border-white/[0.08] flex items-center gap-2 text-[11px] text-[#94A3B8]">
                      <ShieldCheck className="h-4 w-4 text-[#14B8A6] shrink-0" strokeWidth={1.6} />
                      <span>Role-isolated access protected by encrypted sessions</span>
                    </div>
                  </div>

                  {/* Right Sign-In Form Panel */}
                  <div className="lg:col-span-7 p-6 sm:p-8 flex flex-col justify-center">
                    {/* Quick Portal Switcher */}
                    <div className="mb-6 flex flex-wrap items-center gap-1.5 rounded-xl bg-white/[0.03] border border-white/[0.07] p-1 w-fit">
                      {portals.map((p) => {
                        const active = p.id === selectedPortal;
                        return (
                          <button
                            key={p.id}
                            type="button"
                            onClick={() => choosePortal(p.id)}
                            className={`rounded-lg px-3 py-1.5 text-[11px] font-medium transition-all ${
                              active
                                ? 'bg-white/[0.1] text-white shadow-sm'
                                : 'text-[#94A3B8] hover:text-white'
                            }`}
                          >
                            {p.id === 'mentor' ? 'Faculty' : p.id === 'admin' ? 'Admin' : 'Student'}
                          </button>
                        );
                      })}
                    </div>

                    <div className="mb-6">
                      <h1 className="text-2xl font-bold tracking-tight text-white">
                        Sign in to continue
                      </h1>
                      <p className="text-xs sm:text-sm text-[#94A3B8] mt-1">
                        {selectedPortal === 'mentor'
                          ? 'Use the faculty credentials provisioned by your institution.'
                          : 'Enter your registered institutional credentials for this portal.'}
                      </p>
                    </div>

                    <form onSubmit={handleLogin} className="space-y-4">
                      <label className="block space-y-1.5">
                        <span className="text-xs font-medium text-[#CBD5E1]">
                          {selectedPortal === 'student' ? 'College email, username, or USN' :
                            selectedPortal === 'mentor' ? 'Faculty email or faculty ID' :
                              'Administrator email or administrator ID'}
                        </span>
                        <div className="relative">
                          <Mail className="w-4 h-4 text-[#94A3B8] absolute left-3.5 top-3" strokeWidth={1.5} />
                          <input
                            type="text"
                            autoComplete="username"
                            value={identifier}
                            onChange={(event) => {
                              setIdentifier(event.target.value);
                              if (accountNotFound) setAccountNotFound(false);
                            }}
                            placeholder={selectedPortal === 'student' ? 'name@college.edu or USN' : 'name@college.edu or account ID'}
                            className={`${inputClass} pl-10`}
                            disabled={isSubmitting}
                            required
                          />
                        </div>
                      </label>

                      {selectedPortal === 'admin' && (
                        <div className="flex gap-2 p-1 rounded-xl bg-white/[0.03] border border-white/[0.08]">
                          {[
                            { id: 'password', label: 'Password' },
                            { id: 'otp', label: 'Email one-time code' }
                          ].map((method) => (
                            <button
                              key={method.id}
                              type="button"
                              onClick={() => {
                                setAuthMethod(method.id);
                                setError('');
                                setAccountNotFound(false);
                                setNotice('');
                              }}
                              className={`flex-1 rounded-lg px-3 py-2 text-xs transition-colors ${
                                authMethod === method.id ? 'bg-white/[0.1] text-white' : 'text-[#94A3B8] hover:text-white'
                              }`}
                            >
                              {method.label}
                            </button>
                          ))}
                        </div>
                      )}

                      {authMethod === 'password' ? (
                        <label className="block space-y-1.5">
                          <span className="text-xs font-medium text-[#CBD5E1]">Password</span>
                          <div className="relative">
                            <LockKeyhole className="w-4 h-4 text-[#94A3B8] absolute left-3.5 top-3" strokeWidth={1.5} />
                            <input
                              type={showPassword ? 'text' : 'password'}
                              autoComplete="current-password"
                              value={password}
                              onChange={(event) => setPassword(event.target.value)}
                              placeholder="Enter your password"
                              className={`${inputClass} pl-10 pr-10`}
                              disabled={isSubmitting}
                              required
                            />
                            <button
                              type="button"
                              onClick={() => setShowPassword((prev) => !prev)}
                              aria-label={showPassword ? 'Hide password' : 'Show password'}
                              className="absolute right-3 top-2.5 p-0.5 text-[#94A3B8] hover:text-white transition-colors"
                            >
                              {showPassword ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                            </button>
                          </div>
                        </label>
                      ) : (
                        <div className="space-y-2">
                          <label className="block space-y-1.5">
                            <span className="text-xs font-medium text-[#CBD5E1]">One-time code</span>
                            <input
                              type="text"
                              inputMode="numeric"
                              autoComplete="one-time-code"
                              value={otp}
                              onChange={(event) => setOtp(event.target.value)}
                              placeholder="Enter the code sent to your email"
                              className={inputClass}
                              disabled={isSubmitting}
                              required
                            />
                          </label>
                          <button
                            type="button"
                            onClick={handleRequestOtp}
                            disabled={isSubmitting}
                            className="text-xs text-[#38BDF8] hover:text-[#00F2FE] disabled:opacity-50"
                          >
                            {otpSent ? 'Resend code' : 'Send a one-time code'}
                          </button>
                        </div>
                      )}

                      <label className="flex items-center gap-2 text-xs text-[#94A3B8] cursor-pointer">
                        <input
                          type="checkbox"
                          checked={rememberMe}
                          onChange={(event) => setRememberMe(event.target.checked)}
                          className="h-3.5 w-3.5 accent-[#00F2FE]"
                        />
                        Keep me signed in on this device
                      </label>

                      {renderMessages()}

                      <button
                        type="submit"
                        disabled={isSubmitting}
                        className={`w-full py-3 px-4 rounded-xl text-sm font-bold transition-all disabled:opacity-60 disabled:cursor-not-allowed flex items-center justify-center gap-2 ${selectedPortalConfig.accent.button}`}
                      >
                        {isSubmitting ? 'Signing in...' : <>Sign in to {selectedPortal === 'mentor' ? 'Faculty Hub' : selectedPortal === 'admin' ? 'Admin Console' : 'Workspace'} <ArrowRight className="w-4 h-4" /></>}
                      </button>

                      {selectedPortalConfig.accountCreation && (
                        <p className="text-center text-xs text-[#94A3B8] pt-1">
                          New to Aetheris?{' '}
                          <button
                            type="button"
                            onClick={() => {
                              setMode('register');
                              setError('');
                              setAccountNotFound(false);
                              setNotice('');
                            }}
                            className="text-[#00F2FE] hover:text-[#58F5FC] font-semibold"
                          >
                            Create {selectedPortal === 'admin' ? 'institution admin' : 'student'} account
                          </button>
                        </p>
                      )}
                      {selectedPortal === 'mentor' && (
                        <p className="text-center text-[11px] text-[#64748B]">
                          Faculty access is provisioned by your institution administrator.
                        </p>
                      )}
                    </form>
                  </div>
                </div>
              ) : (
                <div className="p-6 sm:p-8">
                  <div className="flex flex-wrap items-center justify-between gap-3 mb-6">
                    <button
                      type="button"
                      onClick={() => choosePortal(null)}
                      className="text-xs text-[#94A3B8] hover:text-white flex items-center gap-1.5"
                    >
                      <ArrowLeft className="w-3.5 h-3.5" /> All portals
                    </button>
                    <button
                      type="button"
                      onClick={() => { setMode('login'); setError(''); setAccountNotFound(false); setNotice(''); }}
                      className="text-xs text-[#00F2FE] hover:text-[#58F5FC] font-medium"
                    >
                      Already registered? Sign in
                    </button>
                  </div>

                  <div className={selectedPortal === 'student' ? 'max-w-3xl mx-auto' : 'max-w-2xl mx-auto'}>
                    <div className="text-center mb-6">
                      <Badge variant={selectedPortal === 'admin' ? 'coral' : 'glacier'} size="xs">
                        {selectedPortalConfig.title}
                      </Badge>
                      <h1 className="text-2xl font-bold text-[#F1F5F9] mt-3">
                        Create your account
                      </h1>
                      <p className="text-sm text-[#94A3B8] mt-1.5">
                        Enter your institutional details to create your workspace profile.
                      </p>
                    </div>

                    <form onSubmit={handleRegister} className="space-y-4">
                  {selectedPortal === 'student' ? (
                    <div className="space-y-3">
                      <RegisterSection
                        icon={GraduationCap}
                        title="Academic Details"
                        subtitle="Identity, degree program, USN, branch, and semester"
                        badge="Required"
                        isOpen={openSections.academic}
                        onToggle={() => toggleSection('academic')}
                      >
                        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                          <label className="space-y-1.5">
                            <span className="text-[11px] font-medium text-[#CBD5E1]">Full name *</span>
                            <input value={account.fullName} onChange={(event) => updateAccount('fullName', event.target.value)} className={inputClass} autoComplete="name" required />
                          </label>
                          <label className="space-y-1.5">
                            <span className="text-[11px] font-medium text-[#CBD5E1]">College email *</span>
                            <input type="email" value={account.email} onChange={(event) => updateAccount('email', event.target.value)} className={inputClass} autoComplete="email" placeholder="you@college.edu" required />
                          </label>
                          <label className="space-y-1.5">
                            <span className="text-[11px] font-medium text-[#CBD5E1]">Degree Program *</span>
                            <input value={account.program} onChange={(event) => updateAccount('program', event.target.value)} className={inputClass} placeholder="e.g. Bachelor of Engineering (B.E/B.Tech)" required />
                          </label>
                          <label className="space-y-1.5">
                            <span className="text-[11px] font-medium text-[#CBD5E1]">USN / Registration Number *</span>
                            <input value={account.roleNumber} onChange={(event) => updateAccount('roleNumber', event.target.value)} className={`${inputClass} font-mono-tabular`} placeholder="e.g. CS2024001" autoComplete="off" required />
                          </label>
                          <label className="space-y-1.5 sm:col-span-2">
                            <span className="text-[11px] font-medium text-[#CBD5E1]">College Name *</span>
                            <input value={account.collegeName} onChange={(event) => updateAccount('collegeName', event.target.value)} className={inputClass} autoComplete="organization" required />
                          </label>
                          <label className="space-y-1.5">
                            <span className="text-[11px] font-medium text-[#CBD5E1]">Department / Branch *</span>
                            <input value={account.department} onChange={(event) => updateAccount('department', event.target.value)} className={inputClass} placeholder="e.g. Artificial Intelligence and Machine Learning" required />
                          </label>
                          <label className="space-y-1.5">
                            <span className="text-[11px] font-medium text-[#CBD5E1]">Semester *</span>
                            <select value={account.semester} onChange={(event) => updateAccount('semester', event.target.value)} className={inputClass} required>
                              <option value="" className="bg-[#11141C]">Select semester</option>
                              {SEMESTER_OPTIONS.map((sem) => (
                                <option key={sem} value={sem} className="bg-[#11141C]">
                                  {formatSemester(sem)}
                                </option>
                              ))}
                            </select>
                          </label>
                        </div>
                      </RegisterSection>

                      <RegisterSection
                        icon={MapPin}
                        title="Location"
                        subtitle="Street address, city, state, and country"
                        badge="Optional"
                        isOpen={openSections.location}
                        onToggle={() => toggleSection('location')}
                      >
                        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                          <label className="space-y-1.5 sm:col-span-2">
                            <span className="text-[11px] font-medium text-[#CBD5E1]">Street Address</span>
                            <input value={account.address} onChange={(event) => updateAccount('address', event.target.value)} className={inputClass} autoComplete="street-address" placeholder="House / Street / Area" />
                          </label>
                          <label className="space-y-1.5">
                            <span className="text-[11px] font-medium text-[#CBD5E1]">Country</span>
                            <input value={account.country} onChange={(event) => updateAccount('country', event.target.value)} className={inputClass} placeholder="e.g. India" autoComplete="country-name" />
                          </label>
                          <label className="space-y-1.5">
                            <span className="text-[11px] font-medium text-[#CBD5E1]">State</span>
                            <input value={account.state} onChange={(event) => updateAccount('state', event.target.value)} className={inputClass} placeholder="e.g. Karnataka" autoComplete="address-level1" />
                          </label>
                          <label className="space-y-1.5 sm:col-span-2">
                            <span className="text-[11px] font-medium text-[#CBD5E1]">City</span>
                            <input value={account.city} onChange={(event) => updateAccount('city', event.target.value)} className={inputClass} placeholder="e.g. Bengaluru Urban" autoComplete="address-level2" />
                          </label>
                        </div>
                      </RegisterSection>

                      <RegisterSection
                        icon={Sparkles}
                        title="Additional Info"
                        subtitle="Skills, interests, LinkedIn, and optional contact links"
                        badge="Skills required"
                        isOpen={openSections.additional}
                        onToggle={() => toggleSection('additional')}
                      >
                        <TagChipInput
                          label="Skills *"
                          values={account.skills}
                          onChange={(value) => updateAccount('skills', value)}
                          placeholder="e.g. Google Cloud, Machine learning, MongoDB"
                          maxItems={50}
                          tone="cyan"
                          helperText="Press Enter or comma to add each skill. At least one skill is required."
                        />
                        <TagChipInput
                          label="Interests"
                          values={account.interests}
                          onChange={(value) => updateAccount('interests', value)}
                          placeholder="e.g. Artificial Intelligence, Data Science"
                          maxItems={25}
                          tone="teal"
                          helperText="Add up to 25 research or domain interests."
                        />
                        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                          <label className="space-y-1.5">
                            <span className="text-[11px] font-medium text-[#CBD5E1]">LinkedIn Profile URL</span>
                            <input type="url" value={account.linkedinUrl} onChange={(event) => updateAccount('linkedinUrl', event.target.value)} className={inputClass} placeholder="https://linkedin.com/in/your-handle" />
                          </label>
                          <label className="space-y-1.5">
                            <span className="text-[11px] font-medium text-[#CBD5E1]">Phone Number</span>
                            <input type="tel" value={account.phone} onChange={(event) => updateAccount('phone', event.target.value)} className={inputClass} autoComplete="tel" />
                          </label>
                          <label className="space-y-1.5">
                            <span className="text-[11px] font-medium text-[#CBD5E1]">GitHub URL (optional)</span>
                            <input type="url" value={account.githubUrl} onChange={(event) => updateAccount('githubUrl', event.target.value)} className={inputClass} placeholder="https://github.com/username" />
                          </label>
                          <label className="space-y-1.5">
                            <span className="text-[11px] font-medium text-[#CBD5E1]">Portfolio URL (optional)</span>
                            <input type="url" value={account.portfolioUrl} onChange={(event) => updateAccount('portfolioUrl', event.target.value)} className={inputClass} placeholder="https://your-site.dev" />
                          </label>
                        </div>
                      </RegisterSection>

                      <RegisterSection
                        icon={FileText}
                        title="Documents"
                        subtitle="Resume visibility control and link"
                        badge="Optional"
                        isOpen={openSections.documents}
                        onToggle={() => toggleSection('documents')}
                      >
                        <div className="space-y-1.5">
                          <span className="text-[11px] font-medium text-[#CBD5E1]">Resume Visibility</span>
                          <ResumeVisibilitySelector
                            value={account.resumeVisibility}
                            onChange={(value) => updateAccount('resumeVisibility', value)}
                          />
                        </div>
                        <label className="block space-y-1.5">
                          <span className="text-[11px] font-medium text-[#CBD5E1]">Resume URL</span>
                          <input type="url" value={account.resumeUrl} onChange={(event) => updateAccount('resumeUrl', event.target.value)} className={inputClass} placeholder="https://drive.google.com/... or hosted PDF link" />
                          <span className="block text-[10px] text-[#64748B]">
                            Provide a shareable http(s) link to your resume PDF. Visibility determines who can view it.
                          </span>
                        </label>
                      </RegisterSection>
                    </div>
                  ) : (
                    <>
                      <div className="rounded-xl border border-[#F43F5E]/20 bg-[#F43F5E]/5 px-3.5 py-2.5 text-xs text-[#FDA4AF]">
                        Institution registration is subject to server-side college-code verification and administrator approval.
                      </div>
                      <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                        <label className="space-y-1.5">
                          <span className="text-xs font-medium text-[#CBD5E1]">College name *</span>
                          <input value={account.collegeName} onChange={(event) => updateAccount('collegeName', event.target.value)} className={inputClass} autoComplete="organization" required />
                        </label>
                        <label className="space-y-1.5">
                          <span className="text-xs font-medium text-[#CBD5E1]">College verification code *</span>
                          <input value={account.collegeCode} onChange={(event) => updateAccount('collegeCode', event.target.value)} className={inputClass} required />
                        </label>
                        <label className="space-y-1.5 sm:col-span-2">
                          <span className="text-xs font-medium text-[#CBD5E1]">College address *</span>
                          <div className="relative">
                            <MapPin className="w-4 h-4 text-[#94A3B8] absolute left-3.5 top-3" strokeWidth={1.5} />
                            <input value={account.collegeAddress} onChange={(event) => updateAccount('collegeAddress', event.target.value)} className={`${inputClass} pl-10`} autoComplete="street-address" required />
                          </div>
                        </label>
                        <label className="space-y-1.5">
                          <span className="text-xs font-medium text-[#CBD5E1]">Manager / administrator name *</span>
                          <input value={account.managerName} onChange={(event) => updateAccount('managerName', event.target.value)} className={inputClass} autoComplete="name" required />
                        </label>
                        <label className="space-y-1.5">
                          <span className="text-xs font-medium text-[#CBD5E1]">Institutional email *</span>
                          <input type="email" value={account.managerEmail} onChange={(event) => updateAccount('managerEmail', event.target.value)} className={inputClass} autoComplete="email" required />
                        </label>
                        <label className="space-y-1.5 sm:col-span-2">
                          <span className="text-xs font-medium text-[#CBD5E1]">Contact phone (optional)</span>
                          <input type="tel" value={account.managerPhone} onChange={(event) => updateAccount('managerPhone', event.target.value)} className={inputClass} autoComplete="tel" />
                        </label>
                      </div>
                    </>
                  )}

                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                    <label className="space-y-1.5">
                      <span className="text-xs font-medium text-[#CBD5E1]">Password *</span>
                      <div className="relative">
                        <input
                          type={showRegisterPassword ? 'text' : 'password'}
                          value={account.password}
                          onChange={(event) => updateAccount('password', event.target.value)}
                          className={`${inputClass} pr-10`}
                          autoComplete="new-password"
                          minLength={8}
                          required
                        />
                        <button
                          type="button"
                          onClick={() => setShowRegisterPassword((prev) => !prev)}
                          aria-label={showRegisterPassword ? 'Hide password' : 'Show password'}
                          className="absolute right-3 top-2.5 p-0.5 text-[#94A3B8] hover:text-white transition-colors"
                        >
                          {showRegisterPassword ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                        </button>
                      </div>
                    </label>
                    <label className="space-y-1.5">
                      <span className="text-xs font-medium text-[#CBD5E1]">Confirm password *</span>
                      <input
                        type={showRegisterPassword ? 'text' : 'password'}
                        value={account.confirmPassword}
                        onChange={(event) => updateAccount('confirmPassword', event.target.value)}
                        className={inputClass}
                        autoComplete="new-password"
                        minLength={8}
                        required
                      />
                    </label>
                  </div>

                  {renderMessages()}

                  <button
                    type="submit"
                    disabled={isSubmitting}
                    className={`w-full py-3 px-4 rounded-xl text-sm font-bold transition-all disabled:opacity-60 disabled:cursor-not-allowed flex items-center justify-center gap-2 ${selectedPortalConfig.accent.button}`}
                  >
                    {isSubmitting ? 'Submitting account...' : <>Create account <ArrowRight className="w-4 h-4" /></>}
                  </button>

                  <p className="text-center text-xs text-[#94A3B8]">
                    Already registered?{' '}
                    <button type="button" onClick={() => { setMode('login'); setError(''); setNotice(''); }} className="text-[#00F2FE] hover:text-[#58F5FC] font-medium">
                      Sign in
                    </button>
                  </p>
                </form>
                  </div>
                </div>
              )}
            </section>
          )}

          <p className="mt-7 flex items-center justify-center gap-2 text-center text-[10px] tracking-wide text-[#718096]">
            <ShieldCheck aria-hidden="true" className="h-3.5 w-3.5 text-[#94A3B8]" strokeWidth={1.6} />
            Authorized academic use only
          </p>
        </motion.div>
      </main>
    </div>
  );
};
