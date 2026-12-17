import React from 'react';
import { Badge } from '../../common/Badge';
import { Activity, Cpu } from 'lucide-react';

export const DocumentationTokenSummary = ({ activeDocument, tokenUsage }) => {
  const docLlm = activeDocument?.llm_metadata || null;
  const summary = tokenUsage?.summary || null;
  const byCap = summary?.by_capability || {};

  return (
    <div className="glass-panel rounded-2xl p-4 border-white/[0.08] space-y-3.5">
      <div className="flex items-center justify-between gap-2">
        <span className="text-xs font-semibold text-white flex items-center gap-1.5">
          <Activity className="w-3.5 h-3.5 text-[#00F2FE]" />
          Documentation Token Analytics
        </span>
        <Badge variant="cyan" size="xs">
          Groq Shared Telemetry
        </Badge>
      </div>

      {docLlm && (
        <div className="p-3 rounded-xl bg-white/[0.02] border border-white/[0.06] space-y-2">
          <div className="flex items-center justify-between text-[11px]">
            <span className="text-[#94A3B8]">Selected Document (v{activeDocument.version || 1})</span>
            <span className="font-mono-tabular text-[#CBD5E1] flex items-center gap-1">
              <Cpu className="w-3 h-3 text-[#38BDF8]" />
              {docLlm.model}
            </span>
          </div>
          <div className="grid grid-cols-3 gap-2 text-center font-mono-tabular text-[11px]">
            <div className="p-1.5 rounded bg-black/30">
              <span className="text-[10px] text-[#94A3B8] block">Prompt</span>
              <span className="text-white font-semibold">{docLlm.prompt_tokens ?? 0}</span>
            </div>
            <div className="p-1.5 rounded bg-black/30">
              <span className="text-[10px] text-[#94A3B8] block">Completion</span>
              <span className="text-white font-semibold">{docLlm.completion_tokens ?? 0}</span>
            </div>
            <div className="p-1.5 rounded bg-black/30">
              <span className="text-[10px] text-[#94A3B8] block">Total</span>
              <span className="text-[#00F2FE] font-bold">{docLlm.total_tokens ?? 0}</span>
            </div>
          </div>
          {typeof docLlm.latency_ms === 'number' && (
            <div className="text-[10px] font-mono-tabular text-[#64748B] text-right">
              Latency: {docLlm.latency_ms} ms
            </div>
          )}
        </div>
      )}

      {summary ? (
        <div className="space-y-2">
          <div className="flex items-center justify-between text-[11px] font-mono-tabular">
            <span className="text-[#94A3B8]">Project Total ({summary.call_count ?? 0} calls)</span>
            <span className="text-emerald-400 font-bold">
              {(summary.total_tokens ?? 0).toLocaleString()} tokens
            </span>
          </div>
          <div className="grid grid-cols-3 gap-1.5 text-[10px] font-mono-tabular">
            {[
              { id: 'synopsis', label: 'Synopsis' },
              { id: 'methodology', label: 'Methodology' },
              { id: 'progress', label: 'Progress' }
            ].map((item) => {
              const bucket = byCap[item.id] || {};
              return (
                <div key={item.id} className="p-2 rounded-lg bg-white/[0.02] border border-white/[0.05]">
                  <span className="text-[#94A3B8] block">{item.label}</span>
                  <span className="text-white font-semibold">{(bucket.total_tokens ?? 0).toLocaleString()}</span>
                  <span className="text-[9px] text-[#64748B] block">{bucket.calls ?? 0} runs</span>
                </div>
              );
            })}
          </div>
        </div>
      ) : (
        <p className="text-[11px] text-[#64748B]">
          No token telemetry recorded for this project yet.
        </p>
      )}
    </div>
  );
};
