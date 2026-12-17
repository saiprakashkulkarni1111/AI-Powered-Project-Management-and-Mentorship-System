import React, { useCallback, useEffect, useState } from 'react';
import {
  Activity,
  ArrowDownLeft,
  ArrowRight,
  ArrowUpRight,
  BarChart3,
  Clock,
  Cpu,
  Layers,
  RefreshCw,
  Sparkles,
} from 'lucide-react';
import { api } from '../../services/api';
import { Badge } from '../common/Badge';

const formatNumber = (value) => {
  const num = Number(value || 0);
  return Number.isFinite(num) ? num.toLocaleString() : '0';
};

const formatTimestamp = (iso) => {
  if (!iso) return '—';
  const dt = new Date(iso);
  if (Number.isNaN(dt.getTime())) return String(iso);
  return dt.toLocaleString(undefined, {
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  });
};

export const AiTokenUsagePanel = ({
  project = null,
  compact = false,
  onOpenFullView = null,
}) => {
  const [scopeMode, setScopeMode] = useState(project?.id ? 'project' : 'all');
  const [agentFilter, setAgentFilter] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [usageData, setUsageData] = useState({
    summary: {
      prompt_tokens: 0,
      completion_tokens: 0,
      total_tokens: 0,
      calls: 0,
      records_count: 0,
    },
    by_agent: [],
    by_model: [],
    by_conversation: [],
    by_turn: [],
    history: [],
    total_history_count: 0,
    total_turns_count: 0,
  });

  useEffect(() => {
    if (!project?.id && scopeMode === 'project') {
      setScopeMode('all');
    }
  }, [project?.id, scopeMode]);

  const fetchUsage = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const targetProjectId = scopeMode === 'project' && project?.id ? project.id : null;
      const limit = compact ? 5 : 40;
      const res = targetProjectId
        ? await api.getProjectTokenUsage(targetProjectId, {
            agent: agentFilter || null,
            limit,
          })
        : await api.getTokenUsageSummary({
            agent: agentFilter || null,
            limit,
          });

      setUsageData({
        summary: res.summary || {
          prompt_tokens: 0,
          completion_tokens: 0,
          total_tokens: 0,
          calls: 0,
          records_count: 0,
        },
        by_agent: Array.isArray(res.by_agent) ? res.by_agent : [],
        by_model: Array.isArray(res.by_model) ? res.by_model : [],
        by_conversation: Array.isArray(res.by_conversation) ? res.by_conversation : [],
        by_turn: Array.isArray(res.by_turn) ? res.by_turn : [],
        history: Array.isArray(res.history) ? res.history : [],
        total_history_count: res.total_history_count || 0,
        total_turns_count: res.total_turns_count || 0,
      });
    } catch (err) {
      setError(err.message || 'Failed to load AI token usage data.');
    } finally {
      setLoading(false);
    }
  }, [scopeMode, project?.id, agentFilter, compact]);

  useEffect(() => {
    fetchUsage();
  }, [fetchUsage]);

  const {
    summary,
    by_agent: byAgent,
    by_model: byModel,
    by_conversation: byConversation,
    by_turn: byTurn,
    history,
  } = usageData;
  const maxAgentTokens = Math.max(1, ...byAgent.map((a) => Number(a.total_tokens || 0)));

  return (
    <div className="glass-panel rounded-2xl p-5 border-white/[0.08] space-y-5">
      {/* Header Controls */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pb-3 border-b border-white/[0.06]">
        <div className="flex items-center gap-2.5">
          <div className="w-8 h-8 rounded-xl bg-[#00F2FE]/10 border border-[#00F2FE]/30 flex items-center justify-center text-[#00F2FE]">
            <Sparkles className="w-4 h-4" />
          </div>
          <div>
            <div className="flex items-center gap-2">
              <h3 className="text-sm font-bold text-white">Cumulative AI Token Analytics</h3>
              <Badge variant="glacier" size="xs">
                MongoDB Verified
              </Badge>
            </div>
            <p className="text-[11px] text-[#94A3B8]">
              Cumulative execution totals (standalone &amp; mentor) separated cleanly from per-turn usage
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {project?.id && (
            <div className="flex items-center p-0.5 rounded-lg bg-white/[0.04] border border-white/[0.08] text-[11px]">
              <button
                type="button"
                onClick={() => setScopeMode('project')}
                className={`px-2.5 py-1 rounded-md transition-all ${
                  scopeMode === 'project'
                    ? 'bg-[#00F2FE]/15 text-[#00F2FE] font-semibold'
                    : 'text-[#94A3B8] hover:text-white'
                }`}
              >
                Active Project
              </button>
              <button
                type="button"
                onClick={() => setScopeMode('all')}
                className={`px-2.5 py-1 rounded-md transition-all ${
                  scopeMode === 'all'
                    ? 'bg-[#00F2FE]/15 text-[#00F2FE] font-semibold'
                    : 'text-[#94A3B8] hover:text-white'
                }`}
              >
                All My Usage
              </button>
            </div>
          )}

          {!compact && byAgent.length > 0 && (
            <select
              aria-label="Filter by AI agent"
              value={agentFilter}
              onChange={(e) => setAgentFilter(e.target.value)}
              className="text-xs px-2.5 py-1.5 rounded-lg bg-[#0B0D12] text-white border border-white/[0.12] focus:outline-none focus:border-[#00F2FE]"
            >
              <option value="">All Agents</option>
              {byAgent.map((ag) => (
                <option key={ag.agent} value={ag.agent}>
                  {ag.agent_label || ag.agent}
                </option>
              ))}
            </select>
          )}

          <button
            type="button"
            onClick={fetchUsage}
            disabled={loading}
            className="px-2.5 py-1.5 rounded-lg bg-white/[0.05] hover:bg-white/[0.1] border border-white/[0.08] text-xs text-[#CBD5E1] flex items-center gap-1.5 disabled:opacity-50"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} />
            <span>Refresh</span>
          </button>

          {compact && onOpenFullView && (
            <button
              type="button"
              onClick={onOpenFullView}
              className="text-xs text-[#38BDF8] hover:underline flex items-center gap-1 pl-1"
            >
              <span>Full Breakdown</span>
              <ArrowRight className="w-3.5 h-3.5" />
            </button>
          )}
        </div>
      </div>

      {error && (
        <div className="p-3 rounded-xl bg-rose-500/10 border border-rose-500/30 text-xs text-rose-300">
          {error}
        </div>
      )}

      {/* Top Cumulative Token Totals */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
        <div className="p-3.5 rounded-xl bg-white/[0.03] border border-white/[0.06]">
          <div className="flex items-center justify-between text-[11px] text-[#94A3B8]">
            <span>Cumulative Tokens</span>
            <Activity className="w-3.5 h-3.5 text-[#00F2FE]" />
          </div>
          <div className="mt-1.5 text-xl font-bold font-mono-tabular text-white">
            {formatNumber(summary.total_tokens)}
          </div>
          <div className="text-[10px] font-mono-tabular text-[#64748B] mt-0.5">
            {formatNumber(summary.records_count)} executions (non-double-counted)
          </div>
        </div>

        <div className="p-3.5 rounded-xl bg-white/[0.03] border border-white/[0.06]">
          <div className="flex items-center justify-between text-[11px] text-[#94A3B8]">
            <span>Cumulative Input</span>
            <ArrowUpRight className="w-3.5 h-3.5 text-[#38BDF8]" />
          </div>
          <div className="mt-1.5 text-xl font-bold font-mono-tabular text-[#38BDF8]">
            {formatNumber(summary.prompt_tokens)}
          </div>
          <div className="text-[10px] font-mono-tabular text-[#64748B] mt-0.5">
            Prompt context &amp; tool schemas
          </div>
        </div>

        <div className="p-3.5 rounded-xl bg-white/[0.03] border border-white/[0.06]">
          <div className="flex items-center justify-between text-[11px] text-[#94A3B8]">
            <span>Cumulative Output</span>
            <ArrowDownLeft className="w-3.5 h-3.5 text-emerald-400" />
          </div>
          <div className="mt-1.5 text-xl font-bold font-mono-tabular text-emerald-400">
            {formatNumber(summary.completion_tokens)}
          </div>
          <div className="text-[10px] font-mono-tabular text-[#64748B] mt-0.5">
            Generated responses &amp; JSON
          </div>
        </div>

        <div className="p-3.5 rounded-xl bg-white/[0.03] border border-white/[0.06]">
          <div className="flex items-center justify-between text-[11px] text-[#94A3B8]">
            <span>Cumulative LLM Calls</span>
            <Cpu className="w-3.5 h-3.5 text-[#F59E0B]" />
          </div>
          <div className="mt-1.5 text-xl font-bold font-mono-tabular text-[#F59E0B]">
            {formatNumber(summary.calls)}
          </div>
          <div className="text-[10px] font-mono-tabular text-[#64748B] mt-0.5 truncate">
            {byModel.length > 0 ? byModel.map((m) => m.model).join(', ') : 'No calls recorded yet'}
          </div>
        </div>
      </div>

      {/* Per-Turn Mentor Breakdown & Conversation Cumulative Totals */}
      {!compact && (byTurn.length > 0 || byConversation.length > 0) && (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
          <div className="lg:col-span-8 p-4 rounded-xl bg-black/20 border border-white/[0.06] space-y-3">
            <div className="flex items-center justify-between">
              <span className="text-xs font-semibold text-white flex items-center gap-1.5">
                <Sparkles className="w-3.5 h-3.5 text-[#00F2FE]" />
                Per-Turn Mentor Consumption (Individual Turns)
              </span>
              <span className="text-[10px] font-mono-tabular text-[#94A3B8]">
                {formatNumber(usageData.total_turns_count || byTurn.length)} tracked turns
              </span>
            </div>

            {byTurn.length === 0 ? (
              <p className="text-xs text-[#64748B] py-3">
                No per-turn mentor records captured yet.
              </p>
            ) : (
              <div className="overflow-x-auto max-h-60 overflow-y-auto">
                <table className="w-full text-left border-collapse text-[11px]">
                  <thead>
                    <tr className="border-b border-white/[0.08] text-[#94A3B8] font-mono-tabular">
                      <th className="py-1.5 pr-2 font-medium">Turn / Status</th>
                      <th className="py-1.5 px-2 font-medium text-right">Calls</th>
                      <th className="py-1.5 px-2 font-medium text-right">Input</th>
                      <th className="py-1.5 px-2 font-medium text-right">Output</th>
                      <th className="py-1.5 px-2 font-medium text-right">Turn Total</th>
                      <th className="py-1.5 pl-2 font-medium text-right">When</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-white/[0.04]">
                    {byTurn.map((t, idx) => (
                      <tr key={t.turn_id || t.usage_id || idx} className="hover:bg-white/[0.02]">
                        <td className="py-1.5 pr-2">
                          <div className="text-[#F1F5F9] font-mono-tabular truncate max-w-[170px]">
                            {t.turn_id}
                          </div>
                          <div className="text-[10px] text-[#64748B]">
                            {t.is_deterministic
                              ? 'Deterministic (0 LLM calls)'
                              : t.usage_available === false
                              ? 'Usage unavailable'
                              : t.model || 'Groq'}
                          </div>
                        </td>
                        <td className="py-1.5 px-2 font-mono-tabular text-right text-[#CBD5E1]">
                          {formatNumber(t.llm_call_count ?? t.calls ?? 0)}
                        </td>
                        <td className="py-1.5 px-2 font-mono-tabular text-right text-[#38BDF8]">
                          {t.usage_available === false && !t.is_deterministic
                            ? '—'
                            : formatNumber(t.prompt_tokens)}
                        </td>
                        <td className="py-1.5 px-2 font-mono-tabular text-right text-emerald-400">
                          {t.usage_available === false && !t.is_deterministic
                            ? '—'
                            : formatNumber(t.completion_tokens)}
                        </td>
                        <td className="py-1.5 px-2 font-mono-tabular text-right font-semibold text-white">
                          {t.is_deterministic
                            ? '0'
                            : t.usage_available === false
                            ? 'Unavailable'
                            : formatNumber(t.total_tokens)}
                        </td>
                        <td className="py-1.5 pl-2 font-mono-tabular text-right text-[#94A3B8] whitespace-nowrap">
                          {formatTimestamp(t.created_at)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>

          <div className="lg:col-span-4 p-4 rounded-xl bg-black/20 border border-white/[0.06] space-y-3">
            <div className="flex items-center justify-between">
              <span className="text-xs font-semibold text-white flex items-center gap-1.5">
                <Layers className="w-3.5 h-3.5 text-[#F59E0B]" />
                Conversation Totals
              </span>
              <span className="text-[10px] font-mono-tabular text-[#94A3B8]">
                {byConversation.length} sessions
              </span>
            </div>
            {byConversation.length === 0 ? (
              <p className="text-xs text-[#64748B] py-3">
                No conversation-scoped token totals recorded yet.
              </p>
            ) : (
              <div className="space-y-2 max-h-60 overflow-y-auto pr-1">
                {byConversation.map((c) => (
                  <div
                    key={c.conversation_id}
                    className="p-2.5 rounded-lg bg-white/[0.02] border border-white/[0.05] text-[11px]"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-mono-tabular text-[#E2E8F0] truncate">
                        {c.conversation_id}
                      </span>
                      <span className="font-mono-tabular font-semibold text-[#00F2FE]">
                        {formatNumber(c.total_tokens)} tok
                      </span>
                    </div>
                    <div className="flex items-center justify-between text-[10px] font-mono-tabular text-[#94A3B8] mt-1">
                      <span>{c.turns_count} turns · {c.llm_call_count} calls</span>
                      <span>In: {formatNumber(c.prompt_tokens)} | Out: {formatNumber(c.completion_tokens)}</span>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      )}

      {/* Breakdown by Agent & Recent History */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
        {/* Token Usage by Agent (Cumulative) */}
        <div className="lg:col-span-5 p-4 rounded-xl bg-black/20 border border-white/[0.06] space-y-3">
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold text-white flex items-center gap-1.5">
              <BarChart3 className="w-3.5 h-3.5 text-[#00F2FE]" />
              Token Usage by Agent
            </span>
            <span className="text-[10px] font-mono-tabular text-[#94A3B8]">
              {byAgent.length} active {byAgent.length === 1 ? 'agent' : 'agents'}
            </span>
          </div>

          {byAgent.length === 0 ? (
            <p className="text-xs text-[#64748B] py-4">
              No AI agent token usage recorded yet. Run Feasibility, Scope, Skill Assessment, or Milestone Planning to capture live metrics.
            </p>
          ) : (
            <div className="space-y-3">
              {byAgent.map((item) => {
                const pct = Math.max(4, Math.round((Number(item.total_tokens || 0) / maxAgentTokens) * 100));
                return (
                  <div key={item.agent} className="space-y-1">
                    <div className="flex items-center justify-between text-xs">
                      <span className="text-[#E2E8F0] font-medium truncate">
                        {item.agent_label || item.agent}
                      </span>
                      <span className="font-mono-tabular text-[#00F2FE] font-semibold">
                        {formatNumber(item.total_tokens)} tok
                      </span>
                    </div>
                    <div className="w-full h-1.5 rounded-full bg-white/[0.06] overflow-hidden">
                      <div
                        className="h-full rounded-full bg-gradient-to-r from-[#38BDF8] to-[#00F2FE]"
                        style={{ width: `${pct}%` }}
                      />
                    </div>
                    <div className="flex items-center justify-between text-[10px] font-mono-tabular text-[#94A3B8]">
                      <span>
                        In: {formatNumber(item.prompt_tokens)} • Out: {formatNumber(item.completion_tokens)}
                      </span>
                      <span>{item.calls} calls</span>
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>

        {/* Recent Token Usage History */}
        <div className="lg:col-span-7 p-4 rounded-xl bg-black/20 border border-white/[0.06] space-y-3">
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold text-white flex items-center gap-1.5">
              <Clock className="w-3.5 h-3.5 text-[#38BDF8]" />
              Recent Token Usage History
            </span>
            <span className="text-[10px] font-mono-tabular text-[#94A3B8]">
              Showing {history.length} of {formatNumber(usageData.total_history_count)}
            </span>
          </div>

          {history.length === 0 ? (
            <p className="text-xs text-[#64748B] py-4">
              No historical token usage records stored for this scope yet.
            </p>
          ) : (
            <div className="overflow-x-auto max-h-72 overflow-y-auto">
              <table className="w-full text-left border-collapse text-[11px]">
                <thead>
                  <tr className="border-b border-white/[0.08] text-[#94A3B8] font-mono-tabular">
                    <th className="py-1.5 pr-2 font-medium">Agent / Operation</th>
                    <th className="py-1.5 px-2 font-medium">Model</th>
                    <th className="py-1.5 px-2 font-medium text-right">Input</th>
                    <th className="py-1.5 px-2 font-medium text-right">Output</th>
                    <th className="py-1.5 px-2 font-medium text-right">Total</th>
                    <th className="py-1.5 pl-2 font-medium text-right">When</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-white/[0.04]">
                  {history.map((rec, idx) => (
                    <tr key={rec.usage_id || rec.id || idx} className="hover:bg-white/[0.02]">
                      <td className="py-2 pr-2">
                        <div className="text-[#F1F5F9] font-medium">
                          {rec.agent_label || rec.agent}
                        </div>
                        <div className="text-[10px] font-mono-tabular text-[#64748B] flex items-center gap-1">
                          <Layers className="w-2.5 h-2.5" />
                          <span>{rec.operation}</span>
                          {!rec.usage_available && (
                            <span className="text-[#F59E0B]">(metadata unavailable)</span>
                          )}
                        </div>
                      </td>
                      <td className="py-2 px-2 font-mono-tabular text-[#CBD5E1]">{rec.model || '—'}</td>
                      <td className="py-2 px-2 font-mono-tabular text-right text-[#38BDF8]">
                        {formatNumber(rec.prompt_tokens)}
                      </td>
                      <td className="py-2 px-2 font-mono-tabular text-right text-emerald-400">
                        {formatNumber(rec.completion_tokens)}
                      </td>
                      <td className="py-2 px-2 font-mono-tabular text-right font-semibold text-white">
                        {formatNumber(rec.total_tokens)}
                      </td>
                      <td className="py-2 pl-2 font-mono-tabular text-right text-[#94A3B8] whitespace-nowrap">
                        {formatTimestamp(rec.created_at)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
