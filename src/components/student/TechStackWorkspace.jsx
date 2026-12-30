import React, { useCallback, useEffect, useState } from 'react';
import { useApp } from '../../context/AppContext';
import { techStackApi } from '../../services/api';
import { Badge } from '../common/Badge';
import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  Cpu,
  Info,
  Layers,
  Loader2,
  Plus,
  RefreshCw,
  Save,
  ShieldAlert,
  Sparkles,
  Wrench,
  X,
} from 'lucide-react';

export const TechStackWorkspace = () => {
  const {
    project,
    projectBlueprint,
    studentProfile,
    saveProjectTechnologies,
    refreshDashboardSummary,
    setActiveStudentView,
  } = useApp();

  const [techInput, setTechInput] = useState('');
  const [selectedTechs, setSelectedTechs] = useState([]);
  const [latestReport, setLatestReport] = useState(null);
  const [readiness, setReadiness] = useState(null);
  const [savedScope, setSavedScope] = useState(null);
  const [budgetPref, setBudgetPref] = useState('');
  const [focusPref, setFocusPref] = useState('');
  const [assessRisksOnSave, setAssessRisksOnSave] = useState(false);

  const [loadingState, setLoadingState] = useState(false);
  const [generating, setGenerating] = useState(false);
  const [saving, setSaving] = useState(false);
  const [saveMessage, setSaveMessage] = useState('');
  const [errorMsg, setErrorMsg] = useState('');

  const loadTechStackState = useCallback(async () => {
    if (!project?.id) {
      setLatestReport(null);
      setSelectedTechs([]);
      return;
    }
    setLoadingState(true);
    setErrorMsg('');
    try {
      const res = await techStackApi.getState(project.id);
      if (res?.success && res.data) {
        const d = res.data;
        setLatestReport(d.latest_report || null);
        setReadiness(d.context_readiness || null);
        setSavedScope(d.saved_scope || null);
        if (Array.isArray(d.selected_technologies) && d.selected_technologies.length > 0) {
          setSelectedTechs(d.selected_technologies);
        } else {
          setSelectedTechs(project?.selectedTechnologies || project?.preferredTechnologies || []);
        }
      }
    } catch (err) {
      setSelectedTechs(project?.selectedTechnologies || project?.preferredTechnologies || []);
      setErrorMsg(err.message || 'Could not load technology stack state.');
    } finally {
      setLoadingState(false);
    }
  }, [project?.id]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    setSaveMessage('');
    setErrorMsg('');
    loadTechStackState();
  }, [loadTechStackState]);

  const handleAddTech = (value) => {
    const entries = Array.isArray(value)
      ? value.map((s) => String(s).trim()).filter(Boolean)
      : String(value || '')
          .split(',')
          .map((s) => s.trim())
          .filter(Boolean);
    if (!entries.length) return;
    setSelectedTechs((prev) => {
      const seen = new Set(prev.map((x) => x.toLowerCase()));
      const merged = [...prev];
      entries.forEach((item) => {
        if (!seen.has(item.toLowerCase())) {
          seen.add(item.toLowerCase());
          merged.push(item);
        }
      });
      return merged;
    });
    if (!Array.isArray(value)) setTechInput('');
  };

  const handleRemoveTech = (item) => {
    setSelectedTechs((prev) => prev.filter((t) => t !== item));
  };

  const handleGenerateRecommendations = async () => {
    if (!project?.id) return;
    setGenerating(true);
    setErrorMsg('');
    setSaveMessage('');
    try {
      const prefs = {};
      if (budgetPref.trim()) prefs.budget = budgetPref.trim();
      if (focusPref.trim()) prefs.focus = focusPref.trim();
      const res = await techStackApi.recommend(project.id, Object.keys(prefs).length ? prefs : null);
      if (res?.success && res.data?.report) {
        setLatestReport(res.data.report);
        setSaveMessage(
          `Recommendations generated (${res.data.usage?.total_tokens ?? 0} tokens) and saved to MongoDB.`
        );
      }
    } catch (err) {
      setErrorMsg(err.message || 'Failed to generate AI technology stack recommendations.');
    } finally {
      setGenerating(false);
    }
  };

  const handlePersistTechnologies = async () => {
    if (!project?.id) return;
    setSaving(true);
    setSaveMessage('');
    setErrorMsg('');
    try {
      const res = await techStackApi.saveSelection(project.id, selectedTechs, assessRisksOnSave);
      // Sync AppContext project state as well
      await saveProjectTechnologies(selectedTechs);
      await refreshDashboardSummary(project.id);
      if (res?.data?.risk_assessment && !res.data.risk_assessment.error) {
        setSaveMessage(
          'Selected technologies saved to MongoDB and evaluated by Risk Assessment Agent.'
        );
      } else {
        setSaveMessage(
          'Selected technologies saved to MongoDB and shared with Milestone, Progress, Risk, Mentor & Documentation agents.'
        );
      }
    } catch (err) {
      setErrorMsg(err.message || 'Could not save selected technologies.');
    } finally {
      setSaving(false);
    }
  };

  if (!project?.id) {
    return (
      <div className="glass-panel rounded-2xl p-8 text-center space-y-4">
        <Cpu className="w-10 h-10 text-[#00F2FE] mx-auto" />
        <h3 className="text-lg font-bold text-white">No Project Selected</h3>
        <p className="text-sm text-[#94A3B8] max-w-md mx-auto">
          Select or create a project first to generate tailored AI technology stack recommendations and save your verified architecture.
        </p>
        <button
          type="button"
          onClick={() => setActiveStudentView('discovery')}
          className="px-4 py-2 rounded-xl bg-[#00F2FE] text-[#0B0D12] text-xs font-bold"
        >
          Go to Project Discovery
        </button>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      {/* Header Banner */}
      <div className="glass-panel rounded-2xl p-5 border-[#00F2FE]/25 space-y-3">
        <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-3">
          <div className="flex items-center gap-2.5 flex-wrap">
            <Cpu className="w-5 h-5 text-[#00F2FE]" />
            <h2 className="text-lg font-bold text-white">Technology Stack Recommendation Agent</h2>
            <Badge variant="emerald" size="xs">AI Advisor Active</Badge>
            <Badge variant="glacier" size="xs">{selectedTechs.length} Selected</Badge>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={handleGenerateRecommendations}
              disabled={generating || loadingState}
              className="flex items-center gap-1.5 px-4 py-2 rounded-xl bg-[#00F2FE] text-[#06070B] text-xs font-bold hover:opacity-90 disabled:opacity-50"
            >
              {generating ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Sparkles className="w-3.5 h-3.5" />}
              {generating ? 'Recommending...' : latestReport ? 'Regenerate Recommendations' : 'Recommend Tech Stack'}
            </button>
            <button
              type="button"
              onClick={() => setActiveStudentView('milestones')}
              className="flex items-center gap-1.5 px-3 py-2 rounded-xl bg-white/[0.06] border border-white/[0.12] text-[#CBD5E1] text-xs font-semibold hover:text-white"
            >
              Milestones <ArrowRight className="w-3.5 h-3.5" />
            </button>
          </div>
        </div>
        <p className="text-xs text-[#CBD5E1] leading-relaxed">
          Analyzes your saved project scope, domain, team skills, academic level, timeline, constraints, and feasibility findings to recommend a complete, tailored technology stack — covering relevant components such as frontend, backend, database, AI/ML, APIs, infrastructure, testing, and deployment with rationale and trade-offs.
        </p>
      </div>

      {errorMsg && (
        <div className="p-3 rounded-xl bg-rose-500/15 border border-rose-500/40 text-xs text-rose-200 flex items-center gap-2">
          <AlertTriangle className="w-4 h-4 shrink-0" />
          <span className="flex-1">{errorMsg}</span>
        </div>
      )}
      {saveMessage && (
        <div className="p-3 rounded-xl bg-emerald-500/15 border border-emerald-500/35 text-xs text-emerald-200 flex items-center gap-2">
          <CheckCircle2 className="w-4 h-4 shrink-0" />
          <span className="flex-1">{saveMessage}</span>
        </div>
      )}

      {/* Selected Project Context & Preferences */}
      <div className="glass-panel rounded-2xl p-5 space-y-4">
        <div className="flex items-center justify-between flex-wrap gap-2">
          <h3 className="text-sm font-semibold text-[#F1F5F9] flex items-center gap-2">
            <Layers className="w-4 h-4 text-[#38BDF8]" /> Project Context &amp; Recommendation Preferences
          </h3>
          <span className="text-[11px] font-mono-tabular text-[#94A3B8]">{project.code}</span>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-3 text-xs">
          <div className="p-3 rounded-xl bg-white/[0.03] border border-white/[0.06]">
            <span className="text-[10px] uppercase font-mono-tabular text-[#94A3B8]">Project Title &amp; Domain</span>
            <p className="text-white font-semibold mt-1">{project.title}</p>
            <p className="text-[#38BDF8] mt-0.5">{project.domain} • {project.durationWeeks || 12} weeks</p>
          </div>
          <div className="p-3 rounded-xl bg-white/[0.03] border border-white/[0.06]">
            <span className="text-[10px] uppercase font-mono-tabular text-[#94A3B8]">Recorded Skills</span>
            <div className="flex flex-wrap gap-1 mt-1.5">
              {(project.studentSkills?.length ? project.studentSkills : studentProfile?.skills || []).length === 0 ? (
                <span className="text-[#64748B]">No specific skills tagged yet</span>
              ) : (
                (project.studentSkills?.length ? project.studentSkills : studentProfile?.skills || []).slice(0, 8).map((s) => (
                  <Badge key={s} variant="teal" size="xs">{s}</Badge>
                ))
              )}
            </div>
          </div>
          <div className="p-3 rounded-xl bg-white/[0.03] border border-white/[0.06]">
            <span className="text-[10px] uppercase font-mono-tabular text-[#94A3B8]">Upstream Context</span>
            <div className="mt-1.5 flex flex-wrap gap-1.5">
              <Badge variant={projectBlueprint?.feasibility || readiness?.has_feasibility ? 'emerald' : 'slate'} size="xs">
                Feasibility: {projectBlueprint?.feasibility?.verdict || (readiness?.has_feasibility ? 'Available' : 'Optional')}
              </Badge>
              <Badge variant={projectBlueprint?.scope || readiness?.has_scope ? 'emerald' : 'slate'} size="xs">
                Scope: {projectBlueprint?.scope || readiness?.has_scope ? `Saved (v${readiness?.scope_version || projectBlueprint?.scope?.scopeVersion || 1})` : 'Optional'}
              </Badge>
            </div>
          </div>
        </div>

        {(savedScope?.overview || projectBlueprint?.scope?.overview) && (
          <div
            data-testid="tech-stack-saved-scope"
            className="p-3 rounded-xl bg-emerald-500/[0.06] border border-emerald-500/25 text-xs space-y-1"
          >
            <div className="flex items-center justify-between gap-2 flex-wrap">
              <span className="text-[10px] font-mono-tabular uppercase text-emerald-300 font-semibold">
                Loaded from Saved Project Scope (v{savedScope?.scope_version || projectBlueprint?.scope?.scopeVersion || 1})
              </span>
              {(savedScope?.core_modules?.length > 0 || projectBlueprint?.scope?.coreModules?.length > 0) && (
                <span className="text-[10px] font-mono-tabular text-[#94A3B8]">
                  {(savedScope?.core_modules || projectBlueprint?.scope?.coreModules || []).length} module(s) • {savedScope?.in_scope_count ?? (projectBlueprint?.scope?.inScope?.length || 0)} in-scope item(s)
                </span>
              )}
            </div>
            <p className="text-[11px] text-[#CBD5E1] leading-relaxed">
              {savedScope?.overview || projectBlueprint?.scope?.overview}
            </p>
          </div>
        )}

        <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
          <input
            value={budgetPref}
            onChange={(e) => setBudgetPref(e.target.value)}
            placeholder="Optional budget / hosting constraint (e.g. Free tiers only, local GPU)"
            className="text-xs px-3 py-2 rounded-xl glass-input text-white"
          />
          <input
            value={focusPref}
            onChange={(e) => setFocusPref(e.target.value)}
            placeholder="Optional architecture preference (e.g. REST API, Python ecosystem, Docker)"
            className="text-xs px-3 py-2 rounded-xl glass-input text-white"
          />
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
        {/* Left: Persisted Selected Technologies */}
        <section className="lg:col-span-5 glass-panel rounded-2xl p-5 space-y-4">
          <div className="flex items-center justify-between flex-wrap gap-2">
            <div>
              <h3 className="text-sm font-semibold text-[#F1F5F9] flex items-center gap-2">
                <CheckCircle2 className="w-4 h-4 text-[#10B981]" /> Selected Project Technologies
              </h3>
              <p className="text-[11px] text-[#94A3B8] mt-0.5">
                Persisted in MongoDB and shared across all Milestone 3 agents.
              </p>
            </div>
            <Badge variant="emerald" size="xs">{selectedTechs.length} Selected</Badge>
          </div>

          <div className="flex gap-2">
            <input
              type="text"
              value={techInput}
              onChange={(e) => setTechInput(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === 'Enter') {
                  e.preventDefault();
                  handleAddTech(techInput);
                }
              }}
              placeholder="Add technology (comma separated)..."
              className="flex-1 text-xs px-3 py-2 rounded-xl glass-input text-white"
            />
            <button
              type="button"
              onClick={() => handleAddTech(techInput)}
              className="px-3 py-2 rounded-xl bg-white/[0.06] border border-white/[0.12] text-xs text-white hover:bg-white/[0.1] flex items-center gap-1"
            >
              <Plus className="w-3.5 h-3.5" /> Add
            </button>
          </div>

          <div className="min-h-[110px] p-3 rounded-xl bg-white/[0.02] border border-white/[0.06] flex flex-wrap gap-2 items-start">
            {selectedTechs.length === 0 ? (
              <p className="text-xs text-[#94A3B8]">
                No technologies saved yet. Generate AI recommendations on the right and click + Adopt, or enter technologies above.
              </p>
            ) : (
              selectedTechs.map((tech) => (
                <span
                  key={tech}
                  className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-[#10B981]/15 border border-[#10B981]/30 text-xs text-[#6EE7B7]"
                >
                  {tech}
                  <button
                    type="button"
                    onClick={() => handleRemoveTech(tech)}
                    className="hover:text-white"
                    aria-label={`Remove ${tech}`}
                  >
                    <X className="w-3 h-3" />
                  </button>
                </span>
              ))
            )}
          </div>

          <label className="flex items-center gap-2 text-[11px] text-[#CBD5E1] cursor-pointer">
            <input
              type="checkbox"
              checked={assessRisksOnSave}
              onChange={(e) => setAssessRisksOnSave(e.target.checked)}
            />
            Also trigger Risk Assessment Agent for skill-gap / stack risks on save
          </label>

          <div className="flex items-center gap-2 flex-wrap">
            <button
              type="button"
              onClick={handlePersistTechnologies}
              disabled={saving}
              className="flex items-center gap-1.5 px-4 py-2 rounded-xl bg-[#10B981] text-[#0B0D12] text-xs font-bold hover:opacity-90 disabled:opacity-50"
            >
              <Save className="w-3.5 h-3.5" />
              {saving ? 'Saving to MongoDB...' : 'Save Selected Technologies'}
            </button>
            <button
              type="button"
              onClick={() => setActiveStudentView('risks')}
              className="px-3 py-2 rounded-xl bg-white/[0.05] text-xs text-[#CBD5E1] hover:text-white flex items-center gap-1"
            >
              <ShieldAlert className="w-3.5 h-3.5 text-amber-400" /> View Risks
            </button>
          </div>
        </section>

        {/* Right: Structured AI Recommendations */}
        <section className="lg:col-span-7 glass-panel rounded-2xl p-5 space-y-4">
          <div className="flex items-center justify-between flex-wrap gap-2">
            <div>
              <h3 className="text-sm font-semibold text-[#F1F5F9] flex items-center gap-2">
                <Wrench className="w-4 h-4 text-[#00F2FE]" /> AI Stack Recommendations
              </h3>
              {latestReport && (
                <p className="text-[10px] font-mono-tabular text-[#94A3B8] mt-0.5">
                  v{latestReport.version || 1} • {latestReport.model_used} • {latestReport.token_usage?.total_tokens ?? 0} tokens
                </p>
              )}
            </div>
            {latestReport?.recommended_core_stack?.length > 0 && (
              <button
                type="button"
                onClick={() => handleAddTech(latestReport.recommended_core_stack)}
                className="px-3 py-1.5 rounded-lg bg-[#00F2FE]/15 border border-[#00F2FE]/30 text-[11px] font-semibold text-[#00F2FE] hover:bg-[#00F2FE]/25"
              >
                + Adopt Core Stack ({latestReport.recommended_core_stack.length})
              </button>
            )}
          </div>

          {loadingState ? (
            <div className="py-12 flex items-center justify-center gap-2 text-xs text-[#94A3B8]">
              <Loader2 className="w-4 h-4 animate-spin text-[#00F2FE]" /> Loading saved recommendations...
            </div>
          ) : !latestReport ? (
            <div className="p-8 rounded-xl bg-white/[0.02] border border-dashed border-white/[0.1] text-center space-y-3">
              <Sparkles className="w-8 h-8 text-[#00F2FE] mx-auto" />
              <p className="text-xs font-semibold text-white">No AI Stack Report Generated Yet</p>
              <p className="text-[11px] text-[#94A3B8] max-w-md mx-auto">
                Click <strong>Recommend Tech Stack</strong> above to generate a complete, tailored stack based on your saved project requirements — with rationale, alternatives, and trade-offs.
              </p>
            </div>
          ) : (
            <div className="space-y-4">
              {latestReport.architecture_overview && (
                <div className="p-3 rounded-xl bg-[#00F2FE]/10 border border-[#00F2FE]/25 text-xs text-[#E2E8F0]">
                  {latestReport.architecture_overview}
                </div>
              )}

              <div className="space-y-2.5 max-h-[460px] overflow-y-auto pr-1">
                {(latestReport.categories || []).map((cat) => (
                  <div
                    key={cat.category}
                    className="p-3.5 rounded-xl bg-white/[0.03] border border-white/[0.08] space-y-2"
                  >
                    <div className="flex items-start justify-between gap-2">
                      <div>
                        <span className="text-[10px] font-mono-tabular uppercase text-[#00F2FE]">{cat.category}</span>
                        <h4 className="text-xs font-bold text-white mt-0.5">{cat.primary_choice}</h4>
                      </div>
                      <button
                        type="button"
                        onClick={() =>
                          handleAddTech(cat.technologies?.length ? cat.technologies : [cat.primary_choice])
                        }
                        className="shrink-0 px-2.5 py-1 rounded-lg bg-emerald-500/15 border border-emerald-500/30 text-[10px] font-semibold text-emerald-300 hover:bg-emerald-500/25"
                      >
                        + Adopt
                      </button>
                    </div>
                    {cat.reason && <p className="text-[11px] text-[#CBD5E1]">{cat.reason}</p>}
                    <div className="flex flex-wrap gap-1.5">
                      {(cat.technologies || []).map((t) => (
                        <button
                          key={t}
                          type="button"
                          onClick={() => handleAddTech([t])}
                          className="px-2 py-0.5 rounded bg-white/[0.05] hover:bg-white/[0.1] text-[10px] text-white border border-white/[0.08]"
                          title="Click to add this technology"
                        >
                          + {t}
                        </button>
                      ))}
                    </div>
                    {(cat.alternatives?.length > 0 || cat.trade_offs) && (
                      <div className="text-[10px] text-[#94A3B8] space-y-0.5 pt-1 border-t border-white/[0.05]">
                        {cat.alternatives?.length > 0 && (
                          <p><strong>Alternatives:</strong> {cat.alternatives.join(', ')}</p>
                        )}
                        {cat.trade_offs && <p><strong>Trade-offs:</strong> {cat.trade_offs}</p>}
                        {cat.skill_match_note && <p className="text-[#38BDF8]">{cat.skill_match_note}</p>}
                      </div>
                    )}
                  </div>
                ))}
              </div>

              {(latestReport.skill_gaps_and_learning?.length > 0 || latestReport.resource_and_budget_fit) && (
                <div className="p-3 rounded-xl bg-white/[0.02] border border-white/[0.06] text-[11px] text-[#CBD5E1] space-y-1">
                  {latestReport.resource_and_budget_fit && (
                    <p><strong className="text-white">Budget &amp; Resource Fit:</strong> {latestReport.resource_and_budget_fit}</p>
                  )}
                  {latestReport.skill_gaps_and_learning?.length > 0 && (
                    <p><strong className="text-amber-300">Skill Notes:</strong> {latestReport.skill_gaps_and_learning.join(' • ')}</p>
                  )}
                </div>
              )}
            </div>
          )}
        </section>
      </div>
    </div>
  );
};
