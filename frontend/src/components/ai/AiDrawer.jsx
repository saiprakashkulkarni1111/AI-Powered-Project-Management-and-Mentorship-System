import React, { useState } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import { useApp } from '../../context/AppContext';
import { 
  Sparkles, 
  X, 
  Cpu, 
  Map, 
  Plus, 
  Check, 
  ArrowRight, 
  RefreshCw, 
  ShieldAlert, 
  TrendingUp,
  FileCode,
  Zap,
  CheckCircle2,
  AlertTriangle,
  Mic,
  MicOff,
  Square,
  Volume2
} from 'lucide-react';
import { Badge } from '../common/Badge';
import { useVoiceConversation } from '../../hooks/useVoiceConversation';

export const AiDrawer = () => {
  const { 
    aiDrawerOpen, 
    setAiDrawerOpen, 
    aiActiveTab, 
    setAiActiveTab,
    recommendations,
    activeProject,
    blueprintGenerating,
    milestones,
    submitProjectCheckin,
    syncProjectTokenUsage,
    setActiveStudentView,
    refreshWorkspace
  } = useApp();

  const [generatingRoadmap, setGeneratingRoadmap] = useState(false);
  const [roadmapOutput, setRoadmapOutput] = useState(null);
  const [customPrompt, setCustomPrompt] = useState('');
  const [streamingResponse, setStreamingResponse] = useState('');
  const [sendingPrompt, setSendingPrompt] = useState(false);
  const [actionError, setActionError] = useState('');
  const voice = useVoiceConversation({
    onTranscriptChange: setCustomPrompt,
    onTokenUsageChange: syncProjectTokenUsage,
    projectId: activeProject?.id
  });
  const tokenUsage = activeProject?.token_usage || {};
  const requestInFlight =
    sendingPrompt || generatingRoadmap || blueprintGenerating || voice.transcribing;

  const handleApply = () => {
    setActiveStudentView('blueprint');
    setAiDrawerOpen(false);
  };

  const handleGenerateRoadmap = () => {
    if (!activeProject) return;
    setGeneratingRoadmap(true);
    setRoadmapOutput({
      title: `${activeProject.title} — Milestone Roadmap`,
      generatedAt: activeProject.updated_at || activeProject.created_at,
      targetVelocity: `${activeProject.target_duration_weeks} weeks`,
      phases: (activeProject.timeline?.weeks || []).map((week) => ({
        sprint: `Week ${week.week_number}: ${week.phase_name}`,
        focus: (week.objectives || []).join(' '),
        items: week.deliverables || []
      }))
    });
    setGeneratingRoadmap(false);
  };

  const handleSendPrompt = async (event) => {
    event?.preventDefault();
    if (!customPrompt.trim() || !activeProject) return;
    voice.stopListening();
    setActionError('');
    setSendingPrompt(true);
    try {
      const response = await submitProjectCheckin({
        completed_tasks: [],
        blockers: [],
        delay_days: 0,
        student_message: customPrompt.trim()
      });
      const reply = response.checkin.mentor_response?.mentor_reply || '';
      setStreamingResponse(reply);
      if (reply) voice.speakIfEnabled(reply, 'ai-drawer-response');
      setCustomPrompt('');
    } catch (error) {
      setActionError(error.message);
    } finally {
      setSendingPrompt(false);
    }
  };

  return (
    <AnimatePresence>
      {aiDrawerOpen && (
        <>
          {/* Backdrop */}
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            onClick={() => setAiDrawerOpen(false)}
            className="fixed inset-0 bg-[#0B0D12]/60 backdrop-blur-sm z-40 lg:hidden"
          />

          {/* Drawer Panel */}
          <motion.aside
            initial={{ x: '100%' }}
            animate={{ x: 0 }}
            exit={{ x: '100%' }}
            transition={{ type: 'spring', damping: 30, stiffness: 300 }}
            className="fixed right-0 top-0 bottom-0 w-full sm:w-[480px] z-50 glass-modal border-l border-white/[0.12] flex flex-col shadow-2xl overflow-hidden"
          >
            {/* Header */}
            <div className="flex items-center justify-between px-5 py-4 border-b border-white/[0.08] bg-white/[0.02]">
              <div className="flex items-center gap-2.5">
                <div className="p-1.5 rounded-lg bg-[#F59E0B]/15 border border-[#F59E0B]/30 shadow-amber-glow">
                  <Sparkles className="w-4 h-4 text-[#F59E0B]" strokeWidth={1.5} />
                </div>
                <div>
                  <h3 className="text-sm font-semibold text-[#F1F5F9] flex items-center gap-2">
                    Aetheris AI Intelligence
                    <span className="text-[10px] font-mono-tabular px-1.5 py-0.5 rounded bg-[#F59E0B]/15 text-[#F59E0B] border border-[#F59E0B]/30">
                      SOLAR ENGINE
                    </span>
                  </h3>
                  <p className="text-[11px] text-[#94A3B8]">
                    Real-time research telemetry & synthesis
                  </p>
                </div>
              </div>
              <button
                onClick={() => setAiDrawerOpen(false)}
                className="p-1.5 rounded-lg text-[#94A3B8] hover:text-[#F1F5F9] hover:bg-white/[0.06] transition-colors"
              >
                <X className="w-4 h-4" strokeWidth={1.5} />
              </button>
            </div>

            {/* Navigation Tabs */}
            <div className="flex items-center px-4 py-2 border-b border-white/[0.06] bg-white/[0.01] gap-1">
              {[
                { id: 'recommendations', label: 'Tasks Engine', icon: Zap },
                { id: 'roadmap', label: 'Roadmap Gen', icon: Map },
                { id: 'risk', label: 'Risk Telemetry', icon: ShieldAlert },
                { id: 'mentor', label: 'Ask AI', icon: Sparkles },
              ].map((tab) => {
                const Icon = tab.icon;
                const isActive = aiActiveTab === tab.id;
                return (
                  <button
                    key={tab.id}
                    onClick={() => setAiActiveTab(tab.id)}
                    className={`flex-1 flex items-center justify-center gap-1.5 py-1.5 px-2 rounded-lg text-xs font-medium transition-all ${
                      isActive
                        ? 'bg-[#F59E0B]/15 text-[#F59E0B] border border-[#F59E0B]/30 shadow-sm'
                        : 'text-[#94A3B8] hover:text-[#F1F5F9] hover:bg-white/[0.02]'
                    }`}
                  >
                    <Icon className="w-3.5 h-3.5" strokeWidth={1.5} />
                    <span>{tab.label}</span>
                  </button>
                );
              })}
            </div>

            {/* Content Body */}
            <div className="flex-1 overflow-y-auto p-5 space-y-6">
              
              {/* TAB 1: TASK RECOMMENDATION ENGINE */}
              {aiActiveTab === 'recommendations' && (
                <div className="space-y-4">
                  <div className="flex items-center justify-between">
                    <div>
                      <h4 className="text-xs font-semibold text-[#F1F5F9]">
                        Synthesized Engineering Tasks
                      </h4>
                      <p className="text-[11px] text-[#94A3B8]">
                        High-leverage tasks derived from current blockers & commits
                      </p>
                    </div>
                    <Badge variant="amber" size="xs">
                      {recommendations.length} available
                    </Badge>
                  </div>

                  {recommendations.length === 0 ? (
                    <div className="p-8 text-center rounded-xl bg-white/[0.02] border border-white/[0.06]">
                      <CheckCircle2 className="w-8 h-8 text-emerald-400 mx-auto mb-2" strokeWidth={1.5} />
                      <p className="text-xs text-[#F1F5F9] font-medium">All recommendations applied!</p>
                      <p className="text-[11px] text-[#94A3B8] mt-1">
                        Your sprint backlog is fully aligned with AI telemetry.
                      </p>
                    </div>
                  ) : (
                    recommendations.map((rec) => (
                        <div
                          key={rec.id}
                          className="p-4 rounded-xl glass-panel space-y-3 relative group border-white/[0.08] hover:border-[#F59E0B]/40 transition-all"
                        >
                          <div className="flex items-start justify-between gap-2">
                            <div className="space-y-1">
                              <div className="flex items-center gap-2">
                                <Badge variant={rec.priority === 'P0' ? 'p0' : 'p1'} size="xs">
                                  {rec.priority}
                                </Badge>
                                <span className="text-[10px] font-mono-tabular text-[#94A3B8]">
                                  ~{rec.estimatedHours}h est.
                                </span>
                              </div>
                              <h5 className="text-xs font-semibold text-[#F1F5F9] leading-snug">
                                {rec.title}
                              </h5>
                            </div>
                          </div>

                          <p className="text-[11px] text-[#94A3B8] leading-relaxed bg-black/20 p-2.5 rounded-lg border border-white/[0.04]">
                            <span className="text-[#F59E0B] font-medium">Telemetry Rationale: </span>
                            {rec.reasoning}
                          </p>

                          <div className="flex items-center justify-between pt-1">
                            <div className="flex items-center gap-1.5 flex-wrap">
                              {rec.tags.map((t) => (
                                <span
                                  key={t}
                                  className="text-[10px] font-mono-tabular px-1.5 py-0.5 rounded bg-white/[0.04] text-[#94A3B8] border border-white/[0.06]"
                                >
                                  #{t}
                                </span>
                              ))}
                            </div>

                            <button
                              onClick={handleApply}
                              className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium transition-all bg-[#F59E0B]/20 hover:bg-[#F59E0B]/30 text-[#F59E0B] border border-[#F59E0B]/40 shadow-sm"
                            >
                              <ArrowRight className="w-3.5 h-3.5" strokeWidth={1.5} />
                              <span>Review Plan</span>
                            </button>
                          </div>
                        </div>
                    ))
                  )}
                </div>
              )}

              {/* TAB 2: ROADMAP GENERATOR */}
              {aiActiveTab === 'roadmap' && (
                <div className="space-y-4">
                  <div className="space-y-1">
                    <h4 className="text-xs font-semibold text-[#F1F5F9]">
                      Project Roadmap Generator
                    </h4>
                    <p className="text-[11px] text-[#94A3B8]">
                      Live milestone plan and revisions from the selected project
                    </p>
                  </div>

                  <div className="p-4 rounded-xl glass-panel space-y-3 border-white/[0.08]">
                    <div className="space-y-1.5">
                      <label className="text-[11px] font-medium text-[#94A3B8]">
                        Capstone Focus Parameter
                      </label>
                      <input
                        type="text"
                        defaultValue="Jetson Orin Nano TensorRT INT8 Real-Time Pipeline"
                        className="w-full text-xs px-3 py-2 rounded-lg glass-input text-[#F1F5F9]"
                      />
                    </div>
                    <button
                      onClick={handleGenerateRoadmap}
                      disabled={generatingRoadmap || !activeProject}
                      className="w-full flex items-center justify-center gap-2 px-3 py-2 rounded-lg bg-[#F59E0B]/20 hover:bg-[#F59E0B]/30 text-[#F59E0B] border border-[#F59E0B]/40 text-xs font-medium transition-all shadow-sm"
                    >
                      {generatingRoadmap ? (
                        <>
                          <RefreshCw className="w-3.5 h-3.5 animate-spin" strokeWidth={1.5} />
                          <span>Synthesizing Sprint Graph...</span>
                        </>
                      ) : (
                        <>
                          <Sparkles className="w-3.5 h-3.5" strokeWidth={1.5} />
                          <span>{activeProject ? 'View Current Roadmap' : 'Select a project first'}</span>
                        </>
                      )}
                    </button>
                  </div>

                  {generatingRoadmap && (
                    <div className="space-y-3 p-4 rounded-xl glass-panel animate-pulse">
                      <div className="h-4 bg-white/[0.06] rounded w-3/4" />
                      <div className="h-3 bg-white/[0.04] rounded w-full" />
                      <div className="h-3 bg-white/[0.04] rounded w-5/6" />
                    </div>
                  )}

                  {roadmapOutput && (
                    <motion.div
                      initial={{ opacity: 0, y: 10 }}
                      animate={{ opacity: 1, y: 0 }}
                      className="p-4 rounded-xl glass-panel space-y-4 border-[#F59E0B]/30 bg-[#F59E0B]/[0.02]"
                    >
                      <div className="flex items-center justify-between border-b border-white/[0.06] pb-3">
                        <div>
                          <h5 className="text-xs font-semibold text-[#F1F5F9]">
                            {roadmapOutput.title}
                          </h5>
                          <span className="text-[10px] font-mono-tabular text-[#F59E0B]">
                            Target: {roadmapOutput.targetVelocity}
                          </span>
                        </div>
                        <Badge variant="amber" size="xs">
                          Live plan
                        </Badge>
                      </div>

                      {roadmapOutput.phases.map((phase, pIdx) => (
                        <div key={pIdx} className="space-y-2">
                          <div className="flex items-center gap-2">
                            <span className="w-1.5 h-1.5 rounded-full bg-[#F59E0B]" />
                            <h6 className="text-xs font-semibold text-[#F1F5F9]">
                              {phase.sprint}
                            </h6>
                          </div>
                          <p className="text-[10px] font-mono-tabular text-[#94A3B8] pl-3.5">
                            Focus: {phase.focus}
                          </p>
                          <ul className="space-y-1.5 pl-3.5">
                            {phase.items.map((item, iIdx) => (
                              <li
                                key={iIdx}
                                className="text-[11px] text-[#94A3B8] flex items-start gap-2"
                              >
                                <span className="text-[#38BDF8] mt-1 text-[10px]">›</span>
                                <span>{item}</span>
                              </li>
                            ))}
                          </ul>
                        </div>
                      ))}
                    </motion.div>
                  )}
                </div>
              )}

              {/* TAB 3: PROGRESS & RISK ANALYZER */}
              {aiActiveTab === 'risk' && (
                <div className="space-y-4">
                  <div className="space-y-1">
                    <h4 className="text-xs font-semibold text-[#F1F5F9]">
                      Automated Risk & Telemetry Analyzer
                    </h4>
                    <p className="text-[11px] text-[#94A3B8]">
                      Risk assessment and mitigation data saved with the selected project
                    </p>
                  </div>

                  <div className="grid grid-cols-2 gap-3">
                    <div className="p-3.5 rounded-xl glass-panel text-center">
                      <span className="text-[10px] font-mono-tabular text-[#94A3B8]">
                        System Risk Index
                      </span>
                      <div className="text-xl font-bold font-mono-tabular text-emerald-400 mt-1">
                        {(activeProject?.risk_assessment?.risks || []).length}
                      </div>
                      <span className="text-[10px] text-[#94A3B8]">Recorded risks</span>
                    </div>
                    <div className="p-3.5 rounded-xl glass-panel text-center">
                      <span className="text-[10px] font-mono-tabular text-[#94A3B8]">
                        Milestone Buffer
                      </span>
                      <div className="text-xl font-bold font-mono-tabular text-[#38BDF8] mt-1">
                        {activeProject?.plan_revisions?.length || 0}
                      </div>
                      <span className="text-[10px] text-[#94A3B8]">Plan revisions</span>
                    </div>
                  </div>

                  <div className="p-4 rounded-xl glass-panel space-y-3">
                    <div className="flex items-center justify-between">
                      <div className="flex items-center gap-2">
                        <AlertTriangle className="w-4 h-4 text-[#F59E0B]" strokeWidth={1.5} />
                        <h5 className="text-xs font-semibold text-[#F1F5F9]">
                          Detected Risks ({(activeProject?.risk_assessment?.risks || []).length})
                        </h5>
                      </div>
                      <Badge
                        variant={(activeProject?.risk_assessment?.risks || []).some((risk) => risk.severity?.toLowerCase() === 'high') ? 'coral' : 'amber'}
                        size="xs"
                      >
                        {(activeProject?.risk_assessment?.risks || []).some((risk) => risk.severity?.toLowerCase() === 'high') ? 'High risk' : 'Assessment'}
                      </Badge>
                    </div>

                    {(activeProject?.risk_assessment?.risks || []).map((risk, index) => (
                      <div key={`${risk.title}-${index}`} className="p-3 rounded-lg bg-white/[0.03] border border-white/[0.06] space-y-1">
                        <div className="flex items-center justify-between gap-2">
                          <span className="text-xs font-semibold text-[#F1F5F9]">{risk.title}</span>
                          <Badge variant={risk.severity?.toLowerCase() === 'high' ? 'coral' : 'amber'} size="xs">{risk.severity}</Badge>
                        </div>
                        <p className="text-[10px] text-[#94A3B8]">
                          {risk.category} · {Math.round((risk.probability || 0) * 100)}% likelihood
                        </p>
                        <p className="text-[11px] text-[#94A3B8]">
                          Early warning: {risk.early_warning_sign}
                        </p>
                        <p className="text-[11px] text-[#CBD5E1]">
                          Mitigation: {(risk.mitigation_steps || []).join(' · ')}
                        </p>
                        <p className="text-[11px] text-[#94A3B8]">
                          Fallback: {risk.fallback_plan}
                        </p>
                      </div>
                    ))}
                    {(activeProject?.risk_assessment?.risks || []).length === 0 && (
                      <p className="text-xs text-[#94A3B8]">No risk records are available for this project.</p>
                    )}
                    <button
                      onClick={() => refreshWorkspace().catch((error) => setActionError(error.message))}
                      className="w-full flex items-center justify-center gap-2 px-3 py-2 rounded-lg bg-white/[0.04] hover:bg-white/[0.08] text-xs font-medium text-[#F1F5F9] border border-white/[0.08] transition-all"
                    >
                      <RefreshCw className="w-3.5 h-3.5" strokeWidth={1.5} />
                      <span>Refresh project data</span>
                    </button>
                  </div>
                </div>
              )}

              {aiActiveTab === 'mentor' && (
                <div className="space-y-3">
                  <h4 className="text-xs font-semibold text-[#F1F5F9]">Ask AI Mentorship Assistant</h4>
                  <p className="text-[11px] text-[#94A3B8]">
                    Questions submitted here are saved as project check-ins and answered against the live plan.
                  </p>
                  {(activeProject?.plan_revisions || []).map((revision, index) => (
                    <div key={`${revision.created_at}-${index}`} className="p-3 rounded-lg bg-white/[0.03] border border-white/[0.06] text-xs text-[#CBD5E1]">
                      Plan revision: {revision.summary}
                    </div>
                  ))}
                </div>
              )}

              {/* Interactive Ask AI Assistant Prompt Box */}
              <form onSubmit={handleSendPrompt} className="pt-2 border-t border-white/[0.06] space-y-2">
                <label className="text-[11px] font-semibold text-[#F1F5F9] flex items-center gap-1.5">
                  <Sparkles className="w-3 h-3 text-[#F59E0B]" strokeWidth={1.5} />
                  Ask AI Mentorship Assistant
                </label>
                <div className="flex gap-2">
                  <input
                    type="text"
                    placeholder="Ask about your project or current milestone..."
                    value={customPrompt}
                    onChange={(e) => setCustomPrompt(e.target.value)}
                    className="min-w-0 flex-1 text-xs px-3 py-2 rounded-lg glass-input text-[#F1F5F9]"
                  />
                  <button
                    type="button"
                    onClick={() => voice.toggleListening(customPrompt)}
                    disabled={
                      (!voice.speechRecognitionSupported && !voice.mediaRecorderSupported) ||
                      sendingPrompt ||
                      voice.requestingMicrophone ||
                      voice.transcribing
                    }
                    className={`relative px-3 rounded-lg border transition-colors disabled:opacity-50 ${voice.listening ? 'border-[#00F2FE]/70 text-[#00F2FE]' : 'border-white/[0.08] text-[#94A3B8] hover:text-[#00F2FE]'}`}
                    aria-label={voice.listening ? 'Stop voice input' : 'Start voice input'}
                    title={voice.listening ? 'Stop voice input' : 'Dictate a question'}
                  >
                    {voice.listening && <span className="absolute inset-0 rounded-lg bg-[#00F2FE]/10 animate-pulse" />}
                    {voice.listening
                      ? <MicOff className="relative w-4 h-4" />
                      : <Mic className="relative w-4 h-4" />}
                  </button>
                  <button
                    type="submit"
                    disabled={sendingPrompt || !activeProject}
                    className="px-3 py-2 rounded-lg bg-[#F59E0B]/20 hover:bg-[#F59E0B]/30 text-[#F59E0B] border border-[#F59E0B]/40 text-xs font-medium transition-all disabled:opacity-50"
                  >
                    {sendingPrompt ? 'Sending…' : 'Ask'}
                  </button>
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
                  <p className="text-[11px] text-[#94A3B8]">Voice input is unavailable in this browser. You can still type your question.</p>
                )}
                {voice.error && <p role="alert" className="text-xs text-[#F43F5E]">{voice.error}</p>}
                <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
                  <label className="flex items-center gap-2 text-[11px] text-[#CBD5E1]">
                    <input type="checkbox" checked={voice.autoSpeak} onChange={(event) => voice.setAutoSpeak(event.target.checked)} disabled={!voice.speechSynthesisSupported} className="accent-[#00F2FE]" />
                    Auto-Speak Replies
                  </label>
                  {!voice.speechSynthesisSupported && (
                    <p className="text-[11px] text-[#94A3B8]">Speech playback is unavailable in this browser.</p>
                  )}
                  {voice.speechSynthesisSupported && (
                    <>
                      <label className="flex items-center gap-1.5 text-[10px] text-[#94A3B8]">
                        Voice
                        <select value={voice.selectedVoiceName} onChange={(event) => voice.setSelectedVoiceName(event.target.value)} className="max-w-36 rounded-md glass-input px-1.5 py-1">
                          <option value="">System default</option>
                          {voice.voices.map((availableVoice) => <option key={availableVoice.voiceURI} value={availableVoice.name}>{availableVoice.name}</option>)}
                        </select>
                      </label>
                      <label className="flex items-center gap-1.5 text-[10px] text-[#94A3B8]">
                        Rate
                        <input type="range" min="0.75" max="1.5" step="0.05" value={voice.rate} onChange={(event) => voice.setRate(Number(event.target.value))} aria-label="Speech rate" className="w-20 accent-[#00F2FE]" />
                        <span>{voice.rate.toFixed(2)}x</span>
                      </label>
                    </>
                  )}
                </div>
                {actionError && <p role="alert" className="text-xs text-[#F43F5E]">{actionError}</p>}
                {streamingResponse && (
                  <motion.div
                    initial={{ opacity: 0 }}
                    animate={{ opacity: 1 }}
                    className="flex items-start gap-2 p-3 rounded-lg bg-white/[0.03] border border-[#F59E0B]/30 text-xs text-[#94A3B8] whitespace-pre-wrap leading-relaxed"
                  >
                    <p className="flex-1">{streamingResponse}</p>
                    <button
                      type="button"
                      onClick={() => voice.activeSpeechId === 'ai-drawer-response'
                        ? voice.stopSpeaking()
                        : voice.speak(streamingResponse, 'ai-drawer-response')}
                      disabled={!voice.speechSynthesisSupported}
                      className="shrink-0 p-1 rounded-md text-[#00F2FE] hover:bg-[#00F2FE]/10 disabled:opacity-50"
                      aria-label={voice.activeSpeechId === 'ai-drawer-response' ? 'Stop reply playback' : 'Play AI reply'}
                      title={voice.activeSpeechId === 'ai-drawer-response' ? 'Stop playback' : 'Read reply aloud'}
                    >
                      {voice.activeSpeechId === 'ai-drawer-response'
                        ? <Square className="w-3.5 h-3.5" />
                        : <Volume2 className="w-3.5 h-3.5" />}
                    </button>
                  </motion.div>
                )}
              </form>

            </div>

            {/* Footer Status */}
            <div className="px-5 py-3 border-t border-white/[0.08] bg-white/[0.02] flex flex-wrap items-center justify-between gap-x-3 gap-y-2 text-[11px] font-mono-tabular text-[#94A3B8]">
              <span>Project context: live</span>
              <div className="flex items-center gap-3">
                <button
                  type="button"
                  title={`Input: ${Number(tokenUsage.prompt_tokens ?? 0).toLocaleString()} • Output: ${Number(tokenUsage.output_tokens ?? 0).toLocaleString()} • Last model: ${tokenUsage.last_model || 'Not recorded'}`}
                  aria-label={`Tokens: ${Number(tokenUsage.total_tokens ?? 0).toLocaleString()} used. Input ${Number(tokenUsage.prompt_tokens ?? 0).toLocaleString()}, output ${Number(tokenUsage.output_tokens ?? 0).toLocaleString()}, last model ${tokenUsage.last_model || 'not recorded'}.`}
                  className="flex items-center gap-1.5 text-[#FF6B00] hover:text-[#FF8A33] focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-[#FF6B00] rounded"
                >
                  <Zap className={`h-3.5 w-3.5 ${requestInFlight ? 'animate-pulse' : ''}`} />
                  Tokens: {Number(tokenUsage.total_tokens ?? 0).toLocaleString()} used
                </button>
                <span className="text-[#F59E0B] flex items-center gap-1">
                  <span className="w-1.5 h-1.5 rounded-full bg-[#F59E0B] animate-pulse" />
                  Model: Gemini
                </span>
              </div>
            </div>
          </motion.aside>
        </>
      )}
    </AnimatePresence>
  );
};
