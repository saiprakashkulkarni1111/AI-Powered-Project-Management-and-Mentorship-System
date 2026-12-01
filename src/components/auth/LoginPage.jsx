import React, { useState } from 'react';
import { motion } from 'framer-motion';
import {
  ArrowLeft,
  ArrowRight,
  GraduationCap,
  Layers,
  LockKeyhole,
  Mail,
  MapPin,
  ShieldCheck,
  Users
} from 'lucide-react';
import { useApp } from '../../context/AppContext';
import { Badge } from '../common/Badge';

const portals = [
  {
    id: 'student',
    title: 'Student Workspace',
    description: 'Plan and manage your project from idea to final report. Resolve doubts instantly with AI or escalate to Mentors when needed.',
    action: 'Access Portal',
    icon: GraduationCap,
    accent: 'cyan',
    accountCreation: true
  },
  {
    id: 'mentor',
    title: 'Faculty & Mentor Hub',
    description: 'Monitor student team progress, review project milestones, and provide structured feedback.',
    action: 'Access Hub',
    icon: Users,
    accent: 'amber',
    accountCreation: false
  },
  {
    id: 'admin',
    title: 'Administrative Dashboard',
    description: 'Manage platform access, oversee institutional metrics, and configure workspace settings.',
    action: 'Access Dashboard',
    icon: ShieldCheck,
    accent: 'rose',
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
  academicYear: '',
  phone: '',
  skills: '',
  collegeCode: '',
  collegeAddress: '',
  managerName: '',
  managerEmail: '',
  managerPhone: '',
  password: '',
  confirmPassword: ''
};

const inputClass = 'w-full text-sm px-3.5 py-2.5 rounded-xl glass-input';

const roleForApi = (portal) => (portal === 'mentor' ? 'faculty' : portal === 'admin' ? 'administrator' : 'student');

export const LoginPage = () => {
  const { login, register, requestLoginOtp } = useApp();
  const [selectedPortal, setSelectedPortal] = useState(null);
  const [mode, setMode] = useState('login');
  const [identifier, setIdentifier] = useState('');
  const [password, setPassword] = useState('');
  const [otp, setOtp] = useState('');
  const [authMethod, setAuthMethod] = useState('password');
  const [account, setAccount] = useState(initialAccount);
  const [rememberMe, setRememberMe] = useState(true);
  const [otpSent, setOtpSent] = useState(false);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');

  const selectedPortalConfig = portals.find((portal) => portal.id === selectedPortal);

  const choosePortal = (portal) => {
    setSelectedPortal(portal);
    setMode('login');
    setAuthMethod('password');
    setOtpSent(false);
    setIdentifier('');
    setPassword('');
    setOtp('');
    setError('');
    setNotice('');
  };

  const updateAccount = (field, value) => {
    setAccount((current) => ({ ...current, [field]: value }));
  };

  const handleLogin = async (event) => {
    event.preventDefault();
    setError('');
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
      setError(loginError.message || 'Unable to sign in. Check your details and try again.');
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

    const registration = selectedPortal === 'student'
      ? {
          role: 'student',
          full_name: account.fullName.trim(),
          email: account.email.trim(),
          role_number: account.roleNumber.trim(),
          college_name: account.collegeName.trim(),
          department: account.department.trim(),
          program: account.program.trim(),
          academic_year: account.academicYear,
          phone: account.phone.trim(),
          skills: account.skills.split(',').map((skill) => skill.trim()).filter(Boolean),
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

  const renderMessages = () => (
    <>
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
    <main className="relative min-h-screen flex items-center justify-center px-4 py-10">
      <motion.div
        initial={{ opacity: 0, y: 12 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.35, ease: 'easeOut' }}
        className="w-full max-w-6xl"
      >
        <div className="flex items-center justify-center gap-3 mb-10">
          <div className="w-10 h-10 rounded-xl bg-white/[0.06] border border-white/[0.12] flex items-center justify-center">
            <Layers className="w-5 h-5 text-[#00F2FE]" strokeWidth={1.5} />
          </div>
          <div>
            <p className="font-mono-tabular text-sm font-bold tracking-wider text-white">Aetheris OS</p>
            <p className="text-[10px] text-[#94A3B8] font-mono-tabular">AI ACADEMIC PROJECT MENTOR</p>
          </div>
        </div>

        {!selectedPortal ? (
          <section aria-labelledby="portal-selection-heading" className="w-full">
            <div className="text-center mb-9">
              <Badge variant="glacier" size="sm" className="border-[#00F2FE]/50 bg-[#00F2FE]/10 text-[#67E8F9]">
                ACADEMIC PROJECT WORKSPACE
              </Badge>
              <h1 id="portal-selection-heading" className="text-3xl sm:text-4xl font-bold tracking-tight text-white mt-5">
                Welcome to Aetheris OS
              </h1>
              <p className="text-base sm:text-lg text-[#CBD5E1] mt-3">
                Choose your portal to enter the workspace.
              </p>
            </div>
            <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
              {portals.map((portal) => {
                const Icon = portal.icon;
                return (
                  <button
                    key={portal.id}
                    type="button"
                    onClick={() => choosePortal(portal.id)}
                    aria-label={`${portal.action} for ${portal.title}`}
                    className="glass-panel-interactive group bg-[#111326]/90 text-left rounded-2xl p-6 sm:p-7 border border-white/[0.14] hover:border-[#67E8F9]/50 hover:shadow-[0_16px_50px_rgba(0,0,0,0.45),0_0_24px_rgba(0,242,254,0.08)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#67E8F9] focus-visible:ring-offset-2 focus-visible:ring-offset-[#06070B] min-h-64 flex flex-col"
                  >
                    <span className={`w-12 h-12 rounded-xl flex items-center justify-center mb-5 border ${
                      portal.accent === 'amber' ? 'bg-[#F59E0B]/15 text-[#F59E0B]' :
                      portal.accent === 'rose' ? 'bg-[#F43F5E]/15 text-[#F43F5E]' :
                      'bg-[#00F2FE]/15 text-[#67E8F9]'
                    }`}>
                      <Icon className="w-5 h-5" strokeWidth={1.5} />
                    </span>
                    <span className="text-lg font-semibold text-white tracking-tight">{portal.title}</span>
                    <span className="text-sm text-[#CBD5E1] mt-2.5 leading-relaxed">{portal.description}</span>
                    <span className="mt-auto pt-6 text-sm font-semibold text-[#67E8F9] flex items-center gap-2 group-hover:text-white transition-colors">
                      {portal.action} <ArrowRight aria-hidden="true" className="w-4 h-4" />
                    </span>
                  </button>
                );
              })}
            </div>
          </section>
        ) : (
          <section className="glass-modal rounded-3xl p-6 sm:p-8 border border-white/[0.12] shadow-2xl">
            <button
              type="button"
              onClick={() => choosePortal(null)}
              className="text-xs text-[#94A3B8] hover:text-white flex items-center gap-1.5 mb-5"
            >
              <ArrowLeft className="w-3.5 h-3.5" /> All portals
            </button>

            <div className="max-w-2xl mx-auto">
              <div className="text-center mb-6">
                <Badge variant={selectedPortal === 'admin' ? 'coral' : selectedPortal === 'mentor' ? 'amber' : 'glacier'} size="xs">
                  {selectedPortalConfig.title}
                </Badge>
                <h1 className="text-2xl font-bold text-[#F1F5F9] mt-3">
                  {mode === 'register' ? 'Create your account' : `Welcome to Aetheris`}
                </h1>
                <p className="text-sm text-[#94A3B8] mt-1.5">
                  {selectedPortal === 'mentor'
                    ? 'Use the faculty account provisioned by your institution.'
                    : mode === 'register'
                      ? 'Enter your institutional details to request account access.'
                      : 'Sign in with the account registered for this portal.'}
                </p>
              </div>

              {mode === 'login' ? (
                <form onSubmit={handleLogin} className="space-y-4">
                  <label className="block space-y-1.5">
                    <span className="text-xs font-medium text-[#CBD5E1]">
                      {selectedPortal === 'student' ? 'College email, username, or role number' :
                        selectedPortal === 'mentor' ? 'Faculty email or faculty ID' :
                          'Administrator email or administrator ID'}
                    </span>
                    <div className="relative">
                      <Mail className="w-4 h-4 text-[#94A3B8] absolute left-3.5 top-3" strokeWidth={1.5} />
                      <input
                        type="text"
                        autoComplete="username"
                        value={identifier}
                        onChange={(event) => setIdentifier(event.target.value)}
                        placeholder={selectedPortal === 'student' ? 'name@college.edu or role number' : 'name@college.edu or account ID'}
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
                          type="password"
                          autoComplete="current-password"
                          value={password}
                          onChange={(event) => setPassword(event.target.value)}
                          placeholder="Enter your password"
                          className={`${inputClass} pl-10`}
                          disabled={isSubmitting}
                          required
                        />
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
                    className="w-full py-3 px-4 rounded-xl bg-[#00F2FE] text-[#06070B] text-sm font-bold hover:bg-[#38BDF8] transition-all shadow-neon-cyan disabled:opacity-60 disabled:cursor-not-allowed flex items-center justify-center gap-2"
                  >
                    {isSubmitting ? 'Signing in...' : <>Sign in <ArrowRight className="w-4 h-4" /></>}
                  </button>

                  {selectedPortalConfig.accountCreation && (
                    <p className="text-center text-xs text-[#94A3B8]">
                      New to Aetheris?{' '}
                      <button
                        type="button"
                        onClick={() => {
                          setMode('register');
                          setError('');
                          setNotice('');
                        }}
                        className="text-[#38BDF8] hover:text-[#00F2FE] font-medium"
                      >
                        Create {selectedPortal === 'admin' ? 'institution admin' : 'student'} account
                      </button>
                    </p>
                  )}
                  {selectedPortal === 'mentor' && (
                    <p className="text-center text-[11px] text-[#64748B]">Faculty access is provisioned by your institution.</p>
                  )}
                </form>
              ) : (
                <form onSubmit={handleRegister} className="space-y-4">
                  {selectedPortal === 'student' ? (
                    <>
                      <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                        <label className="space-y-1.5">
                          <span className="text-xs font-medium text-[#CBD5E1]">Full name *</span>
                          <input value={account.fullName} onChange={(event) => updateAccount('fullName', event.target.value)} className={inputClass} autoComplete="name" required />
                        </label>
                        <label className="space-y-1.5">
                          <span className="text-xs font-medium text-[#CBD5E1]">College email *</span>
                          <input type="email" value={account.email} onChange={(event) => updateAccount('email', event.target.value)} className={inputClass} autoComplete="email" placeholder="you@college.edu" required />
                        </label>
                        <label className="space-y-1.5">
                          <span className="text-xs font-medium text-[#CBD5E1]">Role / registration number *</span>
                          <input value={account.roleNumber} onChange={(event) => updateAccount('roleNumber', event.target.value)} className={inputClass} autoComplete="off" required />
                        </label>
                        <label className="space-y-1.5">
                          <span className="text-xs font-medium text-[#CBD5E1]">College name *</span>
                          <input value={account.collegeName} onChange={(event) => updateAccount('collegeName', event.target.value)} className={inputClass} autoComplete="organization" required />
                        </label>
                        <label className="space-y-1.5">
                          <span className="text-xs font-medium text-[#CBD5E1]">Department *</span>
                          <input value={account.department} onChange={(event) => updateAccount('department', event.target.value)} className={inputClass} placeholder="e.g. Computer Science" required />
                        </label>
                        <label className="space-y-1.5">
                          <span className="text-xs font-medium text-[#CBD5E1]">Degree / program *</span>
                          <input value={account.program} onChange={(event) => updateAccount('program', event.target.value)} className={inputClass} placeholder="e.g. B.Tech Computer Science" required />
                        </label>
                        <label className="space-y-1.5">
                          <span className="text-xs font-medium text-[#CBD5E1]">Current academic year *</span>
                          <select value={account.academicYear} onChange={(event) => updateAccount('academicYear', event.target.value)} className={inputClass} required>
                            <option value="" className="bg-[#11141C]">Select year</option>
                            {['1', '2', '3', '4', '5', 'Postgraduate'].map((year) => <option key={year} value={year} className="bg-[#11141C]">{year === 'Postgraduate' ? year : `Year ${year}`}</option>)}
                          </select>
                        </label>
                        <label className="space-y-1.5">
                          <span className="text-xs font-medium text-[#CBD5E1]">Phone number (optional)</span>
                          <input type="tel" value={account.phone} onChange={(event) => updateAccount('phone', event.target.value)} className={inputClass} autoComplete="tel" />
                        </label>
                      </div>
                      <label className="block space-y-1.5">
                        <span className="text-xs font-medium text-[#CBD5E1]">Skills *</span>
                        <input value={account.skills} onChange={(event) => updateAccount('skills', event.target.value)} className={inputClass} placeholder="Python, Java, SQL, Power BI" required />
                        <span className="block text-[11px] text-[#64748B]">Separate skills with commas. You can update your profile later.</span>
                      </label>
                    </>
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
                      <input type="password" value={account.password} onChange={(event) => updateAccount('password', event.target.value)} className={inputClass} autoComplete="new-password" minLength={8} required />
                    </label>
                    <label className="space-y-1.5">
                      <span className="text-xs font-medium text-[#CBD5E1]">Confirm password *</span>
                      <input type="password" value={account.confirmPassword} onChange={(event) => updateAccount('confirmPassword', event.target.value)} className={inputClass} autoComplete="new-password" minLength={8} required />
                    </label>
                  </div>

                  {renderMessages()}

                  <button
                    type="submit"
                    disabled={isSubmitting}
                    className="w-full py-3 px-4 rounded-xl bg-[#00F2FE] text-[#06070B] text-sm font-bold hover:bg-[#38BDF8] transition-all shadow-neon-cyan disabled:opacity-60 disabled:cursor-not-allowed flex items-center justify-center gap-2"
                  >
                    {isSubmitting ? 'Submitting account...' : <>Create account <ArrowRight className="w-4 h-4" /></>}
                  </button>

                  <p className="text-center text-xs text-[#94A3B8]">
                    Already registered?{' '}
                    <button type="button" onClick={() => { setMode('login'); setError(''); setNotice(''); }} className="text-[#38BDF8] hover:text-[#00F2FE] font-medium">
                      Sign in
                    </button>
                  </p>
                </form>
              )}
            </div>

            <div className="mt-6 pt-5 border-t border-white/[0.07] flex items-center justify-center gap-2 text-[11px] text-[#94A3B8] font-mono-tabular">
              <ShieldCheck className="w-3.5 h-3.5 text-emerald-400" strokeWidth={1.5} />
              Credentials are submitted to your institution’s authentication service
            </div>
          </section>
        )}

        <p className="text-center text-[11px] text-[#94A3B8] mt-5">Authorized academic use only</p>
      </motion.div>
    </main>
  );
};
