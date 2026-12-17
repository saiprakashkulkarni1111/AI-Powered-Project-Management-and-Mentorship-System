import React, { useState, useEffect } from 'react';
import { Badge } from '../../common/Badge';
import {
  FileText,
  ShieldCheck,
  Clock,
  Cpu,
  CheckCircle2,
  Pencil,
  Save,
  X,
  RefreshCw,
  Download,
  Loader2,
  Lock,
  AlertTriangle
} from 'lucide-react';

const CAPABILITY_BADGE = {
  synopsis: { label: 'Project Synopsis', variant: 'cyan' },
  methodology: { label: 'Project Methodology', variant: 'teal' },
  progress: { label: 'Progress Report', variant: 'amber' }
};

const LOCKED_PROGRESS_FIELDS = new Set([
  'verified_metrics_summary',
  'completed_agent_analyses',
  'completed_milestones',
  'pending_milestones',
  'completed_tasks',
  'in_progress_tasks',
  'pending_tasks',
  'delayed_tasks',
  'identified_risks_and_mitigations'
]);

function formatHeading(key) {
  return String(key || '')
    .replace(/_/g, ' ')
    .replace(/\b\w/g, (c) => c.toUpperCase());
}

export const DocumentEditorPreview = ({
  document,
  onSaveEdits,
  savingEdits = false,
  onRegenerateSection,
  regeneratingSectionKey = '',
  onRetryIncomplete,
  retryingIncomplete = false,
  onDownloadPdf,
  downloadingPdf = false
}) => {
  const [editMode, setEditMode] = useState(false);
  const [draftTitle, setDraftTitle] = useState('');
  const [draftSections, setDraftSections] = useState({});
  const [regenTargetKey, setRegenTargetKey] = useState('');
  const [regenInstruction, setRegenInstruction] = useState('');

  useEffect(() => {
    setEditMode(false);
    setRegenTargetKey('');
    setRegenInstruction('');
    if (document) {
      setDraftTitle(document.title || '');
      setDraftSections(document.sections || {});
    } else {
      setDraftTitle('');
      setDraftSections({});
    }
  }, [document?.doc_id]); // eslint-disable-line react-hooks/exhaustive-deps

  if (!document) {
    return (
      <div className="glass-panel rounded-2xl p-10 border-white/[0.08] text-center space-y-3 min-h-[420px] flex flex-col items-center justify-center">
        <FileText className="w-10 h-10 text-[#38BDF8]/50" strokeWidth={1.4} />
        <h3 className="text-sm font-semibold text-white">No Generated Document Selected</h3>
        <p className="text-xs text-[#94A3B8] max-w-md leading-relaxed">
          Configure parameters on the left and click Generate to create a grounded Synopsis, Methodology, or Progress Report with the Documentation Generation Agent, or pick a saved version from History.
        </p>
      </div>
    );
  }

  const capMeta = CAPABILITY_BADGE[document.capability] || { label: document.capability, variant: 'slate' };
  const sections = document.sections || {};
  const verifiedMetrics =
    sections.verified_metrics_summary || document.verified_metrics || null;
  const llm = document.llm_metadata || {};
  const failedSections = document.failed_sections || [];
  const isIncomplete = document.status === 'incomplete' || failedSections.length > 0;

  const isSectionLocked = (key) =>
    document.capability === 'progress' && LOCKED_PROGRESS_FIELDS.has(key);

  const handleEnterEditMode = () => {
    setRegenTargetKey('');
    setDraftTitle(document.title || '');
    setDraftSections(JSON.parse(JSON.stringify(sections)));
    setEditMode(true);
  };

  const handleCancelEdit = () => {
    setEditMode(false);
    setDraftTitle(document.title || '');
    setDraftSections(sections);
  };

  const handleSectionDraftChange = (key, rawValue, isArrayField) => {
    setDraftSections((prev) => ({
      ...prev,
      [key]: isArrayField
        ? String(rawValue || '')
            .split('\n')
            .map((line) => line.replace(/^[-•*]\s*/, ''))
        : rawValue
    }));
  };

  const handleSave = async () => {
    if (!onSaveEdits) return;
    const cleanedSections = {};
    Object.entries(draftSections).forEach(([k, v]) => {
      if (isSectionLocked(k)) return;
      if (Array.isArray(v)) {
        cleanedSections[k] = v.map((item) => String(item).trim()).filter(Boolean);
      } else {
        cleanedSections[k] = String(v || '').trim();
      }
    });
    const ok = await onSaveEdits({
      title: draftTitle.trim() || document.title,
      sections: cleanedSections
    });
    if (ok) {
      setEditMode(false);
    }
  };

  const handleConfirmSectionRegen = async (sectionKey) => {
    if (!onRegenerateSection) return;
    const ok = await onRegenerateSection(sectionKey, regenInstruction.trim());
    if (ok) {
      setRegenTargetKey('');
      setRegenInstruction('');
    }
  };

  return (
    <div className="glass-panel rounded-2xl border-white/[0.08] overflow-hidden flex flex-col">
      {/* Document Header & Actions */}
      <div className="p-5 border-b border-white/[0.08] bg-white/[0.02] space-y-3">
        <div className="flex items-center justify-between gap-2 flex-wrap">
          <div className="flex items-center gap-2 flex-wrap">
            <Badge variant={capMeta.variant} size="xs">
              {capMeta.label}
            </Badge>
            <Badge variant="emerald" size="xs">
              v{document.version || 1}
            </Badge>
            {document.previous_version && (
              <span className="text-[10px] font-mono-tabular text-[#94A3B8]">
                (from v{document.previous_version})
              </span>
            )}
            <Badge
              variant={isIncomplete ? 'amber' : document.is_edited ? 'amber' : 'slate'}
              size="xs"
            >
              {document.status || 'generated'}
            </Badge>
          </div>
          <span className="text-[10px] font-mono-tabular text-[#94A3B8] flex items-center gap-1">
            <Clock className="w-3 h-3" />
            {document.created_at ? new Date(document.created_at).toLocaleString() : ''}
          </span>
        </div>

        {editMode ? (
          <div>
            <label className="text-[10px] font-mono-tabular text-[#94A3B8] block mb-1">
              Document Title
            </label>
            <input
              type="text"
              value={draftTitle}
              onChange={(e) => setDraftTitle(e.target.value)}
              className="w-full text-sm font-bold px-3 py-1.5 rounded-lg glass-input text-white"
            />
          </div>
        ) : (
          <h3 className="text-base font-bold text-white">{document.title}</h3>
        )}

        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div className="flex items-center gap-4 flex-wrap text-[11px] font-mono-tabular text-[#94A3B8]">
            <span>Author: {document.student_name || 'Student Researcher'}</span>
            {llm.model && (
              <span className="flex items-center gap-1 text-[#CBD5E1]">
                <Cpu className="w-3 h-3 text-[#38BDF8]" />
                {llm.model}
              </span>
            )}
            <span>ID: {document.doc_id}</span>
          </div>

          <div className="flex items-center gap-2 flex-wrap">
            {isIncomplete && onRetryIncomplete && !editMode && (
              <button
                type="button"
                onClick={() => onRetryIncomplete(document)}
                disabled={retryingIncomplete}
                className="px-2.5 py-1.5 rounded-lg bg-[#F59E0B]/15 hover:bg-[#F59E0B]/25 text-[#FBBF24] border border-[#F59E0B]/40 text-xs font-semibold flex items-center gap-1.5 disabled:opacity-50"
              >
                {retryingIncomplete ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <RefreshCw className="w-3.5 h-3.5" />}
                <span>{retryingIncomplete ? 'Retrying...' : 'Retry Failed Sections'}</span>
              </button>
            )}
            {editMode ? (
              <>
                <button
                  type="button"
                  onClick={handleSave}
                  disabled={savingEdits}
                  className="px-3 py-1.5 rounded-lg bg-[#10B981] hover:bg-[#059669] text-[#06070B] text-xs font-bold flex items-center gap-1.5 disabled:opacity-50"
                >
                  {savingEdits ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Save className="w-3.5 h-3.5" />}
                  <span>{savingEdits ? 'Saving New Version...' : 'Save as New Version'}</span>
                </button>
                <button
                  type="button"
                  onClick={handleCancelEdit}
                  disabled={savingEdits}
                  className="px-2.5 py-1.5 rounded-lg bg-white/[0.05] hover:bg-white/[0.1] text-[#CBD5E1] border border-white/[0.1] text-xs flex items-center gap-1"
                >
                  <X className="w-3.5 h-3.5" /> Cancel
                </button>
              </>
            ) : (
              <>
                <button
                  type="button"
                  onClick={handleEnterEditMode}
                  disabled={Boolean(regeneratingSectionKey)}
                  className="px-2.5 py-1.5 rounded-lg bg-white/[0.05] hover:bg-white/[0.1] text-white border border-white/[0.12] text-xs font-medium flex items-center gap-1.5 disabled:opacity-50"
                >
                  <Pencil className="w-3.5 h-3.5 text-[#38BDF8]" />
                  <span>Edit Document</span>
                </button>
                <button
                  type="button"
                  onClick={() => onDownloadPdf && onDownloadPdf(document)}
                  disabled={downloadingPdf}
                  className="px-3 py-1.5 rounded-lg bg-[#00F2FE]/15 hover:bg-[#00F2FE]/25 text-[#00F2FE] border border-[#00F2FE]/35 text-xs font-semibold flex items-center gap-1.5 disabled:opacity-50"
                >
                  {downloadingPdf ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Download className="w-3.5 h-3.5" />}
                  <span>{downloadingPdf ? 'Exporting...' : 'Download PDF'}</span>
                </button>
              </>
            )}
          </div>
        </div>
      </div>

      {/* Incomplete notice */}
      {isIncomplete && (
        <div className="mx-5 mt-4 p-3 rounded-xl bg-[#F59E0B]/10 border border-[#F59E0B]/30 text-xs text-[#FDE68A] flex items-start gap-2">
          <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5 text-[#FBBF24]" />
          <div>
            <p className="font-semibold">Partial Generation Saved</p>
            <p className="text-[11px] opacity-90">
              Pending sections: {failedSections.map(formatHeading).join(', ') || 'See section list'}.
              {document.partial_error ? ` (${document.partial_error})` : ''} Click &quot;Retry Failed Sections&quot; to complete only the missing sections.
            </p>
          </div>
        </div>
      )}

      {/* Structured Body */}
      <div className="p-5 space-y-4 max-h-[680px] overflow-y-auto">
        {document.capability === 'progress' && verifiedMetrics && (
          <div className="p-4 rounded-xl bg-emerald-500/[0.06] border border-emerald-500/25 space-y-3">
            <div className="flex items-center justify-between flex-wrap gap-2">
              <span className="text-xs font-bold text-emerald-300 flex items-center gap-1.5">
                <ShieldCheck className="w-4 h-4" />
                Verified Project Progress Metrics (MongoDB &amp; Python Calculated)
              </span>
              <Badge variant="emerald" size="xs">
                <CheckCircle2 className="w-3 h-3" /> Grounded
              </Badge>
            </div>

            <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5 text-xs font-mono-tabular">
              <div className="p-2.5 rounded-lg bg-black/30 border border-white/[0.06]">
                <span className="text-[10px] text-[#94A3B8] block">Actual Progress</span>
                <span className="text-lg font-bold text-emerald-400">
                  {verifiedMetrics.actual_progress_percentage ?? 0}%
                </span>
              </div>
              <div className="p-2.5 rounded-lg bg-black/30 border border-white/[0.06]">
                <span className="text-[10px] text-[#94A3B8] block">Tasks Completed</span>
                <span className="text-lg font-bold text-white">
                  {verifiedMetrics.completed_tasks_count ?? 0} / {verifiedMetrics.total_tasks ?? 0}
                </span>
              </div>
              <div className="p-2.5 rounded-lg bg-black/30 border border-white/[0.06]">
                <span className="text-[10px] text-[#94A3B8] block">In Progress / Pending</span>
                <span className="text-lg font-bold text-[#38BDF8]">
                  {verifiedMetrics.in_progress_tasks_count ?? 0} / {verifiedMetrics.pending_tasks_count ?? 0}
                </span>
              </div>
              <div className="p-2.5 rounded-lg bg-black/30 border border-white/[0.06]">
                <span className="text-[10px] text-[#94A3B8] block">Delayed / Milestones</span>
                <span className="text-lg font-bold text-amber-400">
                  {verifiedMetrics.delayed_tasks_count ?? 0} delayed • {verifiedMetrics.completed_milestones_count ?? 0}/{verifiedMetrics.total_milestones ?? 0} ms
                </span>
              </div>
            </div>
          </div>
        )}

        {Object.entries(sections)
          .filter(([key]) => key !== 'verified_metrics_summary')
          .map(([key, value]) => {
            const locked = isSectionLocked(key);
            const isArray = Array.isArray(value);
            const isRegenOpen = regenTargetKey === key;
            const isThisRegenerating = regeneratingSectionKey === key;
            const draftVal = draftSections[key];

            return (
              <div
                key={key}
                className="p-4 rounded-xl bg-white/[0.02] border border-white/[0.06] space-y-2.5"
              >
                <div className="flex items-center justify-between gap-2 flex-wrap">
                  <div className="flex items-center gap-2">
                    <h4 className="text-xs font-bold text-[#38BDF8] uppercase tracking-wider font-mono-tabular">
                      {formatHeading(key)}
                    </h4>
                    {locked && (
                      <span className="text-[10px] font-mono-tabular text-emerald-400 flex items-center gap-1 px-1.5 py-0.5 rounded bg-emerald-500/10 border border-emerald-500/20">
                        <Lock className="w-2.5 h-2.5" /> DB Verified
                      </span>
                    )}
                  </div>

                  {!editMode && !locked && (
                    <button
                      type="button"
                      onClick={() => {
                        if (isRegenOpen) {
                          setRegenTargetKey('');
                          setRegenInstruction('');
                        } else {
                          setRegenTargetKey(key);
                          setRegenInstruction('');
                        }
                      }}
                      disabled={Boolean(regeneratingSectionKey)}
                      className="px-2 py-1 rounded-md bg-white/[0.04] hover:bg-[#00F2FE]/15 text-[11px] text-[#CBD5E1] hover:text-[#00F2FE] border border-white/[0.08] flex items-center gap-1 disabled:opacity-50"
                    >
                      <RefreshCw className={`w-3 h-3 ${isThisRegenerating ? 'animate-spin' : ''}`} />
                      <span>{isThisRegenerating ? 'Regenerating...' : 'Regenerate Section'}</span>
                    </button>
                  )}
                </div>

                {isRegenOpen && !editMode && !locked && (
                  <div className="p-3 rounded-lg bg-black/35 border border-[#00F2FE]/25 space-y-2">
                    <label className="text-[11px] text-[#94A3B8] block">
                      Optional refinement instructions for <span className="text-white font-semibold">{formatHeading(key)}</span>
                    </label>
                    <input
                      type="text"
                      value={regenInstruction}
                      onChange={(e) => setRegenInstruction(e.target.value)}
                      placeholder="e.g. Make this more concise and emphasize evaluation metrics..."
                      className="w-full text-xs px-3 py-1.5 rounded-lg glass-input text-white"
                    />
                    <div className="flex items-center gap-2">
                      <button
                        type="button"
                        onClick={() => handleConfirmSectionRegen(key)}
                        disabled={isThisRegenerating}
                        className="px-3 py-1 rounded-lg bg-[#00F2FE] text-[#06070B] text-xs font-bold flex items-center gap-1 disabled:opacity-50"
                      >
                        {isThisRegenerating ? <Loader2 className="w-3 h-3 animate-spin" /> : <RefreshCw className="w-3 h-3" />}
                        <span>{isThisRegenerating ? 'Regenerating...' : 'Regenerate & Save New Version'}</span>
                      </button>
                      <button
                        type="button"
                        onClick={() => {
                          setRegenTargetKey('');
                          setRegenInstruction('');
                        }}
                        disabled={isThisRegenerating}
                        className="px-2.5 py-1 rounded-lg bg-white/[0.05] text-xs text-[#94A3B8] hover:text-white"
                      >
                        Cancel
                      </button>
                    </div>
                  </div>
                )}

                {editMode && !locked ? (
                  isArray ? (
                    <div className="space-y-1">
                      <span className="text-[10px] text-[#94A3B8] block">One list item per line</span>
                      <textarea
                        rows={Math.max(3, Math.min(8, (Array.isArray(draftVal) ? draftVal.length : 3) + 1))}
                        value={Array.isArray(draftVal) ? draftVal.join('\n') : String(draftVal || '')}
                        onChange={(e) => handleSectionDraftChange(key, e.target.value, true)}
                        className="w-full text-xs px-3 py-2 rounded-lg glass-input text-white leading-relaxed"
                      />
                    </div>
                  ) : (
                    <textarea
                      rows={4}
                      value={String(draftVal ?? '')}
                      onChange={(e) => handleSectionDraftChange(key, e.target.value, false)}
                      className="w-full text-xs px-3 py-2 rounded-lg glass-input text-white leading-relaxed"
                    />
                  )
                ) : Array.isArray(value) ? (
                  value.length > 0 ? (
                    <ul className="space-y-1.5 text-xs text-[#E2E8F0] list-disc list-inside">
                      {value.map((item, idx) => (
                        <li key={idx} className="leading-relaxed">
                          {typeof item === 'object' ? JSON.stringify(item) : String(item)}
                        </li>
                      ))}
                    </ul>
                  ) : (
                    <p className="text-xs text-[#64748B] italic">None recorded.</p>
                  )
                ) : typeof value === 'object' && value !== null ? (
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 text-xs">
                    {Object.entries(value).map(([subK, subV]) => (
                      <div key={subK} className="p-2 rounded bg-black/25 border border-white/[0.05]">
                        <span className="text-[10px] text-[#94A3B8] uppercase block">
                          {formatHeading(subK)}
                        </span>
                        <span className="text-[#F1F5F9]">{String(subV)}</span>
                      </div>
                    ))}
                  </div>
                ) : (
                  <p className="text-xs text-[#E2E8F0] leading-relaxed whitespace-pre-line">
                    {String(value || 'Not specified.')}
                  </p>
                )}
              </div>
            );
          })}
      </div>
    </div>
  );
};
