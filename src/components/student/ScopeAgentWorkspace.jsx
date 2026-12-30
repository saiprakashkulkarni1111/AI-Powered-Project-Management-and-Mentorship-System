import React, { useState, useEffect, useMemo } from 'react';
import { useApp } from '../../context/AppContext';
import { api, mapScopeDocument } from '../../services/api';
import { Badge } from '../common/Badge';
import {
  Compass,
  CheckCircle2,
  XCircle,
  HelpCircle,
  MessageSquare,
  History,
  FileText,
  Download,
  Sparkles,
  ShieldCheck,
  ShieldAlert,
  Clock,
  Send,
  RefreshCw,
  Layers,
  AlertTriangle,
  ArrowRight,
  Cpu
} from 'lucide-react';

const SCOPE_SECTIONS = [
  { id: 'overview', label: 'A. Scope Overview', icon: Compass },
  { id: 'in_scope', label: 'B. In-Scope Concepts', icon: CheckCircle2 },
  { id: 'out_of_scope', label: 'C. Out-of-Scope Concepts', icon: XCircle },
  { id: 'questions', label: 'D. Scope Questions & Classification', icon: HelpCircle },
  { id: 'assistant', label: 'E. Scope AI Assistant', icon: MessageSquare },
  { id: 'history', label: 'F. Scope Interaction History', icon: History },
  { id: 'report', label: 'G. Scope Report', icon: FileText },
];

const CLASSIFICATION_STYLES = {
  WITHIN_SCOPE: { label: 'Within Scope', variant: 'emerald', icon: CheckCircle2 },
  OUT_OF_SCOPE: { label: 'Out of Scope', variant: 'coral', icon: XCircle },
  NEEDS_CLARIFICATION: { label: 'Clarification Required', variant: 'amber', icon: HelpCircle },
  SAFETY_RESTRICTION: { label: 'Safety Restriction', variant: 'coral', icon: ShieldAlert },
};

function getClassificationMeta(rawClass) {
  const key = String(rawClass || '').toUpperCase();
  return CLASSIFICATION_STYLES[key] || {
    label: key ? key.replace(/_/g, ' ') : 'Evaluated',
    variant: 'cyan',
    icon: ShieldCheck
  };
}

export const ScopeAgentWorkspace = () => {
  const {
    project,
    projectBlueprint,
    scopeHistory = [],
    loadScopeHistory,
    scopeInteractions = { chat_messages: [], audit_logs: [], agent_scope: null },
    loadScopeInteractions,
    generateScopeForProject,
    checkScopeQuery,
    setActiveStudentView
  } = useApp();

  const [activeSection, setActiveSection] = useState('overview');
  const [generatingScope, setGeneratingScope] = useState(false);
  const [scopeError, setScopeError] = useState('');
  const [scopeSuccess, setScopeSuccess] = useState('');

  // Section D: Question classification state
  const [classifyInput, setClassifyInput] = useState('');
  const [classifyLoading, setClassifyLoading] = useState(false);
  const [classifyError, setClassifyError] = useState('');
  const [latestClassification, setLatestClassification] = useState(null);

  // Section E: Assistant chat state
  const [chatInput, setChatInput] = useState('');
  const [chatLoading, setChatLoading] = useState(false);
  const [chatError, setChatError] = useState('');

  // Section F: History filter state
  const [historyFilter, setHistoryFilter] = useState('all');
  const [historyLoading, setHistoryLoading] = useState(false);

  // Section G: Selected version & PDF download state
  const [selectedReportId, setSelectedReportId] = useState('');
  const [pdfDownloading, setPdfDownloading] = useState(false);
  const [pdfMessage, setPdfMessage] = useState('');

  useEffect(() => {
    setLatestClassification(null);
    setClassifyError('');
    setChatError('');
    setScopeError('');
    setScopeSuccess('');
    setSelectedReportId('');
    if (project?.id) {
      loadScopeHistory(project.id);
      loadScopeInteractions(project.id);
    }
  }, [project?.id]); // eslint-disable-line react-hooks/exhaustive-deps

  const currentScope = useMemo(() => {
    if (projectBlueprint?.scope) return projectBlueprint.scope;
    if (scopeHistory.length > 0) return mapScopeDocument(scopeHistory[0]);
    return null;
  }, [projectBlueprint?.scope, scopeHistory]);

  const viewedScope = useMemo(() => {
    if (selectedReportId && scopeHistory.length > 0) {
      const found = scopeHistory.find((h) => h.scope_report_id === selectedReportId);
      if (found) return mapScopeDocument(found);
    }
    return currentScope;
  }, [selectedReportId, scopeHistory, currentScope]);

  const approvedConcepts = currentScope?.requiredConcepts || [];
  const inScopeFeatures = currentScope?.inScope || [];
  const coreModules = currentScope?.coreModules || [];
  const allowedTopics = currentScope?.allowedTopics || [];
  const outOfScopeFeatures = currentScope?.outOfScope || [];
  const excludedTopics = currentScope?.unrelatedTopicsExcluded || [];
  const restrictedTopics = currentScope?.restrictedTopics || [];

  const approvedCount = approvedConcepts.length + inScopeFeatures.length;
  const excludedCount = Array.from(new Set([...outOfScopeFeatures, ...excludedTopics])).length;

  const auditLogs = scopeInteractions?.audit_logs || [];
  const chatMessages = scopeInteractions?.chat_messages || [];

  const handleGenerateScope = async () => {
    setGeneratingScope(true);
    setScopeError('');
    setScopeSuccess('');
    try {
      await generateScopeForProject();
      setScopeSuccess('Scope Definition generated and saved to MongoDB Atlas.');
    } catch (err) {
      setScopeError(err.message || 'Failed to generate scope definition.');
    } finally {
      setGeneratingScope(false);
    }
  };

  const handleClassifySubmit = async (e) => {
    e.preventDefault();
    if (!classifyInput.trim()) return;
    setClassifyLoading(true);
    setClassifyError('');
    try {
      const res = await checkScopeQuery(classifyInput.trim(), 'check');
      setLatestClassification(res);
      setClassifyInput('');
    } catch (err) {
      setClassifyError(err.message || 'Scope classification failed.');
    } finally {
      setClassifyLoading(false);
    }
  };

  const handleChatSubmit = async (e) => {
    e.preventDefault();
    if (!chatInput.trim()) return;
    setChatLoading(true);
    setChatError('');
    try {
      await checkScopeQuery(chatInput.trim(), 'chat');
      setChatInput('');
    } catch (err) {
      setChatError(err.message || 'Scope AI Assistant could not process your question.');
    } finally {
      setChatLoading(false);
    }
  };

  const handleRefreshHistory = async () => {
    if (!project?.id) return;
    setHistoryLoading(true);
    try {
      await Promise.all([loadScopeHistory(project.id), loadScopeInteractions(project.id)]);
    } finally {
      setHistoryLoading(false);
    }
  };

  const handleDownloadScopePdf = async (reportId) => {
    if (!reportId) return;
    setPdfDownloading(true);
    setPdfMessage('');
    try {
      const res = await api.downloadReportPdf(
        'scope',
        reportId,
        `${project?.title || 'Project'}_Scope_Report.pdf`
      );
      setPdfMessage(`Downloaded ${res.filename}`);
    } catch (err) {
      setPdfMessage(`PDF error: ${err.message}`);
    } finally {
      setPdfDownloading(false);
    }
  };

  if (!project?.id) {
    return (
      <div className="glass-panel rounded-2xl p-8 text-center space-y-4">
        <Compass className="w-10 h-10 text-[#38BDF8] mx-auto" />
        <h3 className="text-lg font-bold text-white">No Project Selected</h3>
        <p className="text-sm text-[#94A3B8] max-w-md mx-auto">
          Select or create a project in Project Discovery or Feasibility Agent before opening the Scope Definition Agent workspace.
        </p>
        <button
          onClick={() => setActiveStudentView('discovery')}
          className="px-4 py-2 rounded-xl bg-[#00F2FE] text-[#0B0D12] text-xs font-bold hover:opacity-90"
        >
          Go to Project Discovery
        </button>
      </div>
    );
  }

  return (
    <div className="space-y-5">
      {/* Scope Agent Header & Context Bar */}
      <div className="glass-panel rounded-2xl p-5 border-white/[0.08] flex flex-col lg:flex-row lg:items-center justify-between gap-4">
        <div className="space-y-1">
          <div className="flex items-center gap-2 flex-wrap">
            <Compass className="w-5 h-5 text-[#14B8A6]" />
            <h2 className="text-lg font-bold text-white">Scope Definition Agent Workspace</h2>
            <Badge variant="teal" size="xs">Reusable_AI_Scope_Agent</Badge>
            {currentScope && (
              <Badge variant="emerald" size="xs">v{currentScope.scopeVersion} • {currentScope.scopeStatus}</Badge>
            )}
          </div>
          <p className="text-xs text-[#94A3B8]">
            Project: <span className="text-[#F1F5F9] font-semibold">{project.title}</span> ({project.domain} • {project.academicLevel})
          </p>
        </div>

        <div className="flex items-center gap-2 flex-wrap">
          <button
            onClick={handleGenerateScope}
            disabled={generatingScope}
            className="flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-[#14B8A6]/15 border border-[#14B8A6]/40 text-[#14B8A6] hover:bg-[#14B8A6]/25 text-xs font-semibold transition-all disabled:opacity-50"
          >
            <Sparkles className="w-3.5 h-3.5" />
            {generatingScope
              ? 'Running Scope Engine...'
              : currentScope
              ? 'Regenerate Scope Definition'
              : 'Generate Scope Definition'}
          </button>
          {currentScope && (
            <button
              type="button"
              onClick={() => setActiveStudentView('tech_stack')}
              className="flex items-center gap-1.5 px-4 py-2 rounded-xl bg-[#00F2FE] hover:bg-[#38BDF8] text-[#06070B] text-xs font-bold transition-all"
              data-testid="continue-to-tech-stack-btn"
            >
              <Cpu className="w-3.5 h-3.5" />
              <span>Continue to Technology Stack</span>
              <ArrowRight className="w-3.5 h-3.5" />
            </button>
          )}
        </div>
      </div>

      {scopeError && (
        <div className="p-3 rounded-xl bg-[#F43F5E]/10 border border-[#F43F5E]/30 text-xs text-[#FDA4AF] flex items-center gap-2">
          <AlertTriangle className="w-4 h-4 shrink-0" /> {scopeError}
        </div>
      )}
      {scopeSuccess && (
        <div className="p-3 rounded-xl bg-[#10B981]/10 border border-[#10B981]/30 text-xs text-[#6EE7B7] flex items-center gap-2">
          <CheckCircle2 className="w-4 h-4 shrink-0" /> {scopeSuccess}
        </div>
      )}

      {/* 7 Independent Navigable Section Tabs */}
      <nav aria-label="Scope Agent Sections" className="flex flex-wrap gap-2 p-1.5 rounded-2xl bg-[#121620] border border-white/[0.08]">
        {SCOPE_SECTIONS.map((sec) => {
          const Icon = sec.icon;
          const isActive = activeSection === sec.id;
          return (
            <button
              key={sec.id}
              onClick={() => setActiveSection(sec.id)}
              className={`flex items-center gap-1.5 px-3 py-2 rounded-xl text-xs font-medium transition-all ${
                isActive
                  ? 'bg-[#14B8A6]/20 text-[#5EEAD4] border border-[#14B8A6]/40 shadow-sm'
                  : 'text-[#94A3B8] hover:text-white hover:bg-white/[0.04] border border-transparent'
              }`}
            >
              <Icon className="w-3.5 h-3.5" />
              <span>{sec.label}</span>
            </button>
          );
        })}
      </nav>

      {/* ONLY ONE SELECTED SECTION CONTENT VISIBLE AT A TIME */}

      {/* A. SCOPE OVERVIEW */}
      {activeSection === 'overview' && (
        <section className="glass-panel rounded-2xl p-6 space-y-5">
          <div className="flex items-center justify-between flex-wrap gap-3">
            <h3 className="text-base font-bold text-white flex items-center gap-2">
              <Compass className="w-4 h-4 text-[#14B8A6]" /> Scope Overview
            </h3>
            {currentScope && (
              <span className="text-[11px] font-mono-tabular text-[#94A3B8] flex items-center gap-1.5">
                <Clock className="w-3.5 h-3.5" /> Last analyzed:{' '}
                {currentScope.createdAt ? new Date(currentScope.createdAt).toLocaleString() : 'N/A'}
              </span>
            )}
          </div>

          {!currentScope ? (
            <div className="p-6 rounded-xl bg-white/[0.02] border border-white/[0.06] text-center space-y-3">
              <p className="text-sm text-[#CBD5E1]">
                No Scope Definition report has been generated for <span className="text-white font-semibold">{project.title}</span> yet.
              </p>
              <p className="text-xs text-[#94A3B8]">
                Click "Generate Scope Definition" above or run Feasibility Analysis to produce the saved Scope report.
              </p>
            </div>
          ) : (
            <>
              <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
                <div className="p-3.5 rounded-xl bg-white/[0.03] border border-white/[0.06]">
                  <span className="text-[10px] font-mono-tabular uppercase text-[#94A3B8]">Approved Concepts</span>
                  <div className="text-2xl font-bold text-[#10B981] font-mono-tabular mt-1">{approvedCount}</div>
                  <p className="text-[11px] text-[#94A3B8] mt-0.5">Concepts & in-scope items</p>
                </div>
                <div className="p-3.5 rounded-xl bg-white/[0.03] border border-white/[0.06]">
                  <span className="text-[10px] font-mono-tabular uppercase text-[#94A3B8]">Excluded Concepts</span>
                  <div className="text-2xl font-bold text-[#F43F5E] font-mono-tabular mt-1">{excludedCount}</div>
                  <p className="text-[11px] text-[#94A3B8] mt-0.5">Out-of-scope & unrelated topics</p>
                </div>
                <div className="p-3.5 rounded-xl bg-white/[0.03] border border-white/[0.06]">
                  <span className="text-[10px] font-mono-tabular uppercase text-[#94A3B8]">Analysis Status</span>
                  <div className="mt-1.5 flex items-center gap-1.5">
                    <Badge variant="emerald" size="xs">{currentScope.scopeStatus || 'completed'}</Badge>
                    <Badge variant="cyan" size="xs">{currentScope.scopeClassificationStatus || 'WITHIN_SCOPE'}</Badge>
                  </div>
                  <p className="text-[11px] text-[#94A3B8] mt-1">
                    Safety: {currentScope.safetyCheckPassed ? 'Passed' : 'Checked'}
                  </p>
                </div>
                <div className="p-3.5 rounded-xl bg-white/[0.03] border border-white/[0.06]">
                  <span className="text-[10px] font-mono-tabular uppercase text-[#94A3B8]">Selected Project</span>
                  <div className="text-xs font-semibold text-white mt-1 line-clamp-2">{project.title}</div>
                  <p className="text-[11px] text-[#38BDF8] font-mono-tabular mt-0.5">{currentScope.domainClassification || project.domain}</p>
                </div>
              </div>

              <div className="p-4 rounded-xl bg-white/[0.03] border border-white/[0.06] space-y-2">
                <h4 className="text-xs font-mono-tabular uppercase text-[#38BDF8]">Scope Summary</h4>
                <p className="text-sm text-[#E2E8F0] leading-relaxed">{currentScope.overview}</p>
              </div>

              <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
                <div className="p-4 rounded-xl bg-white/[0.03] border border-white/[0.06] space-y-2">
                  <h4 className="text-xs font-mono-tabular uppercase text-[#10B981]">Project Objectives</h4>
                  {(currentScope.objectives || []).length === 0 ? (
                    <p className="text-xs text-[#94A3B8]">None recorded.</p>
                  ) : (
                    <ul className="space-y-1.5 text-xs text-[#CBD5E1]">
                      {currentScope.objectives.map((obj, idx) => (
                        <li key={idx} className="flex items-start gap-2">
                          <span className="text-[#10B981]">•</span>
                          <span>{obj}</span>
                        </li>
                      ))}
                    </ul>
                  )}
                </div>

                <div className="p-4 rounded-xl bg-white/[0.03] border border-white/[0.06] space-y-2">
                  <h4 className="text-xs font-mono-tabular uppercase text-[#38BDF8]">Academic Boundaries</h4>
                  {(currentScope.projectBoundaries || currentScope.limitations || []).length === 0 ? (
                    <p className="text-xs text-[#94A3B8]">Defined from project domain and semester timeframe.</p>
                  ) : (
                    <ul className="space-y-1.5 text-xs text-[#CBD5E1]">
                      {(currentScope.projectBoundaries?.length ? currentScope.projectBoundaries : currentScope.limitations).map((b, idx) => (
                        <li key={idx} className="flex items-start gap-2">
                          <span className="text-[#38BDF8]">•</span>
                          <span>{b}</span>
                        </li>
                      ))}
                    </ul>
                  )}
                </div>

                <div className="p-4 rounded-xl bg-white/[0.03] border border-white/[0.06] space-y-2">
                  <h4 className="text-xs font-mono-tabular uppercase text-[#F59E0B]">Project Constraints</h4>
                  <ul className="space-y-1.5 text-xs text-[#CBD5E1]">
                    {(project.constraints || []).map((c, idx) => (
                      <li key={`c-${idx}`} className="flex items-start gap-2">
                        <span className="text-[#F59E0B]">•</span>
                        <span>{c}</span>
                      </li>
                    ))}
                    {(currentScope.limitations || []).map((l, idx) => (
                      <li key={`l-${idx}`} className="flex items-start gap-2">
                        <span className="text-[#F59E0B]">•</span>
                        <span>{l}</span>
                      </li>
                    ))}
                    {(project.constraints || []).length === 0 && (currentScope.limitations || []).length === 0 && (
                      <li className="text-[#94A3B8]">
                        Duration: {project.durationWeeks} weeks • Team size: {project.teamSize}
                      </li>
                    )}
                  </ul>
                </div>
              </div>
            </>
          )}
        </section>
      )}

      {/* B. IN-SCOPE CONCEPTS */}
      {activeSection === 'in_scope' && (
        <section className="glass-panel rounded-2xl p-6 space-y-5">
          <div className="flex items-center justify-between flex-wrap gap-2">
            <div>
              <h3 className="text-base font-bold text-white flex items-center gap-2">
                <CheckCircle2 className="w-4 h-4 text-[#10B981]" /> Approved In-Scope Concepts & Functionalities
              </h3>
              <p className="text-xs text-[#94A3B8] mt-0.5">
                Approved academic concepts, required technologies, and supported functionalities verified by the Scope Agent.
              </p>
            </div>
            <Badge variant="emerald" size="xs">{approvedCount} Approved Entries</Badge>
          </div>

          {!currentScope ? (
            <p className="text-sm text-[#94A3B8]">Generate a Scope Definition first to inspect approved concepts.</p>
          ) : (
            <div className="space-y-5">
              <div>
                <h4 className="text-xs font-mono-tabular uppercase text-[#10B981] mb-3">
                  Required Academic Topics & Approved Concepts
                </h4>
                <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3">
                  {approvedConcepts.map((concept, idx) => (
                    <div key={idx} className="p-4 rounded-xl bg-[#10B981]/[0.06] border border-[#10B981]/25 space-y-1.5">
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-[10px] font-mono-tabular text-[#6EE7B7]">CONCEPT #{idx + 1}</span>
                        <Badge variant="emerald" size="xs">Approved</Badge>
                      </div>
                      <p className="text-sm font-semibold text-white">{concept}</p>
                      <p className="text-[11px] text-[#94A3B8]">
                        Included because it aligns with {currentScope.domainClassification || project.domain} and the approved project objectives.
                      </p>
                    </div>
                  ))}
                </div>
              </div>

              <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
                <div className="p-4 rounded-xl bg-white/[0.03] border border-white/[0.06] space-y-2.5">
                  <h4 className="text-xs font-mono-tabular uppercase text-[#38BDF8]">Supported Project Functionalities</h4>
                  <div className="space-y-2">
                    {inScopeFeatures.map((feat, idx) => (
                      <div key={idx} className="p-3 rounded-lg bg-white/[0.03] border border-white/[0.06] text-xs text-[#E2E8F0]">
                        {feat}
                      </div>
                    ))}
                  </div>
                </div>

                <div className="p-4 rounded-xl bg-white/[0.03] border border-white/[0.06] space-y-2.5">
                  <h4 className="text-xs font-mono-tabular uppercase text-[#14B8A6]">Relevant Technologies & Core Modules</h4>
                  <div className="flex flex-wrap gap-1.5 mb-2">
                    {Array.from(new Set([...(currentScope.dependencies || []), ...(project.selectedTechnologies || [])])).map((tech, idx) => (
                      <Badge key={idx} variant="cyan" size="xs">{tech}</Badge>
                    ))}
                  </div>
                  <div className="space-y-2">
                    {coreModules.map((mod, idx) => (
                      <div key={idx} className="p-3 rounded-lg bg-white/[0.03] border border-white/[0.06]">
                        <div className="flex items-center justify-between text-xs font-semibold text-white">
                          <span>{mod.module_name}</span>
                          {mod.estimated_effort_weeks && (
                            <span className="text-[10px] font-mono-tabular text-[#38BDF8]">{mod.estimated_effort_weeks} wks</span>
                          )}
                        </div>
                        <p className="text-[11px] text-[#94A3B8] mt-1">{mod.description}</p>
                      </div>
                    ))}
                  </div>
                </div>
              </div>

              {currentScope.classificationReasoning && (
                <div className="p-4 rounded-xl bg-[#10B981]/5 border border-[#10B981]/20 text-xs text-[#CBD5E1]">
                  <span className="text-[#10B981] font-semibold block mb-1">Inclusion & Classification Reasoning:</span>
                  {currentScope.classificationReasoning}
                </div>
              )}

              {allowedTopics.length > 0 && (
                <div className="p-4 rounded-xl bg-white/[0.02] border border-white/[0.06]">
                  <span className="text-[10px] font-mono-tabular uppercase text-[#94A3B8] block mb-2">
                    Active Allowed Scope Topics
                  </span>
                  <div className="flex flex-wrap gap-1.5">
                    {allowedTopics.map((topic, idx) => (
                      <Badge key={idx} variant="teal" size="xs">{topic}</Badge>
                    ))}
                  </div>
                </div>
              )}
            </div>
          )}
        </section>
      )}

      {/* C. OUT-OF-SCOPE CONCEPTS */}
      {activeSection === 'out_of_scope' && (
        <section className="glass-panel rounded-2xl p-6 space-y-5">
          <div className="flex items-center justify-between flex-wrap gap-2">
            <div>
              <h3 className="text-base font-bold text-white flex items-center gap-2">
                <XCircle className="w-4 h-4 text-[#F43F5E]" /> Out-of-Scope & Excluded Concepts
              </h3>
              <p className="text-xs text-[#94A3B8] mt-0.5">
                Strict project guardrails — excluded concepts, unrelated technologies, and unsupported features are permanently separated from approved items.
              </p>
            </div>
            <Badge variant="coral" size="xs">{excludedCount} Excluded Entries</Badge>
          </div>

          {!currentScope ? (
            <p className="text-sm text-[#94A3B8]">Generate a Scope Definition first to inspect excluded items and guardrails.</p>
          ) : (
            <div className="space-y-5">
              <div>
                <h4 className="text-xs font-mono-tabular uppercase text-[#F43F5E] mb-3">
                  Unsupported Functionalities & Out-of-Scope Features
                </h4>
                {outOfScopeFeatures.length === 0 ? (
                  <p className="text-xs text-[#94A3B8]">No explicit out-of-scope features recorded.</p>
                ) : (
                  <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                    {outOfScopeFeatures.map((item, idx) => (
                      <div key={idx} className="p-4 rounded-xl bg-[#F43F5E]/[0.06] border border-[#F43F5E]/25 space-y-1.5">
                        <div className="flex items-center justify-between">
                          <span className="text-[10px] font-mono-tabular text-[#FDA4AF]">EXCLUDED #{idx + 1}</span>
                          <Badge variant="coral" size="xs">Out of Scope</Badge>
                        </div>
                        <p className="text-sm font-semibold text-white">{item}</p>
                        <p className="text-[11px] text-[#94A3B8]">
                          Reason for exclusion: Exceeds approved {project.durationWeeks}-week academic boundary or introduces unsupported scope expansion.
                        </p>
                      </div>
                    ))}
                  </div>
                )}
              </div>

              <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
                <div className="p-4 rounded-xl bg-white/[0.03] border border-[#F43F5E]/20 space-y-2.5">
                  <h4 className="text-xs font-mono-tabular uppercase text-[#F43F5E]">Unrelated Topics & Screened Technologies</h4>
                  {excludedTopics.length === 0 && restrictedTopics.length === 0 ? (
                    <p className="text-xs text-[#94A3B8]">No unrelated topics recorded in the latest scope run.</p>
                  ) : (
                    <div className="space-y-2">
                      {excludedTopics.map((topic, idx) => (
                        <div key={`ex-${idx}`} className="p-2.5 rounded-lg bg-[#F43F5E]/10 border border-[#F43F5E]/20 text-xs text-[#FECDD3]">
                          • {topic} — Screened out as unrelated to {currentScope.domainClassification || project.domain}
                        </div>
                      ))}
                      {restrictedTopics.map((topic, idx) => (
                        <div key={`res-${idx}`} className="p-2.5 rounded-lg bg-white/[0.03] border border-white/[0.06] text-xs text-[#CBD5E1]">
                          • Restricted guardrail: {topic}
                        </div>
                      ))}
                    </div>
                  )}
                </div>

                <div className="p-4 rounded-xl bg-white/[0.03] border border-white/[0.06] space-y-2.5">
                  <h4 className="text-xs font-mono-tabular uppercase text-[#F59E0B]">Project Boundaries & Safety Rules Applied</h4>
                  <ul className="space-y-1.5 text-xs text-[#CBD5E1]">
                    {(currentScope.projectBoundaries || []).map((b, idx) => (
                      <li key={`b-${idx}`} className="flex items-start gap-2">
                        <span className="text-[#F59E0B]">•</span><span>{b}</span>
                      </li>
                    ))}
                    {(currentScope.safetyRulesApplied || []).map((rule, idx) => (
                      <li key={`sr-${idx}`} className="flex items-start gap-2">
                        <span className="text-[#38BDF8]">•</span><span>Safety Rule: {rule}</span>
                      </li>
                    ))}
                  </ul>
                </div>
              </div>
            </div>
          )}
        </section>
      )}

      {/* D. SCOPE QUESTIONS & CLASSIFICATION */}
      {activeSection === 'questions' && (
        <section className="glass-panel rounded-2xl p-6 space-y-5">
          <div>
            <h3 className="text-base font-bold text-white flex items-center gap-2">
              <HelpCircle className="w-4 h-4 text-[#38BDF8]" /> Scope Questions & Classification Engine
            </h3>
            <p className="text-xs text-[#94A3B8] mt-0.5">
              Test whether a concept, feature idea, or technology question belongs within <span className="text-white">{project.title}</span> using Teammate's ScopeClassificationEngine.
            </p>
          </div>

          <form onSubmit={handleClassifySubmit} className="space-y-3">
            <div className="flex flex-col sm:flex-row gap-2">
              <input
                type="text"
                value={classifyInput}
                onChange={(e) => setClassifyInput(e.target.value)}
                placeholder="Enter a feature, topic, or question (e.g., Should we add blockchain smart contracts?)"
                className="flex-1 text-xs px-3.5 py-2.5 rounded-xl glass-input text-white"
              />
              <button
                type="submit"
                disabled={classifyLoading || !classifyInput.trim()}
                className="px-4 py-2.5 rounded-xl bg-[#38BDF8] text-[#0B0D12] text-xs font-bold flex items-center justify-center gap-1.5 disabled:opacity-50"
              >
                <ShieldCheck className="w-3.5 h-3.5" />
                {classifyLoading ? 'Classifying...' : 'Classify Question'}
              </button>
            </div>
            {classifyError && <p className="text-xs text-[#FDA4AF]">{classifyError}</p>}
          </form>

          {latestClassification && (() => {
            const meta = getClassificationMeta(latestClassification.classification);
            const MetaIcon = meta.icon;
            return (
              <div className="p-4 rounded-xl bg-white/[0.04] border border-white/[0.1] space-y-3">
                <div className="flex items-center justify-between flex-wrap gap-2">
                  <div className="flex items-center gap-2">
                    <MetaIcon className="w-4 h-4 text-[#38BDF8]" />
                    <span className="text-xs font-semibold text-white">Submitted: "{latestClassification.question}"</span>
                  </div>
                  <div className="flex items-center gap-2">
                    <Badge variant={meta.variant} size="xs">{meta.label}</Badge>
                    {latestClassification.confidence != null && (
                      <span className="text-[10px] font-mono-tabular text-[#94A3B8]">
                        Confidence: {Math.round(Number(latestClassification.confidence) * 100)}%
                      </span>
                    )}
                  </div>
                </div>
                <p className="text-xs text-[#CBD5E1]"><span className="text-white font-semibold">Reasoning:</span> {latestClassification.reason}</p>
                {latestClassification.response && (
                  <p className="text-xs text-[#94A3B8]"><span className="text-[#38BDF8] font-semibold">Evaluation Summary:</span> {latestClassification.response}</p>
                )}
                <div className="flex flex-wrap gap-3 text-[11px] text-[#94A3B8]">
                  <span>Action: <strong className="text-white">{latestClassification.action}</strong></span>
                  {latestClassification.routing_path && (
                    <span>Routing: <strong className="text-white">{latestClassification.routing_path}</strong></span>
                  )}
                  <span>Project Context: <strong className="text-white">{project.title}</strong></span>
                </div>
              </div>
            );
          })()}

          <div className="space-y-2">
            <h4 className="text-xs font-mono-tabular uppercase text-[#94A3B8]">Recent Classification Checks (Saved in MongoDB)</h4>
            {auditLogs.length === 0 ? (
              <p className="text-xs text-[#94A3B8]">No classification questions submitted yet for this project.</p>
            ) : (
              <div className="space-y-2 max-h-64 overflow-y-auto pr-1">
                {auditLogs.slice(0, 8).map((log, idx) => {
                  const meta = getClassificationMeta(log.classification);
                  return (
                    <div key={log.id || idx} className="p-3 rounded-xl bg-white/[0.02] border border-white/[0.06] flex flex-col sm:flex-row sm:items-center justify-between gap-2">
                      <div className="space-y-1">
                        <p className="text-xs font-medium text-white">{log.query}</p>
                        <p className="text-[11px] text-[#94A3B8]">{log.reason}</p>
                      </div>
                      <Badge variant={meta.variant} size="xs">{meta.label}</Badge>
                    </div>
                  );
                })}
              </div>
            )}
          </div>
        </section>
      )}

      {/* E. SCOPE AI ASSISTANT */}
      {activeSection === 'assistant' && (
        <section className="glass-panel rounded-2xl p-6 space-y-4">
          <div className="flex items-center justify-between flex-wrap gap-2">
            <div>
              <h3 className="text-base font-bold text-white flex items-center gap-2">
                <MessageSquare className="w-4 h-4 text-[#14B8A6]" /> Scope AI Assistant
              </h3>
              <p className="text-xs text-[#94A3B8] mt-0.5">
                Conversational academic assistant enforced by ScopeDefinitionAgent safety checks, classification engine, and response validator. Unrelated or restricted questions are blocked from bypassing project boundaries.
              </p>
            </div>
            <Badge variant="teal" size="xs">Safety & Validation Active</Badge>
          </div>

          <div className="min-h-[260px] max-h-[380px] overflow-y-auto space-y-3 p-4 rounded-xl bg-[#0D1119] border border-white/[0.06]">
            {chatMessages.length === 0 ? (
              <div className="text-center py-10 space-y-2">
                <Cpu className="w-8 h-8 text-[#14B8A6]/60 mx-auto" />
                <p className="text-xs text-[#94A3B8]">
                  Ask project-specific academic questions grounded in <span className="text-white">{project.title}</span>.
                </p>
              </div>
            ) : (
              chatMessages.map((msg, idx) => {
                const isAssistant = msg.role === 'assistant';
                const meta = msg.classification ? getClassificationMeta(msg.classification) : null;
                return (
                  <div
                    key={msg.id || idx}
                    className={`p-3 rounded-xl text-xs space-y-1.5 ${
                      isAssistant
                        ? 'bg-[#14B8A6]/10 border border-[#14B8A6]/25 text-[#F1F5F9]'
                        : 'bg-white/[0.05] border border-white/[0.08] text-[#E2E8F0] ml-6'
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2 flex-wrap">
                      <span className="text-[10px] font-mono-tabular uppercase text-[#94A3B8]">
                        {isAssistant ? 'Scope AI Assistant' : 'You'}
                      </span>
                      <div className="flex items-center gap-2">
                        {meta && <Badge variant={meta.variant} size="xs">{meta.label}</Badge>}
                        {msg.created_at && (
                          <span className="text-[10px] font-mono-tabular text-[#64748B]">
                            {new Date(msg.created_at).toLocaleTimeString()}
                          </span>
                        )}
                      </div>
                    </div>
                    <p className="whitespace-pre-wrap leading-relaxed">{msg.content}</p>
                    {msg.reason && (
                      <p className="text-[10px] text-[#94A3B8] border-t border-white/[0.06] pt-1">
                        Validation / Reasoning: {msg.reason}
                      </p>
                    )}
                  </div>
                );
              })
            )}
          </div>

          <form onSubmit={handleChatSubmit} className="flex gap-2">
            <input
              type="text"
              value={chatInput}
              onChange={(e) => setChatInput(e.target.value)}
              placeholder="Ask the Scope AI Assistant about modules, boundaries, or academic requirements..."
              className="flex-1 text-xs px-3.5 py-2.5 rounded-xl glass-input text-white"
            />
            <button
              type="submit"
              disabled={chatLoading || !chatInput.trim()}
              className="px-4 py-2.5 rounded-xl bg-[#14B8A6] text-[#0B0D12] text-xs font-bold flex items-center gap-1.5 disabled:opacity-50"
            >
              <Send className="w-3.5 h-3.5" />
              {chatLoading ? 'Sending...' : 'Ask'}
            </button>
          </form>
          {chatError && <p className="text-xs text-[#FDA4AF]">{chatError}</p>}
        </section>
      )}

      {/* F. SCOPE INTERACTION HISTORY */}
      {activeSection === 'history' && (
        <section className="glass-panel rounded-2xl p-6 space-y-4">
          <div className="flex items-center justify-between flex-wrap gap-3">
            <div>
              <h3 className="text-base font-bold text-white flex items-center gap-2">
                <History className="w-4 h-4 text-[#38BDF8]" /> Scope Interaction History
              </h3>
              <p className="text-xs text-[#94A3B8] mt-0.5">
                Persisted classification checks and Scope AI Assistant exchanges for <span className="text-white">{project.title}</span> across sessions.
              </p>
            </div>
            <div className="flex items-center gap-2">
              {['all', 'classifications', 'assistant'].map((f) => (
                <button
                  key={f}
                  onClick={() => setHistoryFilter(f)}
                  className={`px-2.5 py-1 rounded-lg text-[11px] font-medium capitalize border ${
                    historyFilter === f
                      ? 'bg-[#38BDF8]/15 border-[#38BDF8]/40 text-[#38BDF8]'
                      : 'bg-white/[0.03] border-white/[0.08] text-[#94A3B8]'
                  }`}
                >
                  {f}
                </button>
              ))}
              <button
                onClick={handleRefreshHistory}
                disabled={historyLoading}
                className="p-1.5 rounded-lg bg-white/[0.04] border border-white/[0.08] text-[#CBD5E1] hover:text-white"
                title="Refresh History"
              >
                <RefreshCw className={`w-3.5 h-3.5 ${historyLoading ? 'animate-spin' : ''}`} />
              </button>
            </div>
          </div>

          <div className="space-y-4">
            {(historyFilter === 'all' || historyFilter === 'classifications') && (
              <div className="space-y-2">
                <h4 className="text-xs font-mono-tabular uppercase text-[#38BDF8]">
                  Submitted Questions & Classifications ({auditLogs.length})
                </h4>
                {auditLogs.length === 0 ? (
                  <p className="text-xs text-[#94A3B8]">No recorded scope classification queries.</p>
                ) : (
                  <div className="space-y-2">
                    {auditLogs.map((log, idx) => {
                      const meta = getClassificationMeta(log.classification);
                      return (
                        <div key={log.id || idx} className="p-3.5 rounded-xl bg-white/[0.03] border border-white/[0.06] space-y-1.5">
                          <div className="flex items-center justify-between flex-wrap gap-2">
                            <span className="text-xs font-semibold text-white">{log.query}</span>
                            <div className="flex items-center gap-2">
                              <Badge variant={meta.variant} size="xs">{meta.label}</Badge>
                              <span className="text-[10px] font-mono-tabular text-[#64748B]">
                                {log.created_at ? new Date(log.created_at).toLocaleString() : ''}
                              </span>
                            </div>
                          </div>
                          <p className="text-xs text-[#CBD5E1]">{log.reason}</p>
                          <p className="text-[10px] text-[#94A3B8]">Project: {project.title} ({log.project_id || project.id})</p>
                        </div>
                      );
                    })}
                  </div>
                )}
              </div>
            )}

            {(historyFilter === 'all' || historyFilter === 'assistant') && (
              <div className="space-y-2">
                <h4 className="text-xs font-mono-tabular uppercase text-[#14B8A6]">
                  Persisted Assistant Conversation Log ({chatMessages.length})
                </h4>
                {chatMessages.length === 0 ? (
                  <p className="text-xs text-[#94A3B8]">No persisted Scope Assistant messages yet.</p>
                ) : (
                  <div className="space-y-2">
                    {chatMessages.map((m, idx) => (
                      <div key={m.id || idx} className="p-3 rounded-xl bg-white/[0.02] border border-white/[0.06] text-xs space-y-1">
                        <div className="flex items-center justify-between">
                          <span className="font-mono-tabular uppercase text-[10px] text-[#14B8A6]">{m.role}</span>
                          <span className="text-[10px] font-mono-tabular text-[#64748B]">
                            {m.created_at ? new Date(m.created_at).toLocaleString() : ''}
                          </span>
                        </div>
                        <p className="text-[#E2E8F0]">{m.content}</p>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            )}
          </div>
        </section>
      )}

      {/* G. SCOPE REPORT */}
      {activeSection === 'report' && (
        <section className="glass-panel rounded-2xl p-6 space-y-5">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
            <div>
              <h3 className="text-base font-bold text-white flex items-center gap-2">
                <FileText className="w-4 h-4 text-[#10B981]" /> Structured Scope Report
              </h3>
              <p className="text-xs text-[#94A3B8] mt-0.5">
                Complete saved Scope Agent deliverable with version history and ReportLab PDF export.
              </p>
            </div>

            <div className="flex items-center gap-2 flex-wrap">
              {scopeHistory.length > 0 && (
                <select
                  value={viewedScope?.scopeReportId || ''}
                  onChange={(e) => setSelectedReportId(e.target.value)}
                  className="text-xs px-3 py-1.5 rounded-xl bg-[#111722] border border-white/[0.12] text-white"
                >
                  {scopeHistory.map((h) => (
                    <option key={h.scope_report_id} value={h.scope_report_id}>
                      v{h.scope_version} — {h.scope_status}
                    </option>
                  ))}
                </select>
              )}
              {viewedScope?.scopeReportId && (
                <button
                  onClick={() => handleDownloadScopePdf(viewedScope.scopeReportId)}
                  disabled={pdfDownloading}
                  className="flex items-center gap-1.5 px-3.5 py-1.5 rounded-xl bg-[#10B981]/15 border border-[#10B981]/40 text-[#6EE7B7] hover:bg-[#10B981]/25 text-xs font-semibold disabled:opacity-50"
                >
                  <Download className="w-3.5 h-3.5" />
                  {pdfDownloading ? 'Downloading PDF...' : 'Download Scope PDF'}
                </button>
              )}
            </div>
          </div>

          {pdfMessage && <p className="text-xs text-[#6EE7B7]">{pdfMessage}</p>}

          {!viewedScope ? (
            <p className="text-sm text-[#94A3B8]">No Scope Report available for this project yet.</p>
          ) : (
            <div className="space-y-4 text-xs">
              <div className="p-4 rounded-xl bg-white/[0.03] border border-white/[0.06] space-y-1.5">
                <span className="text-[10px] font-mono-tabular uppercase text-[#38BDF8]">Project Overview</span>
                <p className="text-sm text-[#E2E8F0] leading-relaxed">{viewedScope.overview}</p>
              </div>

              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                <div className="p-4 rounded-xl bg-white/[0.03] border border-white/[0.06] space-y-2">
                  <span className="text-[10px] font-mono-tabular uppercase text-[#10B981]">Functional Requirements</span>
                  <ul className="space-y-1 text-[#CBD5E1]">
                    {(viewedScope.functionalRequirements || []).map((r, i) => <li key={i}>• {r}</li>)}
                  </ul>
                </div>
                <div className="p-4 rounded-xl bg-white/[0.03] border border-white/[0.06] space-y-2">
                  <span className="text-[10px] font-mono-tabular uppercase text-[#38BDF8]">Non-Functional Requirements</span>
                  <ul className="space-y-1 text-[#CBD5E1]">
                    {(viewedScope.nonFunctionalRequirements || []).map((r, i) => <li key={i}>• {r}</li>)}
                  </ul>
                </div>
              </div>

              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                <div className="p-4 rounded-xl bg-white/[0.03] border border-white/[0.06] space-y-2">
                  <span className="text-[10px] font-mono-tabular uppercase text-[#14B8A6]">Expected Deliverables</span>
                  <ul className="space-y-1 text-[#CBD5E1]">
                    {(viewedScope.deliverables || []).map((d, i) => <li key={i}>• {d}</li>)}
                  </ul>
                </div>
                <div className="p-4 rounded-xl bg-white/[0.03] border border-white/[0.06] space-y-2">
                  <span className="text-[10px] font-mono-tabular uppercase text-[#F59E0B]">Success Criteria</span>
                  <ul className="space-y-1 text-[#CBD5E1]">
                    {(viewedScope.successCriteria || []).map((s, i) => <li key={i}>• {s}</li>)}
                  </ul>
                </div>
              </div>
            </div>
          )}
        </section>
      )}
    </div>
  );
};
