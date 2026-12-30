import React, { useCallback, useEffect, useState } from 'react';
import { api } from '../../services/api';
import { useApp } from '../../context/AppContext';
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
  History,
  Plus,
  RefreshCw,
  RotateCcw,
  Sparkles,
  TrendingDown,
  TrendingUp,
  UserCheck,
  X,
} from 'lucide-react';
import { Badge } from '../common/Badge';

export const SkillAssessment = () => {
  const { refreshCurrentUser } = useApp();

  const [activeTab, setActiveTab] = useState('assess'); // 'assess' | 'profile' | 'history'
  const [skillInput, setSkillInput] = useState('');
  const [skills, setSkills] = useState([]);
  const [noPriorKnowledge, setNoPriorKnowledge] = useState(false);
  const [error, setError] = useState('');

  const [phase, setPhase] = useState('skills'); // 'skills' | 'quiz' | 'results'
  const [isLoading, setIsLoading] = useState(false);

  const [assessmentId, setAssessmentId] = useState(null);
  const [allQuestions, setAllQuestions] = useState([]);
  const [questionIndex, setQuestionIndex] = useState(0);
  const [answers, setAnswers] = useState({});
  const [results, setResults] = useState(null);

  // History & merged skill profile state
  const [historyItems, setHistoryItems] = useState([]);
  const [skillProfile, setSkillProfile] = useState({});
  const [improvements, setImprovements] = useState({});
  const [loadingHistory, setLoadingHistory] = useState(false);

  const loadHistoryAndProfile = useCallback(async () => {
    setLoadingHistory(true);
    try {
      const res = await api.getSkillAssessmentHistory();
      if (res?.success) {
        setHistoryItems(Array.isArray(res.data) ? res.data : []);
        setSkillProfile(res.skill_profile || {});
        setImprovements(res.improvements || {});
      }
    } catch {
      // Non-fatal on initial load
    } finally {
      setLoadingHistory(false);
    }
  }, []);

  useEffect(() => {
    loadHistoryAndProfile();
  }, [loadHistoryAndProfile]);

  const addSkill = (value = skillInput) => {
    const cleaned = value
      .split(',')
      .map((s) => s.trim())
      .filter(Boolean);
    if (!cleaned.length) return;
    setNoPriorKnowledge(false);

    setSkills((current) => {
      const existing = new Set(current.map((s) => s.toLowerCase()));
      const newSkills = cleaned.filter((s) => !existing.has(s.toLowerCase()));
      if (current.length + newSkills.length > MAX_ASSESSMENT_TECHNOLOGIES) {
        setError(`Maximum ${MAX_ASSESSMENT_TECHNOLOGIES} technologies per assessment.`);
        return current;
      }
      setError('');
      return [...current, ...newSkills];
    });
    setSkillInput('');
  };

  const toggleSkill = (tech) => {
    setNoPriorKnowledge(false);
    setError('');
    setSkills((curr) => {
      const exists = curr.some((s) => s.toLowerCase() === tech.toLowerCase());
      if (exists) return curr.filter((s) => s.toLowerCase() !== tech.toLowerCase());
      if (curr.length >= MAX_ASSESSMENT_TECHNOLOGIES) {
        setError(`Maximum ${MAX_ASSESSMENT_TECHNOLOGIES} technologies per assessment.`);
        return curr;
      }
      return [...curr, tech];
    });
  };

  const startAssessment = async (overrideSkills = null, overrideNoPrior = false) => {
    const targetSkills = overrideSkills ?? skills;
    const useFoundational = Boolean(overrideNoPrior || (overrideSkills === null && noPriorKnowledge));
    if (!useFoundational && targetSkills.length === 0) {
      setError('Please select at least one technology or choose the foundational beginner track.');
      return;
    }

    setError('');
    setIsLoading(true);
    try {
      const response = await api.generateSkillQuestions({
        selected_technologies: useFoundational ? [] : targetSkills,
        no_prior_knowledge: useFoundational,
        mode: 'reassessment',
      });
      if (!response.questions?.length || !response.assessment_id) {
        throw new Error('No questions were generated. Please try again.');
      }
      setAssessmentId(response.assessment_id);
      setAllQuestions(response.questions);
      setQuestionIndex(0);
      setAnswers({});
      setResults(null);
      setActiveTab('assess');
      setPhase('quiz');
    } catch (err) {
      setError(err.message || 'Unable to generate questions. Please retry.');
    } finally {
      setIsLoading(false);
    }
  };

  const handleSelectOption = (qid, optionIdx) => {
    const nextAnswers = { ...answers, [String(qid)]: optionIdx };
    setAnswers(nextAnswers);
    if (assessmentId) {
      api.saveSkillAssessmentProgress(assessmentId, nextAnswers, questionIndex).catch(() => {});
    }
  };

  const submitAssessment = async () => {
    setError('');
    setIsLoading(true);
    try {
      const response = await api.submitSkillAssessment(assessmentId, answers);
      setResults(response);
      setPhase('results');
      await loadHistoryAndProfile();
      if (refreshCurrentUser) await refreshCurrentUser().catch(() => {});
    } catch (err) {
      setError(err.message || 'Unable to submit assessment. Your answers are preserved.');
    } finally {
      setIsLoading(false);
    }
  };

  const restartAssessment = () => {
    setPhase('skills');
    setQuestionIndex(0);
    setAssessmentId(null);
    setAllQuestions([]);
    setAnswers({});
    setResults(null);
    setError('');
    setIsLoading(false);
  };

  const profileEntries = Object.values(skillProfile || {});
  const currentQuestion = allQuestions[questionIndex];
  const answeredCount = allQuestions.filter((q) => answers[String(q.id)] !== undefined).length;
  const plannedCount = getDynamicQuestionCount(skills.length, noPriorKnowledge);

  return (
    <div className="space-y-5">
      {/* Header & Tabs */}
      <div className="glass-panel rounded-2xl border border-white/[0.08] p-4 sm:p-5 flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-center gap-3">
          <div className="w-10 h-10 rounded-xl bg-[#00F2FE]/10 border border-[#00F2FE]/30 flex items-center justify-center">
            <Sparkles className="w-5 h-5 text-[#00F2FE]" />
          </div>
          <div>
            <h2 className="text-base sm:text-lg font-bold text-white">Skill Assessment & Profile</h2>
            <p className="text-xs text-[#94A3B8]">
              Reassess technologies, add new skills, and track preliminary proficiency improvements over time.
            </p>
          </div>
        </div>

        <div className="flex items-center gap-1.5 p-1 rounded-xl bg-white/[0.04] border border-white/[0.08]">
          {[
            { id: 'assess', label: 'Assess / Reassess', icon: Sparkles },
            { id: 'profile', label: `Skill Profile (${profileEntries.length})`, icon: UserCheck },
            { id: 'history', label: `History (${historyItems.length})`, icon: History },
          ].map((tab) => {
            const Icon = tab.icon;
            const active = activeTab === tab.id;
            return (
              <button
                key={tab.id}
                type="button"
                onClick={() => setActiveTab(tab.id)}
                className={`px-3 py-1.5 rounded-lg text-xs font-semibold flex items-center gap-1.5 transition-all ${
                  active ? 'bg-[#00F2FE] text-[#06070B]' : 'text-[#CBD5E1] hover:text-white'
                }`}
              >
                <Icon className="w-3.5 h-3.5" />
                <span>{tab.label}</span>
              </button>
            );
          })}
        </div>
      </div>

      {/* TAB: SKILL PROFILE */}
      {activeTab === 'profile' && (
        <section className="glass-panel rounded-2xl border border-white/[0.08] p-5 sm:p-7 space-y-5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h3 className="text-sm font-bold text-white">Current Preliminary Skill Profile</h3>
              <p className="text-xs text-[#94A3B8] mt-0.5">
                Reassessing a subset of technologies preserves all other entries below. Levels are preliminary assessment-based estimates.
              </p>
            </div>
            <button
              type="button"
              onClick={loadHistoryAndProfile}
              className="px-3 py-1.5 rounded-lg border border-white/[0.1] text-xs text-[#CBD5E1] hover:text-white flex items-center gap-1.5"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${loadingHistory ? 'animate-spin' : ''}`} />
              <span>Refresh</span>
            </button>
          </div>

          {profileEntries.length === 0 ? (
            <p className="text-xs text-[#94A3B8] py-8 text-center">
              No assessed technologies saved yet. Take an assessment to build your skill profile.
            </p>
          ) : (
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
              {profileEntries.map((entry) => {
                const tech = entry.technology;
                const imp = improvements[tech];
                return (
                  <div key={tech} className="p-4 rounded-xl bg-white/[0.03] border border-white/[0.08] space-y-3">
                    <div className="flex items-start justify-between gap-2">
                      <div>
                        <h4 className="text-sm font-semibold text-white">{tech}</h4>
                        <p className="text-[11px] text-[#94A3B8] font-mono-tabular">
                          {entry.correct}/{entry.total} correct ({entry.percentage}%)
                        </p>
                      </div>
                      <span className={`px-2 py-0.5 rounded-full border text-[10px] font-semibold ${getProficiencyBadgeStyle(entry.proficiency_level)}`}>
                        {entry.proficiency_level}
                      </span>
                    </div>

                    {imp && imp.attempts >= 2 && (
                      <div className={`flex items-center gap-1 text-[11px] font-mono-tabular ${imp.delta >= 0 ? 'text-emerald-400' : 'text-amber-400'}`}>
                        {imp.delta >= 0 ? <TrendingUp className="w-3.5 h-3.5" /> : <TrendingDown className="w-3.5 h-3.5" />}
                        <span>
                          {imp.delta >= 0 ? `+${imp.delta}%` : `${imp.delta}%`} vs previous ({imp.attempts} attempts)
                        </span>
                      </div>
                    )}

                    <button
                      type="button"
                      disabled={isLoading}
                      onClick={() => {
                        setSkills([tech]);
                        startAssessment([tech], false);
                      }}
                      className="w-full py-1.5 rounded-lg bg-[#00F2FE]/10 hover:bg-[#00F2FE]/20 border border-[#00F2FE]/30 text-[#7DD3FC] text-xs font-semibold flex items-center justify-center gap-1.5"
                    >
                      <RotateCcw className="w-3 h-3" />
                      <span>Reassess {tech}</span>
                    </button>
                  </div>
                );
              })}
            </div>
          )}
        </section>
      )}

      {/* TAB: ASSESSMENT HISTORY */}
      {activeTab === 'history' && (
        <section className="glass-panel rounded-2xl border border-white/[0.08] p-5 sm:p-7 space-y-4">
          <h3 className="text-sm font-bold text-white">Immutable Assessment History</h3>
          {loadingHistory ? (
            <p className="text-xs text-[#94A3B8]">Loading assessment history...</p>
          ) : historyItems.length === 0 ? (
            <p className="text-xs text-[#94A3B8] py-8 text-center">No assessments recorded yet.</p>
          ) : (
            <div className="space-y-3">
              {historyItems.map((item) => (
                <div key={item.assessment_id} className="p-4 rounded-xl bg-white/[0.03] border border-white/[0.08] space-y-2.5">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2 flex-wrap">
                      <Badge variant={item.mode === 'onboarding' ? 'emerald' : 'glacier'} size="xs">
                        {item.mode === 'onboarding' ? 'Onboarding' : item.mode === 'reassessment' ? 'Reassessment' : 'Assessment'}
                      </Badge>
                      <span className="text-xs text-white font-semibold">
                        {(item.selected_technologies?.length ? item.selected_technologies : item.skills || []).join(', ') || 'Foundational Track'}
                      </span>
                    </div>
                    <div className="text-right">
                      <span className="text-sm font-bold font-mono-tabular text-[#00F2FE]">{item.percentage}%</span>
                      <span className="text-[10px] text-[#94A3B8] block font-mono-tabular">
                        {item.completed_at || item.created_at ? new Date(item.completed_at || item.created_at).toLocaleString() : ''}
                      </span>
                    </div>
                  </div>
                  <div className="flex flex-wrap gap-1.5">
                    {Object.entries(item.proficiency_levels || {}).map(([tech, level]) => (
                      <span key={tech} className={`px-2 py-0.5 rounded-full border text-[10px] ${getProficiencyBadgeStyle(level)}`}>
                        {tech}: {level}
                      </span>
                    ))}
                  </div>
                  {(item.learning_recommendations || []).length > 0 && (
                    <ul className="text-[11px] text-[#94A3B8] space-y-0.5 pt-1 border-t border-white/[0.06]">
                      {item.learning_recommendations.slice(0, 3).map((rec, i) => (
                        <li key={i}>• {rec}</li>
                      ))}
                    </ul>
                  )}
                </div>
              ))}
            </div>
          )}
        </section>
      )}

      {/* TAB: ASSESS / REASSESS */}
      {activeTab === 'assess' && phase === 'skills' && (
        <section className="glass-panel rounded-2xl border border-white/[0.08] p-5 sm:p-7 space-y-6">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <p className="text-[10px] font-mono-tabular uppercase tracking-[0.18em] text-[#00F2FE]">Dynamic Groq Evaluation</p>
              <h3 className="mt-1 text-lg font-bold text-white">Assess New or Existing Technologies</h3>
              <p className="mt-1 text-xs text-[#94A3B8]">
                Select up to {MAX_ASSESSMENT_TECHNOLOGIES} technologies per run. Question count scales automatically: 1→10, 2→12, 3→15, 4→20, 5→25.
              </p>
            </div>
            <div className="px-3 py-1.5 rounded-xl bg-[#00F2FE]/10 border border-[#00F2FE]/30 text-xs font-mono-tabular text-[#7DD3FC]">
              {plannedCount} questions scheduled
            </div>
          </div>

          <button
            type="button"
            onClick={() => {
              setNoPriorKnowledge((prev) => {
                const next = !prev;
                if (next) setSkills([]);
                return next;
              });
              setError('');
            }}
            className={`w-full p-3.5 rounded-xl border text-left text-xs transition-all flex items-center justify-between ${
              noPriorKnowledge
                ? 'bg-emerald-500/15 border-emerald-400/50 text-white'
                : 'bg-white/[0.02] border-white/[0.08] text-[#CBD5E1]'
            }`}
          >
            <span>Beginner Foundational Assessment ({FOUNDATIONAL_QUESTION_COUNT} questions, no prior technical knowledge)</span>
            <CheckCircle2 className={`w-4 h-4 ${noPriorKnowledge ? 'text-emerald-400' : 'text-white/20'}`} />
          </button>

          <div className="flex flex-col sm:flex-row gap-2">
            <input
              id="skill-input"
              value={skillInput}
              onChange={(e) => setSkillInput(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === 'Enter') {
                  e.preventDefault();
                  addSkill();
                }
              }}
              placeholder="Add custom technology (e.g. FastAPI, Docker, PyTorch)"
              disabled={isLoading}
              className="flex-1 rounded-xl border border-white/10 bg-[#080D17]/80 px-4 py-2.5 text-xs text-white outline-none focus:border-[#00F2FE]/60"
            />
            <button
              type="button"
              onClick={() => addSkill()}
              disabled={!skillInput.trim() || isLoading}
              className="inline-flex items-center justify-center gap-1.5 rounded-xl border border-[#00F2FE]/30 bg-[#00F2FE]/10 px-4 py-2.5 text-xs font-semibold text-[#00F2FE] disabled:opacity-40"
            >
              <Plus className="w-3.5 h-3.5" />
              <span>Add</span>
            </button>
          </div>

          <div className="space-y-3 max-h-64 overflow-y-auto pr-1">
            {TECHNOLOGY_CATEGORIES.map((cat) => (
              <div key={cat.id} className="space-y-1.5">
                <p className="text-[10px] font-mono-tabular uppercase tracking-wider text-[#94A3B8]">{cat.label}</p>
                <div className="flex flex-wrap gap-1.5">
                  {cat.items.map((tech) => {
                    const added = skills.some((s) => s.toLowerCase() === tech.toLowerCase());
                    return (
                      <button
                        key={tech}
                        type="button"
                        disabled={isLoading || (!added && !noPriorKnowledge && skills.length >= MAX_ASSESSMENT_TECHNOLOGIES)}
                        onClick={() => toggleSkill(tech)}
                        className={`rounded-full border px-3 py-1 text-xs transition-all disabled:opacity-35 ${
                          added
                            ? 'bg-[#00F2FE]/20 border-[#00F2FE]/60 text-white'
                            : 'border-white/10 bg-white/[0.03] text-[#CBD5E1] hover:border-[#00F2FE]/35'
                        }`}
                      >
                        {added ? '✓ ' : '+ '}{tech}
                      </button>
                    );
                  })}
                </div>
              </div>
            ))}
          </div>

          {skills.length > 0 && (
            <div className="flex flex-wrap gap-2 pt-3 border-t border-white/[0.07]">
              {skills.map((skill) => (
                <span key={skill} className="inline-flex items-center gap-1.5 rounded-lg border border-[#14B8A6]/30 bg-[#14B8A6]/10 px-3 py-1.5 text-xs text-[#99F6E4]">
                  {skill}
                  <button type="button" onClick={() => setSkills((c) => c.filter((s) => s !== skill))} aria-label={`Remove ${skill}`}>
                    <X className="w-3.5 h-3.5" />
                  </button>
                </span>
              ))}
            </div>
          )}

          {error && (
            <div role="alert" className="p-3 rounded-xl bg-rose-500/10 border border-rose-500/30 text-xs text-rose-300 flex items-center gap-2">
              <AlertCircle className="w-4 h-4 shrink-0" />
              <span>{error}</span>
            </div>
          )}

          <div className="flex justify-end border-t border-white/[0.07] pt-4">
            <button
              type="button"
              onClick={() => startAssessment()}
              disabled={isLoading || (!noPriorKnowledge && skills.length === 0)}
              className="inline-flex items-center gap-2 rounded-xl bg-[#00F2FE] px-5 py-2.5 text-xs font-bold text-[#06070B] disabled:opacity-45"
            >
              {isLoading ? (
                <>
                  <RefreshCw className="w-3.5 h-3.5 animate-spin" />
                  <span>Generating questions...</span>
                </>
              ) : (
                <>
                  <span>Start Assessment ({plannedCount} Qs)</span>
                  <ArrowRight className="w-4 h-4" />
                </>
              )}
            </button>
          </div>
        </section>
      )}

      {/* QUIZ VIEW */}
      {activeTab === 'assess' && phase === 'quiz' && currentQuestion && (
        <section className="glass-panel rounded-2xl border border-white/[0.08] p-5 sm:p-7 space-y-5">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <Badge variant="glacier" size="xs">{currentQuestion.skill}</Badge>
              <h3 className="mt-1 text-lg font-bold text-white">
                Question {questionIndex + 1} of {allQuestions.length}
              </h3>
            </div>
            <span className="rounded-full border border-[#14B8A6]/30 bg-[#14B8A6]/10 px-3 py-1 text-xs text-[#99F6E4]">
              {currentQuestion.d}
            </span>
          </div>

          <div className="flex flex-wrap gap-1.5">
            {allQuestions.map((q, idx) => {
              const isAns = answers[String(q.id)] !== undefined;
              return (
                <button
                  key={q.id}
                  type="button"
                  onClick={() => setQuestionIndex(idx)}
                  className={`w-7 h-7 rounded-lg text-[11px] font-mono-tabular font-semibold border ${
                    idx === questionIndex
                      ? 'bg-[#00F2FE] text-[#06070B] border-[#00F2FE]'
                      : isAns
                      ? 'bg-emerald-500/20 text-emerald-300 border-emerald-500/40'
                      : 'bg-white/[0.03] text-[#94A3B8] border-white/[0.1]'
                  }`}
                >
                  {idx + 1}
                </button>
              );
            })}
          </div>

          <h4 className="text-base font-semibold leading-relaxed text-white">{currentQuestion.q}</h4>

          <div className="space-y-2.5">
            {currentQuestion.o.map((option, idx) => {
              const selected = answers[String(currentQuestion.id)] === idx;
              return (
                <button
                  key={idx}
                  type="button"
                  onClick={() => handleSelectOption(currentQuestion.id, idx)}
                  disabled={isLoading}
                  className={`flex w-full items-center gap-3 rounded-xl border p-3.5 text-left text-xs sm:text-sm ${
                    selected
                      ? 'border-[#00F2FE]/60 bg-[#00F2FE]/10 text-white'
                      : 'border-white/10 bg-white/[0.02] text-[#CBD5E1] hover:border-[#00F2FE]/30'
                  }`}
                >
                  <span className={`flex h-6 w-6 shrink-0 items-center justify-center rounded-full border text-xs ${selected ? 'border-[#00F2FE] bg-[#00F2FE] text-[#06070B] font-bold' : 'border-white/20'}`}>
                    {String.fromCharCode(65 + idx)}
                  </span>
                  <span className="flex-1">{option}</span>
                  {selected && <CheckCircle2 className="w-4 h-4 text-[#00F2FE]" />}
                </button>
              );
            })}
          </div>

          {error && <p role="alert" className="text-xs text-rose-400">{error}</p>}

          <div className="flex items-center justify-between gap-3 border-t border-white/[0.08] pt-4">
            <span className="text-xs text-[#94A3B8]">{answeredCount} of {allQuestions.length} answered</span>
            <div className="flex gap-2">
              <button
                type="button"
                disabled={questionIndex === 0 || isLoading}
                onClick={() => setQuestionIndex((i) => i - 1)}
                className="inline-flex items-center gap-1.5 rounded-lg border border-white/10 px-4 py-2 text-xs text-white disabled:opacity-35"
              >
                <ArrowLeft className="w-3.5 h-3.5" /> Previous
              </button>
              {questionIndex < allQuestions.length - 1 ? (
                <button
                  type="button"
                  onClick={() => setQuestionIndex((i) => i + 1)}
                  className="inline-flex items-center gap-1.5 rounded-lg bg-[#00F2FE] px-4 py-2 text-xs font-bold text-[#06070B]"
                >
                  Next <ArrowRight className="w-3.5 h-3.5" />
                </button>
              ) : (
                <button
                  type="button"
                  disabled={answeredCount < allQuestions.length || isLoading}
                  onClick={submitAssessment}
                  className="rounded-lg bg-[#14B8A6] px-4 py-2 text-xs font-bold text-[#04110F] disabled:opacity-40"
                >
                  {isLoading ? 'Submitting...' : 'Submit Assessment'}
                </button>
              )}
            </div>
          </div>
        </section>
      )}

      {/* RESULTS VIEW */}
      {activeTab === 'assess' && phase === 'results' && results && (
        <section className="glass-panel rounded-2xl border border-white/[0.08] p-6 sm:p-8 space-y-6">
          <div className="text-center space-y-2">
            <Award className="mx-auto h-12 w-12 text-[#00F2FE]" />
            <h3 className="text-2xl font-bold text-white">Assessment Completed</h3>
            <p className="text-5xl font-bold font-mono-tabular text-[#00F2FE]">{results.percentage}%</p>
            <p className="text-xs text-[#94A3B8]">
              {results.correct_count ?? results.score} correct • {results.incorrect_count ?? ((results.total_questions || 0) - (results.score || 0))} incorrect out of {results.total_questions}
            </p>
            <p className="text-[11px] text-[#64748B]">Preliminary assessment-based estimates saved to your profile history.</p>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            {Object.entries(results.technology_scores || {}).map(([tech, info]) => (
              <div key={tech} className="flex items-center justify-between rounded-xl border border-white/[0.08] bg-white/[0.03] p-4">
                <div>
                  <p className="text-sm font-semibold text-white">{tech}</p>
                  <p className="text-xs text-[#94A3B8]">{info.correct}/{info.total} correct ({info.percentage}%)</p>
                </div>
                <span className={`px-2.5 py-1 rounded-full border text-[10px] font-semibold ${getProficiencyBadgeStyle(info.proficiency_level)}`}>
                  {info.proficiency_level}
                </span>
              </div>
            ))}
          </div>

          {(results.learning_recommendations || []).length > 0 && (
            <div className="p-4 rounded-xl bg-white/[0.03] border border-white/[0.08] space-y-1.5">
              <h4 className="text-xs font-semibold text-[#7DD3FC]">Recommended Learning Areas</h4>
              <ul className="text-xs text-[#CBD5E1] space-y-1">
                {results.learning_recommendations.map((rec, i) => <li key={i}>• {rec}</li>)}
              </ul>
            </div>
          )}

          <div className="flex flex-wrap gap-2">
            <button onClick={restartAssessment} className="inline-flex items-center gap-2 rounded-xl bg-[#00F2FE] px-5 py-2.5 text-xs font-bold text-[#06070B]">
              <RotateCcw className="w-3.5 h-3.5" /> Assess Another Technology
            </button>
            <button onClick={() => setActiveTab('profile')} className="inline-flex items-center gap-2 rounded-xl border border-white/[0.15] px-5 py-2.5 text-xs font-semibold text-white">
              <UserCheck className="w-3.5 h-3.5" /> View Skill Profile
            </button>
          </div>
        </section>
      )}
    </div>
  );
};
