import React, { useState, useEffect } from 'react';
import { useApp } from '../../context/AppContext';
import { api } from '../../services/api';
import {
  Bot,
  CheckCircle2,
  FileText,
  MessageSquare,
  Send,
  Sparkles,
  Target,
  TriangleAlert,
  HelpCircle,
  TrendingUp,
  AlertCircle,
  RotateCcw,
  ChevronDown,
  ChevronUp,
  History,
  Layers,
  ShieldAlert,
  ArrowRight,
  Database,
  Clock,
  Check,
  FolderGit2,
  ListChecks,
  Boxes,
  ShieldCheck,
  CheckCircle,
  Zap,
  Download,
  Eye,
  X
} from 'lucide-react';
import { Badge } from '../common/Badge';
import {
  ACADEMIC_LEVELS,
  DOMAINS,
  TEAM_SIZE_OPTIONS,
  DURATION_OPTIONS,
  AVAILABILITY_OPTIONS,
  BUDGET_OPTIONS,
  RESOURCE_OPTIONS,
  CONSTRAINT_OPTIONS
} from '../../data/projectOptions';

const agentStages = [
  'Feasibility Analysis Agent',
  'Scope Definition Agent',
  'Technology Stack Agent',
  'Milestone Planning Agent',
  'Project Roadmap Agent'
];

const agentPipelineMetadata = [
  { id: 'feasibility_analysis', name: 'Feasibility Analysis Agent', number: 1, isAvailable: true },
  { id: 'scope_definition', name: 'Scope Definition Agent', number: 2, isAvailable: true },
  { id: 'tech_stack_recommendation', name: 'Technology Stack Agent', number: 3, isAvailable: false },
  { id: 'milestone_timeline_planning', name: 'Milestone Planning Agent', number: 4, isAvailable: true },
  { id: 'roadmap_generation', name: 'Project Roadmap Agent', number: 5, isAvailable: false }
];

export const ProjectBlueprint = () => {
  const {
    project,
    studentProjects = [],
    switchProject,
    studentProfile,
    saveStudentProfile,
    projectBlueprint,
    blueprintGenerating,
    generateProjectBlueprint,
    feasibilityHistory,
    loadFeasibilityHistory,
    activeWorkflow,
    scopeHistory,
    loadScopeHistory,
    scopeInteractions,
    checkScopeQuery,
    submitWorkflowClarifications,
    confirmWorkflow,
    retryWorkflow,
    resumeWorkflow,
    mentorMessages,
    sendMentorMessage,
    generatedReports,
    generateProjectReport,
    setActiveStudentView
  } = useApp();

  // Primary Input States
  const [projectTitle, setProjectTitle] = useState(projectBlueprint?.projectTitle || project?.title || '');
  const [idea, setIdea] = useState(projectBlueprint?.idea || project?.description || '');
  const [domain, setDomain] = useState(project?.domain || 'Cybersecurity & Information Assurance');
  const [customDomain, setCustomDomain] = useState('');
  const [skillsText, setSkillsText] = useState((studentProfile?.skills || []).join(', '));
  const [academicLevel, setAcademicLevel] = useState(studentProfile?.academicLevel || 'Undergraduate');
  const [customAcademicLevel, setCustomAcademicLevel] = useState('');

  // Scope & Clarification States
  const [clarificationInputs, setClarificationInputs] = useState({});
  const [selectedScopeReport, setSelectedScopeReport] = useState(null);
  const [showScopeHistory, setShowScopeHistory] = useState(false);
  const [scopeQuestion, setScopeQuestion] = useState('');
  const [scopeChecking, setScopeChecking] = useState(false);
  const [scopeCheckError, setScopeCheckError] = useState('');

  // Report Generation & Full Report Viewer Modal
  const [reportGeneratingType, setReportGeneratingType] = useState(null);
  const [pdfDownloadingKey, setPdfDownloadingKey] = useState(null);
  const [viewingReportModal, setViewingReportModal] = useState(null);

  // Advanced / Optional Parameters
  const [showAdvanced, setShowAdvanced] = useState(false);
  const [teamSize, setTeamSize] = useState(project?.team?.length || 1);
  const [durationWeeks, setDurationWeeks] = useState(12);
  const [availableHours, setAvailableHours] = useState(15);
  const [budget, setBudget] = useState('Zero Budget / Free Tier Only');
  const [preferredTech, setPreferredTech] = useState('');
  const [selectedResources, setSelectedResources] = useState([
    'Free Cloud Tiers (AWS/GCP/Vercel)',
    'Open-Source Datasets (Kaggle/HuggingFace)'
  ]);
  const [customResource, setCustomResource] = useState('');
  const [selectedConstraints, setSelectedConstraints] = useState([
    'Strict Semester Deadlines'
  ]);
  const [customConstraint, setCustomConstraint] = useState('');

  // UI States
  const [activeStage, setActiveStage] = useState(null);
  const [error, setError] = useState('');
  const [latestAnalysisFailed, setLatestAnalysisFailed] = useState(false);
  const [showHistory, setShowHistory] = useState(false);
  const [selectedHistoryReport, setSelectedHistoryReport] = useState(null);
  const [elapsedSeconds, setElapsedSeconds] = useState(0);

  // Live Timer during analysis
  useEffect(() => {
    let timer;
    if (blueprintGenerating) {
      setElapsedSeconds(0);
      timer = setInterval(() => {
        setElapsedSeconds((prev) => prev + 1);
      }, 1000);
    } else {
      setElapsedSeconds(0);
    }
    return () => {
      if (timer) clearInterval(timer);
    };
  }, [blueprintGenerating]);

  const getPhaseDescription = (seconds) => {
    if (seconds < 6) return 'Connecting to Gemini 3.1 Flash-Lite & validating inputs...';
    if (seconds < 16) return 'Synthesizing technical viability, constraints & skill gaps...';
    if (seconds < 30) return 'Evaluating academic timeline, budget & resource dependencies...';
    return 'Finalizing structured verdict and recording to MongoDB Atlas...';
  };

  // Context-Aware Re-analysis & Clarification States
  const [clarificationAnswers, setClarificationAnswers] = useState({});
  const [isReanalysis, setIsReanalysis] = useState(false);
  const [previousReportId, setPreviousReportId] = useState(null);
  const [statementAdopted, setStatementAdopted] = useState(false);

  // Sync inputs strictly when active project or blueprint changes
  useEffect(() => {
    setProjectTitle(projectBlueprint?.projectTitle || project?.title || '');
    setIdea(projectBlueprint?.idea || project?.description || '');
    setPreviousReportId(projectBlueprint?.reportId || null);
    setSelectedHistoryReport(null);
    setSelectedScopeReport(null);
  }, [project?.id, projectBlueprint?.reportId]);

  useEffect(() => {
    if (studentProfile?.skills) {
      setSkillsText(studentProfile.skills.join(', '));
    }
  }, [studentProfile?.skills]);

  const handleAdoptRecommendedStatement = (refinedText) => {
    if (!refinedText) return;
    setIdea(refinedText);
    setIsReanalysis(true);
    setPreviousReportId(activeReport?.reportId || projectBlueprint?.reportId || null);
    setStatementAdopted(true);
    const inputEl = document.getElementById('project-idea-input');
    if (inputEl) {
      inputEl.focus();
      inputEl.scrollIntoView({ behavior: 'smooth', block: 'center' });
    }
  };

  const handleGenerate = async (event) => {
    if (event) event.preventDefault();
    setError('');
    setLatestAnalysisFailed(false);

    if (!idea.trim()) {
      setError('Please provide a project problem statement or rough idea.');
      return;
    }

    if (!projectTitle.trim()) {
      setError('Please enter a project title.');
      return;
    }

    const parsedSkills = skillsText
      .split(',')
      .map((s) => s.trim())
      .filter(Boolean);

    const effectiveDomain = (domain === 'Other' && customDomain.trim()) ? customDomain.trim() : domain.trim();
    const effectiveAcademicLevel = (academicLevel === 'Other' && customAcademicLevel.trim()) ? customAcademicLevel.trim() : academicLevel;

    const allResources = [
      ...selectedResources.filter((r) => r !== 'Other'),
      ...(customResource.trim() ? customResource.split(',').map((s) => s.trim()).filter(Boolean) : [])
    ];

    const allConstraints = [
      ...selectedConstraints.filter((c) => c !== 'Other'),
      ...(customConstraint.trim() ? customConstraint.split(',').map((s) => s.trim()).filter(Boolean) : [])
    ];

    const updatedProfile = {
      ...studentProfile,
      academicLevel: effectiveAcademicLevel,
      skills: parsedSkills
    };
    saveStudentProfile(updatedProfile);

    setActiveStage(0);

    const extraOptions = {
      projectTitle: projectTitle.trim(),
      domain: effectiveDomain,
      academicLevel: effectiveAcademicLevel,
      budget,
      teamSize: Number(teamSize) || 1,
      durationWeeks: Number(durationWeeks) || 12,
      availableHoursPerWeek: Number(availableHours) || 15,
      preferredTechnologies: preferredTech.split(',').map((s) => s.trim()).filter(Boolean),
      availableResources: allResources,
      constraints: allConstraints,
      previousReportId: previousReportId || activeReport?.reportId || projectBlueprint?.reportId || null,
      isReanalysis: isReanalysis || Boolean(activeReport?.reportId || projectBlueprint?.reportId),
      clarificationAnswers: clarificationAnswers,
      revisedProblemStatement: statementAdopted ? idea.trim() : null
    };

    try {
      await generateProjectBlueprint(idea, updatedProfile, extraOptions);
      setActiveStage(1); // Feasibility Analysis Agent complete
      setSelectedHistoryReport(null);
      setLatestAnalysisFailed(false);
      setStatementAdopted(false);
      setClarificationAnswers({});
      setIsReanalysis(false);
    } catch (generationError) {
      console.error("Blueprint generation error:", generationError);
      setError(generationError.message || 'Analysis failed. Please check backend connection.');
      setActiveStage(null);
      setLatestAnalysisFailed(true);
    }
  };

  const handleMentorMessage = async (event) => {
    event.preventDefault();
    const inputEl = event.target.elements.mentorInput;
    const msg = inputEl?.value?.trim();
    if (!msg) return;
    setError('');
    try {
      await sendMentorMessage(msg);
      inputEl.value = '';
    } catch (messageError) {
      setError(messageError.message);
    }
  };

  const handleGenerateDocReport = async (type) => {
    setError('');
    setReportGeneratingType(type);
    try {
      const doc = await generateProjectReport(type);
      if (doc) {
        setViewingReportModal({
          kind: type,
          title: doc.title,
          version: doc.version,
          createdAt: doc.created_at,
          reportId: doc.report_id,
          sections: doc.sections,
          metrics: doc.metrics
        });
      }
    } catch (reportError) {
      setError(reportError.message || `Failed to generate ${type} report.`);
    } finally {
      setReportGeneratingType(null);
    }
  };

  const handleDownloadPdf = async (reportType, reportId, fallbackFilename) => {
    if (!reportId) return;
    const key = `${reportType}_${reportId}`;
    setPdfDownloadingKey(key);
    setError('');
    try {
      await api.downloadReportPdf(reportType, reportId, fallbackFilename);
    } catch (err) {
      setError(err.message || 'Failed to download PDF report.');
    } finally {
      setPdfDownloadingKey(null);
    }
  };

  const handleScopeCheckSubmit = async (e) => {
    e.preventDefault();
    if (!scopeQuestion.trim()) return;
    setScopeCheckError('');
    setScopeChecking(true);
    try {
      await checkScopeQuery(scopeQuestion.trim(), 'chat');
      setScopeQuestion('');
    } catch (err) {
      setScopeCheckError(err.message || 'Scope classification request failed.');
    } finally {
      setScopeChecking(false);
    }
  };

  // Determine active displayed feasibility report
  const activeReport = selectedHistoryReport
    ? {
        score: selectedHistoryReport.feasibility_score,
        verdict: selectedHistoryReport.verdict,
        reportVersion: selectedHistoryReport.report_version || 1,
        previousReportId: selectedHistoryReport.previous_report_id || null,
        isReanalysis: Boolean(selectedHistoryReport.is_reanalysis),
        resolvedConcerns: selectedHistoryReport.feasibility_report?.resolved_concerns || [],
        remainingConcerns: selectedHistoryReport.feasibility_report?.remaining_concerns || [],
        newConcerns: selectedHistoryReport.feasibility_report?.new_concerns || [],
        categoryScores: selectedHistoryReport.feasibility_report?.category_scores || {},
        categoryExplanations: selectedHistoryReport.feasibility_report?.category_explanations || {},
        refinedProblemStatement: selectedHistoryReport.feasibility_report?.refined_problem_statement,
        strengths: selectedHistoryReport.feasibility_report?.strengths || [],
        concerns: selectedHistoryReport.feasibility_report?.concerns || [],
        suggestedChanges: selectedHistoryReport.feasibility_report?.suggested_changes || [],
        clarifyingQuestions: selectedHistoryReport.feasibility_report?.clarifying_questions || [],
        skillGaps: selectedHistoryReport.feasibility_report?.skill_gaps || [],
        learningRequirements: selectedHistoryReport.feasibility_report?.learning_requirements || [],
        criticalBlockers: selectedHistoryReport.feasibility_report?.critical_blockers || [],
        missingInformation: selectedHistoryReport.feasibility_report?.missing_information || [],
        assumptions: selectedHistoryReport.feasibility_report?.assumptions || [],
        schemaVersion: selectedHistoryReport.feasibility_report?.schema_version || "1.0",
        isHistoryItem: true,
        reportId: selectedHistoryReport.report_id,
        createdAt: selectedHistoryReport.created_at
      }
    : projectBlueprint?.feasibility
    ? {
        ...projectBlueprint.feasibility,
        reportVersion: projectBlueprint.feasibility.reportVersion || projectBlueprint.reportVersion || 1,
        previousReportId: projectBlueprint.feasibility.previousReportId || projectBlueprint.previousReportId || null,
        isReanalysis: Boolean(projectBlueprint.feasibility.isReanalysis ?? projectBlueprint.isReanalysis),
        resolvedConcerns: projectBlueprint.feasibility.resolvedConcerns || [],
        remainingConcerns: projectBlueprint.feasibility.remainingConcerns || [],
        newConcerns: projectBlueprint.feasibility.newConcerns || [],
        reportId: projectBlueprint.reportId,
        createdAt: projectBlueprint.generatedAt
      }
    : null;

  // Verdict configuration helpers
  const getVerdictBadge = (verdict) => {
    switch (verdict) {
      case 'feasible':
        return <Badge variant="emerald" size="sm">FEASIBLE (APPROVED TO PROCEED)</Badge>;
      case 'feasible_with_changes':
        return <Badge variant="amber" size="sm">FEASIBLE WITH CHANGES</Badge>;
      case 'not_feasible':
        return <Badge variant="coral" size="sm">NOT FEASIBLE (PIVOT RECOMMENDED)</Badge>;
      case 'too_vague':
        return <Badge variant="glacier" size="sm">TOO VAGUE (CLARIFICATION NEEDED)</Badge>;
      default:
        return <Badge variant="amber" size="sm">{verdict || 'EVALUATED'}</Badge>;
    }
  };

  const getScoreColor = (score) => {
    if (score === null || score === undefined) return 'text-[#94A3B8]';
    if (score >= 7.5) return 'text-emerald-400';
    if (score >= 5.0) return 'text-amber-400';
    return 'text-[#F43F5E]';
  };

  return (
    <div className="space-y-6">
      {/* Header Panel */}
      <div className="glass-panel rounded-2xl p-6 border-white/[0.08] space-y-5">
        <div className="flex flex-col sm:flex-row sm:items-start justify-between gap-3">
          <div>
            <div className="flex items-center gap-2">
              <Badge variant="amber" size="xs">MILESTONE 2: DYNAMIC FEASIBILITY AGENT</Badge>
              {projectBlueprint?.metadata?.execution_mode && (
                <span className="text-[10px] font-mono-tabular px-2 py-0.5 rounded bg-white/[0.04] text-[#94A3B8] border border-white/[0.08]">
                  Mode: {projectBlueprint.metadata.execution_mode.toUpperCase()}
                </span>
              )}
            </div>
            <h3 className="text-lg font-semibold text-[#F1F5F9] mt-2">
              Input-Driven AI Feasibility Evaluation & Project Blueprint
            </h3>
            <p className="text-xs text-[#94A3B8] mt-1 max-w-2xl leading-relaxed">
              Submit your project idea, technical skills, and semester timeline constraints. The Feasibility Analysis Agent evaluates technical viability, skill alignment, semester duration, and resources using the Gemini API and stores verified reports in MongoDB.
            </p>
          </div>
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => setShowHistory(!showHistory)}
              className="px-3 py-1.5 rounded-xl bg-white/[0.03] hover:bg-white/[0.06] border border-white/[0.08] text-xs text-[#CBD5E1] flex items-center gap-1.5 transition-all"
            >
              <History className="w-3.5 h-3.5 text-[#38BDF8]" />
              <span>MongoDB History ({feasibilityHistory.length})</span>
            </button>
            <Bot className="w-7 h-7 text-[#F59E0B]" strokeWidth={1.5} />
          </div>
        </div>

        {/* History Drawer if toggled */}
        {showHistory && (
          <div className="p-4 rounded-xl bg-[#0B0D12]/80 border border-white/[0.1] space-y-3">
            <div className="flex items-center justify-between text-xs">
              <span className="font-semibold text-[#F1F5F9] flex items-center gap-1.5">
                <Database className="w-3.5 h-3.5 text-emerald-400" />
                Previous Reports in MongoDB (Collection: feasibility_reports)
              </span>
              <button onClick={() => setShowHistory(false)} className="text-[#94A3B8] hover:text-white">Close</button>
            </div>
            {feasibilityHistory.length === 0 ? (
              <p className="text-xs text-[#94A3B8]">No previous reports found for this project in MongoDB yet.</p>
            ) : (
              <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 gap-2.5 max-h-48 overflow-y-auto pr-1">
                {feasibilityHistory.map((item) => (
                  <button
                    key={item.report_id}
                    onClick={() => {
                      setSelectedHistoryReport(item);
                      setShowHistory(false);
                    }}
                    className={`p-2.5 rounded-lg border text-left text-xs transition-all ${
                      (selectedHistoryReport?.report_id === item.report_id || projectBlueprint?.reportId === item.report_id)
                        ? 'bg-[#38BDF8]/15 border-[#38BDF8]/50 text-white'
                        : 'bg-white/[0.02] border-white/[0.06] text-[#CBD5E1] hover:bg-white/[0.05]'
                    }`}
                  >
                    <div className="flex items-center justify-between mb-1">
                      <div className="flex items-center gap-1.5">
                        <span className="font-mono-tabular text-[10px] text-[#38BDF8]">{item.report_id}</span>
                        <span className="text-[9px] font-mono-tabular px-1 py-0.2 rounded bg-white/[0.08] text-[#CBD5E1]">
                          v{item.report_version || 1}
                        </span>
                        {item.is_reanalysis && (
                          <span className="text-[9px] px-1 py-0.2 rounded bg-[#38BDF8]/20 text-[#38BDF8]">
                            rev
                          </span>
                        )}
                      </div>
                      <span className="font-bold text-emerald-400 font-mono-tabular">
                        {item.feasibility_score !== null ? `${item.feasibility_score}/10` : 'Vague'}
                      </span>
                    </div>
                    <p className="font-medium truncate text-[#F1F5F9] text-[11px]">{item.project_title}</p>
                    <div className="flex items-center justify-between text-[10px] text-[#94A3B8] mt-1">
                      <span>{item.verdict}</span>
                      <span>{new Date(item.created_at).toLocaleDateString()}</span>
                    </div>
                  </button>
                ))}
              </div>
            )}
          </div>
        )}

        {/* Project Switcher Bar */}
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 p-3 rounded-xl bg-white/[0.02] border border-white/[0.06]">
          <div className="flex items-center gap-2">
            <FolderGit2 className="w-4 h-4 text-[#38BDF8]" />
            <span className="text-xs font-medium text-[#CBD5E1]">Active Project:</span>
            <select
              value={project?.id || ''}
              onChange={(e) => {
                const val = e.target.value;
                if (val === '__new__') {
                  setProjectTitle('');
                  setIdea('');
                  setIsReanalysis(false);
                  setPreviousReportId(null);
                  setSelectedHistoryReport(null);
                } else {
                  switchProject(val);
                }
              }}
              className="text-xs px-2.5 py-1.5 rounded-lg bg-[#0B0D12] text-white border border-white/[0.12] focus:outline-none focus:border-[#38BDF8]"
            >
              {studentProjects.map((p) => (
                <option key={p.project_id} value={p.project_id}>
                  {p.project_title} ({p.project_id})
                </option>
              ))}
              <option value="__new__">+ Create New Capstone Project</option>
            </select>
          </div>
          <div className="flex items-center gap-2 text-xs text-[#94A3B8]">
            <span>MongoDB Atlas Projects: <strong className="text-white">{studentProjects.length}</strong></span>
          </div>
        </div>

        {/* Input Form */}
        <form onSubmit={handleGenerate} className="space-y-4">
          <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
            <label className="space-y-1.5">
              <span className="text-xs font-medium text-[#94A3B8]">Project Title *</span>
              <input
                value={projectTitle}
                onChange={(e) => setProjectTitle(e.target.value)}
                placeholder="e.g. AI-Based Phishing Website Detection"
                className="w-full text-xs px-3 py-2 rounded-lg glass-input text-white"
                required
              />
            </label>
            <label className="space-y-1.5">
              <span className="text-xs font-medium text-[#94A3B8]">Domain / Specialization *</span>
              <select
                value={DOMAINS.includes(domain) ? domain : 'Other'}
                onChange={(e) => {
                  const val = e.target.value;
                  setDomain(val);
                  if (val !== 'Other') setCustomDomain('');
                }}
                className="w-full text-xs px-3 py-2 rounded-lg bg-[#0B0D12] text-white border border-white/[0.12] focus:outline-none focus:border-[#38BDF8]"
              >
                {DOMAINS.map((d) => (
                  <option key={d} value={d} className="bg-[#0B0D12] text-white">
                    {d}
                  </option>
                ))}
              </select>
              {(domain === 'Other' || (!DOMAINS.includes(domain) && domain)) && (
                <input
                  type="text"
                  value={customDomain || (DOMAINS.includes(domain) ? '' : domain)}
                  onChange={(e) => {
                    setCustomDomain(e.target.value);
                    setDomain(e.target.value);
                  }}
                  placeholder="Specify custom project domain..."
                  className="w-full text-xs px-3 py-1.5 rounded-lg glass-input text-white mt-1 border-[#38BDF8]/40"
                />
              )}
            </label>
            <label className="space-y-1.5">
              <span className="text-xs font-medium text-[#94A3B8]">Academic Level *</span>
              <select
                value={ACADEMIC_LEVELS.includes(academicLevel) ? academicLevel : 'Other'}
                onChange={(e) => {
                  const val = e.target.value;
                  setAcademicLevel(val);
                  if (val !== 'Other') setCustomAcademicLevel('');
                }}
                className="w-full text-xs px-3 py-2 rounded-lg bg-[#0B0D12] text-white border border-white/[0.12] focus:outline-none focus:border-[#38BDF8]"
              >
                {ACADEMIC_LEVELS.map((lvl) => (
                  <option key={lvl} value={lvl} className="bg-[#0B0D12] text-white">
                    {lvl}
                  </option>
                ))}
              </select>
              {(academicLevel === 'Other' || (!ACADEMIC_LEVELS.includes(academicLevel) && academicLevel)) && (
                <input
                  type="text"
                  value={customAcademicLevel || (ACADEMIC_LEVELS.includes(academicLevel) ? '' : academicLevel)}
                  onChange={(e) => {
                    setCustomAcademicLevel(e.target.value);
                    setAcademicLevel(e.target.value);
                  }}
                  placeholder="Specify custom academic level..."
                  className="w-full text-xs px-3 py-1.5 rounded-lg glass-input text-white mt-1 border-[#38BDF8]/40"
                />
              )}
            </label>
          </div>

          <label className="block space-y-1.5">
            <span className="text-xs font-medium text-[#94A3B8]">Student Technical Skills (Comma separated) *</span>
            <input
              value={skillsText}
              onChange={(e) => setSkillsText(e.target.value)}
              placeholder="e.g. Python, Scikit-learn, React, Flask, MongoDB"
              className="w-full text-xs px-3 py-2 rounded-lg glass-input text-white"
            />
          </label>

          <label className="block space-y-1.5">
            <div className="flex items-center justify-between">
              <span className="text-xs font-medium text-[#94A3B8]">Rough Project Idea or Problem Statement *</span>
              {statementAdopted && (
                <span className="text-[10px] font-semibold text-emerald-400 bg-emerald-500/10 border border-emerald-500/30 px-2 py-0.5 rounded flex items-center gap-1">
                  <Check className="w-3 h-3" /> Recommended Statement Adopted
                </span>
              )}
            </div>
            <textarea
              id="project-idea-input"
              rows={3}
              value={idea}
              onChange={(e) => {
                setIdea(e.target.value);
                if (statementAdopted) setStatementAdopted(false);
              }}
              placeholder="Describe what you plan to build, intended users, data source, and expected outcomes..."
              className="w-full text-xs px-3 py-2 rounded-lg glass-input resize-none text-white leading-relaxed"
            />
          </label>

          {/* Toggle for Advanced Parameters */}
          <button
            type="button"
            onClick={() => setShowAdvanced(!showAdvanced)}
            className="flex items-center gap-1.5 text-xs text-[#38BDF8] hover:text-[#00F2FE] transition-colors font-medium"
          >
            {showAdvanced ? <ChevronUp className="w-3.5 h-3.5" /> : <ChevronDown className="w-3.5 h-3.5" />}
            <span>{showAdvanced ? 'Hide Team & Constraint Parameters' : 'Configure Team Size, Duration, Resources & Constraints (Optional)'}</span>
          </button>

          {showAdvanced && (
            <div className="p-4 rounded-xl bg-white/[0.02] border border-white/[0.06] space-y-4">
              <div className="grid grid-cols-1 sm:grid-cols-4 gap-3">
                <label className="space-y-1">
                  <span className="text-[11px] text-[#94A3B8]">Team Size</span>
                  <select
                    value={teamSize}
                    onChange={(e) => setTeamSize(Number(e.target.value))}
                    className="w-full text-xs px-3 py-1.5 rounded-lg bg-[#0B0D12] text-white border border-white/[0.12] focus:outline-none focus:border-[#38BDF8]"
                  >
                    {TEAM_SIZE_OPTIONS.map((opt) => (
                      <option key={opt.value} value={opt.value}>{opt.label}</option>
                    ))}
                  </select>
                </label>
                <label className="space-y-1">
                  <span className="text-[11px] text-[#94A3B8]">Duration</span>
                  <select
                    value={durationWeeks}
                    onChange={(e) => setDurationWeeks(Number(e.target.value))}
                    className="w-full text-xs px-3 py-1.5 rounded-lg bg-[#0B0D12] text-white border border-white/[0.12] focus:outline-none focus:border-[#38BDF8]"
                  >
                    {DURATION_OPTIONS.map((opt) => (
                      <option key={opt.value} value={opt.value}>{opt.label}</option>
                    ))}
                  </select>
                </label>
                <label className="space-y-1">
                  <span className="text-[11px] text-[#94A3B8]">Availability</span>
                  <select
                    value={availableHours}
                    onChange={(e) => setAvailableHours(Number(e.target.value))}
                    className="w-full text-xs px-3 py-1.5 rounded-lg bg-[#0B0D12] text-white border border-white/[0.12] focus:outline-none focus:border-[#38BDF8]"
                  >
                    {AVAILABILITY_OPTIONS.map((opt) => (
                      <option key={opt.value} value={opt.value}>{opt.label}</option>
                    ))}
                  </select>
                </label>
                <label className="space-y-1">
                  <span className="text-[11px] text-[#94A3B8]">Budget</span>
                  <select
                    value={budget}
                    onChange={(e) => setBudget(e.target.value)}
                    className="w-full text-xs px-3 py-1.5 rounded-lg bg-[#0B0D12] text-white border border-white/[0.12] focus:outline-none focus:border-[#38BDF8]"
                  >
                    {BUDGET_OPTIONS.map((b) => (
                      <option key={b} value={b}>{b}</option>
                    ))}
                  </select>
                </label>
              </div>

              <div className="space-y-1">
                <label className="space-y-1">
                  <span className="text-[11px] text-[#94A3B8]">Preferred Tech Stack (Optional)</span>
                  <input
                    value={preferredTech}
                    onChange={(e) => setPreferredTech(e.target.value)}
                    placeholder="e.g. PyTorch, FastAPI, MongoDB, React"
                    className="w-full text-xs px-3 py-1.5 rounded-lg glass-input text-white"
                  />
                </label>
              </div>

              {/* Multi-select Available Resources */}
              <div className="space-y-1.5">
                <span className="text-[11px] font-medium text-[#94A3B8]">Available Resources / Infrastructure:</span>
                <div className="flex flex-wrap gap-1.5">
                  {RESOURCE_OPTIONS.map((res) => {
                    const isSelected = selectedResources.includes(res);
                    return (
                      <button
                        key={res}
                        type="button"
                        onClick={() => {
                          if (isSelected) {
                            setSelectedResources(selectedResources.filter((r) => r !== res));
                          } else {
                            setSelectedResources([...selectedResources, res]);
                          }
                        }}
                        className={`px-2.5 py-1 rounded-lg text-[11px] font-medium transition-all border ${
                          isSelected
                            ? 'bg-[#38BDF8]/20 border-[#38BDF8] text-[#38BDF8]'
                            : 'bg-white/[0.02] border-white/[0.08] text-[#94A3B8] hover:text-white'
                        }`}
                      >
                        {isSelected ? '✓ ' : '+ '}{res}
                      </button>
                    );
                  })}
                </div>
                {selectedResources.includes('Other') && (
                  <input
                    type="text"
                    value={customResource}
                    onChange={(e) => setCustomResource(e.target.value)}
                    placeholder="Specify custom resources (e.g. Raspberry Pi 4, Custom Sensor Kit)..."
                    className="w-full text-xs px-3 py-1.5 rounded-lg glass-input text-white mt-1 border-[#38BDF8]/40"
                  />
                )}
              </div>

              {/* Multi-select Constraints */}
              <div className="space-y-1.5">
                <span className="text-[11px] font-medium text-[#94A3B8]">Identified Constraints / Limitations:</span>
                <div className="flex flex-wrap gap-1.5">
                  {CONSTRAINT_OPTIONS.map((con) => {
                    const isSelected = selectedConstraints.includes(con);
                    return (
                      <button
                        key={con}
                        type="button"
                        onClick={() => {
                          if (isSelected) {
                            setSelectedConstraints(selectedConstraints.filter((c) => c !== con));
                          } else {
                            setSelectedConstraints([...selectedConstraints, con]);
                          }
                        }}
                        className={`px-2.5 py-1 rounded-lg text-[11px] font-medium transition-all border ${
                          isSelected
                            ? 'bg-[#F43F5E]/20 border-[#F43F5E] text-[#FDA4AF]'
                            : 'bg-white/[0.02] border-white/[0.08] text-[#94A3B8] hover:text-white'
                        }`}
                      >
                        {isSelected ? '✓ ' : '+ '}{con}
                      </button>
                    );
                  })}
                </div>
                {selectedConstraints.includes('Other') && (
                  <input
                    type="text"
                    value={customConstraint}
                    onChange={(e) => setCustomConstraint(e.target.value)}
                    placeholder="Specify custom constraints (e.g. No external internet access in exam hall)..."
                    className="w-full text-xs px-3 py-1.5 rounded-lg glass-input text-white mt-1 border-[#F43F5E]/40"
                  />
                )}
              </div>
            </div>
          )}

          {/* Live Elapsed Progress Indicator */}
          {blueprintGenerating && (
            <div className="p-3.5 rounded-xl bg-[#F59E0B]/10 border border-[#F59E0B]/30 flex flex-col sm:flex-row sm:items-center justify-between gap-3 animate-pulse">
              <div className="flex items-center gap-2.5">
                <Clock className="w-4 h-4 text-[#F59E0B] animate-spin" />
                <span className="text-xs font-semibold text-white">
                  {getPhaseDescription(elapsedSeconds)}
                </span>
              </div>
              <span className="text-xs font-mono-tabular font-bold text-[#F59E0B] px-2.5 py-1 rounded bg-[#0B0D12] border border-[#F59E0B]/30 self-start sm:self-auto">
                Elapsed: {elapsedSeconds}s
              </span>
            </div>
          )}

          {/* Action Row */}
          <div className="flex flex-wrap items-center gap-3 pt-2">
            <button
              type="submit"
              disabled={blueprintGenerating}
              className="px-5 py-2.5 rounded-xl bg-[#F59E0B] hover:bg-[#D97706] text-[#0B0D12] text-xs font-bold disabled:opacity-60 flex items-center gap-2 shadow-lg shadow-[#F59E0B]/20 transition-all"
            >
              <Sparkles className="w-4 h-4" />
              {blueprintGenerating
                ? 'Running Gemini Feasibility Agent...'
                : (isReanalysis || projectBlueprint || activeReport)
                ? `Re-analyze Feasibility & Update Blueprint (v${(activeReport?.reportVersion || projectBlueprint?.reportVersion || 1) + 1})`
                : 'Evaluate Feasibility & Generate Blueprint'}
            </button>

            {projectBlueprint && (
              <button
                type="button"
                onClick={() => {
                  setIsReanalysis(true);
                  setPreviousReportId(activeReport?.reportId || projectBlueprint?.reportId || null);
                  const inputEl = document.getElementById('project-idea-input');
                  if (inputEl) {
                    inputEl.focus();
                    inputEl.scrollIntoView({ behavior: 'smooth', block: 'center' });
                  }
                }}
                className="px-4 py-2 rounded-xl bg-white/[0.04] hover:bg-white/[0.08] text-xs text-[#CBD5E1] border border-white/[0.08] flex items-center gap-1.5 transition-all"
              >
                <RotateCcw className="w-3.5 h-3.5 text-[#38BDF8]" />
                <span>Revise & Re-analyze</span>
              </button>
            )}
          </div>
        </form>

        {/* Live Multi-Agent Pipeline Status */}
        {(blueprintGenerating || activeReport || activeWorkflow) && (
          <div className="space-y-3 pt-2">
            <div className="flex items-center justify-between text-xs">
              <span className="font-semibold text-white flex items-center gap-2">
                <Layers className="w-4 h-4 text-[#38BDF8]" />
                Multi-Agent Pipeline Progression
              </span>
              <div className="flex items-center gap-2">
                <span className="text-[11px] text-[#94A3B8]">Workflow Status:</span>
                <Badge
                  variant={
                    activeWorkflow?.workflow_status === 'completed'
                      ? 'emerald'
                      : activeWorkflow?.workflow_status === 'running' || blueprintGenerating
                      ? 'amber'
                      : activeWorkflow?.workflow_status === 'awaiting_clarification' || activeWorkflow?.workflow_status === 'awaiting_confirmation'
                      ? 'sky'
                      : activeWorkflow?.workflow_status === 'failed' || activeWorkflow?.workflow_status === 'paused_not_feasible'
                      ? 'rose'
                      : 'slate'
                  }
                  size="xs"
                >
                  {blueprintGenerating
                    ? 'Processing Pipeline...'
                    : activeWorkflow?.workflow_status
                    ? activeWorkflow.workflow_status.replace(/_/g, ' ').toUpperCase()
                    : activeReport
                    ? 'STAGE 1 COMPLETED'
                    : 'IDLE'}
                </Badge>
              </div>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-5 gap-2">
              {agentPipelineMetadata.map((agentMeta, index) => {
                const isStage1Complete = Boolean(activeReport) || activeWorkflow?.completed_stages?.includes('feasibility_analysis');
                const isStage2Complete = Boolean(projectBlueprint?.scope) || activeWorkflow?.completed_stages?.includes('scope_definition');
                const isStageRunning = blueprintGenerating && (
                  (index === 0 && !isStage1Complete) ||
                  (index === 1 && isStage1Complete && !isStage2Complete)
                );
                const isStageFailed = activeWorkflow?.failed_stages?.includes(agentMeta.id);

                let isComplete = false;
                if (index === 0) isComplete = isStage1Complete;
                if (index === 1) isComplete = isStage2Complete;

                return (
                  <div
                    key={agentMeta.id}
                    className={`p-2.5 rounded-lg border text-[10px] transition-all ${
                      isStageRunning
                        ? 'bg-[#F59E0B]/10 border-[#F59E0B]/40 text-[#F59E0B] shadow-sm'
                        : isComplete
                        ? 'bg-emerald-500/10 border-emerald-500/30 text-emerald-400'
                        : isStageFailed
                        ? 'bg-[#F43F5E]/10 border-[#F43F5E]/30 text-[#F43F5E]'
                        : !agentMeta.isAvailable
                        ? 'bg-white/[0.01] border-white/[0.04] text-[#64748B]'
                        : 'bg-white/[0.02] border-white/[0.06] text-[#94A3B8]'
                    }`}
                  >
                    <div className="flex items-center justify-between mb-1">
                      <div className="flex items-center gap-1.5">
                        {isComplete ? (
                          <CheckCircle2 className="w-3.5 h-3.5 text-emerald-400" />
                        ) : isStageRunning ? (
                          <span className="w-2 h-2 rounded-full bg-[#F59E0B] animate-ping" />
                        ) : isStageFailed ? (
                          <ShieldAlert className="w-3.5 h-3.5 text-[#F43F5E]" />
                        ) : (
                          <Clock className="w-3 h-3 text-white/30" />
                        )}
                        <span className="font-mono-tabular font-semibold">Stage {agentMeta.number}</span>
                      </div>
                      {!agentMeta.isAvailable ? (
                        <span className="text-[8px] px-1 py-0.5 rounded bg-white/[0.05] text-[#94A3B8]">Planned</span>
                      ) : isComplete ? (
                        <span className="text-[8px] px-1 py-0.5 rounded bg-emerald-500/20 text-emerald-300">Done</span>
                      ) : isStageRunning ? (
                        <span className="text-[8px] px-1 py-0.5 rounded bg-amber-500/20 text-amber-300">Active</span>
                      ) : null}
                    </div>
                    <span className="font-medium block truncate text-[11px]">{agentMeta.name}</span>
                    <span className="text-[9px] text-[#64748B] block mt-0.5">
                      {agentMeta.isAvailable ? 'Live Integrated' : 'Awaiting Teammate'}
                    </span>
                  </div>
                );
              })}
            </div>

            {/* Interactive Action Card: Feasibility Clarification Required */}
            {(activeWorkflow?.pending_student_action === 'clarification_required' ||
              (activeReport?.verdict === 'too_vague' && activeReport?.clarifyingQuestions?.length > 0 && !projectBlueprint?.scope)) && (
              <div className="p-4 rounded-xl bg-sky-500/10 border border-sky-500/30 space-y-3">
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-2 text-sky-400 font-semibold text-xs">
                    <HelpCircle className="w-4 h-4 shrink-0" />
                    <span>Feasibility Clarification Questions Required</span>
                  </div>
                  <Badge variant="sky" size="xs">Awaiting Student Input</Badge>
                </div>
                <p className="text-xs text-[#CBD5E1] leading-relaxed">
                  The Feasibility Analysis Agent needs clarification to complete its evaluation. Answer the questions below to resume the pipeline:
                </p>
                <div className="space-y-2.5">
                  {(activeReport?.clarifyingQuestions || activeWorkflow?.clarification_questions || []).map((q, qIdx) => (
                    <div key={qIdx} className="space-y-1">
                      <label className="text-[11px] text-white font-medium block">
                        {qIdx + 1}. {q}
                      </label>
                      <input
                        type="text"
                        placeholder="Provide your specific response..."
                        value={clarificationInputs[q] || ''}
                        onChange={(e) => setClarificationInputs((prev) => ({ ...prev, [q]: e.target.value }))}
                        className="w-full text-xs px-3 py-2 rounded-lg bg-black/40 border border-white/10 text-white placeholder-white/30 focus:border-sky-400 focus:outline-none"
                      />
                    </div>
                  ))}
                </div>
                <div className="flex items-center justify-end gap-2 pt-1">
                  <button
                    type="button"
                    disabled={blueprintGenerating}
                    onClick={async () => {
                      if (activeWorkflow?.workflow_id && submitWorkflowClarifications) {
                        await submitWorkflowClarifications(activeWorkflow.workflow_id, clarificationInputs);
                      } else {
                        setClarificationAnswers(clarificationInputs);
                        setIsReanalysis(true);
                        handleGenerate();
                      }
                    }}
                    className="px-4 py-2 rounded-lg bg-sky-500 hover:bg-sky-400 text-black font-semibold text-xs transition-colors flex items-center gap-1.5 shadow"
                  >
                    <Send className="w-3.5 h-3.5" />
                    <span>Submit Answers & Resume Pipeline</span>
                  </button>
                </div>
              </div>
            )}

            {/* Interactive Action Card: Feasible With Changes Confirmation */}
            {(activeWorkflow?.pending_student_action === 'confirmation_required' ||
              (activeReport?.verdict === 'feasible_with_changes' && !projectBlueprint?.scope)) && (
              <div className="p-4 rounded-xl bg-purple-500/10 border border-purple-500/30 space-y-3">
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-2 text-purple-300 font-semibold text-xs">
                    <AlertCircle className="w-4 h-4 shrink-0" />
                    <span>Scope Modifications Recommended Before Proceeding</span>
                  </div>
                  <Badge variant="purple" size="xs">Student Confirmation Required</Badge>
                </div>
                <p className="text-xs text-[#CBD5E1] leading-relaxed">
                  The Feasibility Agent evaluated your project as <strong>Feasible with Changes</strong>. You can accept the recommendations to trigger the Scope Definition Agent directly, or revise your problem statement:
                </p>
                {activeReport?.suggestedChanges?.length > 0 && (
                  <div className="p-2.5 rounded-lg bg-black/30 border border-white/[0.05] space-y-1">
                    <span className="text-[10px] text-purple-300 font-bold uppercase tracking-wider block">Recommended Adjustments:</span>
                    {activeReport.suggestedChanges.map((change, cIdx) => (
                      <p key={cIdx} className="text-[11px] text-[#94A3B8]">• {change}</p>
                    ))}
                  </div>
                )}
                <div className="flex flex-wrap items-center gap-2.5 pt-1">
                  <button
                    type="button"
                    disabled={blueprintGenerating}
                    onClick={async () => {
                      if (activeWorkflow?.workflow_id && confirmWorkflow) {
                        await confirmWorkflow(activeWorkflow.workflow_id, 'approve');
                      } else if (projectBlueprint?.reportId) {
                        // Direct scope trigger fallback
                        try {
                          setBlueprintGenerating(true);
                          const sRes = await api.generateScope({
                            student_id: studentProfile?.id ? String(studentProfile.id) : "student_unknown",
                            project_id: project?.id || "proj_active",
                            feasibility_report_id: projectBlueprint.reportId,
                            project_title: projectTitle,
                            original_problem_statement: idea,
                            approved_problem_statement: activeReport?.refinedProblemStatement || idea,
                            academic_level: academicLevel,
                            project_domain: domain,
                            student_skills: studentProfile?.skills || [],
                            feasibility_score: activeReport?.score,
                            feasibility_verdict: activeReport?.verdict,
                            feasibility_recommendations: activeReport?.suggestedChanges || [],
                            duration_weeks: Number(durationWeeks) || 12,
                            team_size: Number(teamSize) || 1
                          });
                          if (sRes?.success && sRes.report) {
                            setProjectBlueprint((prev) => ({
                              ...prev,
                              scope: {
                                scopeReportId: sRes.scope_report_id,
                                scopeVersion: sRes.scope_version || 1,
                                overview: sRes.report.project_overview,
                                objectives: sRes.report.project_objectives,
                                requiredConcepts: sRes.report.required_concepts,
                                coreModules: sRes.report.core_modules,
                                functionalRequirements: sRes.report.functional_requirements,
                                nonFunctionalRequirements: sRes.report.non_functional_requirements,
                                inScope: sRes.report.in_scope_features,
                                outOfScope: sRes.report.out_of_scope_features
                              }
                            }));
                          }
                        } finally {
                          setBlueprintGenerating(false);
                        }
                      }
                    }}
                    className="px-4 py-2 rounded-lg bg-emerald-500 hover:bg-emerald-400 text-black font-semibold text-xs transition-colors flex items-center gap-1.5 shadow"
                  >
                    <Check className="w-3.5 h-3.5" />
                    <span>Accept Recommendations & Run Scope Agent</span>
                  </button>

                  <button
                    type="button"
                    onClick={() => handleAdoptRecommendedStatement(activeReport?.refinedProblemStatement)}
                    className="px-3.5 py-2 rounded-lg bg-white/10 hover:bg-white/20 text-white font-medium text-xs border border-white/10 transition-colors"
                  >
                    Adopt Refined Statement & Re-analyze
                  </button>
                </div>
              </div>
            )}

            {/* Interactive Action Card: Workflow Retry / Resume */}
            {(activeWorkflow?.workflow_status === 'failed' || activeWorkflow?.workflow_status === 'paused_not_feasible') && (
              <div className="p-3.5 rounded-xl bg-rose-500/10 border border-rose-500/30 flex items-center justify-between text-xs gap-3">
                <div className="flex items-center gap-2 text-rose-300">
                  <ShieldAlert className="w-4 h-4 shrink-0 text-rose-400" />
                  <span>
                    {activeWorkflow.error_details || (activeReport?.verdict === 'not_feasible' ? 'Project identified as Not Feasible. Critical blockers must be mitigated.' : 'Pipeline paused or failed.')}
                  </span>
                </div>
                <button
                  type="button"
                  disabled={blueprintGenerating}
                  onClick={() => {
                    if (activeWorkflow?.workflow_id && retryWorkflow) {
                      retryWorkflow(activeWorkflow.workflow_id);
                    } else {
                      handleGenerate();
                    }
                  }}
                  className="px-3 py-1.5 rounded-lg bg-rose-500 hover:bg-rose-400 text-white font-semibold text-xs shrink-0 transition-colors shadow"
                >
                  Retry Stage
                </button>
              </div>
            )}
          </div>
        )}

        {/* Error Alert with Retry */}
        {error && (
          <div className="p-4 rounded-xl bg-[#F43F5E]/10 border border-[#F43F5E]/30 text-xs text-[#F1F5F9] flex items-start justify-between gap-3">
            <div className="flex items-start gap-2.5">
              <AlertCircle className="w-4 h-4 text-[#F43F5E] shrink-0 mt-0.5" />
              <div>
                <span className="font-semibold block text-[#F43F5E]">Analysis Request Error</span>
                <span className="text-[#CBD5E1] text-[11px] leading-relaxed">{error}</span>
              </div>
            </div>
            <button
              onClick={handleGenerate}
              className="px-3 py-1 rounded-lg bg-[#F43F5E]/20 hover:bg-[#F43F5E]/30 text-[#F43F5E] border border-[#F43F5E]/30 text-xs font-semibold shrink-0"
            >
              Retry
            </button>
          </div>
        )}
      </div>

      {/* Dynamic Results Display */}
      {activeReport && (
        <>
          {/* Previous Report Retained Notice (If latest attempt failed) */}
          {latestAnalysisFailed && (
            <div className="p-3.5 rounded-xl bg-amber-500/10 border border-amber-500/30 text-xs text-amber-200 flex items-start gap-3">
              <TriangleAlert className="w-4 h-4 text-amber-400 shrink-0 mt-0.5" />
              <div>
                <span className="font-semibold block text-amber-300">Previous Feasibility Report Retained</span>
                <span className="text-[#CBD5E1] text-[11px] leading-relaxed">
                  The latest analysis attempt failed. The report displayed below is the previously verified record from {activeReport.createdAt || projectBlueprint?.generatedAt ? new Date(activeReport.createdAt || projectBlueprint?.generatedAt).toLocaleString() : 'a prior session'}.
                </span>
              </div>
            </div>
          )}

          {/* Historical Inspection Notice */}
          {activeReport.isHistoryItem && (
            <div className="p-3 rounded-xl bg-[#38BDF8]/10 border border-[#38BDF8]/30 text-xs flex items-center justify-between text-[#38BDF8]">
              <span className="flex items-center gap-2">
                <History className="w-4 h-4" />
                Viewing historical report <strong>{activeReport.reportId}</strong> generated on {new Date(activeReport.createdAt).toLocaleString()}
              </span>
              <button
                onClick={() => setSelectedHistoryReport(null)}
                className="underline hover:text-white font-medium"
              >
                Return to Latest Report
              </button>
            </div>
          )}

          {/* Section 1: Feasibility Analysis Agent Core Evaluation Card */}
          <div className="glass-panel rounded-2xl p-6 border-white/[0.08] space-y-6">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 pb-4 border-b border-white/[0.08]">
              <div className="space-y-1">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="text-[10px] font-mono-tabular px-2 py-0.5 rounded bg-[#38BDF8]/10 text-[#38BDF8] border border-[#38BDF8]/25 font-semibold">
                    AGENT 1 OUTPUT
                  </span>
                  <span className="text-[10px] font-mono-tabular px-2 py-0.5 rounded bg-white/[0.08] text-white border border-white/[0.15] font-bold">
                    v{activeReport.reportVersion || 1}
                  </span>
                  {activeReport.isReanalysis && (
                    <Badge variant="cyan" size="xs">RE-ANALYSIS REVISION</Badge>
                  )}
                  {getVerdictBadge(activeReport.verdict)}
                  {activeReport.isHistoryItem ? (
                    <Badge variant="glacier" size="xs">MONGODB HISTORY</Badge>
                  ) : projectBlueprint?.isRestoredFromDb ? (
                    <Badge variant="purple" size="xs">RESTORED FROM MONGODB</Badge>
                  ) : projectBlueprint?.isCached ? (
                    <Badge variant="amber" size="xs">CACHED SUBMISSION (MONGODB)</Badge>
                  ) : (
                    <Badge variant="emerald" size="xs">LIVE ANALYSIS (GEMINI 3.1 FLASH LITE)</Badge>
                  )}
                  {(activeReport.createdAt || projectBlueprint?.generatedAt) && (
                    <span className="text-[10px] text-[#94A3B8] font-mono-tabular">
                      • {new Date(activeReport.createdAt || projectBlueprint?.generatedAt).toLocaleTimeString()}
                    </span>
                  )}
                </div>
                <h4 className="text-base sm:text-lg font-bold text-white mt-1">
                  Feasibility Analysis Report
                </h4>
              </div>

              {/* Overall Score Meter & Actions */}
              <div className="flex flex-wrap items-center gap-3">
                <div className="flex items-center gap-4 bg-white/[0.03] px-4 py-2.5 rounded-xl border border-white/[0.06]">
                  <div className="text-right">
                    <span className="text-[10px] font-mono-tabular text-[#94A3B8] block">Overall Weighted Score</span>
                    <span className="text-xs text-[#CBD5E1]">Rubric (0 – 10 Scale)</span>
                  </div>
                  <div className="flex items-baseline gap-1">
                    <span className={`text-3xl font-extrabold font-mono-tabular ${getScoreColor(activeReport.score)}`}>
                      {activeReport.score !== null && activeReport.score !== undefined ? activeReport.score : 'N/A'}
                    </span>
                    <span className="text-xs text-[#94A3B8] font-mono-tabular">/ 10</span>
                  </div>
                </div>
                {activeReport.reportId && (
                  <button
                    type="button"
                    disabled={pdfDownloadingKey === `feasibility_${activeReport.reportId}`}
                    onClick={() => handleDownloadPdf('feasibility', activeReport.reportId, `${projectTitle || 'Project'}_Feasibility.pdf`)}
                    className="px-3 py-2 rounded-xl bg-[#00F2FE]/15 hover:bg-[#00F2FE]/25 text-[#00F2FE] border border-[#00F2FE]/30 text-xs font-semibold flex items-center gap-1.5"
                  >
                    <Download className="w-3.5 h-3.5" />
                    <span>{pdfDownloadingKey === `feasibility_${activeReport.reportId}` ? 'PDF...' : 'Download PDF'}</span>
                  </button>
                )}
              </div>
            </div>

            {/* Refined Problem Statement Box */}
            <div className="p-4 rounded-xl bg-[#38BDF8]/5 border border-[#38BDF8]/20 space-y-2">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="text-[11px] font-mono-tabular text-[#38BDF8] font-semibold flex items-center gap-1.5">
                  <Target className="w-3.5 h-3.5 text-[#38BDF8]" />
                  REFINED PROBLEM STATEMENT (RECOMMENDED BY AI AGENT)
                </span>
                <div className="flex items-center gap-2">
                  {statementAdopted && (
                    <span className="text-[10px] font-semibold text-emerald-400 bg-emerald-500/10 border border-emerald-500/30 px-2 py-0.5 rounded flex items-center gap-1">
                      <Check className="w-3 h-3" /> Adopted
                    </span>
                  )}
                  {activeReport.refinedProblemStatement && (
                    <button
                      type="button"
                      onClick={() => handleAdoptRecommendedStatement(activeReport.refinedProblemStatement)}
                      className="px-2.5 py-1 rounded-lg bg-[#38BDF8]/15 hover:bg-[#38BDF8]/25 text-[#38BDF8] hover:text-white border border-[#38BDF8]/30 text-xs font-semibold flex items-center gap-1.5 transition-all shadow-sm"
                      title="Adopt this refined statement as the input for context-aware re-analysis"
                    >
                      <Sparkles className="w-3 h-3 text-[#38BDF8]" />
                      <span>Use Recommended Statement</span>
                    </button>
                  )}
                </div>
              </div>
              <p className="text-xs sm:text-sm text-[#F1F5F9] font-medium leading-relaxed bg-black/20 p-2.5 rounded-lg border border-white/[0.04]">
                "{activeReport.refinedProblemStatement || projectBlueprint?.idea}"
              </p>
            </div>

            {/* Re-analysis Delta Tracking (Resolved Concerns / Remaining Concerns / New Concerns) */}
            {(activeReport.isReanalysis || (activeReport.reportVersion && activeReport.reportVersion > 1) || (activeReport.resolvedConcerns && activeReport.resolvedConcerns.length > 0)) && (
              <div className="p-4 rounded-xl bg-white/[0.02] border border-[#38BDF8]/30 space-y-3">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-bold text-[#38BDF8] flex items-center gap-1.5 font-mono-tabular">
                    <TrendingUp className="w-4 h-4 text-[#38BDF8]" />
                    RE-ANALYSIS REVISION DELTA (v{activeReport.reportVersion || 2} vs Previous)
                  </span>
                  {activeReport.previousReportId && (
                    <span className="text-[10px] font-mono-tabular text-[#94A3B8]">
                      Predecessor: {activeReport.previousReportId}
                    </span>
                  )}
                </div>

                <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
                  {/* Resolved Concerns */}
                  <div className="p-3 rounded-lg bg-emerald-500/10 border border-emerald-500/25 space-y-1.5">
                    <span className="text-[11px] font-bold text-emerald-400 flex items-center gap-1">
                      <CheckCircle2 className="w-3.5 h-3.5" />
                      Resolved Concerns ({activeReport.resolvedConcerns?.length || 0})
                    </span>
                    {activeReport.resolvedConcerns?.length > 0 ? (
                      <div className="space-y-1">
                        {activeReport.resolvedConcerns.map((rc, idx) => (
                          <p key={idx} className="text-[11px] text-[#CBD5E1] flex items-start gap-1">
                            <span className="text-emerald-400 font-bold shrink-0">✓</span>
                            <span>{rc}</span>
                          </p>
                        ))}
                      </div>
                    ) : (
                      <p className="text-[10px] text-[#94A3B8]">No previous concerns fully resolved yet.</p>
                    )}
                  </div>

                  {/* Remaining Concerns */}
                  <div className="p-3 rounded-lg bg-amber-500/10 border border-amber-500/25 space-y-1.5">
                    <span className="text-[11px] font-bold text-amber-400 flex items-center gap-1">
                      <TriangleAlert className="w-3.5 h-3.5" />
                      Remaining Concerns ({activeReport.remainingConcerns?.length || 0})
                    </span>
                    {activeReport.remainingConcerns?.length > 0 ? (
                      <div className="space-y-1">
                        {activeReport.remainingConcerns.map((rem, idx) => (
                          <p key={idx} className="text-[11px] text-[#CBD5E1] flex items-start gap-1">
                            <span className="text-amber-400 font-bold shrink-0">!</span>
                            <span>{rem}</span>
                          </p>
                        ))}
                      </div>
                    ) : (
                      <p className="text-[10px] text-[#94A3B8]">No lingering concerns noted.</p>
                    )}
                  </div>

                  {/* New Concerns */}
                  <div className="p-3 rounded-lg bg-purple-500/10 border border-purple-500/25 space-y-1.5">
                    <span className="text-[11px] font-bold text-purple-400 flex items-center gap-1">
                      <AlertCircle className="w-3.5 h-3.5" />
                      New Concerns ({activeReport.newConcerns?.length || 0})
                    </span>
                    {activeReport.newConcerns?.length > 0 ? (
                      <div className="space-y-1">
                        {activeReport.newConcerns.map((nc, idx) => (
                          <p key={idx} className="text-[11px] text-[#CBD5E1] flex items-start gap-1">
                            <span className="text-purple-400 font-bold shrink-0">•</span>
                            <span>{nc}</span>
                          </p>
                        ))}
                      </div>
                    ) : (
                      <p className="text-[10px] text-[#94A3B8]">None introduced in this revision.</p>
                    )}
                  </div>
                </div>
              </div>
            )}

            {/* Category Scores Grid (30%, 25%, 25%, 20%) */}
            <div className="space-y-3">
              <h5 className="text-xs font-semibold text-[#CBD5E1] uppercase tracking-wider">
                Category Feasibility Breakdown & Scoring Rubric
              </h5>
              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
                {[
                  {
                    key: 'technical_feasibility',
                    title: 'Technical Feasibility',
                    weight: '30%',
                    score: activeReport.categoryScores?.technical_feasibility,
                    explanation: activeReport.categoryExplanations?.technical_feasibility
                  },
                  {
                    key: 'skill_alignment',
                    title: 'Skill Alignment',
                    weight: '25%',
                    score: activeReport.categoryScores?.skill_alignment,
                    explanation: activeReport.categoryExplanations?.skill_alignment
                  },
                  {
                    key: 'timeline_feasibility',
                    title: 'Timeline Feasibility',
                    weight: '25%',
                    score: activeReport.categoryScores?.timeline_feasibility,
                    explanation: activeReport.categoryExplanations?.timeline_feasibility
                  },
                  {
                    key: 'resource_availability',
                    title: 'Resource Availability',
                    weight: '20%',
                    score: activeReport.categoryScores?.resource_availability,
                    explanation: activeReport.categoryExplanations?.resource_availability
                  }
                ].map((cat) => (
                  <div key={cat.key} className="p-3.5 rounded-xl bg-white/[0.03] border border-white/[0.06] flex flex-col justify-between space-y-2">
                    <div className="flex items-start justify-between">
                      <div>
                        <span className="text-xs font-bold text-white block">{cat.title}</span>
                        <span className="text-[10px] font-mono-tabular text-[#38BDF8]">Weight: {cat.weight}</span>
                      </div>
                      <span className={`text-lg font-bold font-mono-tabular ${getScoreColor(cat.score)}`}>
                        {cat.score !== null && cat.score !== undefined ? `${cat.score}/10` : '—'}
                      </span>
                    </div>
                    <p className="text-[11px] text-[#94A3B8] leading-normal">
                      {cat.explanation || 'No category reasoning provided.'}
                    </p>
                  </div>
                ))}
              </div>
            </div>

            {/* Critical Blockers (Alert Callout) */}
            {activeReport.criticalBlockers && activeReport.criticalBlockers.length > 0 && (
              <div className="p-4 rounded-xl bg-[#F43F5E]/10 border border-[#F43F5E]/30 space-y-2">
                <div className="flex items-center gap-2 text-[#F43F5E] text-xs font-bold">
                  <ShieldAlert className="w-4 h-4" />
                  <span>CRITICAL BLOCKERS DETECTED</span>
                </div>
                <div className="space-y-1">
                  {activeReport.criticalBlockers.map((blocker, idx) => (
                    <p key={idx} className="text-xs text-[#CBD5E1] flex items-start gap-1.5">
                      <span className="text-[#F43F5E] font-bold">•</span>
                      <span>{blocker}</span>
                    </p>
                  ))}
                </div>
              </div>
            )}

            {/* Clarifying Questions for Vague Ideas with Interactive Answer Inputs */}
            {activeReport.clarifyingQuestions && activeReport.clarifyingQuestions.length > 0 && (
              <div className="p-4 rounded-xl bg-[#A855F7]/10 border border-[#A855F7]/30 space-y-3">
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-2 text-[#A855F7] text-xs font-bold">
                    <HelpCircle className="w-4 h-4" />
                    <span>CLARIFYING QUESTIONS & RESOLUTIONS (PROJECT REVISION)</span>
                  </div>
                  <span className="text-[10px] text-[#CBD5E1]">
                    {Object.values(clarificationAnswers).filter(Boolean).length} / {activeReport.clarifyingQuestions.length} Answered
                  </span>
                </div>
                <p className="text-[11px] text-[#CBD5E1]">
                  The evaluator noted ambiguity. Provide answers below so the agent can resolve these concerns in your next re-analysis:
                </p>
                <div className="space-y-3">
                  {activeReport.clarifyingQuestions.map((q, idx) => {
                    const isAnswered = Boolean(clarificationAnswers[q]?.trim());
                    return (
                      <div
                        key={idx}
                        className="p-3 rounded-lg bg-white/[0.03] border border-white/[0.06] space-y-2"
                      >
                        <div className="flex items-start justify-between gap-2">
                          <p className="text-xs text-[#F1F5F9] font-medium leading-relaxed">
                            <span className="text-[#A855F7] font-bold mr-1.5">Q{idx + 1}:</span>
                            {q}
                          </p>
                          {isAnswered && (
                            <span className="text-[10px] text-emerald-400 bg-emerald-500/10 border border-emerald-500/30 px-2 py-0.5 rounded flex items-center gap-1 shrink-0 font-medium">
                              <Check className="w-2.5 h-2.5" /> Answered
                            </span>
                          )}
                        </div>
                        <input
                          type="text"
                          value={clarificationAnswers[q] || ''}
                          onChange={(e) => {
                            const val = e.target.value;
                            setClarificationAnswers((prev) => ({ ...prev, [q]: val }));
                            setIsReanalysis(true);
                            setPreviousReportId(activeReport?.reportId || projectBlueprint?.reportId || null);
                          }}
                          placeholder="Type your resolution / clarification for this question..."
                          className="w-full text-xs px-3 py-1.5 rounded-lg glass-input text-white bg-black/30 placeholder-white/30"
                        />
                      </div>
                    );
                  })}
                </div>
              </div>
            )}

            {/* Detailed Findings: 2-Column Bento Grid */}
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              {/* Strengths */}
              <div className="p-4 rounded-xl bg-white/[0.02] border border-white/[0.06] space-y-2">
                <h6 className="text-xs font-bold text-emerald-400 flex items-center gap-1.5">
                  <CheckCircle2 className="w-3.5 h-3.5 text-emerald-400" />
                  Key Strengths
                </h6>
                <div className="space-y-1.5">
                  {activeReport.strengths?.length > 0 ? (
                    activeReport.strengths.map((s, idx) => (
                      <p key={idx} className="text-xs text-[#CBD5E1] flex items-start gap-1.5">
                        <span className="text-emerald-400 font-bold shrink-0">+</span>
                        <span>{s}</span>
                      </p>
                    ))
                  ) : (
                    <p className="text-xs text-[#94A3B8]">No notable strengths evaluated.</p>
                  )}
                </div>
              </div>

              {/* Concerns & Risks */}
              <div className="p-4 rounded-xl bg-white/[0.02] border border-white/[0.06] space-y-2">
                <h6 className="text-xs font-bold text-[#F59E0B] flex items-center gap-1.5">
                  <TriangleAlert className="w-3.5 h-3.5 text-[#F59E0B]" />
                  Concerns & Limitations
                </h6>
                <div className="space-y-1.5">
                  {activeReport.concerns?.length > 0 ? (
                    activeReport.concerns.map((c, idx) => (
                      <p key={idx} className="text-xs text-[#CBD5E1] flex items-start gap-1.5">
                        <span className="text-[#F59E0B] font-bold shrink-0">!</span>
                        <span>{c}</span>
                      </p>
                    ))
                  ) : (
                    <p className="text-xs text-[#94A3B8]">No immediate concerns noted.</p>
                  )}
                </div>
              </div>

              {/* Suggested Changes / Actionable Pivot */}
              <div className="p-4 rounded-xl bg-white/[0.02] border border-white/[0.06] space-y-2">
                <h6 className="text-xs font-bold text-[#38BDF8] flex items-center gap-1.5">
                  <TrendingUp className="w-3.5 h-3.5 text-[#38BDF8]" />
                  Recommended Scope Adjustments
                </h6>
                <div className="space-y-1.5">
                  {activeReport.suggestedChanges?.length > 0 ? (
                    activeReport.suggestedChanges.map((change, idx) => (
                      <p key={idx} className="text-xs text-[#CBD5E1] flex items-start gap-1.5">
                        <span className="text-[#38BDF8] font-bold shrink-0">→</span>
                        <span>{change}</span>
                      </p>
                    ))
                  ) : (
                    <p className="text-xs text-[#94A3B8]">Proceed with original project boundaries.</p>
                  )}
                </div>
              </div>

              {/* Skill Gaps & Learning Requirements */}
              <div className="p-4 rounded-xl bg-white/[0.02] border border-white/[0.06] space-y-2">
                <h6 className="text-xs font-bold text-[#EC4899] flex items-center gap-1.5">
                  <Sparkles className="w-3.5 h-3.5 text-[#EC4899]" />
                  Skill Gaps & Required Learning
                </h6>
                <div className="space-y-1.5">
                  {activeReport.skillGaps?.map((gap, idx) => (
                    <p key={`gap-${idx}`} className="text-xs text-[#CBD5E1] flex items-start gap-1.5">
                      <span className="text-[#EC4899] font-bold shrink-0">Gap:</span>
                      <span>{gap}</span>
                    </p>
                  ))}
                  {activeReport.learningRequirements?.map((req, idx) => (
                    <p key={`req-${idx}`} className="text-xs text-[#94A3B8] flex items-start gap-1.5">
                      <span className="text-[#38BDF8] font-bold shrink-0">Study:</span>
                      <span>{req}</span>
                    </p>
                  ))}
                  {(!activeReport.skillGaps?.length && !activeReport.learningRequirements?.length) && (
                    <p className="text-xs text-[#94A3B8]">Student skills align well with project dependencies.</p>
                  )}
                </div>
              </div>
            </div>

            {/* Downstream Scope Routing Policy Banner */}
            <div className={`p-4 rounded-xl border flex flex-col sm:flex-row sm:items-center justify-between gap-3 text-xs transition-all ${
              activeReport.verdict === 'feasible'
                ? 'bg-emerald-500/10 border-emerald-500/30'
                : activeReport.verdict === 'feasible_with_changes'
                ? 'bg-[#F59E0B]/10 border-[#F59E0B]/30'
                : 'bg-[#F43F5E]/10 border-[#F43F5E]/30'
            }`}>
              <div className="space-y-1">
                <span className="font-semibold text-white flex items-center gap-1.5">
                  <ArrowRight className="w-3.5 h-3.5 text-[#38BDF8]" />
                  Downstream Multi-Agent Hand-off Contract (Milestone 2 Contract):
                </span>
                <span className="text-[#CBD5E1] text-[11px] block">
                  {activeReport.verdict === 'feasible'
                    ? 'Eligible to proceed directly to Stage 2: Scope Definition Agent.'
                    : activeReport.verdict === 'feasible_with_changes'
                    ? 'Scope adjustments recommended. Downstream contract prepared with required scope modifications.'
                    : activeReport.verdict === 'not_feasible'
                    ? 'Progression paused. Critical blockers prevent progression until project scope is revised.'
                    : 'Progression paused. Clarifying questions must be resolved before proceeding.'}
                </span>
              </div>
              <div className="flex items-center gap-2 shrink-0">
                <span className="text-[10px] font-mono-tabular px-2.5 py-1 rounded bg-black/40 text-[#CBD5E1] border border-white/[0.08]">
                  Contract: v{activeReport.schemaVersion || '1.0'}
                </span>
                <span className={`text-[10px] font-bold px-2.5 py-1 rounded border ${
                  activeReport.verdict === 'feasible'
                    ? 'bg-emerald-500/20 text-emerald-300 border-emerald-500/40'
                    : activeReport.verdict === 'feasible_with_changes'
                    ? 'bg-[#F59E0B]/20 text-[#F59E0B] border-[#F59E0B]/40'
                    : 'bg-[#F43F5E]/20 text-[#F43F5E] border-[#F43F5E]/40'
                }`}>
                  {activeReport.verdict === 'feasible'
                    ? 'READY FOR STAGE 2'
                    : activeReport.verdict === 'feasible_with_changes'
                    ? 'CONFIRMATION REQ'
                    : 'HAND-OFF PAUSED'}
                </span>
              </div>
            </div>
          </div>

          {/* Section 2 & 3: Dedicated Downstream Agent Workspaces */}
          <section className="glass-panel rounded-2xl p-5 space-y-4 border-white/[0.08]">
            <div className="flex items-center justify-between flex-wrap gap-2">
              <div>
                <h4 className="text-sm font-semibold text-[#F1F5F9] flex items-center gap-2">
                  <Layers className="w-4 h-4 text-[#00F2FE]" /> Downstream Multi-Agent Workspaces
                </h4>
                <p className="text-xs text-[#94A3B8]">
                  Each downstream agent operates inside its own dedicated navigable workspace without mixing outputs.
                </p>
              </div>
              <Badge variant="cyan" size="xs">Context Hand-off Active</Badge>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-3 gap-3.5 text-xs">
              <div className="p-4 rounded-xl bg-white/[0.03] border border-white/[0.07] flex flex-col justify-between gap-3">
                <div className="space-y-1.5">
                  <div className="flex items-center justify-between">
                    <span className="font-bold text-white">Scope Definition Agent</span>
                    <Badge variant={projectBlueprint?.scope ? 'emerald' : 'amber'} size="xs">
                      {projectBlueprint?.scope ? ('v' + (projectBlueprint.scope.scopeVersion || 1)) : 'Ready'}
                    </Badge>
                  </div>
                  <p className="text-[11px] text-[#94A3B8]">
                    7-section workspace: Overview, In-Scope, Out-of-Scope, Questions Classifier, Scope Assistant, Persisted History &amp; Report PDF.
                  </p>
                </div>
                <button
                  type="button"
                  onClick={() => setActiveStudentView && setActiveStudentView('scope')}
                  className="w-full py-2 rounded-lg bg-[#14B8A6]/15 hover:bg-[#14B8A6]/25 border border-[#14B8A6]/35 text-[#5EEAD4] font-semibold"
                >
                  Open Scope Workspace
                </button>
              </div>

              <div className="p-4 rounded-xl bg-white/[0.03] border border-white/[0.07] flex flex-col justify-between gap-3">
                <div className="space-y-1.5">
                  <div className="flex items-center justify-between">
                    <span className="font-bold text-white">Technology Stack Agent</span>
                    <Badge variant="amber" size="xs">Frontend Preview</Badge>
                  </div>
                  <p className="text-[11px] text-[#94A3B8]">
                    Manage verified student-selected technologies persisted to MongoDB Atlas alongside teammate frontend preview cards.
                  </p>
                </div>
                <button
                  type="button"
                  onClick={() => setActiveStudentView && setActiveStudentView('tech_stack')}
                  className="w-full py-2 rounded-lg bg-[#F59E0B]/15 hover:bg-[#F59E0B]/25 border border-[#F59E0B]/35 text-[#FBBF24] font-semibold"
                >
                  Open Tech Stack Workspace
                </button>
              </div>

              <div className="p-4 rounded-xl bg-white/[0.03] border border-white/[0.07] flex flex-col justify-between gap-3">
                <div className="space-y-1.5">
                  <div className="flex items-center justify-between">
                    <span className="font-bold text-white">Milestone &amp; Timeline Agent</span>
                    <Badge variant="emerald" size="xs">Active</Badge>
                  </div>
                  <p className="text-[11px] text-[#94A3B8]">
                    AI week-wise planner, milestone deliverables, deadline risk adaptation, team workload &amp; weekly PDF reports ({durationWeeks || 12} wks).
                  </p>
                </div>
                <button
                  type="button"
                  onClick={() => setActiveStudentView && setActiveStudentView('milestones')}
                  className="w-full py-2 rounded-lg bg-[#00F2FE]/15 hover:bg-[#00F2FE]/25 border border-[#00F2FE]/35 text-[#00F2FE] font-semibold"
                >
                  Open Milestone Planner
                </button>
              </div>
            </div>
          </section>

          {/* Section 4: AI Conversational Mentor & On-Demand Artifacts */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
            {/* Conversational Mentor */}
            <section className="glass-panel rounded-2xl p-5 space-y-3 border-white/[0.08]">
              <h4 className="text-sm font-semibold text-[#F1F5F9] flex items-center gap-2">
                <MessageSquare className="w-4 h-4 text-[#38BDF8]" /> Conversational AI Mentor
              </h4>
              <div className="max-h-48 overflow-y-auto space-y-2 pr-1">
                {mentorMessages.length === 0 && (
                  <p className="text-xs text-[#94A3B8]">
                    Ask your mentor questions about feasibility blockers, sprint planning, or faculty presentation preparation.
                  </p>
                )}
                {mentorMessages.map((message) => (
                  <div
                    key={message.id}
                    className={`p-2.5 rounded-lg text-xs ${
                      message.role === 'mentor'
                        ? 'bg-[#38BDF8]/10 text-[#F1F5F9] border border-[#38BDF8]/20'
                        : 'bg-white/[0.04] text-[#CBD5E1]'
                    }`}
                  >
                    <span className="text-[10px] font-mono-tabular text-[#94A3B8] block mb-1">
                      {message.role === 'mentor' ? 'AI Mentor' : 'You'}
                    </span>
                    {message.content}
                  </div>
                ))}
              </div>
              <form onSubmit={handleMentorMessage} className="flex gap-2">
                <input
                  name="mentorInput"
                  placeholder="Ask a question about your feasibility report..."
                  className="flex-1 text-xs px-3 py-2 rounded-lg glass-input text-white"
                />
                <button
                  type="submit"
                  className="px-3 rounded-lg bg-[#38BDF8] hover:bg-[#0284C7] text-[#0B0D12] transition-colors"
                  aria-label="Send mentor message"
                >
                  <Send className="w-4 h-4" />
                </button>
              </form>
            </section>

            {/* Complete 5-Report Blueprint Documentation & PDF Center */}
            <section className="glass-panel rounded-2xl p-5 space-y-4 border-white/[0.08]">
              <div className="flex items-center justify-between">
                <div>
                  <h4 className="text-sm font-semibold text-[#F1F5F9] flex items-center gap-2">
                    <FileText className="w-4 h-4 text-emerald-400" /> Complete Project Reports &amp; PDF Exports
                  </h4>
                  <p className="text-xs text-[#94A3B8]">
                    View complete saved reports in-app or download formatted ReportLab PDFs directly from MongoDB Atlas.
                  </p>
                </div>
              </div>

              <div className="space-y-2.5">
                {/* 1. Feasibility Report Row */}
                <div className="p-3 rounded-xl bg-white/[0.02] border border-white/[0.06] flex flex-wrap items-center justify-between gap-2 text-xs">
                  <div>
                    <span className="font-semibold text-white block">Feasibility Analysis Report</span>
                    <span className="text-[10px] text-[#94A3B8] font-mono-tabular">
                      {activeReport ? `v${activeReport.reportVersion || 1} • Verdict: ${activeReport.verdict} (${activeReport.score ?? 'N/A'}/10)` : 'Not generated yet'}
                    </span>
                  </div>
                  {activeReport?.reportId && (
                    <div className="flex items-center gap-1.5">
                      <button
                        type="button"
                        onClick={() =>
                          setViewingReportModal({
                            kind: 'feasibility',
                            title: `Feasibility Analysis Report — ${projectTitle}`,
                            version: activeReport.reportVersion || 1,
                            createdAt: activeReport.createdAt,
                            reportId: activeReport.reportId,
                            sections: {
                              refined_problem_statement: activeReport.refinedProblemStatement,
                              category_scores: activeReport.categoryScores,
                              category_explanations: activeReport.categoryExplanations,
                              strengths: activeReport.strengths,
                              concerns: activeReport.concerns,
                              suggested_changes: activeReport.suggestedChanges,
                              skill_gaps: activeReport.skillGaps,
                              learning_requirements: activeReport.learningRequirements,
                              critical_blockers: activeReport.criticalBlockers
                            }
                          })
                        }
                        className="px-2.5 py-1.5 rounded-lg bg-white/[0.05] hover:bg-white/[0.1] text-white border border-white/[0.1] flex items-center gap-1"
                      >
                        <Eye className="w-3.5 h-3.5" /> View Report
                      </button>
                      <button
                        type="button"
                        onClick={() => handleDownloadPdf('feasibility', activeReport.reportId, `${projectTitle}_Feasibility.pdf`)}
                        className="px-2.5 py-1.5 rounded-lg bg-[#00F2FE]/15 hover:bg-[#00F2FE]/25 text-[#00F2FE] border border-[#00F2FE]/30 font-semibold flex items-center gap-1"
                      >
                        <Download className="w-3.5 h-3.5" /> PDF
                      </button>
                    </div>
                  )}
                </div>

                {/* 2. Scope Definition Report Row */}
                {(() => {
                  const sRep = selectedScopeReport || projectBlueprint?.scope;
                  return (
                    <div className="p-3 rounded-xl bg-white/[0.02] border border-white/[0.06] flex flex-wrap items-center justify-between gap-2 text-xs">
                      <div>
                        <span className="font-semibold text-white block">Scope Definition Report</span>
                        <span className="text-[10px] text-[#94A3B8] font-mono-tabular">
                          {sRep?.scopeReportId ? `v${sRep.scopeVersion || 1} • ${sRep.scopeClassificationStatus || 'WITHIN_SCOPE'}` : 'Awaiting Stage 2 completion'}
                        </span>
                      </div>
                      {sRep?.scopeReportId && (
                        <div className="flex items-center gap-1.5">
                          <button
                            type="button"
                            onClick={() =>
                              setViewingReportModal({
                                kind: 'scope',
                                title: `Scope Definition Report — ${projectTitle}`,
                                version: sRep.scopeVersion || 1,
                                createdAt: sRep.createdAt,
                                reportId: sRep.scopeReportId,
                                sections: {
                                  project_overview: sRep.overview,
                                  domain_classification: sRep.domainClassification,
                                  scope_classification_status: sRep.scopeClassificationStatus,
                                  classification_reasoning: sRep.classificationReasoning,
                                  project_objectives: sRep.objectives,
                                  required_concepts: sRep.requiredConcepts,
                                  in_scope_features: sRep.inScope,
                                  out_of_scope_features: sRep.outOfScope,
                                  functional_requirements: sRep.functionalRequirements,
                                  non_functional_requirements: sRep.nonFunctionalRequirements,
                                  expected_deliverables: sRep.deliverables,
                                  success_criteria: sRep.successCriteria
                                }
                              })
                            }
                            className="px-2.5 py-1.5 rounded-lg bg-white/[0.05] hover:bg-white/[0.1] text-white border border-white/[0.1] flex items-center gap-1"
                          >
                            <Eye className="w-3.5 h-3.5" /> View Report
                          </button>
                          <button
                            type="button"
                            onClick={() => handleDownloadPdf('scope', sRep.scopeReportId, `${projectTitle}_Scope.pdf`)}
                            className="px-2.5 py-1.5 rounded-lg bg-[#00F2FE]/15 hover:bg-[#00F2FE]/25 text-[#00F2FE] border border-[#00F2FE]/30 font-semibold flex items-center gap-1"
                          >
                            <Download className="w-3.5 h-3.5" /> PDF
                          </button>
                        </div>
                      )}
                    </div>
                  );
                })()}

                {/* 3, 4, 5: Synopsis, Methodology, Progress Reports */}
                {[
                  { type: 'synopsis', label: 'Project Synopsis' },
                  { type: 'methodology', label: 'Project Methodology' },
                  { type: 'progress', label: 'Project Progress Report' }
                ].map(({ type, label }) => {
                  const latestGen = generatedReports.find((r) => r.report_type === type);
                  const isGenRunning = reportGeneratingType === type;
                  return (
                    <div key={type} className="p-3 rounded-xl bg-white/[0.02] border border-white/[0.06] flex flex-wrap items-center justify-between gap-2 text-xs">
                      <div>
                        <span className="font-semibold text-white block">{label}</span>
                        <span className="text-[10px] text-[#94A3B8] font-mono-tabular">
                          {latestGen
                            ? `v${latestGen.version} • Saved ${new Date(latestGen.created_at).toLocaleString()}`
                            : 'Not generated yet'}
                        </span>
                      </div>
                      <div className="flex items-center gap-1.5">
                        <button
                          type="button"
                          disabled={isGenRunning}
                          onClick={() => handleGenerateDocReport(type)}
                          className="px-2.5 py-1.5 rounded-lg bg-emerald-500/15 hover:bg-emerald-500/25 text-emerald-300 border border-emerald-500/30 font-semibold disabled:opacity-50"
                        >
                          {isGenRunning ? 'Generating...' : latestGen ? `Regenerate` : `Generate ${type.charAt(0).toUpperCase() + type.slice(1)}`}
                        </button>
                        {latestGen && (
                          <>
                            <button
                              type="button"
                              onClick={() =>
                                setViewingReportModal({
                                  kind: type,
                                  title: latestGen.title,
                                  version: latestGen.version,
                                  createdAt: latestGen.created_at,
                                  reportId: latestGen.report_id,
                                  sections: latestGen.sections,
                                  metrics: latestGen.metrics
                                })
                              }
                              className="px-2.5 py-1.5 rounded-lg bg-white/[0.05] hover:bg-white/[0.1] text-white border border-white/[0.1] flex items-center gap-1"
                            >
                              <Eye className="w-3.5 h-3.5" /> View
                            </button>
                            <button
                              type="button"
                              disabled={pdfDownloadingKey === `${type}_${latestGen.report_id}`}
                              onClick={() => handleDownloadPdf(type, latestGen.report_id, `${projectTitle}_${type}_v${latestGen.version}.pdf`)}
                              className="px-2.5 py-1.5 rounded-lg bg-[#00F2FE]/15 hover:bg-[#00F2FE]/25 text-[#00F2FE] border border-[#00F2FE]/30 font-semibold flex items-center gap-1"
                            >
                              <Download className="w-3.5 h-3.5" /> PDF
                            </button>
                          </>
                        )}
                      </div>
                    </div>
                  );
                })}
              </div>
            </section>
          </div>
        </>
      )}

      {/* Full In-App Complete Report Viewer Modal */}
      {viewingReportModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-[#0B0D12]/85 backdrop-blur-md">
          <div className="relative w-full max-w-4xl max-h-[88vh] rounded-2xl glass-modal border border-white/[0.14] shadow-2xl flex flex-col overflow-hidden">
            <div className="flex items-center justify-between px-6 py-4 border-b border-white/[0.08] bg-white/[0.02]">
              <div>
                <div className="flex items-center gap-2">
                  <Badge variant="glacier" size="xs">{String(viewingReportModal.kind || '').toUpperCase()}</Badge>
                  <span className="text-[11px] font-mono-tabular text-[#94A3B8]">
                    v{viewingReportModal.version || 1} • {viewingReportModal.createdAt ? new Date(viewingReportModal.createdAt).toLocaleString() : ''}
                  </span>
                </div>
                <h3 className="text-base font-bold text-white mt-1">{viewingReportModal.title}</h3>
              </div>
              <div className="flex items-center gap-2">
                {viewingReportModal.reportId && (
                  <button
                    type="button"
                    onClick={() => handleDownloadPdf(viewingReportModal.kind, viewingReportModal.reportId)}
                    className="px-3 py-1.5 rounded-lg bg-[#00F2FE] text-[#06070B] text-xs font-bold flex items-center gap-1.5"
                  >
                    <Download className="w-3.5 h-3.5" /> Download PDF
                  </button>
                )}
                <button
                  onClick={() => setViewingReportModal(null)}
                  className="p-1.5 rounded-lg text-[#94A3B8] hover:text-white hover:bg-white/[0.06]"
                >
                  <X className="w-5 h-5" />
                </button>
              </div>
            </div>

            <div className="p-6 space-y-5 overflow-y-auto text-xs">
              {viewingReportModal.metrics && viewingReportModal.kind === 'progress' && (
                <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                  <div className="p-3 rounded-xl bg-white/[0.03] border border-white/[0.08]">
                    <span className="text-[10px] text-[#94A3B8] block">Actual Progress</span>
                    <span className="text-lg font-bold text-emerald-400 font-mono-tabular">
                      {viewingReportModal.metrics.actual_progress_percentage}%
                    </span>
                  </div>
                  <div className="p-3 rounded-xl bg-white/[0.03] border border-white/[0.08]">
                    <span className="text-[10px] text-[#94A3B8] block">Tasks Done / Total</span>
                    <span className="text-lg font-bold text-white font-mono-tabular">
                      {viewingReportModal.metrics.completed_tasks_count} / {viewingReportModal.metrics.total_tasks}
                    </span>
                  </div>
                  <div className="p-3 rounded-xl bg-white/[0.03] border border-white/[0.08]">
                    <span className="text-[10px] text-[#94A3B8] block">In Progress</span>
                    <span className="text-lg font-bold text-[#38BDF8] font-mono-tabular">
                      {viewingReportModal.metrics.in_progress_tasks_count}
                    </span>
                  </div>
                  <div className="p-3 rounded-xl bg-white/[0.03] border border-white/[0.08]">
                    <span className="text-[10px] text-[#94A3B8] block">Milestones Done</span>
                    <span className="text-lg font-bold text-[#14B8A6] font-mono-tabular">
                      {viewingReportModal.metrics.completed_milestones_count}
                    </span>
                  </div>
                </div>
              )}

              {Object.entries(viewingReportModal.sections || {}).map(([key, val]) => (
                <div key={key} className="p-4 rounded-xl bg-white/[0.02] border border-white/[0.06] space-y-1.5">
                  <h4 className="text-xs font-bold text-[#38BDF8] uppercase tracking-wider font-mono-tabular">
                    {key.replace(/_/g, ' ')}
                  </h4>
                  {Array.isArray(val) ? (
                    val.length > 0 ? (
                      <ul className="space-y-1 text-[#E2E8F0] list-disc list-inside">
                        {val.map((item, i) => (
                          <li key={i} className="leading-relaxed">
                            {typeof item === 'object' ? JSON.stringify(item) : String(item)}
                          </li>
                        ))}
                      </ul>
                    ) : (
                      <p className="text-[#64748B]">None recorded.</p>
                    )
                  ) : typeof val === 'object' && val !== null ? (
                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                      {Object.entries(val).map(([subK, subV]) => (
                        <div key={subK} className="p-2 rounded bg-black/30 border border-white/[0.04]">
                          <span className="text-[10px] text-[#94A3B8] uppercase block">{subK.replace(/_/g, ' ')}</span>
                          <span className="text-[#F1F5F9]">{String(subV)}</span>
                        </div>
                      ))}
                    </div>
                  ) : (
                    <p className="text-[#E2E8F0] leading-relaxed whitespace-pre-line">{String(val || 'Not specified.')}</p>
                  )}
                </div>
              ))}
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
