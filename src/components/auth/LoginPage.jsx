import React, { useState, useEffect, useRef } from 'react';
import { useApp } from '../../context/AppContext';
import {
  Layers,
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

const REGISTRATION_ROLES = [
  {
    id: 'student',
    label: 'Student',
    icon: GraduationCap,
    badge: 'Student Researcher',
    requiresInvite: false,
    defaultInviteCode: '',
    description: 'Submit project ideas, track milestones, and collaborate with your team.',
  },
  {
    id: 'faculty',
    label: 'Faculty / Mentor',
    icon: Users,
    badge: 'Faculty Advisor',
    requiresInvite: true,
    defaultInviteCode: 'AETHERIS_FACULTY_2026',
    description: 'Monitor assigned students & teams, review progress, and run mentor briefings.',
  },
  {
    id: 'admin',
    label: 'Admin',
    icon: ShieldCheck,
    badge: 'Administrator',
    requiresInvite: true,
    defaultInviteCode: 'AETHERIS_ADMIN_2026',
    description: 'Manage RBAC policies, issue invitations, and assign faculty mentors.',
  },
];

export const LoginPage = () => {
  const { login, register } = useApp();

  const [authMode, setAuthMode] = useState('login'); // 'login' | 'register'
  const [selectedRole, setSelectedRole] = useState('student');
  const [invitationCode, setInvitationCode] = useState('');
  const [name, setName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [error, setError] = useState('');
  const registrationAttemptIdRef = useRef('');

  useEffect(() => {
    // Reset attempt ID whenever user changes credentials or target role; preserved across same-attempt retries
    registrationAttemptIdRef.current = '';
  }, [authMode, selectedRole, email, password]);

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

  return (
    <div className="relative min-h-screen w-full flex flex-col justify-between py-8 px-4 sm:px-6">
      {/* Top Header */}
      <div className="max-w-6xl w-full mx-auto flex items-center justify-between">
        <div className="flex items-center gap-3">
          <div className="w-10 h-10 rounded-xl bg-white/[0.06] border border-white/[0.12] flex items-center justify-center shadow-inner">
            <Layers className="w-5 h-5 text-[#00F2FE]" strokeWidth={1.5} />
          </div>
          <div>
            <div className="flex items-center gap-2">
              <span className="font-mono-tabular text-base font-bold tracking-wider text-white">
                Aetheris OS
              </span>
              <span className="text-[10px] font-mono-tabular px-2 py-0.5 rounded bg-white/[0.06] text-[#CBD5E1] border border-white/[0.08]">
                Role-Verified Auth
              </span>
            </div>
            <p className="text-xs text-[#94A3B8]">
              Academic Project Management &amp; Mentorship Platform
            </p>
          </div>
        </div>

        <div className="hidden sm:flex items-center gap-2 text-xs font-mono-tabular text-[#94A3B8]">
          <span className="w-2 h-2 rounded-full bg-emerald-400 animate-pulse" />
          <span>MongoDB &amp; Flask API Active</span>
        </div>
      </div>

      {/* Main Authentication Card */}
      <div className="max-w-4xl w-full mx-auto my-auto py-6">
        <div className="glass-modal rounded-3xl p-6 sm:p-10 border border-white/[0.12] shadow-2xl relative overflow-hidden">
          <div
            className="absolute -top-24 -right-24 w-72 h-72 rounded-full blur-[100px] pointer-events-none opacity-20"
            style={{ backgroundColor: '#00F2FE' }}
          />

          <div className="grid grid-cols-1 lg:grid-cols-12 gap-8 items-start">
            {/* Left Column: Unified Sign In / Registration Form */}
            <div className="lg:col-span-7 space-y-5">
              <div>
                <div className="flex items-center gap-2 mb-2">
                  <Badge variant="glacier" size="sm">
                    {authMode === 'register' ? activeRoleMeta.badge : 'Unified Sign In'}
                  </Badge>
                  <span className="text-xs text-[#94A3B8] font-mono-tabular">
                    MongoDB Atlas Role Verification
                  </span>
                </div>

                <h2 className="text-xl sm:text-2xl font-bold text-[#F1F5F9] tracking-tight">
                  {authMode === 'register' ? 'Create Your Account' : 'Sign In to Aetheris OS'}
                </h2>
                <p className="text-xs text-[#94A3B8] mt-1 leading-relaxed">
                  {authMode === 'register'
                    ? 'Select your role and create an account. Privileged Faculty/Mentor and Admin registrations require an administrator invitation code.'
                    : 'Authenticate with your email and password. Your dashboard is assigned automatically from your verified MongoDB role.'}
                </p>
              </div>

              {/* Auth Mode Switcher: Sign In vs Create Account */}
              <div className="flex items-center p-1 rounded-xl bg-white/[0.04] border border-white/[0.08] w-fit">
                <button
                  type="button"
                  onClick={() => {
                    setAuthMode('login');
                    setError('');
                  }}
                  className={`px-4 py-1.5 rounded-lg text-xs font-semibold transition-all ${
                    authMode === 'login'
                      ? 'bg-[#00F2FE] text-[#06070B] shadow-sm'
                      : 'text-[#94A3B8] hover:text-white'
                  }`}
                >
                  Sign In
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setAuthMode('register');
                    setError('');
                  }}
                  className={`px-4 py-1.5 rounded-lg text-xs font-semibold transition-all ${
                    authMode === 'register'
                      ? 'bg-[#00F2FE] text-[#06070B] shadow-sm'
                      : 'text-[#94A3B8] hover:text-white'
                  }`}
                >
                  Create Account
                </button>
              </div>

              {error && (
                <div className="p-3.5 rounded-xl bg-[#F43F5E]/10 border border-[#F43F5E]/30 text-xs text-[#F1F5F9] flex items-start gap-2.5">
                  <AlertCircle className="w-4 h-4 text-[#F43F5E] shrink-0 mt-0.5" />
                  <span className="leading-relaxed">{error}</span>
                </div>
              )}

              <form onSubmit={handleSubmit} className="space-y-3.5">
                {/* Role Selection Field (Registration Only) */}
                {authMode === 'register' && (
                  <div className="space-y-2">
                    <label className="text-xs font-medium text-[#94A3B8] block">
                      Account Role *
                    </label>
                    <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
                      {REGISTRATION_ROLES.map((r) => {
                        const RIcon = r.icon;
                        const isSelected = selectedRole === r.id;
                        return (
                          <button
                            key={r.id}
                            type="button"
                            onClick={() => {
                              setSelectedRole(r.id);
                              setInvitationCode(r.defaultInviteCode || '');
                              setError('');
                            }}
                            className={`p-2.5 rounded-xl border text-left transition-all ${
                              isSelected
                                ? 'bg-[#00F2FE]/10 border-[#00F2FE]/60 text-white'
                                : 'bg-white/[0.02] border-white/[0.08] text-[#94A3B8] hover:bg-white/[0.05]'
                            }`}
                          >
                            <div className="flex items-center gap-1.5">
                              <RIcon className={`w-3.5 h-3.5 ${isSelected ? 'text-[#00F2FE]' : 'text-[#94A3B8]'}`} />
                              <span className="text-xs font-semibold">{r.label}</span>
                            </div>
                            <span className="text-[10px] text-[#94A3B8] block mt-1">
                              {r.requiresInvite ? 'Invite Required' : 'Open Signup'}
                            </span>
                          </button>
                        );
                      })}
                    </div>
                  </div>
                )}

                {/* Full Name Input (Register mode) */}
                {authMode === 'register' && (
                  <div className="space-y-1.5">
                    <label className="text-xs font-medium text-[#94A3B8]">
                      Full Name *
                    </label>
                    <div className="relative">
                      <User className="w-4 h-4 text-[#94A3B8] absolute left-3 top-3" strokeWidth={1.5} />
                      <input
                        type="text"
                        required
                        value={name}
                        onChange={(e) => setName(e.target.value)}
                        placeholder="e.g. Sai Prakash"
                        className="w-full text-xs pl-9 pr-3 py-2.5 rounded-xl glass-input text-white"
                      />
                    </div>
                  </div>
                )}

                {/* Email Input */}
                <div className="space-y-1.5">
                  <label className="text-xs font-medium text-[#94A3B8]">
                    Email Address *
                  </label>
                  <div className="relative">
                    <Mail className="w-4 h-4 text-[#94A3B8] absolute left-3 top-3" strokeWidth={1.5} />
                    <input
                      type="email"
                      required
                      value={email}
                      onChange={(e) => setEmail(e.target.value)}
                      placeholder="e.g. yourname@university.edu"
                      className="w-full text-xs pl-9 pr-3 py-2.5 rounded-xl glass-input text-white font-mono-tabular"
                    />
                  </div>
                </div>

                {/* Privileged Invitation Code (Faculty/Mentor & Admin Registration) */}
                {authMode === 'register' && activeRoleMeta.requiresInvite && (
                  <div className="space-y-1.5 p-3 rounded-xl bg-[#F59E0B]/[0.06] border border-[#F59E0B]/30">
                    <label className="text-xs font-medium text-[#FBBF24] block">
                      Administrator Invitation / Approval Code *
                    </label>
                    <div className="relative">
                      <KeyRound className="w-4 h-4 text-[#F59E0B] absolute left-3 top-3" strokeWidth={1.5} />
                      <input
                        type="text"
                        required
                        value={invitationCode}
                        onChange={(e) => setInvitationCode(e.target.value)}
                        placeholder="e.g. AETH-FAC-XXXXXXXX"
                        className="w-full text-xs pl-9 pr-3 py-2.5 rounded-xl glass-input text-white font-mono-tabular"
                      />
                    </div>
                    <p className="text-[11px] text-[#94A3B8]">
                      Public self-registration is restricted for {activeRoleMeta.label}. Enter the single-use code issued by an administrator.
                    </p>
                  </div>
                )}

                {/* Password Input */}
                <div className="space-y-1.5">
                  <label className="text-xs font-medium text-[#94A3B8]">
                    Password {authMode === 'register' && '(Minimum 8 characters)'} *
                  </label>
                  <div className="relative">
                    <Lock className="w-4 h-4 text-[#94A3B8] absolute left-3 top-3" strokeWidth={1.5} />
                    <input
                      type={showPassword ? 'text' : 'password'}
                      required
                      value={password}
                      onChange={(e) => setPassword(e.target.value)}
                      placeholder="Enter secure password"
                      className="w-full text-xs pl-9 pr-10 py-2.5 rounded-xl glass-input text-white font-mono-tabular"
                    />
                    <button
                      type="button"
                      onClick={() => setShowPassword(!showPassword)}
                      className="absolute right-3 top-3 text-[#94A3B8] hover:text-[#F1F5F9]"
                    >
                      {showPassword ? <EyeOff className="w-4 h-4" strokeWidth={1.5} /> : <Eye className="w-4 h-4" strokeWidth={1.5} />}
                    </button>
                  </div>
                </div>

                {/* Confirm Password (Register mode) */}
                {authMode === 'register' && (
                  <div className="space-y-1.5">
                    <label className="text-xs font-medium text-[#94A3B8]">
                      Confirm Password *
                    </label>
                    <div className="relative">
                      <Lock className="w-4 h-4 text-[#94A3B8] absolute left-3 top-3" strokeWidth={1.5} />
                      <input
                        type={showPassword ? 'text' : 'password'}
                        required
                        value={confirmPassword}
                        onChange={(e) => setConfirmPassword(e.target.value)}
                        placeholder="Re-enter your password"
                        className="w-full text-xs pl-9 pr-3 py-2.5 rounded-xl glass-input text-white font-mono-tabular"
                      />
                    </div>
                  </div>
                )}

                <button
                  type="submit"
                  disabled={isSubmitting}
                  className="w-full py-3 px-4 rounded-xl text-xs font-bold transition-all flex items-center justify-center gap-2 shadow-lg bg-[#00F2FE] text-[#06070B] hover:bg-[#38BDF8]"
                >
                  {isSubmitting ? (
                    <span className="flex items-center gap-2">
                      <span className="w-3.5 h-3.5 border-2 border-current border-t-transparent rounded-full animate-spin" />
                      {authMode === 'register' ? 'Creating Account...' : 'Authenticating...'}
                    </span>
                  ) : (
                    <>
                      <span>{authMode === 'register' ? `Create ${activeRoleMeta.label} Account` : 'Sign In'}</span>
                      <ArrowRight className="w-4 h-4" strokeWidth={2.5} />
                    </>
                  )}
                </button>
              </form>

              {/* Quick Fill Credentials (Email & Password only — role resolved by backend MongoDB) */}
              {authMode === 'login' && (
                <div className="pt-2 border-t border-white/[0.06] flex items-center justify-between text-[11px] text-[#94A3B8]">
                  <span>Demo credential fill:</span>
                  <div className="flex gap-2">
                    <button
                      type="button"
                      onClick={() => handleQuickFill('student')}
                      className="hover:text-[#38BDF8] underline"
                    >
                      Student Account
                    </button>
                    <span>•</span>
                    <button
                      type="button"
                      onClick={() => handleQuickFill('mentor')}
                      className="hover:text-[#F59E0B] underline"
                    >
                      Mentor Account
                    </button>
                  </div>
                </div>
              )}
            </div>

            {/* Right Column: Security & Architecture Overview */}
            <div className="lg:col-span-5 p-6 rounded-2xl glass-panel border-white/[0.08] bg-black/30 space-y-5">
              <div className="flex items-center gap-3.5">
                <div className="w-12 h-12 rounded-2xl bg-white/[0.05] border border-white/[0.1] flex items-center justify-center">
                  <ShieldCheck className="w-6 h-6 text-[#00F2FE]" strokeWidth={1.5} />
                </div>
                <div>
                  <h4 className="text-sm font-bold text-[#F1F5F9]">
                    Server-Enforced Role Access
                  </h4>
                  <p className="text-[11px] text-[#94A3B8] font-mono-tabular">
                    Zero Client-Side Role Trust
                  </p>
                </div>
              </div>

              <ul className="space-y-2.5 text-[11px] text-[#94A3B8]">
                <li className="flex items-start gap-2">
                  <span className="text-[#38BDF8] mt-0.5">›</span>
                  <span>Roles (<strong className="text-white">Student</strong>, <strong className="text-white">Faculty/Mentor</strong>, <strong className="text-white">Admin</strong>) are assigned during registration and stored in MongoDB.</span>
                </li>
                <li className="flex items-start gap-2">
                  <span className="text-[#38BDF8] mt-0.5">›</span>
                  <span>Sign in with email and password only—Aetheris verifies your account role and routes you to the matching workspace automatically.</span>
                </li>
                <li className="flex items-start gap-2">
                  <span className="text-[#38BDF8] mt-0.5">›</span>
                  <span>Privileged Faculty and Admin accounts require a valid single-use administrator invitation code or admin approval.</span>
                </li>
                <li className="flex items-start gap-2">
                  <span className="text-[#38BDF8] mt-0.5">›</span>
                  <span>Session restoration on refresh keeps your verified dashboard role active without privilege escalation.</span>
                </li>
              </ul>

              <div className="p-3 rounded-xl bg-white/[0.02] border border-white/[0.05] text-[10px] font-mono-tabular text-[#94A3B8] space-y-1">
                <div className="flex justify-between">
                  <span>Backend Auth:</span>
                  <span className="text-emerald-400">HTTP-Only Flask Session</span>
                </div>
                <div className="flex justify-between">
                  <span>User Store:</span>
                  <span className="text-[#38BDF8]">MongoDB Atlas (users)</span>
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>

      {/* Footer Info */}
      <div className="max-w-6xl w-full mx-auto flex flex-col sm:flex-row items-center justify-between gap-3 text-xs font-mono-tabular text-[#94A3B8]">
        <div>
          <span>AETHERIS Academic OS • Role-Verified Authentication &amp; RBAC</span>
        </div>
        <div className="flex items-center gap-4">
          <span className="text-emerald-400 flex items-center gap-1.5">
            <span className="w-1.5 h-1.5 rounded-full bg-emerald-400" />
            Backend: Port 5000 • MongoDB Atlas
          </span>
        </div>
      </div>
    </div>
  );
};
