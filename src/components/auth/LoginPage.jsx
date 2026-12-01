import React, { useState } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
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
  CheckCircle2,
  Sparkles,
  AlertCircle,
  ExternalLink,
  Smartphone,
  Fingerprint
} from 'lucide-react';
import { Badge } from '../common/Badge';

export const LoginPage = ({ onClose }) => {
  const { login, register, loginAs, role } = useApp();

  const [authMode, setAuthMode] = useState('login'); // 'login' | 'register'
  const [portalType, setPortalType] = useState('student'); // 'student' | 'mentor' | 'admin'
  const [name, setName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [error, setError] = useState('');
  const [successMsg, setSuccessMsg] = useState('');

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');
    setSuccessMsg('');
    setIsSubmitting(true);

    try {
      if (authMode === 'register') {
        if (!name.trim()) throw new Error('Please enter your full name.');
        if (!email.trim() || !email.includes('@') || !email.includes('.')) {
          throw new Error('Please enter a valid academic or personal email address.');
        }
        if (password.length < 8) {
          throw new Error('Password must be at least 8 characters long.');
        }
        if (password !== confirmPassword) {
          throw new Error('Passwords do not match. Please re-enter your password.');
        }

        await register(name.trim(), email.trim(), password);
      } else {
        if (!email.trim()) throw new Error('Please enter your email address.');
        if (!password) throw new Error('Please enter your password.');

        await login(email.trim(), password);
      }
    } catch (err) {
      setError(err.message || 'Authentication failed. Please verify your credentials.');
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleQuickFill = (type) => {
    setError('');
    if (type === 'student') {
      setEmail('student@academic.edu');
      setPassword('CapstonePass2026!');
      setName('Student Researcher');
      setPortalType('student');
    } else if (type === 'mentor') {
      setEmail('elena.vance@mit.edu');
      setPassword('CapstonePass2026!');
      setName('Dr. Elena Vance');
      setPortalType('mentor');
    }
  };

  const portals = [
    {
      id: 'student',
      label: 'Student Portal',
      icon: GraduationCap,
      accent: 'glacier',
      badge: 'Student Researcher',
      description: 'Submit project ideas, run AI feasibility, and track milestones'
    },
    {
      id: 'mentor',
      label: 'Faculty & Mentor Portal',
      icon: Users,
      accent: 'amber',
      badge: 'Faculty Advisor',
      description: 'Supervise multi-team health, grade deliverables & sign off milestones'
    },
    {
      id: 'admin',
      label: 'Department Admin Console',
      icon: ShieldCheck,
      accent: 'coral',
      badge: 'System Admin',
      description: 'Zero-trust RBAC policy engine, cluster SLA & audit trail'
    }
  ];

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
                Milestone 2 Live
              </span>
            </div>
            <p className="text-xs text-[#94A3B8]">
              Academic Project Management & Mentorship Platform
            </p>
          </div>
        </div>

        <div className="hidden sm:flex items-center gap-2 text-xs font-mono-tabular text-[#94A3B8]">
          <span className="w-2 h-2 rounded-full bg-emerald-400 animate-pulse" />
          <span>MongoDB & Flask API Active</span>
        </div>
      </div>

      {/* Main Authentication Card */}
      <div className="max-w-4xl w-full mx-auto my-auto py-6">
        {/* Role Selector Tabs */}
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 mb-6">
          {portals.map((p) => {
            const Icon = p.icon;
            const isSelected = portalType === p.id;
            return (
              <button
                key={p.id}
                type="button"
                onClick={() => {
                  setPortalType(p.id);
                  setError('');
                }}
                className={`p-3.5 rounded-2xl border text-left transition-all ${
                  isSelected
                    ? p.accent === 'amber'
                      ? 'bg-[#F59E0B]/10 border-[#F59E0B]/50 shadow-lg shadow-[#F59E0B]/10'
                      : p.accent === 'coral'
                      ? 'bg-[#F43F5E]/10 border-[#F43F5E]/50 shadow-lg shadow-[#F43F5E]/10'
                      : 'bg-[#38BDF8]/10 border-[#38BDF8]/50 shadow-lg shadow-[#38BDF8]/10'
                    : 'bg-white/[0.02] border-white/[0.08] hover:bg-white/[0.05]'
                }`}
              >
                <div className="flex items-center justify-between mb-1.5">
                  <div className="flex items-center gap-2">
                    <div className={`p-1.5 rounded-lg ${
                      p.accent === 'amber' ? 'bg-[#F59E0B]/15 text-[#F59E0B]' :
                      p.accent === 'coral' ? 'bg-[#F43F5E]/15 text-[#F43F5E]' :
                      'bg-[#38BDF8]/15 text-[#38BDF8]'
                    }`}>
                      <Icon className="w-4 h-4" strokeWidth={1.5} />
                    </div>
                    <span className="text-xs font-semibold text-[#F1F5F9]">
                      {p.label}
                    </span>
                  </div>
                  {isSelected && (
                    <span className="w-2 h-2 rounded-full bg-[#38BDF8] shadow-sm shadow-[#38BDF8]/50" />
                  )}
                </div>
                <p className="text-[11px] text-[#94A3B8] leading-tight">
                  {p.description}
                </p>
              </button>
            );
          })}
        </div>

        {/* Portal Authentication Card */}
        <div className="glass-modal rounded-3xl p-6 sm:p-10 border border-white/[0.12] shadow-2xl relative overflow-hidden">
          {/* Subtle Ambient Glow */}
          <div
            className="absolute -top-24 -right-24 w-72 h-72 rounded-full blur-[100px] pointer-events-none opacity-20"
            style={{
              backgroundColor: portalType === 'student' ? '#38BDF8' : portalType === 'mentor' ? '#F59E0B' : '#F43F5E'
            }}
          />

          <div className="grid grid-cols-1 lg:grid-cols-12 gap-8 items-center">
            {/* Left Column: Form (7 cols) */}
            <div className="lg:col-span-7 space-y-5">
              <div>
                <div className="flex items-center gap-2 mb-2">
                  <Badge
                    variant={portalType === 'student' ? 'glacier' : portalType === 'mentor' ? 'amber' : 'coral'}
                    size="sm"
                  >
                    {portalType === 'student' ? 'Student Workspace' : portalType === 'mentor' ? 'Faculty Advisor' : 'Administrator'}
                  </Badge>
                  <span className="text-xs text-[#94A3B8] font-mono-tabular">
                    Session & DB Authentication
                  </span>
                </div>

                <h2 className="text-xl sm:text-2xl font-bold text-[#F1F5F9] tracking-tight">
                  {authMode === 'register' ? 'Register Student Account' : 'Sign In to Your Workspace'}
                </h2>
                <p className="text-xs text-[#94A3B8] mt-1 leading-relaxed">
                  {authMode === 'register'
                    ? 'Create your dedicated academic identity. Your personal workspace will track your project ideas, skills, and feasibility reports.'
                    : 'Enter your registered credentials to access your personal dashboard and saved feasibility analyses.'}
                </p>
              </div>

              {/* Mode Switcher Tabs */}
              {portalType === 'student' && (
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
              )}

              {/* Error Notice */}
              {error && (
                <div className="p-3.5 rounded-xl bg-[#F43F5E]/10 border border-[#F43F5E]/30 text-xs text-[#F1F5F9] flex items-start gap-2.5">
                  <AlertCircle className="w-4 h-4 text-[#F43F5E] shrink-0 mt-0.5" />
                  <span className="leading-relaxed">{error}</span>
                </div>
              )}

              {/* Form */}
              <form onSubmit={handleSubmit} className="space-y-3.5">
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
                      placeholder="e.g. yourname@gmail.com or student@university.edu"
                      className="w-full text-xs pl-9 pr-3 py-2.5 rounded-xl glass-input text-white font-mono-tabular"
                    />
                  </div>
                </div>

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

                {/* Submit Button */}
                <button
                  type="submit"
                  disabled={isSubmitting}
                  className={`w-full py-3 px-4 rounded-xl text-xs font-bold transition-all flex items-center justify-center gap-2 shadow-lg ${
                    portalType === 'student'
                      ? 'bg-[#00F2FE] text-[#06070B] hover:bg-[#38BDF8] shadow-neon-cyan hover:shadow-neon-cyan-lg'
                      : portalType === 'mentor'
                      ? 'bg-[#FF6B00] text-[#06070B] hover:bg-[#FF8533] shadow-warm-orange'
                      : 'bg-[#FF007F] text-white hover:bg-[#FF2E93] shadow-neon-pink'
                  }`}
                >
                  {isSubmitting ? (
                    <span className="flex items-center gap-2">
                      <span className="w-3.5 h-3.5 border-2 border-current border-t-transparent rounded-full animate-spin" />
                      {authMode === 'register' ? 'Creating Account & Initializing Workspace...' : 'Authenticating...'}
                    </span>
                  ) : (
                    <>
                      <span>{authMode === 'register' ? 'Create Student Account' : 'Sign In'}</span>
                      <ArrowRight className="w-4 h-4" strokeWidth={2.5} />
                    </>
                  )}
                </button>
              </form>

              {/* Quick Fill Shortcuts for Testing */}
              <div className="pt-2 border-t border-white/[0.06] flex items-center justify-between text-[11px] text-[#94A3B8]">
                <span>Testing shortcuts:</span>
                <div className="flex gap-2">
                  <button
                    type="button"
                    onClick={() => handleQuickFill('student')}
                    className="hover:text-[#38BDF8] underline"
                  >
                    Test Student
                  </button>
                  <span>•</span>
                  <button
                    type="button"
                    onClick={() => handleQuickFill('mentor')}
                    className="hover:text-[#F59E0B] underline"
                  >
                    Test Mentor
                  </button>
                </div>
              </div>
            </div>

            {/* Right Column: Persona Card (5 cols) */}
            <div className="lg:col-span-5 p-6 rounded-2xl glass-panel border-white/[0.08] bg-black/30 space-y-5">
              <div className="flex items-center gap-3.5">
                <div className="w-14 h-14 rounded-2xl bg-white/[0.05] border border-white/[0.1] flex items-center justify-center">
                  <GraduationCap className="w-7 h-7 text-[#00F2FE]" strokeWidth={1.5} />
                </div>
                <div>
                  <h4 className="text-sm font-bold text-[#F1F5F9]">
                    Personalized Student Space
                  </h4>
                  <p className="text-[11px] text-[#94A3B8] font-mono-tabular">
                    Milestone 2 Agentic Architecture
                  </p>
                  <span className="text-[10px] text-emerald-400 flex items-center gap-1 mt-1 font-mono-tabular">
                    <span className="w-1.5 h-1.5 rounded-full bg-emerald-400 animate-pulse" />
                    Isolated MongoDB Storage
                  </span>
                </div>
              </div>

              <div className="space-y-2.5 text-xs text-[#94A3B8]">
                <span className="text-[10px] font-mono-tabular uppercase block text-[#CBD5E1]">
                  Authenticated Capabilities:
                </span>
                <ul className="space-y-2 text-[11px]">
                  <li className="flex items-start gap-2">
                    <span className="text-[#38BDF8] mt-0.5">›</span>
                    <span>Submit authentic project ideas and technical skills</span>
                  </li>
                  <li className="flex items-start gap-2">
                    <span className="text-[#38BDF8] mt-0.5">›</span>
                    <span>Gemini API executes real feasibility and scoring analysis</span>
                  </li>
                  <li className="flex items-start gap-2">
                    <span className="text-[#38BDF8] mt-0.5">›</span>
                    <span>Reports persist in MongoDB and restore on browser refresh</span>
                  </li>
                  <li className="flex items-start gap-2">
                    <span className="text-[#38BDF8] mt-0.5">›</span>
                    <span>Your account data is strictly isolated from other students</span>
                  </li>
                </ul>
              </div>

              <div className="p-3 rounded-xl bg-white/[0.02] border border-white/[0.05] text-[10px] font-mono-tabular text-[#94A3B8] space-y-1">
                <div className="flex justify-between">
                  <span>Backend Auth:</span>
                  <span className="text-emerald-400">Flask HTTP-Only Session Cookie</span>
                </div>
                <div className="flex justify-between">
                  <span>Report Store:</span>
                  <span className="text-[#38BDF8]">MongoDB Atlas (academic_mentor_integration)</span>
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>

      {/* Footer Info */}
      <div className="max-w-6xl w-full mx-auto flex flex-col sm:flex-row items-center justify-between gap-3 text-xs font-mono-tabular text-[#94A3B8]">
        <div>
          <span>AETHERIS Academic OS • Milestone 2 Feasibility Agent</span>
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
