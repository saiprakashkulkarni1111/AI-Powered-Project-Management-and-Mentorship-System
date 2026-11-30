import React, { useState, useEffect } from 'react';
import { useApp } from '../../context/AppContext';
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
  FolderGit2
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
  'Multi-Agent Synthesis'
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
    mentorMessages,
    sendMentorMessage,
    generatedReports,
    generateProjectReport
  } = useApp();

  // Primary Input States
  const [projectTitle, setProjectTitle] = useState(projectBlueprint?.projectTitle || project?.title || '');
  const [idea, setIdea] = useState(projectBlueprint?.idea || '');
  const [domain, setDomain] = useState('Cybersecurity & Information Assurance');
  const [customDomain, setCustomDomain] = useState('');
  const [skillsText, setSkillsText] = useState((studentProfile?.skills || []).join(', '));
  const [academicLevel, setAcademicLevel] = useState(studentProfile?.academicLevel || 'Undergraduate');
  const [customAcademicLevel, setCustomAcademicLevel] = useState('');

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

  // Sync inputs if blueprint updates
  useEffect(() => {
    if (projectBlueprint) {
      if (projectBlueprint.projectTitle) setProjectTitle(projectBlueprint.projectTitle);
      if (projectBlueprint.idea) setIdea(projectBlueprint.idea);
      if (projectBlueprint.reportId) setPreviousReportId(projectBlueprint.reportId);
    }
  }, [projectBlueprint]);

  // Load history on mount
  useEffect(() => {
    if (loadFeasibilityHistory && project?.id) {
      loadFeasibilityHistory(project.id);
    }
  }, [project?.id]);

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

  const handleReport = async (type) => {
    setError('');
    try {
      const report = await generateProjectReport(type);
      const blob = new Blob([report.content], { type: 'text/plain;charset=utf-8' });
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement('a');
      anchor.href = url;
      anchor.download = report.name;
      anchor.click();
      URL.revokeObjectURL(url);
    } catch (reportError) {
      setError(reportError.message);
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
        {(blueprintGenerating || activeReport) && (
          <div className="grid grid-cols-1 sm:grid-cols-5 gap-2 pt-2">
            {agentStages.map((stage, index) => {
              const isCurrent = index === 0 && blueprintGenerating;
              const isComplete = index === 0 && !blueprintGenerating && Boolean(activeReport);
              const isPending = index > 0;
              return (
                <div
                  key={stage}
                  className={`p-2.5 rounded-lg border text-[10px] transition-all ${
                    isCurrent
                      ? 'bg-[#F59E0B]/10 border-[#F59E0B]/40 text-[#F59E0B] shadow-sm'
                      : isComplete
                      ? 'bg-emerald-500/10 border-emerald-500/30 text-emerald-400'
                      : 'bg-white/[0.02] border-white/[0.06] text-[#94A3B8]'
                  }`}
                >
                  <div className="flex items-center gap-1.5 mb-1">
                    {isComplete ? (
                      <CheckCircle2 className="w-3.5 h-3.5 text-emerald-400" />
                    ) : isCurrent ? (
                      <span className="w-2 h-2 rounded-full bg-[#F59E0B] animate-ping" />
                    ) : (
                      <Clock className="w-3 h-3 text-white/30" />
                    )}
                    <span className="font-mono-tabular font-semibold">Stage {index + 1}</span>
                    {isPending && (
                      <span className="text-[9px] px-1 py-0.2 rounded bg-white/[0.05] text-[#94A3B8]">Pending</span>
                    )}
                  </div>
                  <span className="font-medium block truncate">{stage}</span>
                </div>
              );
            })}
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

              {/* Overall Score Meter */}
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

          {/* Section 2: Downstream Multi-Agent Plan (Scope, Technology, Weekly Plan) */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
            {/* Scope Boundaries - Stage 2 */}
            <section className="glass-panel rounded-2xl p-5 space-y-3 border-white/[0.08]">
              <div className="flex items-center justify-between">
                <h4 className="text-sm font-semibold text-[#F1F5F9] flex items-center gap-2">
                  <Target className="w-4 h-4 text-[#38BDF8]" /> Project Scope & Objectives (Stage 2)
                </h4>
                {projectBlueprint.scope?.inScope?.length > 0 ? (
                  <Badge variant="emerald" size="xs">Generated</Badge>
                ) : (
                  <Badge variant="amber" size="xs">Pending Teammate Agent</Badge>
                )}
              </div>

              {projectBlueprint.scope?.inScope?.length > 0 ? (
                <>
                  <p className="text-xs text-[#CBD5E1] leading-relaxed">
                    {projectBlueprint.scope.objective || activeReport.refinedProblemStatement}
                  </p>
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs pt-1">
                    <div>
                      <span className="text-emerald-400 font-semibold block mb-1">In-Scope Deliverables</span>
                      {projectBlueprint.scope.inScope.map((item, idx) => (
                        <p key={idx} className="text-[#94A3B8] mb-1">• {item}</p>
                      ))}
                    </div>
                    <div>
                      <span className="text-[#F43F5E] font-semibold block mb-1">Guardrails / Out-of-Scope</span>
                      {(projectBlueprint.scope.outOfScope || []).map((item, idx) => (
                        <p key={idx} className="text-[#94A3B8] mb-1">• {item}</p>
                      ))}
                    </div>
                  </div>
                </>
              ) : (
                <div className="p-3.5 rounded-xl bg-white/[0.02] border border-white/[0.06] space-y-2 text-xs">
                  <p className="text-[#94A3B8] leading-relaxed">
                    Assigned to teammate's <strong className="text-white">Scope Definition Agent</strong>. 
                    The Feasibility Agent has prepared the refined objective contract payload:
                  </p>
                  <div className="p-2.5 rounded-lg bg-black/40 border border-white/[0.05] text-[#CBD5E1] text-[11px] font-mono-tabular">
                    <span className="text-[#38BDF8] font-bold block mb-0.5">Refined Problem Statement (Downstream Hand-off):</span>
                    "{activeReport.refinedProblemStatement || projectBlueprint?.idea}"
                  </div>
                  <div className="flex items-center justify-between text-[11px] text-[#94A3B8] pt-1">
                    <span>Hand-off Contract: <strong className="text-white">DownstreamScopeContext</strong></span>
                    <span className="text-emerald-400 font-mono-tabular">Payload Synthesized</span>
                  </div>
                </div>
              )}
            </section>

            {/* Recommended Tech Stack - Stage 3 */}
            <section className="glass-panel rounded-2xl p-5 space-y-3 border-white/[0.08]">
              <div className="flex items-center justify-between">
                <h4 className="text-sm font-semibold text-[#F1F5F9] flex items-center gap-2">
                  <Sparkles className="w-4 h-4 text-[#F59E0B]" /> Recommended Technology Stack (Stage 3)
                </h4>
                {projectBlueprint.technologyStack?.length > 0 ? (
                  <Badge variant="emerald" size="xs">Generated</Badge>
                ) : (
                  <Badge variant="amber" size="xs">Pending Teammate Agent</Badge>
                )}
              </div>

              {projectBlueprint.technologyStack?.length > 0 ? (
                <div className="space-y-2">
                  {projectBlueprint.technologyStack.map((item, idx) => (
                    <div key={idx} className="p-2.5 rounded-lg bg-white/[0.03] border border-white/[0.05]">
                      <span className="text-[10px] text-[#F59E0B] font-mono-tabular font-semibold uppercase">{item.category}</span>
                      <p className="text-xs text-[#F1F5F9] font-semibold">{item.recommendation}</p>
                      <p className="text-[11px] text-[#94A3B8] mt-0.5">{item.reasoning}</p>
                    </div>
                  ))}
                </div>
              ) : (
                <div className="p-3.5 rounded-xl bg-white/[0.02] border border-white/[0.06] space-y-2 text-xs">
                  <p className="text-[#94A3B8] leading-relaxed">
                    Assigned to teammate's <strong className="text-white">Technology Stack Recommendation Agent</strong>.
                    Feasibility analysis has compiled the student technical baseline:
                  </p>
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 text-[11px]">
                    <div className="p-2 rounded bg-black/40 border border-white/[0.05]">
                      <span className="text-[#94A3B8] block mb-0.5 font-semibold">Student Verified Skills:</span>
                      <span className="text-white font-mono-tabular">{(studentProfile?.skills || []).join(', ') || 'General CS'}</span>
                    </div>
                    <div className="p-2 rounded bg-black/40 border border-white/[0.05]">
                      <span className="text-[#EC4899] block mb-0.5 font-semibold">Feasibility Skill Gaps ({activeReport.skillGaps?.length || 0}):</span>
                      <span className="text-white font-mono-tabular">{activeReport.skillGaps?.slice(0, 2).join(', ') || 'None identified'}</span>
                    </div>
                  </div>
                  <p className="text-[11px] text-[#94A3B8]">
                    Downstream agent will evaluate these skill gaps and recommend optimal stack architectures with reasoning.
                  </p>
                </div>
              )}
            </section>
          </div>

          {/* Section 3: Week-wise Milestones - Stage 4 */}
          <section className="glass-panel rounded-2xl p-5 space-y-4 border-white/[0.08]">
            <div className="flex items-center justify-between">
              <h4 className="text-sm font-semibold text-[#F1F5F9] flex items-center gap-2">
                <Layers className="w-4 h-4 text-[#38BDF8]" /> Week-wise Milestone & Sprint Plan (Stage 4)
              </h4>
              {projectBlueprint.weeklyPlan?.length > 0 ? (
                <Badge variant="emerald" size="xs">Generated</Badge>
              ) : (
                <Badge variant="amber" size="xs">Pending Teammate Agent</Badge>
              )}
            </div>

            {projectBlueprint.weeklyPlan?.length > 0 ? (
              <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3">
                {projectBlueprint.weeklyPlan.map((week, idx) => (
                  <div key={idx} className="p-3.5 rounded-xl bg-white/[0.03] border border-white/[0.06] space-y-1">
                    <span className="text-[10px] text-[#38BDF8] font-mono-tabular font-bold">
                      WEEK {week.week || idx + 1}
                    </span>
                    <p className="text-xs text-[#F1F5F9] font-semibold">{week.title}</p>
                    <p className="text-[11px] text-[#94A3B8] leading-relaxed">{week.outcome}</p>
                  </div>
                ))}
              </div>
            ) : (
              <div className="p-4 rounded-xl bg-white/[0.02] border border-white/[0.06] space-y-3 text-xs">
                <p className="text-[#94A3B8] leading-relaxed">
                  Assigned to teammate's <strong className="text-white">Milestone & Timeline Planning Agent</strong>.
                  Sprint distribution parameters established by the Feasibility Agent:
                </p>
                <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5 text-[11px]">
                  <div className="p-2.5 rounded-lg bg-black/40 border border-white/[0.05]">
                    <span className="text-[#94A3B8] block">Project Duration</span>
                    <span className="text-white font-bold font-mono-tabular text-sm">{durationWeeks || 12} Weeks</span>
                  </div>
                  <div className="p-2.5 rounded-lg bg-black/40 border border-white/[0.05]">
                    <span className="text-[#94A3B8] block">Weekly Development Time</span>
                    <span className="text-white font-bold font-mono-tabular text-sm">{availableHours || 15} Hours / Wk</span>
                  </div>
                  <div className="p-2.5 rounded-lg bg-black/40 border border-white/[0.05]">
                    <span className="text-[#94A3B8] block">Team Capacity</span>
                    <span className="text-white font-bold font-mono-tabular text-sm">{teamSize || 1} Member(s)</span>
                  </div>
                </div>
                <p className="text-[11px] text-[#94A3B8]">
                  When integrated, the milestone agent will decompose this {durationWeeks || 12}-week timeline into weekly deliverable sprints.
                </p>
              </div>
            )}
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

            {/* On-demand Artifacts */}
            <section className="glass-panel rounded-2xl p-5 space-y-3 border-white/[0.08]">
              <h4 className="text-sm font-semibold text-[#F1F5F9] flex items-center gap-2">
                <FileText className="w-4 h-4 text-emerald-400" /> Academic Documentation Artifacts
              </h4>
              <p className="text-xs text-[#94A3B8]">
                Export IEEE/Capstone standard deliverable documentation generated from this feasibility analysis.
              </p>
              <div className="flex flex-wrap gap-2 pt-1">
                {['synopsis', 'methodology', 'progress'].map((type) => (
                  <button
                    key={type}
                    onClick={() => handleReport(type)}
                    className="px-3.5 py-1.5 rounded-lg bg-white/[0.05] border border-white/[0.08] text-xs text-[#F1F5F9] hover:border-[#38BDF8]/40 hover:bg-white/[0.08] transition-all"
                  >
                    Generate {type.toUpperCase()}
                  </button>
                ))}
              </div>
              {generatedReports.length > 0 && (
                <p className="text-[11px] text-emerald-400 font-mono-tabular">
                  ✓ {generatedReports.length} report artifact(s) downloaded.
                </p>
              )}
            </section>
          </div>
        </>
      )}
    </div>
  );
};
