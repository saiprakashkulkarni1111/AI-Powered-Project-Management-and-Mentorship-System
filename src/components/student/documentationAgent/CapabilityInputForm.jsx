import React from 'react';
import { Badge } from '../../common/Badge';
import {
  Sparkles,
  Database,
  CheckCircle2,
  AlertCircle,
  Loader2,
  SlidersHorizontal
} from 'lucide-react';

const ACADEMIC_STYLES = ['Formal Academic', 'IEEE Technical', 'Capstone Submission'];
const DETAIL_LEVELS = [
  { value: 'concise', label: 'Concise' },
  { value: 'standard', label: 'Standard' },
  { value: 'comprehensive', label: 'Comprehensive' }
];
const SDLC_MODELS = [
  'Agile Iterative',
  'CRISP-DM',
  'Design Science Research',
  'Experimental ML Pipeline',
  'Waterfall'
];

export const CapabilityInputForm = ({
  capability,
  projectContext,
  contextLoading,
  contextError,
  onRetryContext,
  formState,
  onChange,
  onSubmit,
  generating,
  llmConfigured
}) => {
  const readiness = projectContext?.readiness || {};
  const metrics = projectContext?.verified_metrics || {};

  const updateField = (field, value) => {
    onChange((prev) => ({
      ...prev,
      [field]: value
    }));
  };

  return (
    <form onSubmit={onSubmit} className="glass-panel rounded-2xl p-5 border-white/[0.08] space-y-5">
      {/* Auto-Hydrated Project Context Summary */}
      <div className="p-3.5 rounded-xl bg-white/[0.02] border border-white/[0.07] space-y-2.5">
        <div className="flex items-center justify-between gap-2 flex-wrap">
          <span className="text-xs font-semibold text-[#F1F5F9] flex items-center gap-1.5">
            <Database className="w-3.5 h-3.5 text-[#38BDF8]" />
            Auto-Hydrated MongoDB Context
          </span>
          {contextLoading && (
            <span className="text-[11px] text-[#94A3B8] flex items-center gap-1">
              <Loader2 className="w-3 h-3 animate-spin" /> Syncing...
            </span>
          )}
        </div>

        {contextLoading ? (
          <div className="text-[11px] text-[#94A3B8] py-1">
            Loading verified project details, feasibility, scope, risks, milestones, and tasks from MongoDB Atlas...
          </div>
        ) : contextError || !projectContext ? (
          <div className="p-2.5 rounded-lg bg-[#F43F5E]/10 border border-[#F43F5E]/30 space-y-2">
            <div className="text-[11px] text-[#FDA4AF] flex items-start gap-1.5">
              <AlertCircle className="w-3.5 h-3.5 shrink-0 mt-0.5" />
              <span>{contextError || 'MongoDB project context could not be loaded for the selected project.'}</span>
            </div>
            {onRetryContext && (
              <button
                type="button"
                onClick={onRetryContext}
                className="px-2.5 py-1 rounded-md bg-white/[0.08] hover:bg-white/[0.14] text-white text-[11px] font-medium"
              >
                Retry Context Sync
              </button>
            )}
          </div>
        ) : (
          <>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 text-[11px]">
              <div>
                <span className="text-[#94A3B8] block">Project Title</span>
                <span className="text-white font-medium">{projectContext.project_title || 'Untitled Project'}</span>
              </div>
              <div>
                <span className="text-[#94A3B8] block">Domain &amp; Level</span>
                <span className="text-white font-medium">
                  {projectContext.domain || 'Not specified'} • {projectContext.academic_level || 'Not specified'}
                </span>
              </div>
            </div>

            {(projectContext.selected_technologies || []).length > 0 && (
              <div className="flex items-center gap-1.5 flex-wrap pt-1">
                <span className="text-[10px] text-[#94A3B8] font-mono-tabular">Tech Stack:</span>
                {projectContext.selected_technologies.map((tech) => (
                  <span
                    key={tech}
                    className="text-[10px] px-1.5 py-0.5 rounded bg-[#00F2FE]/10 text-[#00F2FE] border border-[#00F2FE]/25 font-mono-tabular"
                  >
                    {tech}
                  </span>
                ))}
              </div>
            )}

            <div className="flex items-center gap-1.5 flex-wrap pt-1">
              {[
                { key: 'has_feasibility', label: 'Feasibility' },
                { key: 'has_scope', label: 'Scope' },
                { key: 'has_milestones', label: 'Milestones' },
                { key: 'has_tasks', label: 'Tasks' },
                { key: 'has_risks', label: `Risks${readiness.risk_count ? ` (${readiness.risk_count})` : ''}` }
              ].map((item) => {
                const ok = Boolean(readiness[item.key]);
                return (
                  <Badge key={item.key} variant={ok ? 'emerald' : 'slate'} size="xs">
                    {ok ? <CheckCircle2 className="w-3 h-3" /> : <AlertCircle className="w-3 h-3" />}
                    {item.label}
                  </Badge>
                );
              })}
            </div>

            {capability === 'progress' && (
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 pt-2 border-t border-white/[0.06] text-[11px] font-mono-tabular">
                <div className="p-2 rounded-lg bg-black/25 border border-white/[0.05]">
                  <span className="text-[10px] text-[#94A3B8] block">Actual Progress</span>
                  <span className="text-emerald-400 font-bold">{metrics.actual_progress_percentage ?? 0}%</span>
                </div>
                <div className="p-2 rounded-lg bg-black/25 border border-white/[0.05]">
                  <span className="text-[10px] text-[#94A3B8] block">Tasks Done</span>
                  <span className="text-white font-bold">
                    {metrics.completed_tasks_count ?? 0} / {metrics.total_tasks ?? 0}
                  </span>
                </div>
                <div className="p-2 rounded-lg bg-black/25 border border-white/[0.05]">
                  <span className="text-[10px] text-[#94A3B8] block">Delayed Tasks</span>
                  <span className="text-amber-400 font-bold">{metrics.delayed_tasks_count ?? 0}</span>
                </div>
                <div className="p-2 rounded-lg bg-black/25 border border-white/[0.05]">
                  <span className="text-[10px] text-[#94A3B8] block">Milestones Done</span>
                  <span className="text-[#38BDF8] font-bold">
                    {metrics.completed_milestones_count ?? 0} / {metrics.total_milestones ?? 0}
                  </span>
                </div>
              </div>
            )}
          </>
        )}
      </div>

      {/* Common Style & Detail Settings */}
      <div className="space-y-3">
        <div className="flex items-center gap-1.5 text-xs font-semibold text-white">
          <SlidersHorizontal className="w-3.5 h-3.5 text-[#00F2FE]" />
          <span>Generation Parameters</span>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <div>
            <label className="text-[11px] font-medium text-[#94A3B8] block mb-1">Academic Style</label>
            <select
              value={formState.academic_style}
              onChange={(e) => updateField('academic_style', e.target.value)}
              className="w-full text-xs px-3 py-2 rounded-lg bg-[#0B0D12] text-white border border-white/[0.12] focus:outline-none focus:border-[#00F2FE]"
            >
              {ACADEMIC_STYLES.map((style) => (
                <option key={style} value={style}>
                  {style}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label className="text-[11px] font-medium text-[#94A3B8] block mb-1">Detail Level</label>
            <select
              value={formState.detail_level}
              onChange={(e) => updateField('detail_level', e.target.value)}
              className="w-full text-xs px-3 py-2 rounded-lg bg-[#0B0D12] text-white border border-white/[0.12] focus:outline-none focus:border-[#00F2FE]"
            >
              {DETAIL_LEVELS.map((lvl) => (
                <option key={lvl.value} value={lvl.value}>
                  {lvl.label}
                </option>
              ))}
            </select>
          </div>
        </div>
      </div>

      {/* Capability 1: Synopsis Generator Inputs */}
      {capability === 'synopsis' && (
        <div className="space-y-3">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div>
              <label className="text-[11px] font-medium text-[#94A3B8] block mb-1">
                Department / Institution (Optional)
              </label>
              <input
                type="text"
                value={formState.department_or_institution}
                onChange={(e) => updateField('department_or_institution', e.target.value)}
                placeholder="e.g. Dept. of Computer Science & Engineering"
                className="w-full text-xs px-3 py-2 rounded-lg glass-input text-white"
              />
            </div>
            <div>
              <label className="text-[11px] font-medium text-[#94A3B8] block mb-1">
                Faculty Mentor / Guide Name (Optional)
              </label>
              <input
                type="text"
                value={formState.mentor_or_guide_name}
                onChange={(e) => updateField('mentor_or_guide_name', e.target.value)}
                placeholder="e.g. Dr. Elena Vance"
                className="w-full text-xs px-3 py-2 rounded-lg glass-input text-white"
              />
            </div>
          </div>

          <div>
            <label className="text-[11px] font-medium text-[#94A3B8] block mb-1">
              Target Beneficiaries / Users (Optional)
            </label>
            <input
              type="text"
              value={formState.target_beneficiaries}
              onChange={(e) => updateField('target_beneficiaries', e.target.value)}
              placeholder="e.g. Undergraduate capstone researchers and faculty mentors"
              className="w-full text-xs px-3 py-2 rounded-lg glass-input text-white"
            />
          </div>

          <div>
            <label className="text-[11px] font-medium text-[#94A3B8] block mb-1">
              Problem Statement Override (Leave blank to use saved/refined statement)
            </label>
            <textarea
              rows={2}
              value={formState.problem_statement_override}
              onChange={(e) => updateField('problem_statement_override', e.target.value)}
              placeholder={projectContext?.problem_statement || 'Enter custom problem statement override...'}
              className="w-full text-xs px-3 py-2 rounded-lg glass-input text-white"
            />
          </div>

          <div>
            <label className="text-[11px] font-medium text-[#94A3B8] block mb-1">
              Objectives Override (One per line, optional)
            </label>
            <textarea
              rows={2}
              value={formState.objectives_override}
              onChange={(e) => updateField('objectives_override', e.target.value)}
              placeholder={(projectContext?.objectives || []).join('\n') || 'Optional project objectives...'}
              className="w-full text-xs px-3 py-2 rounded-lg glass-input text-white"
            />
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div>
              <label className="text-[11px] font-medium text-[#94A3B8] block mb-1">
                Methodology Hint (Optional)
              </label>
              <input
                type="text"
                value={formState.proposed_methodology_summary}
                onChange={(e) => updateField('proposed_methodology_summary', e.target.value)}
                placeholder="e.g. Two-stage feature extraction + ML classification"
                className="w-full text-xs px-3 py-2 rounded-lg glass-input text-white"
              />
            </div>
            <div>
              <label className="text-[11px] font-medium text-[#94A3B8] block mb-1">
                Expected Outcomes Notes (Optional)
              </label>
              <input
                type="text"
                value={formState.expected_outcomes_notes}
                onChange={(e) => updateField('expected_outcomes_notes', e.target.value)}
                placeholder="e.g. Deployable REST API and evaluation dashboard"
                className="w-full text-xs px-3 py-2 rounded-lg glass-input text-white"
              />
            </div>
          </div>
        </div>
      )}

      {/* Capability 2: Methodology Generator Inputs */}
      {capability === 'methodology' && (
        <div className="space-y-3">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div>
              <label className="text-[11px] font-medium text-[#94A3B8] block mb-1">
                SDLC / Research Paradigm
              </label>
              <select
                value={formState.research_or_sdlc_model}
                onChange={(e) => updateField('research_or_sdlc_model', e.target.value)}
                className="w-full text-xs px-3 py-2 rounded-lg bg-[#0B0D12] text-white border border-white/[0.12] focus:outline-none focus:border-[#00F2FE]"
              >
                {SDLC_MODELS.map((m) => (
                  <option key={m} value={m}>
                    {m}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="text-[11px] font-medium text-[#94A3B8] block mb-1">
                Architecture Pattern (Optional)
              </label>
              <input
                type="text"
                value={formState.architecture_pattern}
                onChange={(e) => updateField('architecture_pattern', e.target.value)}
                placeholder="e.g. Client-Server REST + Multi-Agent Pipeline"
                className="w-full text-xs px-3 py-2 rounded-lg glass-input text-white"
              />
            </div>
          </div>

          <div>
            <label className="text-[11px] font-medium text-[#94A3B8] block mb-1">
              Data Collection &amp; Input Processing Notes (Optional)
            </label>
            <textarea
              rows={2}
              value={formState.data_collection_notes}
              onChange={(e) => updateField('data_collection_notes', e.target.value)}
              placeholder="Describe datasets, preprocessing steps, or input validation..."
              className="w-full text-xs px-3 py-2 rounded-lg glass-input text-white"
            />
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div>
              <label className="text-[11px] font-medium text-[#94A3B8] block mb-1">
                Evaluation Metrics (Comma-separated)
              </label>
              <input
                type="text"
                value={formState.evaluation_metrics}
                onChange={(e) => updateField('evaluation_metrics', e.target.value)}
                placeholder="e.g. F1-Score, Precision, Recall, Latency"
                className="w-full text-xs px-3 py-2 rounded-lg glass-input text-white"
              />
            </div>
            <div>
              <label className="text-[11px] font-medium text-[#94A3B8] block mb-1">
                Testing Approaches (Comma-separated)
              </label>
              <input
                type="text"
                value={formState.testing_approaches}
                onChange={(e) => updateField('testing_approaches', e.target.value)}
                placeholder="e.g. Unit Testing, Integration Testing, E2E"
                className="w-full text-xs px-3 py-2 rounded-lg glass-input text-white"
              />
            </div>
          </div>
        </div>
      )}

      {/* Capability 3: Progress Report Generator Inputs */}
      {capability === 'progress' && (
        <div className="space-y-3">
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
            <div>
              <label className="text-[11px] font-medium text-[#94A3B8] block mb-1">
                Reporting Period Label
              </label>
              <input
                type="text"
                value={formState.reporting_period_label}
                onChange={(e) => updateField('reporting_period_label', e.target.value)}
                placeholder="e.g. Weeks 1 - 4 / Mid-Term"
                className="w-full text-xs px-3 py-2 rounded-lg glass-input text-white"
              />
            </div>
            <div>
              <label className="text-[11px] font-medium text-[#94A3B8] block mb-1">Start Date (Optional)</label>
              <input
                type="date"
                value={formState.reporting_start_date}
                onChange={(e) => updateField('reporting_start_date', e.target.value)}
                className="w-full text-xs px-3 py-2 rounded-lg glass-input text-white"
              />
            </div>
            <div>
              <label className="text-[11px] font-medium text-[#94A3B8] block mb-1">End Date (Optional)</label>
              <input
                type="date"
                value={formState.reporting_end_date}
                onChange={(e) => updateField('reporting_end_date', e.target.value)}
                className="w-full text-xs px-3 py-2 rounded-lg glass-input text-white"
              />
            </div>
          </div>

          <div>
            <label className="text-[11px] font-medium text-[#94A3B8] block mb-1">
              Qualitative Accomplishments Notes (Optional)
            </label>
            <textarea
              rows={2}
              value={formState.student_accomplishments_notes}
              onChange={(e) => updateField('student_accomplishments_notes', e.target.value)}
              placeholder="Summarize key milestones or implementation highlights (numerical metrics remain strictly DB-verified)..."
              className="w-full text-xs px-3 py-2 rounded-lg glass-input text-white"
            />
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div>
              <label className="text-[11px] font-medium text-[#94A3B8] block mb-1">
                Blockers &amp; Challenges (Optional)
              </label>
              <textarea
                rows={2}
                value={formState.blockers_and_challenges}
                onChange={(e) => updateField('blockers_and_challenges', e.target.value)}
                placeholder="Describe technical bottlenecks or schedule risks..."
                className="w-full text-xs px-3 py-2 rounded-lg glass-input text-white"
              />
            </div>
            <div>
              <label className="text-[11px] font-medium text-[#94A3B8] block mb-1">
                Next Period Goals (Optional)
              </label>
              <textarea
                rows={2}
                value={formState.next_period_goals}
                onChange={(e) => updateField('next_period_goals', e.target.value)}
                placeholder="Goals for the upcoming sprint or review..."
                className="w-full text-xs px-3 py-2 rounded-lg glass-input text-white"
              />
            </div>
          </div>

          <div>
            <label className="text-[11px] font-medium text-[#94A3B8] block mb-1">
              Mentor Feedback Addressed (Optional)
            </label>
            <input
              type="text"
              value={formState.mentor_feedback_addressed}
              onChange={(e) => updateField('mentor_feedback_addressed', e.target.value)}
              placeholder="e.g. Incorporated feedback on dataset splitting and API error handling"
              className="w-full text-xs px-3 py-2 rounded-lg glass-input text-white"
            />
          </div>
        </div>
      )}

      {/* Custom Instructions */}
      <div>
        <label className="text-[11px] font-medium text-[#94A3B8] block mb-1">
          Additional Instructions for Documentation Agent (Optional)
        </label>
        <textarea
          rows={2}
          value={formState.custom_instructions}
          onChange={(e) => updateField('custom_instructions', e.target.value)}
          placeholder="Optional formatting emphasis or focus areas..."
          className="w-full text-xs px-3 py-2 rounded-lg glass-input text-white"
        />
      </div>

      <button
        type="submit"
        disabled={generating || contextLoading || Boolean(contextError) || !projectContext}
        className="w-full py-2.5 px-4 rounded-xl bg-[#00F2FE] hover:bg-[#38BDF8] text-[#06070B] text-xs font-bold transition-all flex items-center justify-center gap-2 disabled:opacity-50"
      >
        {generating ? (
          <>
            <Loader2 className="w-4 h-4 animate-spin" />
            <span>Generating with Shared Groq Pipeline...</span>
          </>
        ) : (
          <>
            <Sparkles className="w-4 h-4" />
            <span>
              Generate{' '}
              {capability === 'synopsis'
                ? 'Project Synopsis'
                : capability === 'methodology'
                ? 'Project Methodology'
                : 'Progress Report'}
            </span>
          </>
        )}
      </button>

      {llmConfigured === false && (
        <p className="text-[11px] text-[#FBBF24] leading-relaxed">
          Note: Backend reports `GROQ_API_KEY` is not currently configured in `backend/.env`. Generation will return an explicit configuration error until set.
        </p>
      )}
    </form>
  );
};
