import React, { useEffect, useRef, useState } from 'react';
import { useApp } from '../../context/AppContext';
import { api } from '../../services/api';
import {
  Bot,
  CheckCircle2,
  FileText,
  Mic,
  MicOff,
  MessageSquare,
  Send,
  Sparkles,
  Square,
  Volume2,
  Target,
  TriangleAlert,
  Zap
} from 'lucide-react';
import { Badge } from '../common/Badge';
import { useVoiceConversation } from '../../hooks/useVoiceConversation';
import { downloadMarkdownAsPdf } from '../../utils/downloadPdf';

const agentStages = [
  'Feasibility Analysis Agent',
  'Scope Definition Agent',
  'Technology Stack Agent',
  'Milestone Planning Agent',
  'Risk Assessment Agent'
];

const toLines = (value) =>
  value.split('\n').map((line) => line.trim()).filter(Boolean);

export const ProjectBlueprint = () => {
  const {
    currentUser,
    studentProfile,
    saveStudentProfile,
    activeProject,
    projectDetails,
    createProject,
    updateProjectMilestone,
    blueprintGenerating,
    submitProjectCheckin,
    generateProjectDocument,
    syncProjectTokenUsage,
    workspaceError
  } = useApp();
  const [title, setTitle] = useState('');
  const [domain, setDomain] = useState('');
  const [duration, setDuration] = useState(12);
  const [teamSize, setTeamSize] = useState(1);
  const [skills, setSkills] = useState((currentUser.profile?.skills || []).join(', '));
  const [problemStatement, setProblemStatement] = useState('');
  const [samples, setSamples] = useState([]);
  const [sampleError, setSampleError] = useState('');
  const [activeStage, setActiveStage] = useState(null);
  const [error, setError] = useState('');
  const [completedTasks, setCompletedTasks] = useState('');
  const [blockers, setBlockers] = useState('');
  const [delayDays, setDelayDays] = useState(0);
  const [studentMessage, setStudentMessage] = useState('');
  const [submittingCheckin, setSubmittingCheckin] = useState(false);
  const [generatingType, setGeneratingType] = useState('');
  const [downloadingPdf, setDownloadingPdf] = useState(false);
  const [selectedDocumentId, setSelectedDocumentId] = useState('');
  const [autoSendVoice, setAutoSendVoice] = useState(false);
  const previousListeningRef = useRef(false);
  const submittingCheckinRef = useRef(false);
  const voice = useVoiceConversation({
    onTranscriptChange: setStudentMessage,
    onTokenUsageChange: syncProjectTokenUsage,
    projectId: activeProject?.id
  });

  useEffect(() => {
    let active = true;
    api.getProjectSamples()
      .then((items) => {
        if (active) setSamples(items);
      })
      .catch((loadError) => {
        if (active) setSampleError(loadError.message);
      });
    return () => {
      active = false;
    };
  }, []);

  const documents = projectDetails?.documents || [];
  const selectedDocument =
    documents.find((document) => document.id === selectedDocumentId) ||
    documents[0] ||
    null;

  const useSample = (sample) => {
    setTitle(sample.title);
    setDomain(sample.domain);
    setProblemStatement(sample.problem_statement);
  };

  const handleGenerate = async (event) => {
    event.preventDefault();
    setError('');
    if (!title.trim() || !domain.trim() || !problemStatement.trim()) {
      setError('Enter a project title, domain, and problem statement.');
      return;
    }

    const studentSkills = skills.split(',').map((skill) => skill.trim()).filter(Boolean);
    saveStudentProfile({ ...studentProfile, skills: studentSkills });
    setActiveStage(0);
    try {
      await createProject({
        title: title.trim(),
        domain: domain.trim(),
        target_duration_weeks: Number(duration),
        team_size: Number(teamSize),
        student_skills: studentSkills,
        problem_statement: problemStatement.trim()
      });
      setActiveStage(agentStages.length);
    } catch (generationError) {
      setError(generationError.message);
      setActiveStage(null);
    }
  };

  const submitCheckin = async (message) => {
    if (!message.trim() || submittingCheckinRef.current) return;
    submittingCheckinRef.current = true;
    previousListeningRef.current = false;
    voice.stopListening();
    setError('');
    setSubmittingCheckin(true);
    try {
      const response = await submitProjectCheckin({
        completed_tasks: toLines(completedTasks),
        blockers: toLines(blockers),
        delay_days: Number(delayDays),
        student_message: message.trim()
      });
      const reply = response.checkin.mentor_response?.mentor_reply;
      if (reply) voice.speakIfEnabled(reply, response.checkin.id);
      setStudentMessage('');
      setCompletedTasks('');
      setBlockers('');
      setDelayDays(0);
    } catch (checkinError) {
      setError(checkinError.message);
    } finally {
      submittingCheckinRef.current = false;
      setSubmittingCheckin(false);
    }
  };

  const handleCheckin = (event) => {
    event.preventDefault();
    submitCheckin(studentMessage);
  };

  useEffect(() => {
    if (
      previousListeningRef.current &&
      !voice.listening &&
      autoSendVoice &&
      voice.transcript.trim() &&
      studentMessage.trim() &&
      !submittingCheckinRef.current
    ) {
      submitCheckin(studentMessage);
    }
    previousListeningRef.current = voice.listening;
  }, [autoSendVoice, studentMessage, voice.listening, voice.transcript]);

  const handleDocument = async (docType) => {
    setError('');
    setGeneratingType(docType);
    try {
      const document = await generateProjectDocument(docType);
      setSelectedDocumentId(document.id);
    } catch (documentError) {
      setError(documentError.message);
    } finally {
      setGeneratingType('');
    }
  };

  const downloadDocument = () => {
    if (!selectedDocument) return;
    const blob = new Blob([selectedDocument.full_markdown], {
      type: 'text/markdown;charset=utf-8'
    });
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement('a');
    anchor.href = url;
    anchor.download = `${selectedDocument.title.replace(/[^a-z0-9-_]+/gi, '-')}.md`;
    anchor.click();
    URL.revokeObjectURL(url);
  };

  const downloadDocumentPdf = async () => {
    if (!selectedDocument || downloadingPdf) return;
    setError('');
    setDownloadingPdf(true);
    try {
      await downloadMarkdownAsPdf({
        title: selectedDocument.title,
        summary: selectedDocument.summary,
        docType: selectedDocument.doc_type,
        generatedAt: selectedDocument.generated_at,
        markdown: selectedDocument.full_markdown || ''
      });
    } catch (pdfError) {
      setError(`Unable to generate PDF: ${pdfError.message}`);
    } finally {
      setDownloadingPdf(false);
    }
  };

  const copyDocument = async () => {
    if (!selectedDocument) return;
    try {
      await navigator.clipboard.writeText(selectedDocument.full_markdown);
    } catch (copyError) {
      setError(`Unable to copy the document: ${copyError.message}`);
    }
  };

  const feasibility = activeProject?.feasibility;
  const planWeeks = activeProject?.timeline?.weeks || [];
  const risks = activeProject?.risk_assessment?.risks || [];
  const checkins = projectDetails?.checkins || [];

  return (
    <div className="space-y-6">
      <div className="glass-panel rounded-2xl p-6 border-white/[0.08] space-y-5">
        <div className="flex flex-col sm:flex-row sm:items-start justify-between gap-3">
          <div>
            <Badge variant="amber" size="xs">MULTI-AGENT PROJECT BLUEPRINT</Badge>
            <h3 className="text-lg font-semibold text-[#F1F5F9] mt-2">
              Turn a rough idea into an actionable academic plan
            </h3>
            <p className="text-xs text-[#94A3B8] mt-1 max-w-2xl">
              Submit a project idea to run the feasibility, scope, technology, milestone, and risk agents.
            </p>
          </div>
          <Bot className="w-7 h-7 text-[#F59E0B]" strokeWidth={1.5} />
        </div>

        <form onSubmit={handleGenerate} className="space-y-4">
          <div className="space-y-2">
            <span className="text-xs font-medium text-[#94A3B8]">Try a sample idea</span>
            <div className="flex flex-wrap gap-2">
              {samples.map((sample) => (
                <button
                  type="button"
                  key={sample.title}
                  onClick={() => useSample(sample)}
                  className="px-3 py-1.5 rounded-full glass-input text-[11px] text-[#CBD5E1]"
                >
                  Try: {sample.title}
                </button>
              ))}
            </div>
            {sampleError && <p role="alert" className="text-xs text-[#F43F5E]">{sampleError}</p>}
          </div>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
            <label className="space-y-1.5">
              <span className="text-xs font-medium text-[#94A3B8]">Project title</span>
              <input value={title} onChange={(event) => setTitle(event.target.value)} required className="w-full text-xs px-3 py-2 rounded-lg glass-input" />
            </label>
            <label className="space-y-1.5">
              <span className="text-xs font-medium text-[#94A3B8]">Domain</span>
              <input value={domain} onChange={(event) => setDomain(event.target.value)} required className="w-full text-xs px-3 py-2 rounded-lg glass-input" />
            </label>
            <label className="space-y-1.5">
              <span className="text-xs font-medium text-[#94A3B8]">Target duration (weeks)</span>
              <input type="number" min="1" max="52" value={duration} onChange={(event) => setDuration(event.target.value)} required className="w-full text-xs px-3 py-2 rounded-lg glass-input" />
            </label>
            <label className="space-y-1.5">
              <span className="text-xs font-medium text-[#94A3B8]">Team size</span>
              <input type="number" min="1" max="20" value={teamSize} onChange={(event) => setTeamSize(event.target.value)} required className="w-full text-xs px-3 py-2 rounded-lg glass-input" />
            </label>
            <label className="md:col-span-2 space-y-1.5">
              <span className="text-xs font-medium text-[#94A3B8]">Student skills (comma separated)</span>
              <input value={skills} onChange={(event) => setSkills(event.target.value)} placeholder="Python, data analysis..." className="w-full text-xs px-3 py-2 rounded-lg glass-input" />
            </label>
          </div>
          <label className="block space-y-1.5">
            <span className="text-xs font-medium text-[#94A3B8]">Problem statement *</span>
            <textarea rows={3} value={problemStatement} onChange={(event) => setProblemStatement(event.target.value)} placeholder="Describe the problem, intended users, and expected outcome..." className="w-full text-xs px-3 py-2 rounded-lg glass-input resize-none" />
          </label>
          <button type="submit" disabled={blueprintGenerating} className="px-4 py-2 rounded-xl bg-[#F59E0B] text-[#0B0D12] text-xs font-bold disabled:opacity-60 flex items-center gap-2">
            <Sparkles className="w-4 h-4" />
            {blueprintGenerating ? 'Running planning agents...' : 'Generate complete blueprint'}
          </button>
        </form>

        {(blueprintGenerating || activeStage !== null) && (
          <div className="grid grid-cols-1 sm:grid-cols-5 gap-2">
            {agentStages.map((stage, index) => {
              const isComplete = activeStage === agentStages.length || index < activeStage;
              return (
                <div key={stage} className="p-2 rounded-lg bg-white/[0.03] border border-white/[0.06] text-[10px] text-[#94A3B8]">
                  <div className="flex items-center gap-1.5 mb-1">
                    {isComplete ? <CheckCircle2 className="w-3.5 h-3.5 text-emerald-400" /> : <span className="w-2 h-2 rounded-full bg-[#F59E0B] animate-pulse" />}
                    <span>Agent {index + 1}</span>
                  </div>
                  {stage}
                </div>
              );
            })}
          </div>
        )}
        {(error || workspaceError) && <p role="alert" className="text-xs text-[#F43F5E]">{error || workspaceError}</p>}
      </div>

      {activeProject && (
        <>
          <div className="glass-panel rounded-2xl p-4 flex items-center justify-between gap-4 border-white/[0.08]">
            <div className="min-w-0">
              <span className="text-[10px] font-mono-tabular uppercase tracking-wider text-[#94A3B8]">Active project</span>
              <h3 className="text-sm font-semibold text-[#F1F5F9] truncate">{activeProject.title}</h3>
            </div>
            <div className="shrink-0 flex items-center gap-2 text-right">
              <Zap className="h-4 w-4 text-[#FF6B00]" />
              <div>
                <span className="block text-[10px] font-mono-tabular text-[#94A3B8]">AI Tokens Used</span>
                <span className="font-mono-tabular text-sm font-semibold text-[#FF6B00]">
                  {Number(activeProject?.token_usage?.total_tokens ?? 0).toLocaleString()}
                </span>
              </div>
            </div>
          </div>
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
            <section className="glass-panel rounded-2xl p-5 space-y-3">
              <h4 className="text-sm font-semibold text-[#F1F5F9] flex items-center gap-2">
                <Target className="w-4 h-4 text-[#38BDF8]" /> Feasibility & Scope
              </h4>
              <div className="flex items-center gap-2">
                <span className="text-2xl font-bold font-mono-tabular text-emerald-400">{feasibility?.feasibility_score ?? '—'}</span>
                <Badge variant="emerald" size="xs">{feasibility?.summary_verdict || 'No assessment'}</Badge>
              </div>
              <p className="text-xs text-[#94A3B8]">Technical: {feasibility?.technical_feasibility}</p>
              <p className="text-xs text-[#94A3B8]">Time: {feasibility?.time_feasibility}</p>
              <p className="text-xs text-[#94A3B8]">Resources: {feasibility?.resource_feasibility}</p>
              <p className="text-xs text-[#F1F5F9]">{feasibility?.objective}</p>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
                <div><span className="text-emerald-400 block mb-1">In scope</span>{(feasibility?.in_scope || []).map((item) => <p key={item} className="text-[#94A3B8] mb-1">• {item}</p>)}</div>
                <div><span className="text-[#F43F5E] block mb-1">Out of scope</span>{(feasibility?.out_of_scope || []).map((item) => <p key={item} className="text-[#94A3B8] mb-1">• {item}</p>)}</div>
              </div>
            </section>

            <section className="glass-panel rounded-2xl p-5 space-y-3">
              <h4 className="text-sm font-semibold text-[#F1F5F9] flex items-center gap-2">
                <Sparkles className="w-4 h-4 text-[#F59E0B]" /> Recommended Technology Stack
              </h4>
              {(activeProject.tech_stack?.recommendations || []).map((item) => (
                <div key={`${item.layer}-${item.chosen_tech}`} className="p-2.5 rounded-lg bg-white/[0.03] border border-white/[0.05]">
                  <span className="text-[10px] text-[#F59E0B] font-mono-tabular">{item.layer}</span>
                  <p className="text-xs text-[#F1F5F9] font-semibold">{item.chosen_tech}</p>
                  <p className="text-[11px] text-[#94A3B8]">{item.reasoning}</p>
                  <p className="text-[10px] text-[#94A3B8]">Learning curve: {item.learning_curve}</p>
                  <p className="text-[10px] text-[#94A3B8]">Alternatives: {(item.rejected_alternatives || []).join(', ')}</p>
                </div>
              ))}
            </section>
          </div>

          <section className="glass-panel rounded-2xl p-5 space-y-4">
            <h4 className="text-sm font-semibold text-[#F1F5F9]">Week-wise Milestone Plan</h4>
            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3">
              {planWeeks.map((week) => (
                <div key={week.week_number} className="p-3 rounded-xl bg-white/[0.03] border border-white/[0.06] space-y-2">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-[10px] text-[#38BDF8] font-mono-tabular">WEEK {week.week_number}</span>
                    <select
                      value={week.status}
                      onChange={async (event) => {
                        try {
                          await updateProjectMilestone(week.week_number, { status: event.target.value });
                        } catch (updateError) {
                          setError(updateError.message);
                        }
                      }}
                      className="text-[10px] px-2 py-1 rounded-lg glass-input"
                    >
                      {['pending', 'in_progress', 'completed', 'adjusted'].map((status) => <option key={status} value={status}>{status.replace('_', ' ')}</option>)}
                    </select>
                  </div>
                  <p className="text-xs text-[#F1F5F9] font-semibold">{week.phase_name}</p>
                  <p className="text-[11px] text-[#94A3B8]">{(week.objectives || []).join(' ')}</p>
                  <p className="text-[11px] text-[#94A3B8]">Deliverables: {(week.deliverables || []).join(' • ')}</p>
                  <p className="text-[10px] text-[#94A3B8]">Verify: {(week.verification_criteria || []).join(' • ')}</p>
                  <p className="text-[10px] text-[#94A3B8]">{week.estimated_hours} hours estimated</p>
                </div>
              ))}
            </div>
            {(activeProject.plan_revisions || []).map((revision, index) => (
              <div key={`${revision.created_at}-${index}`} className="text-xs text-[#F59E0B]">
                Plan revision: {revision.summary}
              </div>
            ))}
          </section>

          <section className="glass-panel rounded-2xl p-5 space-y-3">
            <h4 className="text-sm font-semibold text-[#F1F5F9] flex items-center gap-2">
              <TriangleAlert className="w-4 h-4 text-[#F43F5E]" /> Risks & Mitigation
            </h4>
            {risks.map((risk, index) => (
              <div key={`${risk.title}-${index}`} className="flex flex-col sm:flex-row sm:items-center gap-2 p-2.5 rounded-lg bg-white/[0.03] border border-white/[0.05] text-xs">
                <Badge variant={risk.severity?.toLowerCase() === 'high' ? 'coral' : 'amber'} size="xs">{risk.severity}</Badge>
                <span className="text-[#F1F5F9] font-medium">{risk.title}</span>
                <span className="text-[#94A3B8]">{risk.category} • {Math.round((risk.probability || 0) * 100)}%</span>
                <span className="text-[#94A3B8] sm:ml-auto">{risk.early_warning_sign}</span>
                <span className="text-[#94A3B8]">{(risk.mitigation_steps || []).join(' • ')}</span>
                <span className="text-[#94A3B8]">Fallback: {risk.fallback_plan}</span>
              </div>
            ))}
          </section>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
            <section className="glass-panel rounded-2xl p-5 space-y-3">
              <h4 className="text-sm font-semibold text-[#F1F5F9] flex items-center gap-2">
                <MessageSquare className="w-4 h-4 text-[#38BDF8]" /> Conversational Mentor & Weekly Check-in
              </h4>
              <div className="max-h-48 overflow-y-auto space-y-2">
                {checkins.length === 0 && <p className="text-xs text-[#94A3B8]">Submit a weekly check-in to receive mentor guidance.</p>}
                {checkins.map((checkin) => (
                  <div key={checkin.id} className="p-2.5 rounded-lg bg-[#38BDF8]/10 text-xs text-[#F1F5F9]">
                    <div className="flex items-center justify-between gap-2">
                      <p className="text-[10px] text-[#94A3B8]">{checkin.progress_assessment} • {new Date(checkin.created_at).toLocaleString()}</p>
                      {checkin.mentor_response?.mentor_reply && (
                        <button
                          type="button"
                          onClick={() => voice.activeSpeechId === checkin.id
                            ? voice.stopSpeaking()
                            : voice.speak(checkin.mentor_response.mentor_reply, checkin.id)}
                          className="p-1 rounded-md text-[#00F2FE] hover:bg-[#00F2FE]/10"
                          disabled={!voice.speechSynthesisSupported}
                          aria-label={voice.activeSpeechId === checkin.id ? 'Stop mentor reply playback' : 'Play mentor reply'}
                          title={voice.activeSpeechId === checkin.id ? 'Stop playback' : 'Read reply aloud'}
                        >
                          {voice.activeSpeechId === checkin.id
                            ? <Square className="w-3.5 h-3.5" />
                            : <Volume2 className="w-3.5 h-3.5" />}
                        </button>
                      )}
                    </div>
                    <p className="mt-1">{checkin.mentor_response?.mentor_reply}</p>
                    {(checkin.action_items || []).map((item) => <p key={item} className="mt-1 text-[#CBD5E1]">• {item}</p>)}
                  </div>
                ))}
              </div>
              <form onSubmit={handleCheckin} className="space-y-2">
                <textarea rows={2} value={completedTasks} onChange={(event) => setCompletedTasks(event.target.value)} placeholder="Completed tasks (one per line)" className="w-full text-xs px-3 py-2 rounded-lg glass-input resize-none" />
                <textarea rows={2} value={blockers} onChange={(event) => setBlockers(event.target.value)} placeholder="Blockers (one per line)" className="w-full text-xs px-3 py-2 rounded-lg glass-input resize-none" />
                <input type="number" min="0" value={delayDays} onChange={(event) => setDelayDays(event.target.value)} placeholder="Delay days" className="w-full text-xs px-3 py-2 rounded-lg glass-input" />
                <div className="flex gap-2">
                  <input required value={studentMessage} onChange={(event) => setStudentMessage(event.target.value)} placeholder="Message for your mentor..." className="min-w-0 flex-1 text-xs px-3 py-2 rounded-lg glass-input" />
                  <button
                    type="button"
                    onClick={() => voice.toggleListening(studentMessage)}
                    disabled={
                      (!voice.speechRecognitionSupported && !voice.mediaRecorderSupported) ||
                      submittingCheckin ||
                      voice.requestingMicrophone ||
                      voice.transcribing
                    }
                    className={`relative px-3 rounded-lg border transition-colors disabled:opacity-50 ${voice.listening ? 'border-[#00F2FE]/70 text-[#00F2FE]' : 'border-white/[0.08] text-[#94A3B8] hover:text-[#00F2FE]'}`}
                    aria-label={voice.listening ? 'Stop voice input' : 'Start voice input'}
                    title={voice.listening ? 'Stop voice input' : 'Dictate a message'}
                  >
                    {voice.listening && <span className="absolute inset-0 rounded-lg bg-[#00F2FE]/10 animate-pulse" />}
                    {voice.listening
                      ? <MicOff className="relative w-4 h-4" />
                      : <Mic className="relative w-4 h-4" />}
                  </button>
                  <button disabled={submittingCheckin} className="px-3 rounded-lg bg-[#38BDF8] text-[#0B0D12] disabled:opacity-50" aria-label="Send weekly check-in"><Send className="w-4 h-4" /></button>
                </div>
                {voice.listening && (
                  <p className="flex items-center gap-2 text-[11px] text-[#00F2FE]" aria-live="polite">
                    <span className="w-2 h-2 rounded-full bg-[#00F2FE] animate-pulse" />
                    {voice.useBackendTranscription
                      ? 'Recording… Click the mic again to stop (60-second limit).'
                      : `Listening${voice.transcript ? `: ${voice.transcript}` : '…'}`}
                  </p>
                )}
                {voice.requestingMicrophone && (
                  <p className="text-[11px] text-[#94A3B8]" aria-live="polite">Waiting for microphone access…</p>
                )}
                {voice.transcribing && (
                  <p className="text-[11px] text-[#00F2FE]" aria-live="polite">Transcribing audio…</p>
                )}
                {!voice.speechRecognitionSupported && !voice.mediaRecorderSupported && (
                  <p className="text-[11px] text-[#94A3B8]">Voice input is unavailable in this browser. You can still type your message.</p>
                )}
                {voice.error && <p role="alert" className="text-[11px] text-[#F43F5E]">{voice.error}</p>}
                <div className="flex flex-wrap items-center gap-x-4 gap-y-2 border-t border-white/[0.06] pt-2">
                  <label className="flex items-center gap-2 text-[11px] text-[#CBD5E1]">
                    <input type="checkbox" checked={voice.autoSpeak} onChange={(event) => voice.setAutoSpeak(event.target.checked)} disabled={!voice.speechSynthesisSupported} className="accent-[#00F2FE]" />
                    Auto-Speak Replies
                  </label>
                  {!voice.useBackendTranscription && voice.speechRecognitionSupported && (
                    <label className="flex items-center gap-2 text-[11px] text-[#CBD5E1]">
                      <input
                        type="checkbox"
                        checked={autoSendVoice}
                        onChange={(event) => {
                          setAutoSendVoice(event.target.checked);
                          voice.setStopOnSilence(event.target.checked);
                        }}
                        className="accent-[#00F2FE]"
                      />
                      Auto-send after silence
                    </label>
                  )}
                </div>
                {!voice.speechSynthesisSupported && (
                  <p className="text-[11px] text-[#94A3B8]">Speech playback is unavailable in this browser.</p>
                )}
                {voice.speechSynthesisSupported && (
                  <div className="flex flex-wrap items-center gap-3 text-[10px] text-[#94A3B8]">
                    <label className="flex items-center gap-1.5">
                      Voice
                      <select value={voice.selectedVoiceName} onChange={(event) => voice.setSelectedVoiceName(event.target.value)} className="max-w-36 rounded-md glass-input px-1.5 py-1">
                        <option value="">System default</option>
                        {voice.voices.map((availableVoice) => <option key={availableVoice.voiceURI} value={availableVoice.name}>{availableVoice.name}</option>)}
                      </select>
                    </label>
                    <label className="flex items-center gap-1.5">
                      Rate
                      <input type="range" min="0.75" max="1.5" step="0.05" value={voice.rate} onChange={(event) => voice.setRate(Number(event.target.value))} aria-label="Speech rate" className="w-20 accent-[#00F2FE]" />
                      <span>{voice.rate.toFixed(2)}x</span>
                    </label>
                  </div>
                )}
              </form>
            </section>

            <section className="glass-panel rounded-2xl p-5 space-y-3">
              <h4 className="text-sm font-semibold text-[#F1F5F9] flex items-center gap-2">
                <FileText className="w-4 h-4 text-emerald-400" /> On-demand Documentation
              </h4>
              <p className="text-xs text-[#94A3B8]">Generate project documents from the saved plan and check-ins.</p>
              <div className="flex flex-wrap gap-2">
                {['synopsis', 'methodology', 'progress_report'].map((type) => (
                  <button key={type} onClick={() => handleDocument(type)} disabled={Boolean(generatingType)} className="px-3 py-1.5 rounded-lg bg-white/[0.05] border border-white/[0.08] text-xs text-[#F1F5F9] hover:border-[#38BDF8]/40 disabled:opacity-50">
                    {generatingType === type ? 'Generating…' : `Generate ${type.replace('_', ' ')}`}
                  </button>
                ))}
              </div>
              {documents.length > 0 && (
                <>
                  <select value={selectedDocument?.id || ''} onChange={(event) => setSelectedDocumentId(event.target.value)} className="w-full text-xs px-3 py-2 rounded-lg glass-input">
                    {documents.map((document) => <option key={document.id} value={document.id}>{document.title}</option>)}
                  </select>
                  {selectedDocument && (
                    <>
                      <p className="text-xs text-[#F1F5F9] font-semibold">{selectedDocument.title}</p>
                      <pre className="max-h-64 overflow-auto whitespace-pre-wrap text-[11px] text-[#CBD5E1] p-3 rounded-lg bg-black/20">{selectedDocument.full_markdown}</pre>
                      <div className="flex flex-wrap gap-2">
                        <button onClick={copyDocument} className="px-3 py-1.5 rounded-lg glass-input text-xs">Copy to Clipboard</button>
                        <button onClick={downloadDocument} className="px-3 py-1.5 rounded-lg glass-input text-xs">Download .md</button>
                        <button
                          onClick={downloadDocumentPdf}
                          disabled={downloadingPdf}
                          className="px-3 py-1.5 rounded-lg glass-input text-xs disabled:opacity-50"
                        >
                          {downloadingPdf ? 'Generating PDF…' : 'Download PDF'}
                        </button>
                      </div>
                    </>
                  )}
                </>
              )}
            </section>
          </div>
        </>
      )}
    </div>
  );
};
