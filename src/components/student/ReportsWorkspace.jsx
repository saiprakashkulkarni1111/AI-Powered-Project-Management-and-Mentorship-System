import React, { useState, useEffect, useMemo } from 'react';
import { useApp } from '../../context/AppContext';
import { api, milestoneAgentApi } from '../../services/api';
import { Badge } from '../common/Badge';
import {
  FileText,
  Download,
  Sparkles,
  CheckCircle2,
  ShieldCheck,
  Compass,
  CalendarDays,
  Eye,
  AlertTriangle
} from 'lucide-react';

export const ReportsWorkspace = () => {
  const {
    project,
    projectBlueprint,
    feasibilityHistory = [],
    loadFeasibilityHistory,
    scopeHistory = [],
    loadScopeHistory,
    generatedReports = [],
    generateProjectReport,
    setActiveStudentView
  } = useApp();

  const [weeklyReports, setWeeklyReports] = useState([]);
  const [selectedTab, setSelectedTab] = useState('all');
  const [previewItem, setPreviewItem] = useState(null);
  const [generatingType, setGeneratingType] = useState('');
  const [downloadingId, setDownloadingId] = useState('');
  const [statusMsg, setStatusMsg] = useState('');
  const [errorMsg, setErrorMsg] = useState('');

  useEffect(() => {
    if (!project?.id) {
      setWeeklyReports([]);
      return;
    }
    loadFeasibilityHistory(project.id);
    loadScopeHistory(project.id);
    milestoneAgentApi
      .getReports(project.id)
      .then((res) => setWeeklyReports(res?.reports || []))
      .catch(() => setWeeklyReports([]));
  }, [project?.id]); // eslint-disable-line react-hooks/exhaustive-deps

  const combinedReports = useMemo(() => {
    const items = [];
    feasibilityHistory.forEach((f) => {
      items.push({
        uid: `feas_${f.report_id}`,
        id: f.report_id,
        category: 'feasibility',
        categoryLabel: 'Feasibility Report',
        title: `Feasibility Analysis Report (v${f.report_version || 1})`,
        subtitle: `Verdict: ${f.verdict} • Score: ${f.feasibility_score ?? 'N/A'}/10`,
        createdAt: f.created_at,
        variant: 'cyan',
        raw: f,
        download: () =>
          api.downloadReportPdf('feasibility', f.report_id, `${project?.title || 'Project'}_Feasibility_v${f.report_version || 1}.pdf`)
      });
    });

    scopeHistory.forEach((s) => {
      const gen = s.generated_scope || {};
      items.push({
        uid: `scope_${s.scope_report_id}`,
        id: s.scope_report_id,
        category: 'scope',
        categoryLabel: 'Scope Report',
        title: `Academic Scope Definition Report (v${s.scope_version || 1})`,
        subtitle: `${gen.required_concepts?.length || 0} required concepts • ${gen.core_modules?.length || 0} core modules`,
        createdAt: s.created_at,
        variant: 'teal',
        raw: s,
        download: () =>
          api.downloadReportPdf('scope', s.scope_report_id, `${project?.title || 'Project'}_Scope_v${s.scope_version || 1}.pdf`)
      });
    });

    weeklyReports.forEach((w) => {
      items.push({
        uid: `weekly_${w.id}`,
        id: w.id,
        category: 'weekly',
        categoryLabel: 'Weekly Milestone Report',
        title: w.title || `${w.week_label || `Week ${w.week_number || 1}`} Progress Report`,
        subtitle: `Overall Completion: ${w.summary?.overall_completion_pct ?? 0}% • Completed Tasks: ${w.summary?.tasks_completed ?? 0}`,
        createdAt: w.generated_at,
        variant: 'amber',
        raw: w,
        download: () =>
          milestoneAgentApi.downloadReportPdf(
            project.id,
            w.id,
            `${project?.title || 'Project'}_Weekly_Week_${w.week_number || 1}.pdf`
          )
      });
    });

    generatedReports.forEach((g) => {
      items.push({
        uid: `gen_${g.report_id}`,
        id: g.report_id,
        category: 'academic',
        categoryLabel: `${String(g.report_type || 'Report').toUpperCase()} Report`,
        title: g.title || `${g.report_type} Report (v${g.version || 1})`,
        subtitle: `Generated Academic Deliverable v${g.version || 1}`,
        createdAt: g.created_at,
        variant: 'emerald',
        raw: g,
        download: () =>
          api.downloadReportPdf(
            g.report_type,
            g.report_id,
            `${project?.title || 'Project'}_${g.report_type}_v${g.version || 1}.pdf`
          )
      });
    });

    return items.sort((a, b) => String(b.createdAt || '').localeCompare(String(a.createdAt || '')));
  }, [feasibilityHistory, scopeHistory, weeklyReports, generatedReports, project?.id, project?.title]);

  const filteredReports = useMemo(() => {
    if (selectedTab === 'all') return combinedReports;
    return combinedReports.filter((r) => r.category === selectedTab);
  }, [combinedReports, selectedTab]);

  const handleGenerateAcademic = async (type) => {
    setGeneratingType(type);
    setStatusMsg('');
    setErrorMsg('');
    try {
      await generateProjectReport(type);
      setStatusMsg(`Generated ${type} report and added to Project Reports & Document Library.`);
    } catch (err) {
      setErrorMsg(err.message || `Failed to generate ${type} report.`);
    } finally {
      setGeneratingType('');
    }
  };

  const handleGenerateWeekly = async () => {
    if (!project?.id) return;
    setGeneratingType('weekly');
    setStatusMsg('');
    setErrorMsg('');
    try {
      const res = await milestoneAgentApi.generateReport(project.id);
      if (res?.report) {
        setWeeklyReports((prev) => [res.report, ...prev]);
        setStatusMsg('Weekly Milestone Progress Report generated.');
      }
    } catch (err) {
      setErrorMsg(err.message || 'Failed to generate Weekly Milestone report.');
    } finally {
      setGeneratingType('');
    }
  };

  const handleDownload = async (item) => {
    setDownloadingId(item.uid);
    setErrorMsg('');
    try {
      const res = await item.download();
      setStatusMsg(`Downloaded ${res?.filename || 'report.pdf'}`);
    } catch (err) {
      setErrorMsg(err.message || 'PDF download failed.');
    } finally {
      setDownloadingId('');
    }
  };

  if (!project?.id) {
    return (
      <div className="glass-panel rounded-2xl p-8 text-center space-y-4">
        <FileText className="w-10 h-10 text-[#38BDF8] mx-auto" />
        <h3 className="text-lg font-bold text-white">No Project Selected</h3>
        <p className="text-sm text-[#94A3B8] max-w-md mx-auto">
          Select or create a project first to view Feasibility, Scope, Weekly Milestone, and Academic PDF reports.
        </p>
        <button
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
      {/* Header & On-Demand Report Generators */}
      <div className="glass-panel rounded-2xl p-5 border-white/[0.08] flex flex-col lg:flex-row lg:items-center justify-between gap-4">
        <div>
          <h2 className="text-lg font-bold text-white flex items-center gap-2">
            <FileText className="w-5 h-5 text-[#10B981]" /> Unified Project Reports &amp; PDF Archive
          </h2>
          <p className="text-xs text-[#94A3B8] mt-0.5">
            Project: <span className="text-white font-semibold">{project.title}</span> — View and download Feasibility, Scope, Milestone Weekly, and Academic Synopsis/Methodology/Progress PDFs.
          </p>
        </div>

        <div className="flex flex-wrap gap-2">
          {['synopsis', 'methodology', 'progress'].map((type) => (
            <button
              key={type}
              type="button"
              onClick={() => handleGenerateAcademic(type)}
              disabled={Boolean(generatingType)}
              className="px-3 py-1.5 rounded-xl bg-white/[0.05] hover:bg-white/[0.09] border border-white/[0.1] text-xs text-white capitalize flex items-center gap-1.5 disabled:opacity-50"
            >
              <Sparkles className="w-3.5 h-3.5 text-[#38BDF8]" />
              {generatingType === type ? `Generating ${type}...` : `Generate ${type}`}
            </button>
          ))}
          <button
            type="button"
            onClick={handleGenerateWeekly}
            disabled={Boolean(generatingType)}
            className="px-3 py-1.5 rounded-xl bg-[#F59E0B]/15 hover:bg-[#F59E0B]/25 border border-[#F59E0B]/35 text-xs text-[#FBBF24] flex items-center gap-1.5 disabled:opacity-50"
          >
            <CalendarDays className="w-3.5 h-3.5" />
            {generatingType === 'weekly' ? 'Generating Weekly...' : 'Generate Weekly Milestone'}
          </button>
        </div>
      </div>

      {errorMsg && (
        <div className="p-3 rounded-xl bg-[#F43F5E]/10 border border-[#F43F5E]/30 text-xs text-[#FDA4AF] flex items-center gap-2">
          <AlertTriangle className="w-4 h-4 shrink-0" /> {errorMsg}
        </div>
      )}
      {statusMsg && (
        <div className="p-3 rounded-xl bg-[#10B981]/10 border border-[#10B981]/30 text-xs text-[#6EE7B7] flex items-center gap-2">
          <CheckCircle2 className="w-4 h-4 shrink-0" /> {statusMsg}
        </div>
      )}

      {/* Filter Tabs */}
      <div className="flex flex-wrap gap-2">
        {[
          { id: 'all', label: `All Reports (${combinedReports.length})` },
          { id: 'feasibility', label: 'Feasibility', icon: ShieldCheck },
          { id: 'scope', label: 'Scope Definition', icon: Compass },
          { id: 'weekly', label: 'Weekly Milestone', icon: CalendarDays },
          { id: 'academic', label: 'Synopsis / Methodology / Progress', icon: FileText },
        ].map((tab) => (
          <button
            key={tab.id}
            onClick={() => setSelectedTab(tab.id)}
            className={`px-3 py-1.5 rounded-xl text-xs font-medium border transition-all ${
              selectedTab === tab.id
                ? 'bg-[#00F2FE]/15 border-[#00F2FE]/40 text-[#00F2FE]'
                : 'bg-white/[0.03] border-white/[0.08] text-[#94A3B8] hover:text-white'
            }`}
          >
            {tab.label}
          </button>
        ))}
      </div>

      {/* Reports Grid + Detail Preview */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
        <div className="lg:col-span-6 space-y-3">
          {filteredReports.length === 0 ? (
            <div className="glass-panel rounded-2xl p-8 text-center text-xs text-[#94A3B8]">
              No reports in this category yet. Run Feasibility Analysis, generate a Scope Report, create a Weekly Milestone Report, or click Generate above.
            </div>
          ) : (
            filteredReports.map((item) => (
              <div
                key={item.uid}
                className={`glass-panel rounded-2xl p-4 border transition-all space-y-2 ${
                  previewItem?.uid === item.uid ? 'border-[#00F2FE]/50 bg-[#00F2FE]/[0.04]' : 'border-white/[0.08]'
                }`}
              >
                <div className="flex items-start justify-between gap-3">
                  <div className="space-y-1">
                    <div className="flex items-center gap-2 flex-wrap">
                      <Badge variant={item.variant} size="xs">{item.categoryLabel}</Badge>
                      <span className="text-[10px] font-mono-tabular text-[#64748B]">
                        {item.createdAt ? new Date(item.createdAt).toLocaleString() : ''}
                      </span>
                    </div>
                    <h4 className="text-sm font-semibold text-white">{item.title}</h4>
                    <p className="text-xs text-[#94A3B8]">{item.subtitle}</p>
                  </div>
                </div>
                <div className="flex items-center gap-2 pt-1">
                  <button
                    type="button"
                    onClick={() => setPreviewItem(item)}
                    className="px-2.5 py-1 rounded-lg bg-white/[0.05] hover:bg-white/[0.1] border border-white/[0.08] text-xs text-[#CBD5E1] flex items-center gap-1"
                  >
                    <Eye className="w-3.5 h-3.5" /> View
                  </button>
                  <button
                    type="button"
                    onClick={() => handleDownload(item)}
                    disabled={downloadingId === item.uid}
                    className="px-2.5 py-1 rounded-lg bg-[#10B981]/15 hover:bg-[#10B981]/25 border border-[#10B981]/35 text-xs text-[#6EE7B7] flex items-center gap-1 disabled:opacity-50"
                  >
                    <Download className="w-3.5 h-3.5" />
                    {downloadingId === item.uid ? 'Downloading...' : 'Download PDF'}
                  </button>
                </div>
              </div>
            ))
          )}
        </div>

        <div className="lg:col-span-6">
          <div className="glass-panel rounded-2xl p-5 border-white/[0.08] min-h-[320px]">
            {!previewItem ? (
              <div className="py-16 text-center space-y-2 text-xs text-[#94A3B8]">
                <FileText className="w-8 h-8 text-[#38BDF8]/50 mx-auto" />
                <p>Select any report on the left to inspect its structured contents.</p>
              </div>
            ) : (
              <div className="space-y-4">
                <div className="flex items-center justify-between border-b border-white/[0.08] pb-3">
                  <div>
                    <Badge variant={previewItem.variant} size="xs">{previewItem.categoryLabel}</Badge>
                    <h4 className="text-base font-bold text-white mt-1">{previewItem.title}</h4>
                  </div>
                  <button
                    type="button"
                    onClick={() => handleDownload(previewItem)}
                    className="px-3 py-1.5 rounded-xl bg-[#10B981] text-[#0B0D12] text-xs font-bold flex items-center gap-1"
                  >
                    <Download className="w-3.5 h-3.5" /> PDF
                  </button>
                </div>
                <pre className="text-[11px] text-[#CBD5E1] whitespace-pre-wrap font-mono-tabular max-h-[420px] overflow-y-auto p-3 rounded-xl bg-black/30 border border-white/[0.06]">
                  {JSON.stringify(
                    previewItem.raw?.sections ||
                      previewItem.raw?.feasibility_report ||
                      previewItem.raw?.generated_scope ||
                      previewItem.raw?.summary ||
                      previewItem.raw,
                    null,
                    2
                  )}
                </pre>
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
};
