import React, { useState, useEffect, useMemo } from 'react';
import { useApp } from '../../../context/AppContext';
import { documentationApi } from '../../../services/api';
import { Badge } from '../../common/Badge';
import { CapabilityInputForm } from './CapabilityInputForm';
import { DocumentEditorPreview } from './DocumentEditorPreview';
import { DocumentationTokenSummary } from './DocumentationTokenSummary';
import {
  FileCheck2,
  BookOpen,
  GitBranch,
  BarChart3,
  History,
  AlertTriangle,
  CheckCircle2,
  FolderGit2
} from 'lucide-react';

const CAPABILITIES = [
  {
    id: 'synopsis',
    label: 'Synopsis Generator',
    description: 'Abstract, problem statement, objectives, scope, risks, and expected outcomes.',
    icon: BookOpen
  },
  {
    id: 'methodology',
    label: 'Methodology Generator',
    description: 'System approach, SDLC paradigm, architecture, modules, testing & evaluation.',
    icon: GitBranch
  },
  {
    id: 'progress',
    label: 'Progress Report Generator',
    description: 'DB-verified task/milestone metrics paired with grounded progress & risk narrative.',
    icon: BarChart3
  }
];

const DEFAULT_FORMS = {
  synopsis: {
    academic_style: 'Formal Academic',
    detail_level: 'standard',
    department_or_institution: '',
    mentor_or_guide_name: '',
    target_beneficiaries: '',
    problem_statement_override: '',
    objectives_override: '',
    proposed_methodology_summary: '',
    expected_outcomes_notes: '',
    custom_instructions: ''
  },
  methodology: {
    academic_style: 'IEEE Technical',
    detail_level: 'standard',
    research_or_sdlc_model: 'Agile Iterative',
    architecture_pattern: '',
    data_collection_notes: '',
    evaluation_metrics: '',
    testing_approaches: '',
    custom_instructions: ''
  },
  progress: {
    academic_style: 'Capstone Submission',
    detail_level: 'standard',
    reporting_period_label: '',
    reporting_start_date: '',
    reporting_end_date: '',
    student_accomplishments_notes: '',
    blockers_and_challenges: '',
    mentor_feedback_addressed: '',
    next_period_goals: '',
    include_task_breakdown_table: true,
    custom_instructions: ''
  }
};

export const DocumentationAgentWorkspace = () => {
  const {
    project,
    studentProjects = [],
    switchProject,
    documentationDocs = [],
    documentationTokenUsage,
    refreshDocumentationData,
    setActiveStudentView
  } = useApp();

  const [activeCapability, setActiveCapability] = useState('synopsis');
  const [healthInfo, setHealthInfo] = useState(null);
  const [projectContext, setProjectContext] = useState(null);
  const [contextLoading, setContextLoading] = useState(false);
  const [contextError, setContextError] = useState('');

  const [forms, setForms] = useState(DEFAULT_FORMS);
  const [selectedDocId, setSelectedDocId] = useState('');
  const [generating, setGenerating] = useState(false);
  const [savingEdits, setSavingEdits] = useState(false);
  const [regeneratingSectionKey, setRegeneratingSectionKey] = useState('');
  const [retryingIncomplete, setRetryingIncomplete] = useState(false);
  const [downloadingPdf, setDownloadingPdf] = useState(false);
  const [errorMsg, setErrorMsg] = useState('');
  const [successMsg, setSuccessMsg] = useState('');

  useEffect(() => {
    documentationApi
      .getHealth()
      .then((res) => setHealthInfo(res))
      .catch(() => setHealthInfo(null));
  }, []);

  const loadProjectContext = async (targetProjectId, isCancelled = () => false) => {
    setErrorMsg('');
    setContextError('');
    setProjectContext(null);

    if (!targetProjectId) {
      return;
    }

    setContextLoading(true);
    try {
      const res = await documentationApi.getContext(targetProjectId);
      if (isCancelled()) return;
      if (res?.success && res?.data) {
        setProjectContext(res.data);
      } else {
        const msg = res?.error || 'Failed to load project documentation context.';
        setContextError(msg);
        setErrorMsg(msg);
      }
    } catch (err) {
      if (!isCancelled()) {
        const msg = err.message || 'Failed to load project documentation context.';
        setContextError(msg);
        setErrorMsg(msg);
      }
    } finally {
      if (!isCancelled()) setContextLoading(false);
    }
  };

  useEffect(() => {
    setSuccessMsg('');
    setSelectedDocId('');

    if (!project?.id) {
      setProjectContext(null);
      setContextError('');
      setErrorMsg('');
      return;
    }

    let cancelled = false;
    loadProjectContext(project.id, () => cancelled);
    refreshDocumentationData(project.id);

    return () => {
      cancelled = true;
    };
  }, [project?.id]); // eslint-disable-line react-hooks/exhaustive-deps

  const capabilityVersions = useMemo(
    () => documentationDocs.filter((d) => d.capability === activeCapability),
    [documentationDocs, activeCapability]
  );

  const activeDocument = useMemo(() => {
    if (selectedDocId) {
      const found = capabilityVersions.find((d) => d.doc_id === selectedDocId);
      if (found) return found;
    }
    return capabilityVersions[0] || null;
  }, [capabilityVersions, selectedDocId]);

  const handleFormChange = (updater) => {
    setForms((prev) => ({
      ...prev,
      [activeCapability]:
        typeof updater === 'function' ? updater(prev[activeCapability]) : updater
    }));
  };

  const handleGenerate = async (e) => {
    e.preventDefault();
    if (!project?.id) return;

    setGenerating(true);
    setErrorMsg('');
    setSuccessMsg('');

    try {
      const raw = forms[activeCapability] || {};
      const payloadInputs = { ...raw };
      if (activeCapability === 'synopsis' && typeof payloadInputs.objectives_override === 'string') {
        payloadInputs.objectives_override = payloadInputs.objectives_override
          .split('\n')
          .map((s) => s.trim())
          .filter(Boolean);
      }

      const res = await documentationApi.generate({
        projectId: project.id,
        capability: activeCapability,
        inputs: payloadInputs
      });

      if (!res?.success || !res?.data) {
        throw new Error(res?.error || 'Documentation generation failed.');
      }

      await refreshDocumentationData(project.id);
      setSelectedDocId(res.data.doc_id);
      setSuccessMsg(
        `Generated ${activeCapability} v${res.data.version} using ${res.data.llm_metadata?.model || 'Groq'} (${res.data.llm_metadata?.total_tokens ?? 0} tokens)${res.data.status === 'incomplete' ? ' — saved partially; retry missing sections anytime' : ''}.`
      );
    } catch (err) {
      setErrorMsg(err.message || 'Failed to generate documentation.');
    } finally {
      setGenerating(false);
    }
  };

  const handleSaveEdits = async ({ title, sections }) => {
    if (!activeDocument?.doc_id || !project?.id) return false;
    setSavingEdits(true);
    setErrorMsg('');
    setSuccessMsg('');
    try {
      const res = await documentationApi.updateDocument(activeDocument.doc_id, {
        title,
        sections,
        status: 'edited'
      });
      if (!res?.success || !res?.data) {
        throw new Error(res?.error || 'Failed to save edits.');
      }
      await refreshDocumentationData(project.id);
      setSelectedDocId(res.data.doc_id);
      setSuccessMsg(
        `Saved edits as new version v${res.data.version} (previous v${activeDocument.version} preserved) and updated saved PDF.`
      );
      return true;
    } catch (err) {
      setErrorMsg(err.message || 'Failed to save document edits.');
      return false;
    } finally {
      setSavingEdits(false);
    }
  };

  const handleRegenerateSection = async (sectionKey, instruction = '') => {
    if (!activeDocument?.doc_id || !project?.id) return false;
    setRegeneratingSectionKey(sectionKey);
    setErrorMsg('');
    setSuccessMsg('');
    try {
      const res = await documentationApi.regenerateSection(activeDocument.doc_id, {
        sectionKey,
        instruction
      });
      if (!res?.success || !res?.data) {
        throw new Error(res?.error || 'Failed to regenerate section.');
      }
      await refreshDocumentationData(project.id);
      setSelectedDocId(res.data.doc_id);
      setSuccessMsg(
        `Regenerated "${sectionKey.replace(/_/g, ' ')}" as new version v${res.data.version} (${res.data.llm_metadata?.total_tokens ?? 0} tokens).`
      );
      return true;
    } catch (err) {
      setErrorMsg(err.message || 'Failed to regenerate section.');
      return false;
    } finally {
      setRegeneratingSectionKey('');
    }
  };

  const handleRetryIncomplete = async (docToRetry) => {
    if (!docToRetry?.doc_id || !project?.id) return;
    setRetryingIncomplete(true);
    setErrorMsg('');
    setSuccessMsg('');
    try {
      const res = await documentationApi.retryIncomplete(docToRetry.doc_id);
      if (!res?.success || !res?.data) {
        throw new Error(res?.error || 'Failed to retry failed sections.');
      }
      await refreshDocumentationData(project.id);
      setSelectedDocId(res.data.doc_id);
      setSuccessMsg(
        `Completed retry for v${res.data.version} (${res.data.status}) using ${res.data.llm_metadata?.total_tokens ?? 0} tokens.`
      );
    } catch (err) {
      setErrorMsg(err.message || 'Failed to retry incomplete sections.');
    } finally {
      setRetryingIncomplete(false);
    }
  };

  const handleDownloadPdf = async (docToDownload) => {
    if (!docToDownload?.doc_id) return;
    setDownloadingPdf(true);
    setErrorMsg('');
    try {
      const fallback = `${project?.title || 'Project'}_${docToDownload.capability}_v${docToDownload.version || 1}.pdf`;
      const res = await documentationApi.downloadPdf(docToDownload.doc_id, fallback);
      setSuccessMsg(`Downloaded ${res?.filename || fallback}.`);
    } catch (err) {
      setErrorMsg(err.message || 'Failed to download PDF.');
    } finally {
      setDownloadingPdf(false);
    }
  };

  if (!project?.id) {
    return (
      <div className="glass-panel rounded-2xl p-8 text-center space-y-4 border-white/[0.08]">
        <FileCheck2 className="w-10 h-10 text-[#00F2FE] mx-auto" />
        <h3 className="text-lg font-bold text-white">No Project Selected</h3>
        <p className="text-sm text-[#94A3B8] max-w-md mx-auto">
          Select or create a project first to run the Documentation Generation Agent for Project Synopsis, Project Methodology, and Progress Reports.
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

  const llmConfigured = healthInfo?.groq_configured ?? healthInfo?.llm_configured;

  return (
    <div className="space-y-5">
      {/* Unified Agent Header */}
      <div className="glass-panel rounded-2xl p-5 border-white/[0.08] flex flex-col lg:flex-row lg:items-center justify-between gap-4">
        <div className="space-y-1">
          <div className="flex items-center gap-2 flex-wrap">
            <FileCheck2 className="w-5 h-5 text-[#00F2FE]" />
            <h2 className="text-lg font-bold text-white">Documentation Generation Agent</h2>
            <Badge variant="cyan" size="xs">
              Shared Groq Pipeline
            </Badge>
            {healthInfo && (
              <Badge variant={llmConfigured ? 'emerald' : 'amber'} size="xs">
                {llmConfigured ? `${healthInfo.model} Ready` : 'GROQ_API_KEY Not Set'}
              </Badge>
            )}
          </div>
          <p className="text-xs text-[#94A3B8]">
            Unified documentation agent generating Synopsis, Methodology, and DB-verified Progress Reports grounded in MongoDB records, Progress Tracking, and Risk Assessments.
          </p>
        </div>

        {studentProjects.length > 0 && (
          <div className="flex items-center gap-2 shrink-0">
            <FolderGit2 className="w-4 h-4 text-[#38BDF8]" />
            <select
              aria-label="Documentation active project"
              value={project.id}
              onChange={(e) => switchProject(e.target.value)}
              className="text-xs px-3 py-1.5 rounded-lg bg-[#0B0D12] text-white border border-white/[0.12] focus:outline-none focus:border-[#00F2FE]"
            >
              {studentProjects.map((p) => (
                <option key={p.project_id} value={p.project_id}>
                  {p.project_title}
                </option>
              ))}
            </select>
          </div>
        )}
      </div>

      {/* Three Capability Options inside ONE Agent Workspace */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
        {CAPABILITIES.map((cap) => {
          const Icon = cap.icon;
          const isActive = activeCapability === cap.id;
          const count = documentationDocs.filter((d) => d.capability === cap.id).length;
          return (
            <button
              key={cap.id}
              type="button"
              onClick={() => {
                setActiveCapability(cap.id);
                setSelectedDocId('');
                setErrorMsg('');
                setSuccessMsg('');
              }}
              className={`text-left p-4 rounded-2xl border transition-all space-y-1.5 ${
                isActive
                  ? 'bg-[#00F2FE]/10 border-[#00F2FE]/45 shadow-sm'
                  : 'glass-panel border-white/[0.08] hover:border-white/[0.18]'
              }`}
            >
              <div className="flex items-center justify-between gap-2">
                <span className="flex items-center gap-2 text-xs font-bold text-white">
                  <Icon className={`w-4 h-4 ${isActive ? 'text-[#00F2FE]' : 'text-[#94A3B8]'}`} />
                  {cap.label}
                </span>
                <Badge variant={isActive ? 'cyan' : 'slate'} size="xs">
                  {count} {count === 1 ? 'version' : 'versions'}
                </Badge>
              </div>
              <p className="text-[11px] text-[#94A3B8] leading-relaxed">{cap.description}</p>
            </button>
          );
        })}
      </div>

      {errorMsg && (
        <div className="p-3 rounded-xl bg-[#F43F5E]/10 border border-[#F43F5E]/30 text-xs text-[#FDA4AF] flex items-center gap-2">
          <AlertTriangle className="w-4 h-4 shrink-0" />
          <span>{errorMsg}</span>
        </div>
      )}

      {successMsg && (
        <div className="p-3 rounded-xl bg-[#10B981]/10 border border-[#10B981]/30 text-xs text-[#6EE7B7] flex items-center gap-2">
          <CheckCircle2 className="w-4 h-4 shrink-0" />
          <span>{successMsg}</span>
        </div>
      )}

      {/* Main Split Workspace: Input + History + Tokens | Structured Preview */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5 items-start">
        <div className="lg:col-span-5 space-y-4">
          <CapabilityInputForm
            capability={activeCapability}
            projectContext={projectContext}
            contextLoading={contextLoading}
            contextError={contextError}
            onRetryContext={() => {
              if (project?.id) {
                loadProjectContext(project.id);
                refreshDocumentationData(project.id);
              }
            }}
            formState={forms[activeCapability]}
            onChange={handleFormChange}
            onSubmit={handleGenerate}
            generating={generating}
            llmConfigured={llmConfigured}
          />

          {/* Version History for Active Capability */}
          <div className="glass-panel rounded-2xl p-4 border-white/[0.08] space-y-3">
            <div className="flex items-center justify-between">
              <span className="text-xs font-semibold text-white flex items-center gap-1.5">
                <History className="w-3.5 h-3.5 text-[#38BDF8]" />
                Version History ({capabilityVersions.length})
              </span>
              <span className="text-[10px] font-mono-tabular text-[#94A3B8] uppercase">
                {activeCapability}
              </span>
            </div>

            {capabilityVersions.length === 0 ? (
              <p className="text-xs text-[#64748B]">
                No versions generated for {activeCapability} yet.
              </p>
            ) : (
              <div className="space-y-1.5 max-h-56 overflow-y-auto pr-1">
                {capabilityVersions.map((verDoc) => {
                  const isSelected = activeDocument?.doc_id === verDoc.doc_id;
                  return (
                    <button
                      key={verDoc.doc_id}
                      type="button"
                      onClick={() => setSelectedDocId(verDoc.doc_id)}
                      className={`w-full text-left p-2.5 rounded-xl border text-xs transition-all flex items-center justify-between gap-2 ${
                        isSelected
                          ? 'bg-[#00F2FE]/10 border-[#00F2FE]/45 text-white'
                          : 'bg-white/[0.02] border-white/[0.06] text-[#CBD5E1] hover:bg-white/[0.05]'
                      }`}
                    >
                      <div className="min-w-0">
                        <div className="flex items-center gap-1.5 flex-wrap">
                          <span className="font-mono-tabular font-bold text-[#00F2FE]">
                            v{verDoc.version}
                          </span>
                          <span className="truncate font-medium">{verDoc.title}</span>
                          {verDoc.status && verDoc.status !== 'generated' && (
                            <Badge variant={verDoc.status === 'edited' || verDoc.status === 'incomplete' ? 'amber' : 'teal'} size="xs">
                              {verDoc.status}
                            </Badge>
                          )}
                        </div>
                        <span className="text-[10px] font-mono-tabular text-[#64748B] block">
                          {verDoc.created_at ? new Date(verDoc.created_at).toLocaleString() : ''}
                          {verDoc.library_document_id ? ' • PDF Saved' : ''}
                        </span>
                      </div>
                      <span className="text-[10px] font-mono-tabular text-[#94A3B8] shrink-0">
                        {verDoc.llm_metadata?.total_tokens ?? 0} tok
                      </span>
                    </button>
                  );
                })}
              </div>
            )}
          </div>

          <DocumentationTokenSummary
            activeDocument={activeDocument}
            tokenUsage={documentationTokenUsage}
          />
        </div>

        <div className="lg:col-span-7">
          <DocumentEditorPreview
            document={activeDocument}
            onSaveEdits={handleSaveEdits}
            savingEdits={savingEdits}
            onRegenerateSection={handleRegenerateSection}
            regeneratingSectionKey={regeneratingSectionKey}
            onRetryIncomplete={handleRetryIncomplete}
            retryingIncomplete={retryingIncomplete}
            onDownloadPdf={handleDownloadPdf}
            downloadingPdf={downloadingPdf}
          />
        </div>
      </div>
    </div>
  );
};
