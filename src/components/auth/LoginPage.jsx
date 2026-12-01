import React, { useEffect, useState } from 'react';
import {
  ArrowLeft,
  ArrowRight,
  CheckCircle2,
  Eye,
  EyeOff,
  KeyRound,
  Layers,
  Lock,
  Mail,
  ShieldCheck,
  User,
} from 'lucide-react';
import { useApp } from '../../context/AppContext';
import { authApi } from '../../services/api';
import { TechnicalSkillsSelector } from '../common/TechnicalSkillsSelector';

export const LoginPage = () => {
  const { loginWithBackendUser, authRedirectMessage, setAuthRedirectMessage } = useApp();

  // 'login' | 'register' | 'forgot' | 'reset'
  const [view, setView] = useState('login');
  const [showPassword, setShowPassword] = useState(false);
  const [showConfirmPassword, setShowConfirmPassword] = useState(false);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [error, setError] = useState('');
  const [infoMessage, setInfoMessage] = useState('');

  // Login state
  const [loginEmail, setLoginEmail] = useState('');
  const [loginPassword, setLoginPassword] = useState('');
  const [rememberMe, setRememberMe] = useState(false);

  // Register state (5 core fields + Technical Skills)
  const [registerForm, setRegisterForm] = useState({
    name: '',
    email: '',
    password: '',
    confirm_password: '',
    role: 'student',
    technical_skills: [],
  });

  // Forgot & Reset password state
  const [forgotEmail, setForgotEmail] = useState('');
  const [resetToken, setResetToken] = useState('');
  const [resetPasswordVal, setResetPasswordVal] = useState('');
  const [resetConfirmVal, setResetConfirmVal] = useState('');
  const [devResetPreview, setDevResetPreview] = useState('');

  useEffect(() => {
    setError('');
  }, [view]);

  const handleLoginSubmit = async (e) => {
    e.preventDefault();
    setError('');
    setInfoMessage('');
    setIsSubmitting(true);

    try {
      const res = await authApi.login(loginEmail.trim(), loginPassword, rememberMe);
      setAuthRedirectMessage('');
      loginWithBackendUser(res.user);
    } catch (err) {
      setError(err.message || 'Unable to sign in. Please verify your credentials.');
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleRegisterSubmit = async (e) => {
    e.preventDefault();
    setError('');
    setInfoMessage('');

    if (registerForm.password !== registerForm.confirm_password) {
      setError('Passwords do not match.');
      return;
    }

    setIsSubmitting(true);
    try {
      const res = await authApi.register({
        name: registerForm.name.trim(),
        email: registerForm.email.trim(),
        password: registerForm.password,
        confirm_password: registerForm.confirm_password,
        role: registerForm.role,
        technical_skills: registerForm.technical_skills,
      });
      setLoginEmail(registerForm.email.trim().toLowerCase());
      setLoginPassword('');
      setRegisterForm({
        name: '',
        email: '',
        password: '',
        confirm_password: '',
        role: 'student',
        technical_skills: [],
      });
      setInfoMessage(res.message || 'Account created successfully! Please sign in.');
      setView('login');
    } catch (err) {
      setError(err.message || 'Registration failed.');
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleForgotSubmit = async (e) => {
    e.preventDefault();
    setError('');
    setInfoMessage('');
    setIsSubmitting(true);
    try {
      const res = await authApi.forgotPassword(forgotEmail.trim());
      setDevResetPreview(res.dev_reset_token || '');
      setResetToken(res.dev_reset_token || '');
      setInfoMessage(res.message);
      setView('reset');
    } catch (err) {
      setError(err.message || 'Unable to process password reset request.');
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleResetSubmit = async (e) => {
    e.preventDefault();
    setError('');
    setInfoMessage('');
    if (resetPasswordVal !== resetConfirmVal) {
      setError('Passwords do not match.');
      return;
    }
    setIsSubmitting(true);
    try {
      const res = await authApi.resetPassword({
        token: resetToken.trim(),
        password: resetPasswordVal,
        confirm_password: resetConfirmVal,
      });
      setDevResetPreview('');
      setResetPasswordVal('');
      setResetConfirmVal('');
      setInfoMessage(res.message || 'Password updated. Please sign in.');
      setView('login');
    } catch (err) {
      setError(err.message || 'Password reset failed.');
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <div className="relative min-h-screen w-full flex flex-col justify-between py-8 px-4 sm:px-6">
      {/* Header */}
      <div className="max-w-5xl w-full mx-auto flex items-center justify-between">
        <div className="flex items-center gap-3">
          <div className="flex items-center justify-center w-9 h-9 rounded-xl bg-white/[0.05] border border-white/[0.1] shadow-inner">
            <Layers className="w-5 h-5 text-[#00F2FE]" strokeWidth={1.5} />
          </div>
          <div>
            <span className="font-mono-tabular text-sm font-bold tracking-wider text-white block">
              AETHERIS Academic OS
            </span>
            <span className="text-[11px] text-[#94A3B8]">
              AI-Powered Project Management &amp; Mentorship System
            </span>
          </div>
        </div>
        <span className="hidden sm:inline-flex items-center gap-1.5 text-[11px] font-mono-tabular text-[#14B8A6] px-2.5 py-1 rounded-full bg-[#14B8A6]/10 border border-[#14B8A6]/30">
          <ShieldCheck className="w-3.5 h-3.5" />
          MongoDB Atlas Session Auth
        </span>
      </div>

      {/* Main Card */}
      <div className="max-w-xl w-full mx-auto my-8">
        <div className="glass-modal rounded-3xl p-6 sm:p-9 border border-white/[0.12] shadow-2xl space-y-5">
          {authRedirectMessage && (
            <div className="p-3 rounded-xl bg-[#F59E0B]/10 border border-[#F59E0B]/30 text-xs text-[#FCD34D]">
              {authRedirectMessage}
            </div>
          )}

          {infoMessage && (
            <div className="p-3 rounded-xl bg-[#10B981]/10 border border-[#10B981]/30 text-xs text-[#6EE7B7] flex items-start gap-2">
              <CheckCircle2 className="w-4 h-4 shrink-0 mt-0.5" />
              <span>{infoMessage}</span>
            </div>
          )}

          {/* LOGIN VIEW */}
          {view === 'login' && (
            <>
              <div>
                <h1 className="text-xl sm:text-2xl font-bold text-white tracking-tight">
                  Sign in to your account
                </h1>
                <p className="text-xs text-[#94A3B8] mt-1">
                  Enter your email address and password to access your dashboard.
                </p>
              </div>

              <form onSubmit={handleLoginSubmit} className="space-y-4">
                <div className="space-y-1.5">
                  <label htmlFor="login-email" className="text-xs font-medium text-[#CBD5E1]">
                    Email Address
                  </label>
                  <div className="relative">
                    <Mail className="w-4 h-4 text-[#94A3B8] absolute left-3 top-3" strokeWidth={1.5} />
                    <input
                      id="login-email"
                      type="email"
                      required
                      autoComplete="email"
                      value={loginEmail}
                      onChange={(e) => setLoginEmail(e.target.value)}
                      placeholder="you@gmail.com"
                      className="w-full text-xs pl-9 pr-3 py-2.5 rounded-xl glass-input text-white"
                    />
                  </div>
                </div>

                <div className="space-y-1.5">
                  <div className="flex items-center justify-between">
                    <label htmlFor="login-password" className="text-xs font-medium text-[#CBD5E1]">
                      Password
                    </label>
                    <button
                      type="button"
                      onClick={() => {
                        setForgotEmail(loginEmail);
                        setView('forgot');
                      }}
                      className="text-[11px] text-[#00F2FE] hover:underline"
                    >
                      Forgot password?
                    </button>
                  </div>
                  <div className="relative">
                    <Lock className="w-4 h-4 text-[#94A3B8] absolute left-3 top-3" strokeWidth={1.5} />
                    <input
                      id="login-password"
                      type={showPassword ? 'text' : 'password'}
                      required
                      autoComplete="current-password"
                      value={loginPassword}
                      onChange={(e) => setLoginPassword(e.target.value)}
                      placeholder="Enter your password"
                      className="w-full text-xs pl-9 pr-10 py-2.5 rounded-xl glass-input text-white"
                    />
                    <button
                      type="button"
                      aria-label={showPassword ? 'Hide password' : 'Show password'}
                      onClick={() => setShowPassword(!showPassword)}
                      className="absolute right-3 top-2.5 text-[#94A3B8] hover:text-white"
                    >
                      {showPassword ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                    </button>
                  </div>
                </div>

                <label className="flex items-center gap-2 text-xs text-[#CBD5E1] cursor-pointer select-none">
                  <input
                    type="checkbox"
                    checked={rememberMe}
                    onChange={(e) => setRememberMe(e.target.checked)}
                    className="rounded border-white/20 bg-black/40 text-[#00F2FE] focus:ring-[#00F2FE]"
                  />
                  <span>Remember me for 30 days</span>
                </label>

                {error && (
                  <div role="alert" className="p-3 rounded-xl bg-[#F43F5E]/10 border border-[#F43F5E]/30 text-xs text-[#FDA4AF]">
                    <p>{error}</p>
                  </div>
                )}

                <button
                  type="submit"
                  disabled={isSubmitting}
                  className="w-full py-3 px-4 rounded-xl bg-[#00F2FE] text-[#06070B] hover:bg-[#38BDF8] text-xs font-bold transition-all flex items-center justify-center gap-2 shadow-[0_0_24px_rgba(0,242,254,0.4)] disabled:opacity-50"
                >
                  <span>{isSubmitting ? 'Signing in...' : 'Sign In'}</span>
                  {!isSubmitting && <ArrowRight className="w-4 h-4" strokeWidth={2.5} />}
                </button>
              </form>

              <div className="pt-4 border-t border-white/[0.08] text-center text-xs text-[#94A3B8]">
                Don&apos;t have an account?{' '}
                <button
                  type="button"
                  onClick={() => {
                    setInfoMessage('');
                    setView('register');
                  }}
                  className="text-[#00F2FE] font-semibold hover:underline"
                >
                  Create an account
                </button>
              </div>
            </>
          )}

          {/* REGISTRATION VIEW */}
          {view === 'register' && (
            <>
              <div>
                <h1 className="text-xl sm:text-2xl font-bold text-white tracking-tight">
                  Create your account
                </h1>
                <p className="text-xs text-[#94A3B8] mt-1">
                  Register as a Student or Mentor to access your project workspace.
                </p>
              </div>

              <form onSubmit={handleRegisterSubmit} className="space-y-3.5">
                <div className="space-y-1">
                  <label htmlFor="reg-name" className="text-xs font-medium text-[#CBD5E1]">
                    Full Name *
                  </label>
                  <div className="relative">
                    <User className="w-4 h-4 text-[#94A3B8] absolute left-3 top-2.5" />
                    <input
                      id="reg-name"
                      required
                      value={registerForm.name}
                      onChange={(e) => setRegisterForm({ ...registerForm, name: e.target.value })}
                      placeholder="Your full name"
                      className="w-full text-xs pl-9 pr-3 py-2 rounded-xl glass-input"
                    />
                  </div>
                </div>

                <div className="space-y-1">
                  <label htmlFor="reg-email" className="text-xs font-medium text-[#CBD5E1]">
                    Email Address *
                  </label>
                  <div className="relative">
                    <Mail className="w-4 h-4 text-[#94A3B8] absolute left-3 top-2.5" />
                    <input
                      id="reg-email"
                      type="email"
                      required
                      value={registerForm.email}
                      onChange={(e) => setRegisterForm({ ...registerForm, email: e.target.value })}
                      placeholder="you@gmail.com"
                      className="w-full text-xs pl-9 pr-3 py-2 rounded-xl glass-input"
                    />
                  </div>
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  <div className="space-y-1">
                    <label htmlFor="reg-password" className="text-xs font-medium text-[#CBD5E1]">
                      Password *
                    </label>
                    <div className="relative">
                      <Lock className="w-4 h-4 text-[#94A3B8] absolute left-3 top-2.5" />
                      <input
                        id="reg-password"
                        type={showPassword ? 'text' : 'password'}
                        required
                        minLength={8}
                        value={registerForm.password}
                        onChange={(e) =>
                          setRegisterForm({ ...registerForm, password: e.target.value })
                        }
                        placeholder="8+ chars, letter & number"
                        className="w-full text-xs pl-9 pr-9 py-2 rounded-xl glass-input"
                      />
                      <button
                        type="button"
                        onClick={() => setShowPassword(!showPassword)}
                        className="absolute right-2.5 top-2.5 text-[#94A3B8] hover:text-white"
                      >
                        {showPassword ? <EyeOff className="w-3.5 h-3.5" /> : <Eye className="w-3.5 h-3.5" />}
                      </button>
                    </div>
                  </div>

                  <div className="space-y-1">
                    <label htmlFor="reg-confirm" className="text-xs font-medium text-[#CBD5E1]">
                      Confirm Password *
                    </label>
                    <div className="relative">
                      <Lock className="w-4 h-4 text-[#94A3B8] absolute left-3 top-2.5" />
                      <input
                        id="reg-confirm"
                        type={showConfirmPassword ? 'text' : 'password'}
                        required
                        minLength={8}
                        value={registerForm.confirm_password}
                        onChange={(e) =>
                          setRegisterForm({ ...registerForm, confirm_password: e.target.value })
                        }
                        placeholder="Repeat password"
                        className="w-full text-xs pl-9 pr-9 py-2 rounded-xl glass-input"
                      />
                      <button
                        type="button"
                        onClick={() => setShowConfirmPassword(!showConfirmPassword)}
                        className="absolute right-2.5 top-2.5 text-[#94A3B8] hover:text-white"
                      >
                        {showConfirmPassword ? (
                          <EyeOff className="w-3.5 h-3.5" />
                        ) : (
                          <Eye className="w-3.5 h-3.5" />
                        )}
                      </button>
                    </div>
                  </div>
                </div>

                <div className="space-y-1">
                  <label htmlFor="reg-role" className="text-xs font-medium text-[#CBD5E1]">
                    Role Selection *
                  </label>
                  <select
                    id="reg-role"
                    value={registerForm.role}
                    onChange={(e) => setRegisterForm({ ...registerForm, role: e.target.value })}
                    className="w-full text-xs px-3 py-2 rounded-xl glass-input"
                  >
                    <option value="student" className="bg-[#11141C]">Student</option>
                    <option value="mentor" className="bg-[#11141C]">Mentor</option>
                  </select>
                </div>

                <TechnicalSkillsSelector
                  compact
                  skills={registerForm.technical_skills}
                  onChange={(nextSkills) =>
                    setRegisterForm({ ...registerForm, technical_skills: nextSkills })
                  }
                />

                {error && (
                  <p role="alert" className="text-xs text-[#F43F5E]">
                    {error}
                  </p>
                )}

                <button
                  type="submit"
                  disabled={isSubmitting}
                  className="w-full py-3 px-4 rounded-xl bg-[#00F2FE] text-[#06070B] hover:bg-[#38BDF8] text-xs font-bold transition-all disabled:opacity-50"
                >
                  {isSubmitting ? 'Creating account...' : 'Create Account'}
                </button>
              </form>

              <div className="pt-3 border-t border-white/[0.08] text-center text-xs text-[#94A3B8]">
                Already have an account?{' '}
                <button
                  type="button"
                  onClick={() => setView('login')}
                  className="text-[#00F2FE] font-semibold hover:underline"
                >
                  Sign in
                </button>
              </div>
            </>
          )}

          {/* FORGOT PASSWORD VIEW */}
          {view === 'forgot' && (
            <>
              <div className="flex items-center gap-3">
                <div className="p-2.5 rounded-xl bg-[#F59E0B]/10 border border-[#F59E0B]/30">
                  <KeyRound className="w-5 h-5 text-[#F59E0B]" />
                </div>
                <div>
                  <h2 className="text-lg font-bold text-white">Forgot password</h2>
                  <p className="text-xs text-[#94A3B8]">
                    Enter your registered email to receive a password reset token.
                  </p>
                </div>
              </div>

              <form onSubmit={handleForgotSubmit} className="space-y-4">
                <div className="space-y-1">
                  <label className="text-xs text-[#CBD5E1]">Registered Email</label>
                  <input
                    type="email"
                    required
                    value={forgotEmail}
                    onChange={(e) => setForgotEmail(e.target.value)}
                    placeholder="name@institution.edu"
                    className="w-full text-xs px-3 py-2.5 rounded-xl glass-input"
                  />
                </div>
                {error && <p className="text-xs text-[#F43F5E]">{error}</p>}
                <button
                  type="submit"
                  disabled={isSubmitting}
                  className="w-full py-2.5 rounded-xl bg-[#00F2FE] text-[#06070B] text-xs font-bold disabled:opacity-50"
                >
                  {isSubmitting ? 'Sending reset token...' : 'Request Password Reset'}
                </button>
              </form>

              <button
                type="button"
                onClick={() => setView('login')}
                className="inline-flex items-center gap-1.5 text-xs text-[#94A3B8] hover:text-white"
              >
                <ArrowLeft className="w-3.5 h-3.5" /> Back to Sign In
              </button>
            </>
          )}

          {/* RESET PASSWORD VIEW */}
          {view === 'reset' && (
            <>
              <div>
                <h2 className="text-lg font-bold text-white">Reset your password</h2>
                <p className="text-xs text-[#94A3B8] mt-1">
                  Enter your reset token and choose a new strong password.
                </p>
              </div>

              {devResetPreview && (
                <div className="p-3 rounded-xl bg-[#00F2FE]/10 border border-[#00F2FE]/30 text-xs text-[#BAE6FD] font-mono-tabular break-all">
                  Local SMTP not configured — Reset Token: <strong>{devResetPreview}</strong>
                </div>
              )}

              <form onSubmit={handleResetSubmit} className="space-y-3.5">
                <div className="space-y-1">
                  <label className="text-xs text-[#CBD5E1]">Reset Token</label>
                  <input
                    required
                    value={resetToken}
                    onChange={(e) => setResetToken(e.target.value)}
                    placeholder="Paste reset token"
                    className="w-full text-xs px-3 py-2 rounded-xl glass-input font-mono-tabular"
                  />
                </div>
                <div className="space-y-1">
                  <label className="text-xs text-[#CBD5E1]">New Password</label>
                  <input
                    type="password"
                    required
                    minLength={8}
                    value={resetPasswordVal}
                    onChange={(e) => setResetPasswordVal(e.target.value)}
                    placeholder="8+ chars, letter & number"
                    className="w-full text-xs px-3 py-2 rounded-xl glass-input"
                  />
                </div>
                <div className="space-y-1">
                  <label className="text-xs text-[#CBD5E1]">Confirm New Password</label>
                  <input
                    type="password"
                    required
                    minLength={8}
                    value={resetConfirmVal}
                    onChange={(e) => setResetConfirmVal(e.target.value)}
                    placeholder="Repeat new password"
                    className="w-full text-xs px-3 py-2 rounded-xl glass-input"
                  />
                </div>
                {error && <p className="text-xs text-[#F43F5E]">{error}</p>}
                <button
                  type="submit"
                  disabled={isSubmitting}
                  className="w-full py-2.5 rounded-xl bg-[#00F2FE] text-[#06070B] text-xs font-bold disabled:opacity-50"
                >
                  {isSubmitting ? 'Resetting password...' : 'Update Password'}
                </button>
              </form>

              <button
                type="button"
                onClick={() => setView('login')}
                className="inline-flex items-center gap-1.5 text-xs text-[#94A3B8] hover:text-white"
              >
                <ArrowLeft className="w-3.5 h-3.5" /> Back to Sign In
              </button>
            </>
          )}
        </div>
      </div>

      {/* Footer */}
      <div className="max-w-5xl w-full mx-auto text-center text-[11px] font-mono-tabular text-[#64748B]">
        AETHERIS Academic OS • Protected by Bcrypt &amp; Flask Session Authentication
      </div>
    </div>
  );
};
