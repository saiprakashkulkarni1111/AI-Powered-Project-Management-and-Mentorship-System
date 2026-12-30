import React, { useState } from 'react';
import { ChevronDown, ChevronUp } from 'lucide-react';

const MODEL_DISPLAY_MAP = {
  'openai/gpt-oss-120b': 'GPT-OSS 120B',
  'llama-3.1-8b-instant': 'Llama 3.1 8B Instant',
  'llama-3.3-70b-versatile': 'Llama 3.3 70B Versatile',
  deterministic_mentor: 'Deterministic Workflow',
  deterministic_guard: 'Scope Guardrail',
};

const STAGE_LABEL_MAP = {
  scope_classification: 'Scope Classification',
  risk_assessment: 'Nested Risk Assessment',
  risk_reassessment: 'Nested Risk Reassessment',
  risk_monitoring: 'Nested Risk Monitoring',
  progress_ai_insights: 'Progress AI Insights',
  documentation_synopsis: 'Nested Synopsis Generation',
  documentation_methodology: 'Nested Methodology Generation',
  documentation_progress: 'Nested Progress Report Generation',
  documentation_regen_synopsis: 'Nested Synopsis Section Regen',
  documentation_regen_methodology: 'Nested Methodology Section Regen',
  documentation_regen_progress: 'Nested Progress Section Regen',
};

export const formatModelDisplayName = (modelId) => {
  if (!modelId) return '';
  const key = String(modelId).trim().toLowerCase();
  if (MODEL_DISPLAY_MAP[key]) return MODEL_DISPLAY_MAP[key];
  return String(modelId).replace(/^[^/]+\//, '');
};

const formatStageLabel = (item, idx) => {
  const raw = String(item?.stage || '').trim();
  if (STAGE_LABEL_MAP[raw]) return STAGE_LABEL_MAP[raw];
  if (raw.startsWith('mentor_response_step_')) {
    const stepNum = raw.replace('mentor_response_step_', '');
    return `Mentor Response Step ${stepNum}`;
  }
  if (item?.agent_label) return item.agent_label;
  return `LLM Call ${idx + 1}`;
};

const formatNumber = (val) => {
  const num = Number(val || 0);
  return Number.isFinite(num) ? num.toLocaleString() : '0';
};

export const TurnTokenBadge = ({
  tokenUsage,
  modelUsed = null,
  theme = 'dark',
}) => {
  const [expanded, setExpanded] = useState(false);

  if (!tokenUsage || typeof tokenUsage !== 'object') return null;

  const isLight = theme === 'light';
  const llmCalls = Number(
    tokenUsage.llm_call_count ?? tokenUsage.calls ?? 0
  );
  const totalTokens = Number(tokenUsage.total_tokens || 0);
  const promptTokens = Number(tokenUsage.prompt_tokens || 0);
  const completionTokens = Number(tokenUsage.completion_tokens || 0);
  const isDeterministic =
    Boolean(tokenUsage.is_deterministic) ||
    (llmCalls === 0 && totalTokens === 0);
  const usageUnavailable =
    !isDeterministic &&
    (tokenUsage.usage_available === false ||
      tokenUsage.token_usage_available === false);
  const partialUnavailable = Number(tokenUsage.usage_unavailable_calls || 0) > 0;
  const breakdown = Array.isArray(tokenUsage.call_breakdown)
    ? tokenUsage.call_breakdown
    : [];
  const modelDisplay = formatModelDisplayName(modelUsed || tokenUsage.model_name);
  const byProviderKeys = tokenUsage.by_provider ? Object.keys(tokenUsage.by_provider) : [];
  const rawProvider =
    tokenUsage.provider ||
    (byProviderKeys.length > 1 ? 'hybrid' : byProviderKeys[0] || '');
  const providerLabel = rawProvider
    ? rawProvider.charAt(0).toUpperCase() + rawProvider.slice(1)
    : '';
  const fallbackUsed = Boolean(tokenUsage.fallback_used);

  return (
    <div
      className={`pt-2 border-t text-[10px] font-mono-tabular space-y-1.5 ${
        isLight
          ? 'border-slate-200 text-slate-600'
          : 'border-white/[0.07] text-[#94A3B8]'
      }`}
    >
      {isDeterministic ? (
        <div className="flex flex-wrap items-center justify-between gap-2">
          <span>
            <strong className={isLight ? 'text-slate-800' : 'text-[#CBD5E1]'}>
              Tokens used this turn: 0
            </strong>{' '}
            · Deterministic (0 LLM calls)
          </span>
        </div>
      ) : usageUnavailable ? (
        <div className="flex flex-wrap items-center justify-between gap-2">
          <span>
            <strong className={isLight ? 'text-amber-700' : 'text-[#F59E0B]'}>
              Tokens used this turn: Unavailable
            </strong>{' '}
            · LLM calls: {formatNumber(llmCalls || 1)}
            {modelDisplay ? ` · ${modelDisplay}` : ''}
          </span>
        </div>
      ) : (
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex flex-wrap items-center gap-x-2 gap-y-0.5">
            <span>
              <strong className={isLight ? 'text-slate-900' : 'text-[#E2E8F0]'}>
                Tokens used this turn: {formatNumber(totalTokens)}
              </strong>
            </span>
            <span className="opacity-60">·</span>
            <span>
              Input: {formatNumber(promptTokens)} | Output:{' '}
              {formatNumber(completionTokens)}
            </span>
            <span className="opacity-60">·</span>
            <span>LLM calls: {formatNumber(llmCalls || 1)}</span>
            {providerLabel && (
              <>
                <span className="opacity-60">·</span>
                <span className={isLight ? 'text-indigo-700 font-semibold' : 'text-indigo-300 font-semibold'}>
                  {providerLabel}
                </span>
              </>
            )}
            {modelDisplay && (
              <>
                <span className="opacity-60">·</span>
                <span>{modelDisplay}</span>
              </>
            )}
            {fallbackUsed && (
              <span className={isLight ? 'text-amber-700 font-semibold' : 'text-amber-300 font-semibold'}>
                (Fallback)
              </span>
            )}
            {partialUnavailable && (
              <span className="text-[#F59E0B]">(partial usage metadata)</span>
            )}
          </div>

          {breakdown.length > 0 && (
            <button
              type="button"
              onClick={() => setExpanded((prev) => !prev)}
              className={`inline-flex items-center gap-1 px-1.5 py-0.5 rounded border transition-colors ${
                isLight
                  ? 'border-slate-200 bg-white hover:bg-slate-100 text-slate-600'
                  : 'border-white/[0.08] bg-white/[0.03] hover:bg-white/[0.08] text-[#7DD3FC]'
              }`}
            >
              <span>Breakdown ({breakdown.length})</span>
              {expanded ? (
                <ChevronUp className="w-2.5 h-2.5" />
              ) : (
                <ChevronDown className="w-2.5 h-2.5" />
              )}
            </button>
          )}
        </div>
      )}

      {expanded && breakdown.length > 0 && (
        <div
          className={`rounded-lg p-2 space-y-1 border ${
            isLight
              ? 'bg-white border-slate-200 text-slate-600'
              : 'bg-black/30 border-white/[0.06] text-[#94A3B8]'
          }`}
        >
          {breakdown.map((callItem, idx) => (
            <div
              key={`${idx}-${callItem.stage || callItem.model || 'call'}`}
              className="flex flex-wrap items-center justify-between gap-2 text-[10px]"
            >
              <span className={isLight ? 'text-slate-700' : 'text-[#CBD5E1]'}>
                #{callItem.call_index || idx + 1} {formatStageLabel(callItem, idx)} (
                {formatModelDisplayName(callItem.model) || 'Groq'})
              </span>
              <span>
                {callItem.usage_available === false
                  ? 'Usage unavailable'
                  : `In: ${formatNumber(callItem.prompt_tokens)} | Out: ${formatNumber(
                      callItem.completion_tokens
                    )} | Total: ${formatNumber(callItem.total_tokens)}`}
              </span>
            </div>
          ))}
        </div>
      )}
    </div>
  );
};
