import React, { useEffect, useState } from 'react';
import { Download, FileText, PlusCircle, Sparkles } from 'lucide-react';
import { Badge } from '../../common/Badge';
import { getPriorityBadgeVariant, getStatusBadgeVariant } from './statusTokens';

export const WeeklyReportsPanel = ({
  reports,
  weeks,
  projectId,
  onGenerateReport,
  onDownloadPdf,
  getReportPdfUrl,
}) => {
  const [selectedWeek, setSelectedWeek] = useState('');
  const [activeReport, setActiveReport] = useState(reports?.[0] || null);
  const [generating, setGenerating] = useState(false);
  const [downloadingPdf, setDownloadingPdf] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    if (reports?.length > 0 && (!activeReport || !reports.some((r) => r.id === activeReport.id))) {
      setActiveReport(reports[0]);
    }
  }, [reports]);

  const handleGenerate = async () => {
    setError('');
    setGenerating(true);
    try {
      const created = await onGenerateReport(selectedWeek ? Number(selectedWeek) : null);
      if (created) {
        setActiveReport(created);
      }
    } catch (err) {
      setError(err.message || 'Failed to generate weekly report.');
    } finally {
      setGenerating(false);
    }
  };

  const summary = activeReport?.summary || {};
  const contributions = activeReport?.team_member_contributions || [];
  const upcoming = activeReport?.upcoming_week_activities || {};
  const achieved = activeReport?.milestones_achieved || [];

  return (
    <div className="space-y-5">
      {/* Report Generator Header */}
      <div className="glass-panel rounded-2xl p-5 border-white/[0.08] flex flex-col lg:flex-row lg:items-center justify-between gap-4">
        <div>
          <h3 className="text-sm font-semibold text-white flex items-center gap-2">
            <FileText className="w-4 h-4 text-[#00F2FE]" strokeWidth={1.5} />
            Weekly Milestone Progress Reports
          </h3>
          <p className="text-xs text-[#94A3B8] mt-0.5">
            Auto-generated from live MongoDB tasks, milestones, and member contributions with ReportLab PDF export
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          {weeks?.length > 0 && (
            <select
              aria-label="Report week selection"
              value={selectedWeek}
              onChange={(e) => setSelectedWeek(e.target.value)}
              className="text-xs px-3 py-2 rounded-xl glass-input"
            >
              <option value="" className="bg-[#11141C]">Current / Latest Week</option>
              {weeks.map((w) => (
                <option key={w.week_number} value={w.week_number} className="bg-[#11141C]">
                  {w.label} ({w.start_date} → {w.end_date})
                </option>
              ))}
            </select>
          )}
          <button
            type="button"
            onClick={handleGenerate}
            disabled={generating}
            className="px-4 py-2 rounded-xl bg-[#00F2FE] text-[#06070B] text-xs font-bold hover:bg-[#38BDF8] disabled:opacity-50 flex items-center gap-1.5"
          >
            <PlusCircle className="w-3.5 h-3.5" />
            <span>{generating ? 'Generating...' : 'Generate Weekly Report'}</span>
          </button>
        </div>
      </div>

      {error && (
        <div className="p-3 rounded-xl bg-[#F43F5E]/10 border border-[#F43F5E]/30 text-xs text-[#FDA4AF]">
          {error}
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
        {/* Archive Sidebar (4 cols) */}
        <div className="lg:col-span-4 glass-panel rounded-2xl p-5 border-white/[0.08] space-y-3">
          <div className="flex items-center justify-between pb-2 border-b border-white/[0.06]">
            <h4 className="text-xs font-semibold text-white">Previous Reports Archive</h4>
            <Badge variant="slate" size="xs">{reports.length} saved</Badge>
          </div>

          {reports.length === 0 ? (
            <p className="text-xs text-[#94A3B8] py-6 text-center">
              No weekly reports generated yet.
            </p>
          ) : (
            <div className="space-y-2 max-h-[520px] overflow-y-auto pr-1">
              {reports.map((rep) => {
                const isSelected = activeReport?.id === rep.id;
                return (
                  <button
                    key={rep.id}
                    type="button"
                    onClick={() => setActiveReport(rep)}
                    className={`w-full text-left p-3 rounded-xl border transition-all ${
                      isSelected
                        ? 'bg-[#00F2FE]/10 border-[#00F2FE]/40'
                        : 'bg-white/[0.02] border-white/[0.06] hover:border-white/[0.15]'
                    }`}
                  >
                    <div className="flex items-center justify-between">
                      <span className="text-xs font-semibold text-white">{rep.week_label}</span>
                      <Badge variant="emerald" size="xs">
                        {rep.summary?.overall_completion_pct ?? 0}%
                      </Badge>
                    </div>
                    <p className="text-[10px] font-mono-tabular text-[#94A3B8] mt-1">
                      {rep.week_start || 'N/A'} → {rep.week_end || 'N/A'}
                    </p>
                    <p className="text-[10px] text-[#64748B] mt-0.5">
                      Generated {new Date(rep.generated_at).toLocaleString()}
                    </p>
                  </button>
                );
              })}
            </div>
          )}
        </div>

        {/* Active Report Detail (8 cols) */}
        <div className="lg:col-span-8 glass-panel rounded-2xl p-6 border-white/[0.08] space-y-5">
          {!activeReport ? (
            <div className="py-16 text-center space-y-2">
              <Sparkles className="w-8 h-8 text-[#00F2FE]/60 mx-auto" />
              <p className="text-xs font-semibold text-white">Select or generate a weekly report</p>
              <p className="text-[11px] text-[#94A3B8]">
                Reports include task metrics, milestones achieved, member contributions, upcoming tasks, and PDF export.
              </p>
            </div>
          ) : (
            <>
              <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pb-4 border-b border-white/[0.06]">
                <div>
                  <h4 className="text-base font-bold text-white">
                    {activeReport.week_label} Progress Report
                  </h4>
                  <p className="text-[11px] font-mono-tabular text-[#94A3B8] mt-0.5">
                    {activeReport.project_title} • Generated by {activeReport.generated_by_name}
                  </p>
                </div>

                {onDownloadPdf ? (
                  <button
                    type="button"
                    disabled={downloadingPdf}
                    onClick={async () => {
                      setError('');
                      setDownloadingPdf(true);
                      try {
                        await onDownloadPdf(activeReport.id, activeReport.week_label);
                      } catch (err) {
                        setError(err.message || 'Failed to download PDF report.');
                      } finally {
                        setDownloadingPdf(false);
                      }
                    }}
                    className="px-3.5 py-2 rounded-xl bg-[#10B981]/20 hover:bg-[#10B981]/30 text-[#10B981] border border-[#10B981]/40 text-xs font-bold flex items-center gap-1.5 w-fit disabled:opacity-50"
                  >
                    <Download className="w-3.5 h-3.5" />
                    <span>{downloadingPdf ? 'Downloading...' : 'Download PDF'}</span>
                  </button>
                ) : (
                  <a
                    href={getReportPdfUrl(projectId, activeReport.id)}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="px-3.5 py-2 rounded-xl bg-[#10B981]/20 hover:bg-[#10B981]/30 text-[#10B981] border border-[#10B981]/40 text-xs font-bold flex items-center gap-1.5 w-fit"
                  >
                    <Download className="w-3.5 h-3.5" />
                    <span>Download PDF</span>
                  </a>
                )}
              </div>

              {/* Core Summary Metrics */}
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 font-mono-tabular text-xs">
                <div className="p-3 rounded-xl bg-white/[0.03] border border-white/[0.06]">
                  <span className="text-[10px] text-[#94A3B8] block">Overall Completion</span>
                  <span className="text-lg font-bold text-[#10B981]">
                    {summary.overall_completion_pct ?? 0}%
                  </span>
                </div>
                <div className="p-3 rounded-xl bg-white/[0.03] border border-white/[0.06]">
                  <span className="text-[10px] text-[#94A3B8] block">Tasks Assigned</span>
                  <span className="text-lg font-bold text-white">
                    {summary.total_tasks_assigned ?? 0}
                  </span>
                </div>
                <div className="p-3 rounded-xl bg-white/[0.03] border border-white/[0.06]">
                  <span className="text-[10px] text-[#94A3B8] block">Completed / In Progress</span>
                  <span className="text-lg font-bold text-[#00F2FE]">
                    {summary.tasks_completed ?? 0} / {summary.tasks_in_progress ?? 0}
                  </span>
                </div>
                <div className="p-3 rounded-xl bg-white/[0.03] border border-white/[0.06]">
                  <span className="text-[10px] text-[#94A3B8] block">Pending / Delayed</span>
                  <span className="text-lg font-bold text-[#F43F5E]">
                    {summary.tasks_pending ?? 0} / {summary.delayed_tasks ?? 0}
                  </span>
                </div>
              </div>

              {/* Milestones Achieved */}
              <div className="space-y-2">
                <h5 className="text-xs font-semibold text-white">
                  Milestones Achieved ({summary.milestones_achieved_count ?? 0} / {summary.total_milestones ?? 0})
                </h5>
                {achieved.length === 0 ? (
                  <p className="text-[11px] text-[#94A3B8]">No milestones completed yet.</p>
                ) : (
                  <div className="flex flex-wrap gap-2">
                    {achieved.map((m) => (
                      <Badge key={m.id} variant="emerald" size="sm">
                        ✓ {m.title} ({m.deadline})
                      </Badge>
                    ))}
                  </div>
                )}
              </div>

              {/* Team Member Contributions Table */}
              <div className="space-y-2">
                <h5 className="text-xs font-semibold text-white">Team Member-wise Contributions</h5>
                <div className="overflow-x-auto rounded-xl border border-white/[0.06] bg-black/20">
                  <table className="w-full text-left text-xs">
                    <thead className="bg-white/[0.03] text-[#94A3B8] font-mono-tabular border-b border-white/[0.06]">
                      <tr>
                        <th className="py-2.5 px-3">Member</th>
                        <th className="py-2.5 px-3 text-center">Assigned</th>
                        <th className="py-2.5 px-3 text-center">Completed</th>
                        <th className="py-2.5 px-3 text-center">In Progress</th>
                        <th className="py-2.5 px-3 text-center">Pending</th>
                        <th className="py-2.5 px-3 text-center">Delayed</th>
                        <th className="py-2.5 px-3 text-right">Rate</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-white/[0.04]">
                      {contributions.map((c) => (
                        <tr key={c.user_id}>
                          <td className="py-2.5 px-3 text-white font-medium">{c.name}</td>
                          <td className="py-2.5 px-3 text-center font-mono-tabular">{c.total_assigned}</td>
                          <td className="py-2.5 px-3 text-center font-mono-tabular text-[#10B981]">{c.completed}</td>
                          <td className="py-2.5 px-3 text-center font-mono-tabular text-[#00F2FE]">{c.in_progress}</td>
                          <td className="py-2.5 px-3 text-center font-mono-tabular text-[#F59E0B]">{c.pending}</td>
                          <td className="py-2.5 px-3 text-center font-mono-tabular text-[#F43F5E]">{c.delayed}</td>
                          <td className="py-2.5 px-3 text-right font-mono-tabular text-[#14B8A6]">{c.completion_pct}%</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>

              {/* Upcoming Week Planned Activities */}
              <div className="space-y-2">
                <h5 className="text-xs font-semibold text-white">
                  Upcoming Week&apos;s Planned Activities (Week {upcoming.next_week_number || ''})
                </h5>
                {(!upcoming.tasks || upcoming.tasks.length === 0) &&
                (!upcoming.milestones || upcoming.milestones.length === 0) ? (
                  <p className="text-[11px] text-[#94A3B8]">
                    No activities scheduled for the upcoming week yet.
                  </p>
                ) : (
                  <div className="space-y-2">
                    {(upcoming.tasks || []).map((t) => (
                      <div
                        key={t.id}
                        className="flex items-center justify-between gap-2 p-2.5 rounded-xl bg-white/[0.02] border border-white/[0.06] text-xs"
                      >
                        <div className="flex items-center gap-2 min-w-0">
                          <Badge variant={getPriorityBadgeVariant(t.priority)} size="xs">
                            {t.priority}
                          </Badge>
                          <span className="text-white truncate">{t.title}</span>
                        </div>
                        <div className="flex items-center gap-2 shrink-0 text-[11px] font-mono-tabular text-[#94A3B8]">
                          <span>{t.assigned_to_name}</span>
                          <span>• {t.due_date}</span>
                          <Badge variant={getStatusBadgeVariant(t.status)} size="xs">
                            {t.status}
                          </Badge>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  );
};
