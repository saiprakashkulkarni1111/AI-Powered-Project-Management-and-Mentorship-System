import React, { useEffect, useRef, useState } from 'react';
import { useApp } from '../../context/AppContext';
import { api } from '../../services/api';
import { ACADEMIC_LEVELS } from '../../data/projectOptions';
import {
  FOUNDATIONAL_QUESTION_COUNT,
  MAX_ASSESSMENT_TECHNOLOGIES,
  TECHNOLOGY_CATEGORIES,
  getDynamicQuestionCount,
  getProficiencyBadgeStyle,
} from '../../data/technologyCatalog';
import {
  AlertCircle,
  ArrowLeft,
  ArrowRight,
  Award,
  CheckCircle2,
  Compass,
  Eye,
  EyeOff,
  GraduationCap,
  Layers,
  Lock,
  LogOut,
  Mail,
  Plus,
  RefreshCw,
  RotateCcw,
  Sparkles,
  User,
  X,
} from 'lucide-react';
import { Badge } from '../common/Badge';
import { ThemeToggle } from '../common/ThemeToggle';
import { BrandMark } from '../ui/MotionPrimitives';

const STEPS = [
  { id: 1, label: 'Account' },
  { id: 2, label: 'Technologies' },
  { id: 3, label: 'Assessment' },
  { id: 4, label: 'Results' },
  { id: 5, label: 'Complete' },
];

export const StudentOnboardingWizard = ({
  initialStep = 1,
  isAuthenticated = false,
  onCancelToLogin = null,
}) => {
  const { authUser, register, completeStudentOnboarding, logout } = useApp();

  const [step, setStep] = useState(isAuthenticated ? Math.max(2, initialStep) : 1);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);
  const [restoring, setRestoring] = useState(isAuthenticated);

  // Step 1: Account Details
  const [name, setName] = useState(authUser?.name || '');
  const [email, setEmail] = useState(authUser?.email || '');
  const [password, setPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [academicLevel, setAcademicLevel] = useState(authUser?.academicLevel || 'Undergraduate');
  const [interests, setInterests] = useState(authUser?.interests || '');
  const [showPassword, setShowPassword] = useState(false);

  // Step 2: Technology Selection
  const [selectedTechs, setSelectedTechs] = useState(
    Array.isArray(authUser?.selectedTechnologies) ? authUser.selectedTechnologies.slice(0, MAX_ASSESSMENT_TECHNOLOGIES) : []
  );
  const [customTechInput, setCustomTechInput] = useState('');
  const [noPriorKnowledge, setNoPriorKnowledge] = useState(Boolean(authUser?.noPriorKnowledge));

  // Step 3: Assessment State (resumable from MongoDB)
  const [assessmentId, setAssessmentId] = useState(null);
  const [questions, setQuestions] = useState([]);
  const [answers, setAnswers] = useState({});
  const [questionIndex, setQuestionIndex] = useState(0);
  const [savingDraft, setSavingDraft] = useState(false);
  const [sessionExpired, setSessionExpired] = useState(false);
  const saveTimerRef = useRef(null);

  // Step 4: Evaluation Results
  const [results, setResults] = useState(null);

  // Resume active onboarding assessment or already-graded onboarding result on refresh
  useEffect(() => {
    if (!isAuthenticated) {
      setRestoring(false);
      return;
    }
    let mounted = true;
    const resume = async () => {
      try {
        const res = await api.getActiveSkillAssessment('onboarding');
        if (mounted && res?.has_active_session && res.session?.questions?.length > 0) {
          const s = res.session;
          setAssessmentId(s.assessment_id);
          setQuestions(s.questions);
          setAnswers(s.draft_answers || {});
          setQuestionIndex(Math.min(s.current_question_index || 0, s.questions.length - 1));
          setNoPriorKnowledge(Boolean(s.no_prior_knowledge));
          if (Array.isArray(s.selected_technologies) && s.selected_technologies.length > 0) {
            setSelectedTechs(s.selected_technologies);
          }
          setStep(3);
          return;
        }
        // Check if an onboarding assessment already finished in MongoDB (partial-failure recovery)
        const histRes = await api.getSkillAssessmentHistory().catch(() => null);
        const onbResult = (histRes?.data || []).find((item) => item.mode === 'onboarding');
        if (mounted && onbResult) {
          setResults(onbResult);
          setStep(4);
          return;
        }
        if (mounted) {
          setStep((curr) => (curr < 2 ? 2 : curr));
        }
      } catch {
        if (mounted) setStep((curr) => (curr < 2 ? 2 : curr));
      } finally {
        if (mounted) setRestoring(false);
      }
    };
    resume();
    return () => {
      mounted = false;
      if (saveTimerRef.current) clearTimeout(saveTimerRef.current);
    };
  }, [isAuthenticated]);

  // Step 1 Submit -> Register Account (server ALWAYS sets onboarding_required=true)
  const handleRegisterStep = async (e) => {
    e.preventDefault();
    setError('');
    if (!name.trim()) return setError('Please enter your full name.');
    if (!email.trim() || !email.includes('@') || !email.includes('.')) {
      return setError('Please enter a valid email address.');
    }
    if (password.length < 8) return setError('Password must contain at least 8 characters.');
    if (password !== confirmPassword) return setError('Passwords do not match.');

    setLoading(true);
    try {
      await register(name.trim(), email.trim(), password, {
        academic_level: academicLevel,
        interests: interests.trim(),
      });
      setStep(2);
    } catch (err) {
      setError(err.message || 'Unable to create student account.');
    } finally {
      setLoading(false);
    }
  };

  // Step 2: Technology selection helpers
  const toggleTechnology = (tech) => {
    setError('');
    setNoPriorKnowledge(false);
    setSelectedTechs((prev) => {
      const exists = prev.some((t) => t.toLowerCase() === tech.toLowerCase());
      if (exists) return prev.filter((t) => t.toLowerCase() !== tech.toLowerCase());
      if (prev.length >= MAX_ASSESSMENT_TECHNOLOGIES) {
        setError(`You can select up to ${MAX_ASSESSMENT_TECHNOLOGIES} technologies for onboarding. You can assess more later inside Skill Assessment.`);
        return prev;
      }
      return [...prev, tech];
    });
  };

  const addCustomTechnology = () => {
    const cleaned = customTechInput.trim();
    if (!cleaned) return;
    if (cleaned.length > 50) {
      setError('Technology name must be 50 characters or fewer.');
      return;
    }
    setNoPriorKnowledge(false);
    setSelectedTechs((prev) => {
      if (prev.some((t) => t.toLowerCase() === cleaned.toLowerCase())) {
        setError(`"${cleaned}" is already selected.`);
        return prev;
      }
      if (prev.length >= MAX_ASSESSMENT_TECHNOLOGIES) {
        setError(`Maximum ${MAX_ASSESSMENT_TECHNOLOGIES} technologies allowed for the initial onboarding assessment.`);
        return prev;
      }
      setError('');
      return [...prev, cleaned];
    });
    setCustomTechInput('');
  };

  const toggleNoPriorKnowledge = () => {
    setError('');
    setNoPriorKnowledge((prev) => {
      const next = !prev;
      if (next) setSelectedTechs([]);
      return next;
    });
  };

  // Step 2 -> Step 3: Generate dynamic assessment via Groq
  const handleStartAssessment = async () => {
    setError('');
    setSessionExpired(false);
    if (!noPriorKnowledge && selectedTechs.length === 0) {
      return setError('Select at least one technology or choose "I have no prior technical knowledge".');
    }

    setLoading(true);
    try {
      const res = await api.generateSkillQuestions({
        selected_technologies: noPriorKnowledge ? [] : selectedTechs,
        no_prior_knowledge: noPriorKnowledge,
        mode: 'onboarding',
      });
      if (!res?.assessment_id || !Array.isArray(res.questions) || res.questions.length === 0) {
        throw new Error('No assessment questions were generated. Please try again.');
      }
      setAssessmentId(res.assessment_id);
      setQuestions(res.questions);
      setAnswers({});
      setQuestionIndex(0);
      setStep(3);
    } catch (err) {
      setError(err.message || 'Could not generate your assessment right now. Please retry.');
    } finally {
      setLoading(false);
    }
  };

  // Debounced draft save to MongoDB so refreshing the browser keeps progress
  const persistDraft = (aid, nextAnswers, nextIndex) => {
    if (!aid) return;
    if (saveTimerRef.current) clearTimeout(saveTimerRef.current);
    saveTimerRef.current = setTimeout(async () => {
      setSavingDraft(true);
      try {
        await api.saveSkillAssessmentProgress(aid, nextAnswers, nextIndex);
      } catch (err) {
        if (err?.status === 410) {
          setSessionExpired(true);
          setError('Your assessment session expired. Please regenerate to continue.');
        }
      } finally {
        setSavingDraft(false);
      }
    }, 250);
  };

  const handleSelectOption = (qid, optionIdx) => {
    const key = String(qid);
    const nextAnswers = { ...answers, [key]: optionIdx };
    setAnswers(nextAnswers);
    persistDraft(assessmentId, nextAnswers, questionIndex);
  };

  const handleNavigateQuestion = (targetIdx) => {
    const clamped = Math.max(0, Math.min(questions.length - 1, targetIdx));
    setQuestionIndex(clamped);
    persistDraft(assessmentId, answers, clamped);
  };

  // Step 3 -> Step 4: Submit answers for deterministic backend evaluation
  const handleSubmitAssessment = async () => {
    const answeredCount = questions.filter((q) => answers[String(q.id)] !== undefined).length;
    if (answeredCount < questions.length) {
      return setError(`Please answer all ${questions.length} questions before submitting (${answeredCount} answered).`);
    }
    setError('');
    setLoading(true);
    try {
      if (saveTimerRef.current) clearTimeout(saveTimerRef.current);
      const res = await api.submitSkillAssessment(assessmentId, answers);
      setResults(res);
      setStep(4);
    } catch (err) {
      if (err?.status === 410) {
        setSessionExpired(true);
      }
      setError(err.message || 'Unable to evaluate assessment. Your answers are preserved — please retry.');
    } finally {
      setLoading(false);
    }
  };

  // Step 4 -> Step 5 -> Dashboard
  const handleFinishOnboarding = async () => {
    setError('');
    setLoading(true);
    try {
      const res = await api.completeOnboarding();
      if (res?.onboarding_completed) {
        await completeStudentOnboarding();
      } else {
        throw new Error(res?.error || 'Could not verify onboarding completion.');
      }
    } catch (err) {
      setError(err.message || 'Unable to complete onboarding.');
    } finally {
      setLoading(false);
    }
  };

  const currentQuestion = questions[questionIndex];
  const answeredCount = questions.filter((q) => answers[String(q.id)] !== undefined).length;
  const plannedQuestionCount = getDynamicQuestionCount(selectedTechs.length, noPriorKnowledge);

  if (restoring) {
    return (
      <div className="min-h-screen flex items-center justify-center px-4">
        <div className="glass-modal rounded-2xl p-8 border border-white/[0.12] flex items-center gap-3 text-sm text-[#CBD5E1]">
          <RefreshCw className="w-4 h-4 text-[#00F2FE] animate-spin" />
          <span>Checking your onboarding progress...</span>
        </div>
      </div>
    );
  }

  return (
    <div className="relative min-h-screen w-full flex flex-col justify-between py-6 px-4 sm:px-6">
      {/* Header */}
      <div className="max-w-5xl w-full mx-auto flex items-center justify-between gap-4">
        <div className="flex items-center gap-3">
          <BrandMark size="md" />
          <div className="hidden sm:block pl-2 border-l border-white/[0.1]">
            <Badge variant="glacier" size="xs">Student Onboarding</Badge>
            <p className="text-[11px] text-[#94A3B8] mt-0.5">Mandatory skill assessment before dashboard access</p>
          </div>
        </div>

        <div className="flex items-center gap-2">
          <ThemeToggle compact />
          {isAuthenticated ? (
            <button
              type="button"
              onClick={logout}
              className="px-3 py-1.5 rounded-lg border border-white/[0.1] bg-white/[0.03] hover:bg-white/[0.08] text-xs text-[#CBD5E1] flex items-center gap-1.5"
            >
              <LogOut className="w-3.5 h-3.5" />
              <span>Sign Out</span>
            </button>
          ) : onCancelToLogin ? (
            <button
              type="button"
              onClick={onCancelToLogin}
              className="px-3 py-1.5 rounded-lg border border-white/[0.1] bg-white/[0.03] hover:bg-white/[0.08] text-xs text-[#CBD5E1]"
            >
              Back to Sign In
            </button>
          ) : null}
        </div>
      </div>

      {/* Main Card */}
      <div className="max-w-4xl w-full mx-auto my-6">
        {/* Progress Stepper */}
        <ol className="flex items-center justify-between gap-1 sm:gap-2 mb-6" aria-label="Onboarding steps">
          {STEPS.map((s) => {
            const done = step > s.id;
            const active = step === s.id;
            return (
              <li
                key={s.id}
                className={`flex-1 flex flex-col sm:flex-row items-center gap-1.5 px-2 py-2 rounded-xl border text-center sm:text-left transition-all ${
                  active
                    ? 'bg-[#00F2FE]/12 border-[#00F2FE]/45 text-white'
                    : done
                    ? 'bg-emerald-500/10 border-emerald-500/30 text-emerald-300'
                    : 'bg-white/[0.02] border-white/[0.06] text-[#64748B]'
                }`}
              >
                <span
                  className={`w-5 h-5 rounded-full text-[10px] font-bold flex items-center justify-center shrink-0 ${
                    active
                      ? 'bg-[#00F2FE] text-[#06070B]'
                      : done
                      ? 'bg-emerald-400 text-[#06070B]'
                      : 'bg-white/[0.08] text-[#94A3B8]'
                  }`}
                >
                  {done ? '✓' : s.id}
                </span>
                <span className="text-[10px] sm:text-xs font-semibold truncate">{s.label}</span>
              </li>
            );
          })}
        </ol>

        <div className="glass-modal rounded-3xl p-6 sm:p-8 border border-white/[0.12] shadow-2xl space-y-6">
          {error && (
            <div role="alert" className="p-3.5 rounded-xl bg-rose-500/10 border border-rose-500/35 text-xs text-rose-200 flex items-start gap-2.5">
              <AlertCircle className="w-4 h-4 text-rose-400 shrink-0 mt-0.5" />
              <div className="flex-1 space-y-2">
                <p>{error}</p>
                {(step === 2 || sessionExpired) && (
                  <button
                    type="button"
                    onClick={handleStartAssessment}
                    disabled={loading}
                    className="inline-flex items-center gap-1.5 px-3 py-1 rounded-lg bg-rose-500/20 hover:bg-rose-500/30 text-white font-semibold"
                  >
                    <RotateCcw className="w-3 h-3" />
                    <span>{sessionExpired ? 'Regenerate Assessment' : 'Retry Generation'}</span>
                  </button>
                )}
              </div>
            </div>
          )}

          {/* STEP 1: ACCOUNT DETAILS */}
          {step === 1 && (
            <form onSubmit={handleRegisterStep} className="space-y-4">
              <div>
                <Badge variant="glacier" size="sm">Step 1 of 5</Badge>
                <h1 className="text-xl sm:text-2xl font-bold text-white mt-2">Create Your Student Account</h1>
                <p className="text-xs text-[#94A3B8] mt-1">
                  After creating your account, you will select your technologies and complete a tailored skill assessment to unlock the dashboard.
                </p>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                <div className="space-y-1.5">
                  <label htmlFor="onb-name" className="text-xs font-medium text-[#CBD5E1]">Full Name *</label>
                  <div className="relative">
                    <User className="w-4 h-4 text-[#94A3B8] absolute left-3 top-3" />
                    <input
                      id="onb-name"
                      type="text"
                      required
                      value={name}
                      onChange={(e) => setName(e.target.value)}
                      placeholder="e.g. Aarav Sharma"
                      className="w-full text-xs pl-9 pr-3 py-2.5 rounded-xl glass-input text-white"
                    />
                  </div>
                </div>

                <div className="space-y-1.5">
                  <label htmlFor="onb-email" className="text-xs font-medium text-[#CBD5E1]">Email Address *</label>
                  <div className="relative">
                    <Mail className="w-4 h-4 text-[#94A3B8] absolute left-3 top-3" />
                    <input
                      id="onb-email"
                      type="email"
                      required
                      value={email}
                      onChange={(e) => setEmail(e.target.value)}
                      placeholder="student@university.edu"
                      className="w-full text-xs pl-9 pr-3 py-2.5 rounded-xl glass-input text-white font-mono-tabular"
                    />
                  </div>
                </div>

                <div className="space-y-1.5">
                  <label htmlFor="onb-password" className="text-xs font-medium text-[#CBD5E1]">Password (min 8 chars) *</label>
                  <div className="relative">
                    <Lock className="w-4 h-4 text-[#94A3B8] absolute left-3 top-3" />
                    <input
                      id="onb-password"
                      type={showPassword ? 'text' : 'password'}
                      required
                      value={password}
                      onChange={(e) => setPassword(e.target.value)}
                      placeholder="Enter secure password"
                      className="w-full text-xs pl-9 pr-10 py-2.5 rounded-xl glass-input text-white font-mono-tabular"
                    />
                    <button
                      type="button"
                      aria-label={showPassword ? 'Hide password' : 'Show password'}
                      onClick={() => setShowPassword((p) => !p)}
                      className="absolute right-3 top-3 text-[#94A3B8] hover:text-white"
                    >
                      {showPassword ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                    </button>
                  </div>
                </div>

                <div className="space-y-1.5">
                  <label htmlFor="onb-confirm" className="text-xs font-medium text-[#CBD5E1]">Confirm Password *</label>
                  <div className="relative">
                    <Lock className="w-4 h-4 text-[#94A3B8] absolute left-3 top-3" />
                    <input
                      id="onb-confirm"
                      type={showPassword ? 'text' : 'password'}
                      required
                      value={confirmPassword}
                      onChange={(e) => setConfirmPassword(e.target.value)}
                      placeholder="Re-enter password"
                      className="w-full text-xs pl-9 pr-3 py-2.5 rounded-xl glass-input text-white font-mono-tabular"
                    />
                  </div>
                </div>

                <div className="space-y-1.5">
                  <label htmlFor="onb-level" className="text-xs font-medium text-[#CBD5E1]">Academic Level</label>
                  <div className="relative">
                    <GraduationCap className="w-4 h-4 text-[#94A3B8] absolute left-3 top-3 pointer-events-none" />
                    <select
                      id="onb-level"
                      value={academicLevel}
                      onChange={(e) => setAcademicLevel(e.target.value)}
                      className="w-full text-xs pl-9 pr-3 py-2.5 rounded-xl bg-[#0B0D12] border border-white/[0.12] text-white focus:outline-none focus:border-[#00F2FE]"
                    >
                      {ACADEMIC_LEVELS.map((lvl) => (
                        <option key={lvl} value={lvl}>{lvl}</option>
                      ))}
                    </select>
                  </div>
                </div>

                <div className="space-y-1.5">
                  <label htmlFor="onb-interests" className="text-xs font-medium text-[#CBD5E1]">Research / Project Interests (optional)</label>
                  <div className="relative">
                    <Compass className="w-4 h-4 text-[#94A3B8] absolute left-3 top-3" />
                    <input
                      id="onb-interests"
                      type="text"
                      value={interests}
                      onChange={(e) => setInterests(e.target.value)}
                      placeholder="e.g. Web Apps, AI/ML, Cybersecurity"
                      className="w-full text-xs pl-9 pr-3 py-2.5 rounded-xl glass-input text-white"
                    />
                  </div>
                </div>
              </div>

              <div className="flex justify-end pt-3 border-t border-white/[0.08]">
                <button
                  type="submit"
                  disabled={loading}
                  className="px-5 py-2.5 rounded-xl bg-[#00F2FE] hover:bg-[#38BDF8] text-[#06070B] text-xs font-bold flex items-center gap-2 disabled:opacity-50"
                >
                  <span>{loading ? 'Creating Account...' : 'Continue to Technology Selection'}</span>
                  <ArrowRight className="w-4 h-4" />
                </button>
              </div>
            </form>
          )}

          {/* STEP 2: TECHNOLOGY SELECTION */}
          {step === 2 && (
            <div className="space-y-5">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <Badge variant="glacier" size="sm">Step 2 of 5</Badge>
                  <h2 className="text-xl sm:text-2xl font-bold text-white mt-2">Select Your Technologies</h2>
                  <p className="text-xs text-[#94A3B8] mt-1">
                    Choose up to {MAX_ASSESSMENT_TECHNOLOGIES} technologies you have studied. You can assess more later inside Skill Assessment.
                  </p>
                </div>
                <div className="px-3.5 py-2 rounded-xl bg-[#00F2FE]/10 border border-[#00F2FE]/30 text-right">
                  <span className="text-[10px] font-mono-tabular uppercase text-[#7DD3FC] block">Assessment Size</span>
                  <span className="text-sm font-bold text-white font-mono-tabular">
                    {plannedQuestionCount} Questions
                  </span>
                  <span className="text-[10px] text-[#94A3B8] block">
                    {noPriorKnowledge ? 'Foundational track' : `${selectedTechs.length}/${MAX_ASSESSMENT_TECHNOLOGIES} selected`}
                  </span>
                </div>
              </div>

              {/* Beginner No-Prior-Knowledge Option */}
              <button
                type="button"
                onClick={toggleNoPriorKnowledge}
                aria-pressed={noPriorKnowledge}
                className={`w-full p-4 rounded-2xl border text-left transition-all flex items-center justify-between gap-3 ${
                  noPriorKnowledge
                    ? 'bg-emerald-500/15 border-emerald-400/60 text-white'
                    : 'bg-white/[0.03] border-white/[0.1] hover:border-white/[0.2] text-[#CBD5E1]'
                }`}
              >
                <div>
                  <p className="text-sm font-semibold">I have no prior technical knowledge</p>
                  <p className="text-xs text-[#94A3B8] mt-0.5">
                    Take a beginner-friendly {FOUNDATIONAL_QUESTION_COUNT}-question foundational assessment covering problem solving, basic web/data concepts, and project readiness.
                  </p>
                </div>
                <CheckCircle2 className={`w-5 h-5 shrink-0 ${noPriorKnowledge ? 'text-emerald-400' : 'text-white/20'}`} />
              </button>

              {/* Custom Technology Input */}
              <div className="space-y-2">
                <label htmlFor="custom-tech" className="text-xs font-semibold text-[#CBD5E1]">Add Custom Technology</label>
                <div className="flex flex-col sm:flex-row gap-2">
                  <input
                    id="custom-tech"
                    type="text"
                    value={customTechInput}
                    onChange={(e) => setCustomTechInput(e.target.value)}
                    onKeyDown={(e) => {
                      if (e.key === 'Enter') {
                        e.preventDefault();
                        addCustomTechnology();
                      }
                    }}
                    placeholder="e.g. FastAPI, PyTorch, Flutter, Docker"
                    disabled={loading}
                    className="flex-1 text-xs px-3.5 py-2.5 rounded-xl glass-input text-white"
                  />
                  <button
                    type="button"
                    onClick={addCustomTechnology}
                    disabled={!customTechInput.trim() || loading}
                    className="px-4 py-2.5 rounded-xl border border-[#00F2FE]/35 bg-[#00F2FE]/10 text-[#00F2FE] text-xs font-semibold inline-flex items-center justify-center gap-1.5 disabled:opacity-40"
                  >
                    <Plus className="w-3.5 h-3.5" />
                    <span>Add</span>
                  </button>
                </div>
              </div>

              {/* Categorized Technology Chips */}
              <div className="space-y-4 max-h-72 overflow-y-auto pr-1">
                {TECHNOLOGY_CATEGORIES.map((cat) => (
                  <div key={cat.id} className="space-y-2">
                    <h3 className="text-[11px] font-mono-tabular uppercase tracking-wider text-[#94A3B8]">
                      {cat.label}
                    </h3>
                    <div className="flex flex-wrap gap-2">
                      {cat.items.map((tech) => {
                        const active = selectedTechs.some((t) => t.toLowerCase() === tech.toLowerCase());
                        return (
                          <button
                            key={tech}
                            type="button"
                            onClick={() => toggleTechnology(tech)}
                            disabled={loading || (!active && !noPriorKnowledge && selectedTechs.length >= MAX_ASSESSMENT_TECHNOLOGIES)}
                            className={`px-3 py-1.5 rounded-full border text-xs font-medium transition-all disabled:opacity-35 ${
                              active
                                ? 'bg-[#00F2FE]/20 border-[#00F2FE]/60 text-white'
                                : 'bg-white/[0.03] border-white/[0.1] text-[#CBD5E1] hover:border-[#00F2FE]/35'
                            }`}
                          >
                            {active ? '✓ ' : '+ '}
                            {tech}
                          </button>
                        );
                      })}
                    </div>
                  </div>
                ))}
              </div>

              {/* Selected Pills */}
              {selectedTechs.length > 0 && (
                <div className="flex flex-wrap gap-2 pt-3 border-t border-white/[0.08]">
                  {selectedTechs.map((tech) => (
                    <span
                      key={tech}
                      className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-[#14B8A6]/15 border border-[#14B8A6]/35 text-xs text-[#99F6E4]"
                    >
                      {tech}
                      <button type="button" aria-label={`Remove ${tech}`} onClick={() => toggleTechnology(tech)}>
                        <X className="w-3.5 h-3.5" />
                      </button>
                    </span>
                  ))}
                </div>
              )}

              <p className="text-[11px] text-[#64748B]">
                Dynamic question count: 1 tech = 10 • 2 = 12 • 3 = 15 • 4 = 20 • 5 = 25 questions.
              </p>

              <div className="flex items-center justify-between pt-3 border-t border-white/[0.08]">
                <span className="text-[11px] text-[#94A3B8]">
                  Account: <strong className="text-white">{authUser?.email || email}</strong>
                </span>
                <button
                  type="button"
                  onClick={handleStartAssessment}
                  disabled={loading || (!noPriorKnowledge && selectedTechs.length === 0)}
                  className="px-5 py-2.5 rounded-xl bg-[#00F2FE] hover:bg-[#38BDF8] text-[#06070B] text-xs font-bold flex items-center gap-2 disabled:opacity-45"
                >
                  {loading ? (
                    <>
                      <RefreshCw className="w-3.5 h-3.5 animate-spin" />
                      <span>Generating AI Assessment...</span>
                    </>
                  ) : (
                    <>
                      <Sparkles className="w-3.5 h-3.5" />
                      <span>Generate Skill Assessment</span>
                      <ArrowRight className="w-4 h-4" />
                    </>
                  )}
                </button>
              </div>
            </div>
          )}

          {/* STEP 3: AI-GENERATED ASSESSMENT */}
          {step === 3 && currentQuestion && (
            <div className="space-y-5">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <Badge variant="glacier" size="sm">Step 3 of 5 • {currentQuestion.skill}</Badge>
                  <h2 className="text-lg sm:text-xl font-bold text-white mt-1.5">
                    Question {questionIndex + 1} of {questions.length}
                  </h2>
                </div>
                <div className="flex items-center gap-2">
                  <span className="text-[11px] font-mono-tabular px-2.5 py-1 rounded-full bg-[#14B8A6]/15 border border-[#14B8A6]/35 text-[#99F6E4]">
                    {currentQuestion.d}
                  </span>
                  {savingDraft && <span className="text-[10px] text-[#94A3B8]">Saving draft...</span>}
                </div>
              </div>

              {/* Progress bar */}
              <div className="space-y-1.5">
                <div className="flex justify-between text-[11px] text-[#94A3B8]">
                  <span>{answeredCount} of {questions.length} answered</span>
                  <span>{Math.round((answeredCount / questions.length) * 100)}% complete</span>
                </div>
                <div className="h-2 rounded-full bg-white/[0.08] overflow-hidden">
                  <div
                    className="h-full bg-[#14B8A6] transition-all"
                    style={{ width: `${(answeredCount / questions.length) * 100}%` }}
                  />
                </div>
              </div>

              {/* Question Jump Navigator */}
              <div className="flex flex-wrap gap-1.5" role="navigation" aria-label="Question navigator">
                {questions.map((q, idx) => {
                  const isAnswered = answers[String(q.id)] !== undefined;
                  const isCurrent = idx === questionIndex;
                  return (
                    <button
                      key={q.id}
                      type="button"
                      onClick={() => handleNavigateQuestion(idx)}
                      aria-label={`Jump to question ${idx + 1}${isAnswered ? ' (answered)' : ''}`}
                      className={`w-7 h-7 rounded-lg text-[11px] font-mono-tabular font-semibold border transition-all ${
                        isCurrent
                          ? 'bg-[#00F2FE] text-[#06070B] border-[#00F2FE]'
                          : isAnswered
                          ? 'bg-emerald-500/20 text-emerald-300 border-emerald-500/40'
                          : 'bg-white/[0.03] text-[#94A3B8] border-white/[0.1] hover:border-white/[0.25]'
                      }`}
                    >
                      {idx + 1}
                    </button>
                  );
                })}
              </div>

              {/* Question Body */}
              <div className="p-5 rounded-2xl bg-black/25 border border-white/[0.08] space-y-4">
                <h3 className="text-base font-semibold text-white leading-relaxed">{currentQuestion.q}</h3>
                <div className="space-y-2.5">
                  {currentQuestion.o.map((option, idx) => {
                    const selected = answers[String(currentQuestion.id)] === idx;
                    return (
                      <button
                        key={idx}
                        type="button"
                        onClick={() => handleSelectOption(currentQuestion.id, idx)}
                        disabled={loading}
                        className={`w-full flex items-center gap-3 p-3.5 rounded-xl border text-left text-xs sm:text-sm transition-all ${
                          selected
                            ? 'bg-[#00F2FE]/12 border-[#00F2FE]/60 text-white'
                            : 'bg-white/[0.02] border-white/[0.1] text-[#CBD5E1] hover:border-[#00F2FE]/35'
                        }`}
                      >
                        <span
                          className={`w-6 h-6 rounded-full border text-xs flex items-center justify-center shrink-0 ${
                            selected ? 'bg-[#00F2FE] border-[#00F2FE] text-[#06070B] font-bold' : 'border-white/20'
                          }`}
                        >
                          {String.fromCharCode(65 + idx)}
                        </span>
                        <span className="flex-1">{option}</span>
                        {selected && <CheckCircle2 className="w-4 h-4 text-[#00F2FE] shrink-0" />}
                      </button>
                    );
                  })}
                </div>
              </div>

              {/* Controls */}
              <div className="flex flex-wrap items-center justify-between gap-3 pt-3 border-t border-white/[0.08]">
                <button
                  type="button"
                  onClick={() => setStep(2)}
                  disabled={loading}
                  className="text-xs text-[#94A3B8] hover:text-white underline"
                >
                  Change Technologies
                </button>
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    disabled={questionIndex === 0 || loading}
                    onClick={() => handleNavigateQuestion(questionIndex - 1)}
                    className="px-4 py-2 rounded-xl border border-white/[0.12] text-xs text-white flex items-center gap-1.5 disabled:opacity-35"
                  >
                    <ArrowLeft className="w-3.5 h-3.5" />
                    <span>Previous</span>
                  </button>
                  {questionIndex < questions.length - 1 ? (
                    <button
                      type="button"
                      disabled={loading}
                      onClick={() => handleNavigateQuestion(questionIndex + 1)}
                      className="px-4 py-2 rounded-xl bg-[#00F2FE] hover:bg-[#38BDF8] text-[#06070B] text-xs font-bold flex items-center gap-1.5"
                    >
                      <span>Next</span>
                      <ArrowRight className="w-3.5 h-3.5" />
                    </button>
                  ) : (
                    <button
                      type="button"
                      disabled={loading || answeredCount < questions.length}
                      onClick={handleSubmitAssessment}
                      className="px-5 py-2 rounded-xl bg-[#14B8A6] hover:bg-[#2DD4BF] text-[#04110F] text-xs font-bold flex items-center gap-1.5 disabled:opacity-45"
                    >
                      {loading ? (
                        <>
                          <RefreshCw className="w-3.5 h-3.5 animate-spin" />
                          <span>Evaluating...</span>
                        </>
                      ) : (
                        <>
                          <CheckCircle2 className="w-3.5 h-3.5" />
                          <span>Submit Assessment</span>
                        </>
                      )}
                    </button>
                  )}
                </div>
              </div>
            </div>
          )}

          {/* STEP 4: EVALUATION RESULTS */}
          {step === 4 && results && (
            <div className="space-y-6">
              <div className="text-center space-y-2">
                <Award className="w-12 h-12 text-[#00F2FE] mx-auto" />
                <Badge variant="emerald" size="sm">Step 4 of 5 • Evaluation Complete</Badge>
                <h2 className="text-2xl font-bold text-white">Preliminary Skill Profile Ready</h2>
                <p className="text-5xl font-bold font-mono-tabular text-[#00F2FE]">{results.percentage}%</p>
                <p className="text-xs text-[#94A3B8]">
                  {results.correct_count ?? results.score} correct • {results.incorrect_count ?? ((results.total_questions || 0) - (results.score || 0))} incorrect • {results.total_questions} total questions
                </p>
                <p className="text-[11px] text-[#64748B]">
                  Note: Proficiency levels below are preliminary assessment-based estimates and can be updated anytime via reassessment.
                </p>
              </div>

              {/* Technology-wise Scores */}
              <div className="space-y-2.5">
                <h3 className="text-xs font-semibold uppercase tracking-wider text-[#CBD5E1]">Technology Breakdown</h3>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  {Object.entries(results.technology_scores || {}).map(([tech, info]) => (
                    <div key={tech} className="p-4 rounded-xl bg-white/[0.03] border border-white/[0.08] flex items-center justify-between gap-3">
                      <div className="min-w-0">
                        <p className="text-sm font-semibold text-white truncate">{tech}</p>
                        <p className="text-[11px] text-[#94A3B8] mt-0.5">
                          {info.correct}/{info.total} correct ({info.percentage}%)
                        </p>
                      </div>
                      <span className={`px-2.5 py-1 rounded-full border text-[10px] font-semibold shrink-0 ${getProficiencyBadgeStyle(info.proficiency_level)}`}>
                        {info.proficiency_level}
                      </span>
                    </div>
                  ))}
                </div>
              </div>

              {/* Strengths & Skill Gaps */}
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                <div className="p-4 rounded-xl bg-emerald-500/10 border border-emerald-500/25 space-y-2">
                  <h4 className="text-xs font-semibold text-emerald-300">Identified Strengths</h4>
                  {(results.strengths || []).length > 0 ? (
                    <ul className="text-xs text-[#E2E8F0] space-y-1">
                      {results.strengths.map((s) => <li key={s}>• {s}</li>)}
                    </ul>
                  ) : (
                    <p className="text-xs text-[#94A3B8]">Keep building fundamentals to unlock strong areas.</p>
                  )}
                </div>
                <div className="p-4 rounded-xl bg-amber-500/10 border border-amber-500/25 space-y-2">
                  <h4 className="text-xs font-semibold text-amber-300">Skill Gaps & Focus Areas</h4>
                  {(results.skill_gaps || []).length > 0 ? (
                    <ul className="text-xs text-[#E2E8F0] space-y-1">
                      {results.skill_gaps.map((g) => <li key={g}>• {g}</li>)}
                    </ul>
                  ) : (
                    <p className="text-xs text-[#94A3B8]">No major gaps flagged in this preliminary assessment.</p>
                  )}
                </div>
              </div>

              {/* Personalized Learning Recommendations */}
              {(results.learning_recommendations || []).length > 0 && (
                <div className="p-4 rounded-xl bg-white/[0.03] border border-white/[0.08] space-y-2">
                  <h4 className="text-xs font-semibold text-[#7DD3FC]">Recommended Learning Areas</h4>
                  <ul className="text-xs text-[#CBD5E1] space-y-1.5">
                    {results.learning_recommendations.map((rec, i) => <li key={i}>• {rec}</li>)}
                  </ul>
                </div>
              )}

              <div className="flex justify-end pt-3 border-t border-white/[0.08]">
                <button
                  type="button"
                  onClick={() => setStep(5)}
                  className="px-5 py-2.5 rounded-xl bg-[#00F2FE] hover:bg-[#38BDF8] text-[#06070B] text-xs font-bold flex items-center gap-2"
                >
                  <span>Continue to Finish Onboarding</span>
                  <ArrowRight className="w-4 h-4" />
                </button>
              </div>
            </div>
          )}

          {/* STEP 5: COMPLETE ONBOARDING */}
          {step === 5 && (
            <div className="text-center space-y-5 py-4">
              <div className="w-14 h-14 rounded-2xl bg-emerald-500/15 border border-emerald-400/40 flex items-center justify-center mx-auto">
                <CheckCircle2 className="w-8 h-8 text-emerald-400" />
              </div>
              <div className="space-y-2">
                <Badge variant="emerald" size="sm">Step 5 of 5</Badge>
                <h2 className="text-2xl font-bold text-white">You Are All Set!</h2>
                <p className="text-xs text-[#94A3B8] max-w-md mx-auto leading-relaxed">
                  Your preliminary skill profile is saved in MongoDB Atlas and will be used by AETHERIS agents (Feasibility, Scope, Tech Stack, Risk, Progress, and Conversational Mentor) to personalize your capstone guidance.
                </p>
              </div>
              <button
                type="button"
                disabled={loading}
                onClick={handleFinishOnboarding}
                className="px-6 py-3 rounded-xl bg-[#00F2FE] hover:bg-[#38BDF8] text-[#06070B] text-xs font-bold inline-flex items-center gap-2 disabled:opacity-50"
              >
                <span>{loading ? 'Opening Dashboard...' : 'Enter Student Dashboard'}</span>
                <ArrowRight className="w-4 h-4" />
              </button>
            </div>
          )}
        </div>
      </div>

      {/* Footer */}
      <div className="max-w-5xl w-full mx-auto text-center text-[11px] font-mono-tabular text-[#64748B]">
        AETHERIS Academic OS • Dynamic Skill Assessment & Personalized Mentorship
      </div>
    </div>
  );
};
