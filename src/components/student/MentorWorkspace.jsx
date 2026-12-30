import React, { useCallback, useEffect, useRef, useState } from 'react';
import { useApp } from '../../context/AppContext';
import { api, progressAgentApi } from '../../services/api';
import { Badge } from '../common/Badge';
import { MarkdownRenderer } from '../common/MarkdownRenderer';
import { TurnTokenBadge } from '../common/TurnTokenBadge';
import { MentorStructuredBlocks } from './MentorStructuredBlocks';
import { AetherisVoiceOrb } from './AetherisVoiceOrb';
import { useSpeechRecognition } from '../../hooks/useSpeechRecognition';
import { useSpeechSynthesis } from '../../hooks/useSpeechSynthesis';
import {
  AlertTriangle,
  ArrowUp,
  BellRing,
  Bot,
  CalendarCheck,
  Check,
  ClipboardCheck,
  Copy,
  FileText,
  FolderGit2,
  MessageCircle,
  MessageSquarePlus,
  Mic,
  Moon,
  Paperclip,
  PanelLeft,
  PanelRight,
  RefreshCw,
  RotateCcw,
  Search,
  Send,
  Settings2,
  ShieldAlert,
  Sparkles,
  Square,
  Sun,
  User,
  Volume2,
  Wrench,
  X,
} from 'lucide-react';

const SUGGESTED_PROMPTS = [
  'Analyze my project progress.',
  'Plan my next steps.',
  'Identify project risks.',
  'Help me solve a technical problem.',
  'Show my pending milestones.',
  'Generate my weekly summary.',
  'Start my daily check-in.',
  'Start my weekly check-in.',
  'What are my upcoming deadlines?',
  'Help me adjust my timeline.',
];

const formatTime = (iso) => {
  if (!iso) return '';
  const dt = new Date(iso);
  if (Number.isNaN(dt.getTime())) return '';
  return dt.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
};

const MODEL_DISPLAY_MAP = {
  'openai/gpt-oss-120b': 'GPT-OSS 120B',
  'llama-3.1-8b-instant': 'Llama 3.1 8B Instant',
  'llama-3.3-70b-versatile': 'Llama 3.3 70B Versatile',
  'deterministic_mentor': 'Deterministic Workflow',
  'deterministic_guard': 'Scope Guardrail',
};

const CHECKIN_STATE_LABELS = {
  welcome: 'Welcome',
  awaiting_progress_response: 'Awaiting progress update',
  awaiting_task_clarification: 'Clarifying task',
  awaiting_task_confirmation: 'Awaiting task confirmation',
  awaiting_blocker_response: 'Checking blockers & difficulties',
  providing_guidance: 'Technical guidance',
  awaiting_timeline_clarification: 'Clarifying timeline impact',
  recommending_next_activities: 'Recommending next activities',
  checkin_completed: 'Check-in completed',
  checkin_paused: 'Check-in paused',
  checkin_skipped: 'Check-in skipped',
  normal_conversation: 'Normal conversation',
};

const formatModelDisplayName = (modelId) => {
  if (!modelId) return '';
  const key = String(modelId).trim().toLowerCase();
  if (MODEL_DISPLAY_MAP[key]) return MODEL_DISPLAY_MAP[key];
  return String(modelId).replace(/^[^/]+\//, '');
};

const formatNumber = (val) => {
  const num = Number(val || 0);
  return Number.isFinite(num) ? num.toLocaleString() : '0';
};

const summarizeToolsInvoked = (toolsInvoked = []) => {
  if (!Array.isArray(toolsInvoked) || toolsInvoked.length === 0) return [];
  const counts = new Map();
  for (const ti of toolsInvoked) {
    const name = ti?.tool;
    if (!name) continue;
    const prev = counts.get(name) || { tool: name, count: 0, ok: true };
    counts.set(name, {
      tool: name,
      count: prev.count + 1,
      ok: prev.ok && Boolean(ti.ok),
    });
  }
  return Array.from(counts.values());
};

export const MentorWorkspace = ({ compact = false, workspaceContext = null } = {}) => {
  const {
    project,
    studentProfile,
    progressOverview,
    refreshDashboardSummary,
    refreshNotifications,
    mentorPendingPrompt,
    setMentorPendingPrompt,
    setActiveStudentView,
    activeMentorConvId,
    setActiveMentorConvId,
  } = useApp();

  const [conversations, setConversations] = useState([]);
  const [localActiveConvId, setLocalActiveConvId] = useState(activeMentorConvId || null);
  const activeConvId = activeMentorConvId !== undefined ? activeMentorConvId : localActiveConvId;
  const setActiveConvId = useCallback(
    (cid) => {
      setLocalActiveConvId(cid);
      if (typeof setActiveMentorConvId === 'function') {
        setActiveMentorConvId(cid);
      }
    },
    [setActiveMentorConvId]
  );
  const [messages, setMessages] = useState([]);
  const [loadingHistory, setLoadingHistory] = useState(false);
  const [initiating, setInitiating] = useState(false);
  const [checkinState, setCheckinState] = useState(null);

  const [input, setInput] = useState('');
  const [sending, setSending] = useState(false);
  const [error, setError] = useState('');
  const [lastFailedInput, setLastFailedInput] = useState('');
  const [chatTheme, setChatTheme] = useState('dark');
  const [showSidebar, setShowSidebar] = useState(!compact);
  const [showIntelPanel, setShowIntelPanel] = useState(!compact);
  const [conversationSearch, setConversationSearch] = useState('');
  const [copiedMessageId, setCopiedMessageId] = useState('');
  const [pendingInputMode, setPendingInputMode] = useState('text');
  const [showVoiceSettings, setShowVoiceSettings] = useState(false);
  const submittingRef = useRef(false);
  const initInFlightRef = useRef('');
  const stopListeningRef = useRef(() => {});
  const handleSendRef = useRef(null);

  const formatRecordingTimer = (ms) => {
    const totalSec = Math.max(0, Math.floor((Number(ms) || 0) / 1000));
    const mins = Math.floor(totalSec / 60);
    const secs = String(totalSec % 60).padStart(2, '0');
    return `${mins}:${secs}`;
  };

  // Text-to-Speech (SpeechSynthesis API) — cancels/stops recording before speaking to prevent echo
  const tts = useSpeechSynthesis({
    onBeforeSpeak: () => {
      stopListeningRef.current();
    },
  });

  // Speech-to-Text (MediaRecorder + backend Whisper transcription)
  // Places recognized text into editable composer; only auto-submits when user explicitly chose Stop & Send.
  const stt = useSpeechRecognition({
    lang: tts.prefs.recognitionLang || 'en-IN',
    transcribeFn: api.transcribeMentorAudio,
    onFinalTranscript: (transcript, meta = {}) => {
      if (!transcript) return;
      if (meta?.autoSend && typeof handleSendRef.current === 'function') {
        handleSendRef.current(transcript, null, 'voice');
        return;
      }
      setInput((prev) => (prev.trim() ? `${prev.trim()} ${transcript}` : transcript));
      setPendingInputMode('voice');
    },
  });
  stopListeningRef.current = stt.cancelListening || stt.stopListening;

  const handleToggleMic = () => {
    if (stt.isTranscribing) return;
    if (stt.isListening) {
      stt.stopListening({ autoSend: false });
      return;
    }
    // Cancel active mentor speech before opening microphone to avoid feedback capture
    if (tts.isSpeaking) {
      tts.stop();
    }
    stt.startListening();
  };

  // Confirmations & timeline adjustment action states
  const [actionBusyId, setActionBusyId] = useState('');
  const [resolvedConfirmations, setResolvedConfirmations] = useState({});
  const [resolvedProposals, setResolvedProposals] = useState({});

  // Summaries modal & check-in history counts
  const [activeModal, setActiveModal] = useState(null); // 'summaries' | null
  const [summaries, setSummaries] = useState([]);
  const [dailyCheckins, setDailyCheckins] = useState([]);
  const [weeklyCheckins, setWeeklyCheckins] = useState([]);
  const [generatingSummaryType, setGeneratingSummaryType] = useState('');
  const [reminderNotice, setReminderNotice] = useState('');

  const bottomRef = useRef(null);

  const scrollToBottom = () => {
    setTimeout(() => bottomRef.current?.scrollIntoView({ behavior: 'smooth' }), 80);
  };

  const loadConversationsAndData = useCallback(async () => {
    if (!project?.id) {
      setConversations([]);
      setMessages([]);
      setActiveConvId(null);
      setCheckinState(null);
      return;
    }
    setLoadingHistory(true);
    setInitiating(true);
    try {
      const [convRes, dailyRes, weeklyRes, sumRes] = await Promise.allSettled([
        api.getMentorConversations(project.id),
        api.getDailyCheckins(project.id),
        api.getWeeklyCheckins(project.id),
        api.getMentorSummaries(project.id),
      ]);

      const convList =
        convRes.status === 'fulfilled' && convRes.value?.success
          ? convRes.value.conversations || []
          : [];
      setConversations(convList);

      if (dailyRes.status === 'fulfilled' && dailyRes.value?.success) {
        setDailyCheckins(dailyRes.value.checkins || []);
      }
      if (weeklyRes.status === 'fulfilled' && weeklyRes.value?.success) {
        setWeeklyCheckins(weeklyRes.value.checkins || []);
      }
      if (sumRes.status === 'fulfilled' && sumRes.value?.success) {
        setSummaries(sumRes.value.summaries || []);
      }

      const preferredId =
        activeMentorConvId && convList.some((c) => c.conversation_id === activeMentorConvId)
          ? activeMentorConvId
          : null;
      const targetId = preferredId || (convList.length > 0 ? convList[0].conversation_id : null);
      const initKey = `${project.id}:${targetId || 'new'}`;

      if (initInFlightRef.current !== initKey) {
        initInFlightRef.current = initKey;
        try {
          const initRes = await api.initiateMentorSession({
            projectId: project.id,
            conversationId: targetId,
          });
          if (initRes?.success && initRes.data) {
            const initPayload = initRes.data;
            const cid = initPayload.conversation?.conversation_id || targetId;
            if (cid) setActiveConvId(cid);
            setMessages(initPayload.messages || []);
            setCheckinState(initPayload.checkin_state || initPayload.conversation?.checkin_workflow || null);
            if (initPayload.initiated || convList.length === 0) {
              const refreshedConvs = await api.getMentorConversations(project.id).catch(() => null);
              if (refreshedConvs?.success) {
                setConversations(refreshedConvs.conversations || []);
              }
            }
            scrollToBottom();
          }
        } finally {
          initInFlightRef.current = '';
        }
      } else if (targetId) {
        setActiveConvId(targetId);
        const msgRes = await api.getMentorConversationMessages(targetId);
        if (msgRes?.success) {
          setMessages(msgRes.messages || []);
          setCheckinState(msgRes.checkin_state || msgRes.conversation?.checkin_workflow || null);
        }
      }
    } catch (err) {
      setError(err.message || 'Failed to load mentor conversations.');
    } finally {
      setLoadingHistory(false);
      setInitiating(false);
    }
  }, [project?.id]);

  useEffect(() => {
    loadConversationsAndData();
  }, [loadConversationsAndData]);

  useEffect(() => {
    if (!mentorPendingPrompt?.prompt || !project?.id || loadingHistory || initiating || sending) {
      return;
    }
    const text = String(mentorPendingPrompt.prompt).trim();
    const shouldAuto = Boolean(mentorPendingPrompt.autoSend);
    setMentorPendingPrompt(null);
    if (!text) return;
    if (shouldAuto) {
      handleSend(text);
    } else {
      setInput(text);
    }
  }, [mentorPendingPrompt, project?.id, loadingHistory, initiating, sending]); // eslint-disable-line react-hooks/exhaustive-deps

  const selectConversation = async (cid) => {
    tts.stop();
    (stt.cancelListening || stt.stopListening)();
    setActiveConvId(cid);
    setError('');
    setLoadingHistory(true);
    try {
      const res = await api.getMentorConversationMessages(cid);
      if (res?.success) {
        setMessages(res.messages || []);
        setCheckinState(res.checkin_state || res.conversation?.checkin_workflow || null);
        scrollToBottom();
      }
    } catch (err) {
      setError(err.message || 'Failed to load conversation messages.');
    } finally {
      setLoadingHistory(false);
    }
  };

  const handleNewConversation = async () => {
    setError('');
    setInitiating(true);
    try {
      const res = await api.createMentorConversation({
        projectId: project?.id || null,
        title: `Session — ${new Date().toLocaleDateString()}`,
      });
      if (res?.success && res.conversation) {
        const newCid = res.conversation.conversation_id;
        setConversations((prev) => [res.conversation, ...prev]);
        setActiveConvId(newCid);
        setMessages([]);
        setCheckinState(null);
        if (project?.id) {
          const initRes = await api.initiateMentorSession({
            projectId: project.id,
            conversationId: newCid,
          });
          if (initRes?.success && initRes.data) {
            setMessages(initRes.data.messages || []);
            setCheckinState(initRes.data.checkin_state || null);
          }
        }
      }
    } catch (err) {
      setError(err.message || 'Failed to create new conversation.');
    } finally {
      setInitiating(false);
    }
  };

  const handleCopyMessage = async (msgId, text) => {
    try {
      await navigator.clipboard.writeText(String(text || ''));
      setCopiedMessageId(msgId);
      setTimeout(() => {
        setCopiedMessageId((curr) => (curr === msgId ? '' : curr));
      }, 1800);
    } catch {
      // Clipboard API unavailable in restricted contexts
    }
  };

  const handleSend = async (customText = null, checkinMode = null, explicitInputMode = null) => {
    const text = (customText ?? input).trim();
    if (!text || sending || submittingRef.current) return;

    const effectiveInputMode =
      explicitInputMode === 'voice'
        ? 'voice'
        : customText === null && pendingInputMode === 'voice'
        ? 'voice'
        : 'text';
    if (stt.isListening) (stt.cancelListening || stt.stopListening)();
    if (tts.isSpeaking) tts.stop();

    submittingRef.current = true;
    setError('');
    setLastFailedInput('');
    if (customText === null) {
      setInput('');
      setPendingInputMode('text');
    }
    setSending(true);

    const optimisticMsg = {
      message_id: `local_${Date.now()}`,
      role: 'student',
      content: text,
      input_mode: effectiveInputMode,
      created_at: new Date().toISOString(),
    };
    setMessages((prev) => [...prev, optimisticMsg]);
    scrollToBottom();

    try {
      const res = await api.sendMentorChat({
        projectId: project?.id || null,
        conversationId: activeConvId,
        message: text,
        checkinMode,
        inputMode: effectiveInputMode,
      });

      if (!res?.success || !res.data) {
        throw new Error('Unexpected response from Conversational Mentor.');
      }

      const payload = res.data;
      if (!activeConvId && payload.conversation_id) {
        setActiveConvId(payload.conversation_id);
      }
      if (payload.checkin_state) {
        setCheckinState(payload.checkin_state);
      }

      setMessages((prev) => {
        const withoutOptimistic = prev.filter((m) => m.message_id !== optimisticMsg.message_id);
        return [...withoutOptimistic, ...(payload.messages || [])];
      });

      // Unified experience: always render text; spoken playback is available on-demand via Speak/Replay/Stop.

      // Refresh conversation sidebar preview & check-in lists when needed
      if (project?.id) {
        api.getMentorConversations(project.id).then((cRes) => {
          if (cRes?.success) setConversations(cRes.conversations || []);
        }).catch(() => {});
        if (payload.checkin_state?.completion_status === 'completed') {
          api.getDailyCheckins(project.id).then((r) => r?.success && setDailyCheckins(r.checkins || [])).catch(() => {});
          api.getWeeklyCheckins(project.id).then((r) => r?.success && setWeeklyCheckins(r.checkins || [])).catch(() => {});
        }
        if (payload.tools_invoked?.length > 0) {
          await refreshDashboardSummary(project.id);
        }
      }
      scrollToBottom();
    } catch (err) {
      setMessages((prev) => prev.filter((m) => m.message_id !== optimisticMsg.message_id));
      setLastFailedInput(text);
      const rawErr = err?.message || 'Failed to reach Conversational Mentor.';
      if (err?.status === 429 || rawErr.toLowerCase().includes('rate limit')) {
        setError('AI service rate limit reached. Please wait a few seconds and click Retry.');
      } else {
        setError(rawErr);
      }
    } finally {
      submittingRef.current = false;
      setSending(false);
    }
  };
  handleSendRef.current = handleSend;

  const handleConfirmAction = async (conf) => {
    const cid = conf.confirmation_id;
    setActionBusyId(cid);
    setError('');
    try {
      const res = await api.confirmMentorAction(cid, conf.idempotency_key);
      if (res?.success) {
        setResolvedConfirmations((prev) => ({ ...prev, [cid]: 'confirmed' }));
        if (res.checkin_state) {
          setCheckinState(res.checkin_state);
        }
        if (project?.id) {
          await refreshDashboardSummary(project.id);
        }
        const nextMsg = res.followup_message || {
          message_id: `sys_${Date.now()}`,
          role: 'mentor',
          content: `Confirmed and executed: ${conf.title}. Your project progress and dashboard have been updated in MongoDB.`,
          scope_status: 'in_scope',
          token_usage: res.token_usage || {
            total_tokens: 0,
            prompt_tokens: 0,
            completion_tokens: 0,
            calls: 0,
            llm_call_count: 0,
            is_deterministic: true,
          },
          model_used: res.model_used || 'deterministic_mentor',
          created_at: new Date().toISOString(),
        };
        setMessages((prev) => [...prev, nextMsg]);
        scrollToBottom();
      }
    } catch (err) {
      setError(err.message || 'Failed to confirm action.');
    } finally {
      setActionBusyId('');
    }
  };

  const handleCancelAction = async (conf) => {
    const cid = conf.confirmation_id;
    setActionBusyId(cid);
    setError('');
    try {
      const res = await api.cancelMentorAction(cid);
      setResolvedConfirmations((prev) => ({ ...prev, [cid]: 'cancelled' }));
      if (res?.checkin_state) {
        setCheckinState(res.checkin_state);
      }
      if (res?.followup_message) {
        setMessages((prev) => [...prev, res.followup_message]);
        scrollToBottom();
      }
    } catch (err) {
      setError(err.message || 'Failed to cancel action.');
    } finally {
      setActionBusyId('');
    }
  };

  const handleApproveProposal = async (proposal) => {
    if (!project?.id) return;
    const aid = proposal.adjustment_id;
    setActionBusyId(aid);
    setError('');
    try {
      await progressAgentApi.approveTimelineAdjustment(
        project.id,
        aid,
        Boolean(proposal.requires_final_deadline_extension)
      );
      setResolvedProposals((prev) => ({ ...prev, [aid]: 'approved' }));
      await refreshDashboardSummary(project.id);
    } catch (err) {
      setError(err.message || 'Failed to approve timeline adjustment.');
    } finally {
      setActionBusyId('');
    }
  };

  const handleRejectProposal = async (proposal) => {
    if (!project?.id) return;
    const aid = proposal.adjustment_id;
    setActionBusyId(aid);
    setError('');
    try {
      await progressAgentApi.rejectTimelineAdjustment(project.id, aid);
      setResolvedProposals((prev) => ({ ...prev, [aid]: 'rejected' }));
    } catch (err) {
      setError(err.message || 'Failed to reject timeline adjustment.');
    } finally {
      setActionBusyId('');
    }
  };

  const handleGenerateSummary = async (summaryType) => {
    if (!project?.id) return;
    setGeneratingSummaryType(summaryType);
    setError('');
    try {
      const res = await api.generateMentorSummary({
        projectId: project.id,
        summaryType,
        conversationId: activeConvId,
      });
      if (res?.success && res.summary) {
        setSummaries((prev) => [res.summary, ...prev]);
      }
    } catch (err) {
      setError(err.message || 'Failed to generate summary.');
    } finally {
      setGeneratingSummaryType('');
    }
  };

  const handleTriggerReminders = async () => {
    setReminderNotice('');
    try {
      const res = await api.triggerScheduledReminders(project?.id || null, 'all');
      await refreshNotifications();
      setReminderNotice(`Checked ${res.projects_checked || 0} project(s), created ${res.notifications_created || 0} reminder notification(s).`);
    } catch (err) {
      setError(err.message || 'Failed to check reminders.');
    }
  };

  const healthStatus = progressOverview?.health?.status || 'On Track';
  const completionPct = progressOverview?.overall_completion_pct ?? project?.progress ?? 0;

  if (!project?.id) {
    return (
      <div className="glass-panel rounded-2xl p-10 text-center border-white/[0.08] space-y-4">
        <FolderGit2 className="w-10 h-10 text-[#00F2FE] mx-auto" />
        <h3 className="text-lg font-bold text-white">Select or Create a Project First</h3>
        <p className="text-xs text-[#94A3B8] max-w-md mx-auto">
          Your Conversational Mentor personalizes guidance, check-ins, and task updates strictly to your registered project context.
        </p>
        <button
          type="button"
          onClick={() => setActiveStudentView('discovery')}
          className="px-4 py-2 rounded-xl bg-[#00F2FE] text-[#06070B] text-xs font-bold hover:bg-[#38BDF8]"
        >
          Go to Project Discovery
        </button>
      </div>
    );
  }

  const isLight = chatTheme === 'light';
  const conversationTotalTokens = messages.reduce((acc, m) => {
    if (m?.role === 'student') return acc;
    return acc + Number(m?.token_usage?.total_tokens || 0);
  }, 0);

  const orbState =
    stt.error || tts.ttsError || error
      ? 'error'
      : sending || initiating || stt.isTranscribing
      ? 'processing'
      : tts.isSpeaking
      ? 'speaking'
      : stt.isListening
      ? 'listening'
      : 'idle';

  useEffect(() => {
    if (typeof window === 'undefined') return undefined;
    window.dispatchEvent(new CustomEvent('aetheris:assistant-state', { detail: { state: orbState } }));
    return undefined;
  }, [orbState]);

  const filteredConversations = conversations.filter((conv) => {
    const q = conversationSearch.trim().toLowerCase();
    if (!q) return true;
    return (
      String(conv.title || '').toLowerCase().includes(q) ||
      String(conv.last_message_preview || '').toLowerCase().includes(q)
    );
  });

  const taskStats = progressOverview?.task_stats || {};
  const milestoneStats = progressOverview?.milestone_stats || {};
  const activeBlockersCount = Array.isArray(progressOverview?.blockers)
    ? progressOverview.blockers.length
    : Number(progressOverview?.active_blockers_count || 0);
  const pendingTasksCount =
    Number(taskStats.pending || 0) + Number(taskStats.ongoing || taskStats.in_progress || 0);
  const delayedTasksCount = Number(taskStats.overdue || milestoneStats.delayed || 0);
  const completedMilestonesCount = Number(milestoneStats.completed || 0);
  const totalMilestonesCount = Number(milestoneStats.total || 0);

  return (
    <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
      {/* LEFT SIDEBAR: AETHERIS Studio Navigation & Real Conversation History */}
      {showSidebar && (
        <aside className="lg:col-span-3 space-y-4">
          <div className={`rounded-2xl p-4 border space-y-3 ${isLight ? 'bg-white border-slate-200 text-slate-900 shadow-sm' : 'glass-panel border-indigo-400/20 bg-gradient-to-b from-slate-950/70 to-indigo-950/20'}`}>
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2">
                <div className="w-7 h-7 rounded-lg bg-gradient-to-br from-indigo-500 to-violet-500 flex items-center justify-center text-white shadow-sm">
                  <Sparkles className="w-3.5 h-3.5" />
                </div>
                <div>
                  <span className={`text-xs font-bold block ${isLight ? 'text-slate-900' : 'text-white'}`}>AETHERIS Studio</span>
                  <span className="text-[10px] text-indigo-400 font-medium">AI Copilot &amp; Voice</span>
                </div>
              </div>
              <button
                type="button"
                onClick={handleNewConversation}
                className="px-2.5 py-1 rounded-lg bg-indigo-500/20 hover:bg-indigo-500/30 text-indigo-300 border border-indigo-400/35 text-[11px] font-semibold flex items-center gap-1"
              >
                <MessageSquarePlus className="w-3.5 h-3.5" />
                <span>New</span>
              </button>
            </div>

            <div className="grid grid-cols-2 gap-1.5">
              <button
                type="button"
                disabled={sending || initiating}
                onClick={() => handleSend('Start my daily check-in', 'daily')}
                className="px-2 py-1.5 rounded-xl bg-indigo-500/15 hover:bg-indigo-500/25 border border-indigo-400/30 text-indigo-200 text-[11px] font-semibold flex items-center justify-center gap-1 disabled:opacity-50"
              >
                <ClipboardCheck className="w-3 h-3" />
                <span>Daily ({dailyCheckins.length})</span>
              </button>
              <button
                type="button"
                disabled={sending || initiating}
                onClick={() => handleSend('Start my weekly check-in', 'weekly')}
                className="px-2 py-1.5 rounded-xl bg-violet-500/15 hover:bg-violet-500/25 border border-violet-400/30 text-violet-200 text-[11px] font-semibold flex items-center justify-center gap-1 disabled:opacity-50"
              >
                <CalendarCheck className="w-3 h-3" />
                <span>Weekly ({weeklyCheckins.length})</span>
              </button>
            </div>

            {/* Quick Workspace Links */}
            <div className="grid grid-cols-3 gap-1 pt-1 border-t border-white/[0.06]">
              <button
                type="button"
                onClick={() => setActiveStudentView('mentor_connect')}
                className={`px-2 py-1.5 rounded-lg text-[10px] font-medium flex flex-col items-center gap-0.5 ${isLight ? 'hover:bg-slate-100 text-slate-600' : 'hover:bg-white/[0.06] text-slate-300'}`}
              >
                <MessageCircle className="w-3.5 h-3.5 text-sky-400" />
                <span>Connect</span>
              </button>
              <button
                type="button"
                onClick={() => setActiveStudentView('documents')}
                className={`px-2 py-1.5 rounded-lg text-[10px] font-medium flex flex-col items-center gap-0.5 ${isLight ? 'hover:bg-slate-100 text-slate-600' : 'hover:bg-white/[0.06] text-slate-300'}`}
              >
                <FileText className="w-3.5 h-3.5 text-violet-400" />
                <span>Docs</span>
              </button>
              <button
                type="button"
                onClick={() => setActiveStudentView('dashboard')}
                className={`px-2 py-1.5 rounded-lg text-[10px] font-medium flex flex-col items-center gap-0.5 ${isLight ? 'hover:bg-slate-100 text-slate-600' : 'hover:bg-white/[0.06] text-slate-300'}`}
              >
                <FolderGit2 className="w-3.5 h-3.5 text-indigo-400" />
                <span>Project</span>
              </button>
            </div>

            {checkinState && checkinState.current_state && checkinState.current_state !== 'normal_conversation' && (
              <div className="p-2.5 rounded-xl bg-white/[0.03] border border-white/[0.08] space-y-2 text-[11px]">
                <div className="flex items-center justify-between gap-2">
                  <span className="font-semibold text-white capitalize">
                    {checkinState.checkin_type ? `${checkinState.checkin_type} Check-in` : 'Check-in'}
                  </span>
                  <Badge
                    variant={
                      checkinState.completion_status === 'completed'
                        ? 'emerald'
                        : checkinState.completion_status === 'paused'
                        ? 'amber'
                        : checkinState.completion_status === 'skipped'
                        ? 'slate'
                        : 'glacier'
                    }
                    size="xs"
                  >
                    {CHECKIN_STATE_LABELS[checkinState.current_state] || checkinState.current_state}
                  </Badge>
                </div>
                {checkinState.completion_status === 'in_progress' && (
                  <div className="flex items-center gap-1.5">
                    <button
                      type="button"
                      disabled={sending}
                      onClick={() => handleSend('Pause check-in')}
                      className="px-2 py-1 rounded-lg bg-white/[0.06] hover:bg-white/[0.12] text-[#CBD5E1] text-[10px]"
                    >
                      Pause
                    </button>
                    <button
                      type="button"
                      disabled={sending}
                      onClick={() => handleSend('Skip check-in')}
                      className="px-2 py-1 rounded-lg bg-white/[0.06] hover:bg-white/[0.12] text-[#CBD5E1] text-[10px]"
                    >
                      Skip for now
                    </button>
                  </div>
                )}
                {checkinState.completion_status === 'paused' && (
                  <button
                    type="button"
                    disabled={sending}
                    onClick={() => handleSend('Resume check-in')}
                    className="px-2.5 py-1 rounded-lg bg-indigo-500/20 hover:bg-indigo-500/30 text-indigo-200 text-[10px] font-semibold"
                  >
                    Resume Check-in
                  </button>
                )}
              </div>
            )}

            <div className="grid grid-cols-2 gap-1.5">
              <button
                type="button"
                onClick={() => setActiveModal('summaries')}
                className="px-2 py-1.5 rounded-xl bg-white/[0.04] hover:bg-white/[0.08] border border-white/[0.08] text-[11px] text-[#CBD5E1] flex items-center justify-center gap-1"
              >
                <FileText className="w-3 h-3 text-teal-400" />
                <span>Summaries ({summaries.length})</span>
              </button>
              <button
                type="button"
                onClick={handleTriggerReminders}
                className="px-2 py-1.5 rounded-xl bg-white/[0.04] hover:bg-white/[0.08] border border-white/[0.08] text-[11px] text-[#CBD5E1] flex items-center justify-center gap-1"
              >
                <BellRing className="w-3 h-3 text-amber-400" />
                <span>Reminders</span>
              </button>
            </div>
            {reminderNotice && (
              <p className="text-[11px] text-emerald-400 bg-emerald-500/10 border border-emerald-500/20 rounded-lg p-2">
                {reminderNotice}
              </p>
            )}
          </div>

          {/* Searchable Conversation History (MongoDB-backed) */}
          <div className={`rounded-2xl p-4 border space-y-2.5 ${isLight ? 'bg-white border-slate-200 shadow-sm' : 'glass-panel border-white/[0.08]'}`}>
            <div className="flex items-center justify-between">
              <span className={`text-xs font-semibold ${isLight ? 'text-slate-900' : 'text-white'}`}>History</span>
              <span className="text-[10px] text-[#94A3B8] font-mono-tabular">{conversations.length} chats</span>
            </div>
            <div className="relative">
              <Search className="w-3.5 h-3.5 text-[#94A3B8] absolute left-2.5 top-2" />
              <input
                type="search"
                value={conversationSearch}
                onChange={(e) => setConversationSearch(e.target.value)}
                placeholder="Search conversations..."
                className={`w-full pl-8 pr-2.5 py-1.5 text-[11px] rounded-lg border ${
                  isLight
                    ? 'bg-slate-50 border-slate-200 text-slate-800'
                    : 'glass-input text-white'
                }`}
              />
            </div>

            {filteredConversations.length === 0 ? (
              <p className="text-[11px] text-[#64748B] py-4 text-center">
                {conversations.length === 0 ? 'No saved chats yet. Start below.' : 'No matching conversations.'}
              </p>
            ) : (
              <div className="space-y-1.5 max-h-64 overflow-y-auto pr-1">
                {filteredConversations.map((conv) => {
                  const isActive = conv.conversation_id === activeConvId;
                  return (
                    <button
                      key={conv.conversation_id}
                      type="button"
                      onClick={() => selectConversation(conv.conversation_id)}
                      className={`w-full text-left p-2.5 rounded-xl border transition-all ${
                        isActive
                          ? 'bg-indigo-500/15 border-indigo-400/45'
                          : isLight
                          ? 'bg-slate-50 border-slate-200 hover:border-indigo-300'
                          : 'bg-white/[0.02] border-white/[0.06] hover:border-white/[0.15]'
                      }`}
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className={`text-xs font-medium truncate ${isLight ? 'text-slate-900' : 'text-white'}`}>{conv.title}</span>
                        <span className="text-[10px] font-mono-tabular text-[#94A3B8] shrink-0">
                          {conv.message_count || 0}
                        </span>
                      </div>
                      {conv.last_message_preview && (
                        <p className="text-[10px] text-[#94A3B8] truncate mt-0.5">
                          {conv.last_message_preview}
                        </p>
                      )}
                    </button>
                  );
                })}
              </div>
            )}
          </div>
        </aside>
      )}

      {/* MAIN CHAT PANEL */}
      <section
        className={`${
          showSidebar && showIntelPanel
            ? 'lg:col-span-6'
            : showSidebar || showIntelPanel
            ? 'lg:col-span-9'
            : 'lg:col-span-12'
        } rounded-2xl border flex flex-col ${
          compact ? 'min-h-[440px] max-h-[68vh]' : 'min-h-[640px] max-h-[82vh]'
        } overflow-hidden transition-colors ${
          isLight
            ? 'bg-white border-slate-200 text-slate-900 shadow-lg'
            : 'glass-panel border-indigo-400/15 bg-gradient-to-b from-[#0A0F1F]/95 via-[#0B1120]/95 to-[#0D1326]/95'
        }`}
      >
        {/* Header */}
        <div
          className={`px-4 sm:px-5 py-3.5 border-b flex items-center justify-between gap-3 ${
            isLight
              ? 'border-slate-200 bg-slate-50/90'
              : 'border-white/[0.08] bg-white/[0.02]'
          }`}
        >
          <div className="flex items-center gap-2.5 min-w-0">
            <button
              type="button"
              onClick={() => setShowSidebar((prev) => !prev)}
              title={showSidebar ? 'Hide sidebar' : 'Show sidebar'}
              className={`p-2 rounded-lg border shrink-0 transition-colors ${
                isLight
                  ? 'bg-white hover:bg-slate-100 text-slate-600 border-slate-200'
                  : 'bg-white/[0.04] hover:bg-white/[0.08] text-[#CBD5E1] border-white/[0.08]'
              }`}
            >
              <PanelLeft className="w-3.5 h-3.5" />
            </button>
            <AetherisVoiceOrb state={orbState} size="sm" light={isLight} />
            <div className="min-w-0">
              <h2 className={`text-sm font-bold flex items-center gap-2 truncate ${isLight ? 'text-slate-900' : 'text-white'}`}>
                <span className="truncate">AETHERIS Mentor Studio</span>
                <Badge variant="emerald" size="xs">AI Mentor</Badge>
              </h2>
              <p className={`text-[11px] truncate ${isLight ? 'text-slate-500' : 'text-[#94A3B8]'}`}>
                {project.title} • Voice-enabled AI project mentor
              </p>
            </div>
          </div>
          <div className="flex items-center gap-1.5 shrink-0 flex-wrap justify-end">
            <button
              type="button"
              onClick={() => setShowVoiceSettings((p) => !p)}
              title="Voice & speech settings"
              aria-label="Voice settings"
              className={`p-2 rounded-lg border transition-colors ${
                showVoiceSettings
                  ? 'bg-[#00F2FE]/15 text-[#00F2FE] border-[#00F2FE]/40'
                  : isLight
                  ? 'bg-white hover:bg-slate-100 text-slate-700 border-slate-200'
                  : 'bg-white/[0.04] hover:bg-white/[0.08] text-[#CBD5E1] border-white/[0.08]'
              }`}
            >
              <Settings2 className="w-3.5 h-3.5" />
            </button>
            <span
              title="Cumulative tokens across assistant responses in this conversation"
              className={`hidden sm:inline-flex items-center px-2 py-1 rounded-lg border text-[10px] font-mono-tabular ${
                isLight
                  ? 'bg-white border-slate-200 text-slate-600'
                  : 'bg-white/[0.04] border-white/[0.08] text-[#94A3B8]'
              }`}
            >
              Conversation Total: {formatNumber(conversationTotalTokens)} tok
            </span>
            <button
              type="button"
              onClick={() => setChatTheme((prev) => (prev === 'dark' ? 'light' : 'dark'))}
              title={isLight ? 'Switch mentor chat to dark theme' : 'Switch mentor chat to light theme'}
              className={`p-2 rounded-lg border transition-colors ${
                isLight
                  ? 'bg-white hover:bg-slate-100 text-slate-700 border-slate-200'
                  : 'bg-white/[0.04] hover:bg-white/[0.08] text-[#CBD5E1] border-white/[0.08]'
              }`}
            >
              {isLight ? <Moon className="w-3.5 h-3.5" /> : <Sun className="w-3.5 h-3.5" />}
            </button>
            <button
              type="button"
              onClick={() => setShowIntelPanel((prev) => !prev)}
              title={showIntelPanel ? 'Hide Project Intelligence' : 'Show Project Intelligence'}
              aria-label="Toggle project intelligence panel"
              className={`p-2 rounded-lg border transition-colors ${
                showIntelPanel
                  ? 'bg-indigo-500/20 text-indigo-300 border-indigo-400/40'
                  : isLight
                  ? 'bg-white hover:bg-slate-100 text-slate-700 border-slate-200'
                  : 'bg-white/[0.04] hover:bg-white/[0.08] text-[#CBD5E1] border-white/[0.08]'
              }`}
            >
              <PanelRight className="w-3.5 h-3.5" />
            </button>
            <button
              type="button"
              onClick={loadConversationsAndData}
              title="Reload history from MongoDB"
              className={`p-2 rounded-lg border transition-colors ${
                isLight
                  ? 'bg-white hover:bg-slate-100 text-slate-700 border-slate-200'
                  : 'bg-white/[0.04] hover:bg-white/[0.08] text-[#CBD5E1] border-white/[0.08]'
              }`}
            >
              <RefreshCw className={`w-3.5 h-3.5 ${loadingHistory ? 'animate-spin' : ''}`} />
            </button>
          </div>
        </div>

        {/* Voice Settings & Privacy Panel */}
        {showVoiceSettings && (
          <div
            className={`px-4 sm:px-5 py-3 border-b space-y-2.5 text-xs ${
              isLight ? 'border-slate-200 bg-slate-50 text-slate-700' : 'border-white/[0.08] bg-black/30 text-[#CBD5E1]'
            }`}
          >
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 items-end">
              <div className="space-y-1">
                <label htmlFor="voice-lang" className="text-[10px] font-mono-tabular uppercase opacity-80 block">
                  Recognition Locale
                </label>
                <select
                  id="voice-lang"
                  value={tts.prefs.recognitionLang}
                  onChange={(e) => tts.updatePreferences({ recognitionLang: e.target.value })}
                  className={`w-full text-[11px] px-2.5 py-1.5 rounded-lg border ${
                    isLight ? 'bg-white border-slate-300 text-slate-900' : 'bg-[#0B0D12] border-white/[0.12] text-white'
                  }`}
                >
                  <option value="en-IN">English (India) – en-IN</option>
                  <option value="en-US">English (US) – en-US</option>
                  <option value="en-GB">English (UK) – en-GB</option>
                </select>
              </div>
              <div className="space-y-1">
                <label htmlFor="voice-select" className="text-[10px] font-mono-tabular uppercase opacity-80 block">
                  Mentor Voice
                </label>
                <select
                  id="voice-select"
                  value={tts.prefs.selectedVoiceURI}
                  onChange={(e) => tts.updatePreferences({ selectedVoiceURI: e.target.value })}
                  disabled={!tts.isSupported || tts.voices.length === 0}
                  className={`w-full text-[11px] px-2.5 py-1.5 rounded-lg border disabled:opacity-50 ${
                    isLight ? 'bg-white border-slate-300 text-slate-900' : 'bg-[#0B0D12] border-white/[0.12] text-white'
                  }`}
                >
                  <option value="">System Default Voice</option>
                  {tts.voices.map((v) => (
                    <option key={v.voiceURI} value={v.voiceURI}>
                      {v.name} ({v.lang})
                    </option>
                  ))}
                </select>
              </div>
              <div className="space-y-1">
                <label htmlFor="voice-rate" className="text-[10px] font-mono-tabular uppercase opacity-80 block">
                  Speech Rate ({Number(tts.prefs.rate).toFixed(2)}×)
                </label>
                <input
                  id="voice-rate"
                  type="range"
                  min="0.75"
                  max="1.5"
                  step="0.05"
                  value={tts.prefs.rate}
                  onChange={(e) => tts.updatePreferences({ rate: parseFloat(e.target.value) })}
                  className="w-full accent-[#00F2FE]"
                />
              </div>
            </div>
            <p className={`text-[10px] leading-relaxed ${isLight ? 'text-slate-500' : 'text-[#94A3B8]'}`}>
              <strong>Privacy &amp; voice engine:</strong> Speech-to-text uses Whisper transcription through the authenticated AETHERIS Flask backend after recording finishes (not live streaming). Recorded audio is processed in memory and never stored in MongoDB or GridFS. Mentor responses always appear as text with optional spoken playback using your browser&apos;s SpeechSynthesis API.
            </p>
          </div>
        )}

        {/* Suggested Prompts Bar */}
        <div
          className={`px-4 py-2.5 border-b flex items-center gap-1.5 overflow-x-auto ${
            isLight
              ? 'border-slate-200 bg-slate-50'
              : 'border-white/[0.06] bg-black/20'
          }`}
        >
          <Sparkles className="w-3.5 h-3.5 text-[#F59E0B] shrink-0 mr-1" />
          {SUGGESTED_PROMPTS.map((promptText) => (
            <button
              key={promptText}
              type="button"
              disabled={sending}
              onClick={() => handleSend(promptText)}
              className={`shrink-0 px-2.5 py-1 rounded-full border text-[11px] transition-all disabled:opacity-50 ${
                isLight
                  ? 'bg-white hover:bg-sky-50 border-slate-200 hover:border-sky-300 text-slate-700 hover:text-sky-700'
                  : 'bg-white/[0.04] hover:bg-[#00F2FE]/15 border-white/[0.08] hover:border-[#00F2FE]/40 text-[#CBD5E1] hover:text-[#00F2FE]'
              }`}
            >
              {promptText}
            </button>
          ))}
        </div>

        {/* Messages Feed */}
        <div className="flex-1 overflow-y-auto px-4 sm:px-6 py-5 space-y-5">
          {messages.length === 0 && !loadingHistory && (
            <div className="py-10 text-center space-y-5 flex flex-col items-center">
              <AetherisVoiceOrb state={orbState} size="lg" showLabel light={isLight} />
              <div className="space-y-1">
                <h3 className={`text-base font-bold ${isLight ? 'text-slate-900' : 'text-white'}`}>
                  Welcome to AETHERIS Mentor Studio
                </h3>
                <p className={`text-xs max-w-md mx-auto ${isLight ? 'text-slate-500' : 'text-[#94A3B8]'}`}>
                  Your AI academic command center for {project.title}. Speak or type to analyze progress, resolve blockers, or plan next steps.
                </p>
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 max-w-lg w-full pt-1">
                {SUGGESTED_PROMPTS.slice(0, 6).map((promptText) => (
                  <button
                    key={promptText}
                    type="button"
                    disabled={sending}
                    onClick={() => handleSend(promptText)}
                    className={`text-left px-3 py-2.5 rounded-xl border text-xs transition-all disabled:opacity-50 ${
                      isLight
                        ? 'bg-slate-50 hover:bg-indigo-50 border-slate-200 hover:border-indigo-300 text-slate-700'
                        : 'bg-white/[0.03] hover:bg-indigo-500/15 border-white/[0.08] hover:border-indigo-400/40 text-slate-200'
                    }`}
                  >
                    {promptText}
                  </button>
                ))}
              </div>
            </div>
          )}

          {messages.map((msg, idx) => {
            const msgId = msg.message_id || msg.id || `msg-${idx}`;
            const isStudent = msg.role === 'student';
            const isRefusal =
              msg.scope_status &&
              ['out_of_scope', 'unauthorized', 'potentially_unsafe'].includes(msg.scope_status);
            const groupedTools = summarizeToolsInvoked(msg.tools_invoked);
            const structuredResults = Array.isArray(msg.structured_results) ? msg.structured_results : [];
            const pendingConfirmations = Array.isArray(msg.pending_confirmations) ? msg.pending_confirmations : [];
            const timelineProposals = Array.isArray(msg.timeline_proposals) ? msg.timeline_proposals : [];
            const tokenUsage = msg.token_usage;
            const hasTokenUsage = !isStudent && tokenUsage && typeof tokenUsage === 'object';
            const modelDisplay = formatModelDisplayName(msg.model_used || tokenUsage?.model_name);

            return (
              <div
                key={msgId}
                className={`flex gap-3 ${isStudent ? 'justify-end' : 'justify-start'}`}
              >
                {!isStudent && (
                  <div
                    className={`w-7 h-7 rounded-lg border flex items-center justify-center shrink-0 mt-0.5 ${
                      isRefusal
                        ? 'bg-[#F59E0B]/15 border-[#F59E0B]/35 text-[#F59E0B]'
                        : isLight
                        ? 'bg-sky-50 border-sky-200 text-sky-700'
                        : 'bg-[#00F2FE]/15 border-[#00F2FE]/30 text-[#00F2FE]'
                    }`}
                  >
                    {isRefusal ? <ShieldAlert className="w-4 h-4" /> : <Bot className="w-4 h-4" />}
                  </div>
                )}

                <div
                  className={`rounded-2xl px-4 py-3.5 space-y-3 ${
                    isStudent
                      ? isLight
                        ? 'max-w-[85%] sm:max-w-[75%] bg-sky-50 border border-sky-200 text-slate-900'
                        : 'max-w-[85%] sm:max-w-[75%] bg-[#00F2FE]/12 border border-[#00F2FE]/30 text-white'
                      : isRefusal
                      ? isLight
                        ? 'w-full max-w-[92%] sm:max-w-[88%] bg-amber-50 border border-amber-200 text-amber-950'
                        : 'w-full max-w-[92%] sm:max-w-[88%] bg-[#F59E0B]/10 border border-[#F59E0B]/35 text-[#FDE68A]'
                      : isLight
                      ? 'w-full max-w-[92%] sm:max-w-[88%] bg-slate-50/70 border border-slate-200 text-slate-800'
                      : 'w-full max-w-[92%] sm:max-w-[88%] bg-white/[0.035] border border-white/[0.08] text-[#E2E8F0]'
                  }`}
                >
                  {/* Message Header: Role, Timestamp, Copy Full Response */}
                  <div
                    className={`flex items-center justify-between gap-3 text-[10px] font-mono-tabular ${
                      isLight ? 'text-slate-500' : 'text-[#94A3B8]'
                    }`}
                  >
                    <span className="font-semibold tracking-wide uppercase inline-flex items-center gap-1.5">
                      <span>{isStudent ? 'You' : isRefusal ? 'Scope Guardrail' : 'AETHERIS Mentor'}</span>
                      {isStudent && msg.input_mode === 'voice' && (
                        <span className="inline-flex items-center gap-0.5 px-1.5 py-0.2 rounded bg-[#00F2FE]/15 border border-[#00F2FE]/30 text-[9px] text-[#7DD3FC] normal-case">
                          <Mic className="w-2.5 h-2.5" /> Voice
                        </span>
                      )}
                    </span>
                    <div className="flex items-center gap-1.5">
                      <span>{formatTime(msg.created_at || msg.timestamp)}</span>
                      {!isStudent && msg.content && (
                        <>
                          {tts.isSpeaking && tts.speakingMessageId === msgId ? (
                            <button
                              type="button"
                              onClick={tts.stop}
                              title="Stop speaking"
                              aria-label="Stop speaking"
                              className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded bg-rose-500/20 text-rose-300 hover:bg-rose-500/30"
                            >
                              <Square className="w-2.5 h-2.5 fill-current" />
                              <span className="hidden sm:inline">Stop</span>
                            </button>
                          ) : (
                            <button
                              type="button"
                              onClick={() => tts.speak(msgId, msg.content)}
                              title="Speak response (no LLM tokens used)"
                              aria-label="Speak response"
                              className={`inline-flex items-center gap-1 px-1.5 py-0.5 rounded transition-colors ${
                                isLight
                                  ? 'hover:bg-slate-200 text-slate-600'
                                  : 'hover:bg-white/[0.08] text-[#94A3B8] hover:text-[#00F2FE]'
                              }`}
                            >
                              <Volume2 className="w-3 h-3" />
                              <span className="hidden sm:inline">Speak</span>
                            </button>
                          )}
                          <button
                            type="button"
                            onClick={() => tts.replay(msgId, msg.content)}
                            title="Replay response (no LLM tokens used)"
                            aria-label="Replay response"
                            className={`inline-flex items-center gap-1 px-1 py-0.5 rounded transition-colors ${
                              isLight
                                ? 'hover:bg-slate-200 text-slate-600'
                                : 'hover:bg-white/[0.08] text-[#94A3B8] hover:text-white'
                            }`}
                          >
                            <RotateCcw className="w-2.5 h-2.5" />
                          </button>
                        </>
                      )}
                      {!isStudent && msg.content && (
                        <button
                          type="button"
                          onClick={() => handleCopyMessage(msgId, msg.content)}
                          title="Copy full response"
                          className={`inline-flex items-center gap-1 px-1.5 py-0.5 rounded transition-colors ${
                            isLight
                              ? 'hover:bg-slate-200 text-slate-600'
                              : 'hover:bg-white/[0.08] text-[#94A3B8] hover:text-white'
                          }`}
                        >
                          {copiedMessageId === msgId ? (
                            <>
                              <Check className="w-3 h-3 text-emerald-400" />
                              <span className="text-emerald-400">Copied</span>
                            </>
                          ) : (
                            <>
                              <Copy className="w-3 h-3" />
                              <span className="hidden sm:inline">Copy</span>
                            </>
                          )}
                        </button>
                      )}
                    </div>
                  </div>

                  {/* Message Body — Unified Experience: always display full text response with Speak/Stop/Replay in header */}
                  {isStudent ? (
                    <p className="text-[13px] leading-relaxed whitespace-pre-wrap break-words">
                      {msg.content}
                    </p>
                  ) : (
                    <MarkdownRenderer content={msg.content} theme={chatTheme} />
                  )}

                  {/* Structured Tool Results & Interactive Action Cards */}
                  {!isStudent && (
                    <MentorStructuredBlocks
                      structuredResults={structuredResults}
                      pendingConfirmations={pendingConfirmations}
                      timelineProposals={timelineProposals}
                      resolvedConfirmations={resolvedConfirmations}
                      resolvedProposals={resolvedProposals}
                      actionBusyId={actionBusyId}
                      onConfirmAction={handleConfirmAction}
                      onCancelAction={handleCancelAction}
                      onApproveProposal={handleApproveProposal}
                      onRejectProposal={handleRejectProposal}
                      theme={chatTheme}
                    />
                  )}

                  {/* Deduplicated Tool Usage Summary */}
                  {!isStudent && groupedTools.length > 0 && (
                    <div className="flex flex-wrap items-center gap-1.5 pt-0.5">
                      {groupedTools.map((ti) => (
                        <span
                          key={ti.tool}
                          className={`inline-flex items-center gap-1 text-[10px] font-mono-tabular px-2 py-0.5 rounded-md border ${
                            isLight
                              ? 'bg-white border-slate-200 text-slate-600'
                              : 'bg-black/30 border-white/[0.08] text-[#7DD3FC]'
                          }`}
                        >
                          <Wrench className="w-2.5 h-2.5" />
                          <span>{ti.tool}</span>
                          {ti.count > 1 && <span className="opacity-70">×{ti.count}</span>}
                        </span>
                      ))}
                    </div>
                  )}

                  {/* Compact Per-Turn Token Consumption Footer */}
                  {hasTokenUsage && (
                    <TurnTokenBadge
                      tokenUsage={tokenUsage}
                      modelUsed={msg.model_used}
                      theme={chatTheme}
                    />
                  )}
                </div>

                {isStudent && (
                  <div
                    className={`w-7 h-7 rounded-lg flex items-center justify-center shrink-0 mt-0.5 ${
                      isLight
                        ? 'bg-sky-100 text-sky-800 border border-sky-200'
                        : 'bg-white/[0.08] text-white'
                    }`}
                  >
                    <User className="w-4 h-4" />
                  </div>
                )}
              </div>
            );
          })}

          {(sending || initiating) && (
            <div className="flex items-start gap-3">
              <div
                className={`w-7 h-7 rounded-lg border flex items-center justify-center shrink-0 ${
                  isLight
                    ? 'bg-sky-50 border-sky-200 text-sky-700'
                    : 'bg-[#00F2FE]/15 border-[#00F2FE]/30 text-[#00F2FE]'
                }`}
              >
                <Bot className="w-4 h-4" />
              </div>
              <div
                className={`rounded-2xl px-4 py-3 border flex items-center gap-2.5 text-xs ${
                  isLight
                    ? 'bg-slate-50 border-slate-200 text-slate-600'
                    : 'bg-white/[0.03] border-white/[0.08] text-[#94A3B8]'
                }`}
              >
                <RefreshCw className="w-3.5 h-3.5 text-[#00F2FE] animate-spin shrink-0" />
                <span>{initiating ? 'Starting your mentor session...' : 'Processing your request...'}</span>
              </div>
            </div>
          )}
          <div ref={bottomRef} />
        </div>

        {/* Error & Retry Bar */}
        {error && (
          <div className="mx-4 mb-2 p-2.5 rounded-xl bg-rose-500/10 border border-rose-500/30 text-xs text-rose-300 flex items-center justify-between gap-2">
            <span className="flex items-center gap-1.5">
              <AlertTriangle className="w-3.5 h-3.5 shrink-0" />
              {error}
            </span>
            {lastFailedInput && (
              <button
                type="button"
                disabled={sending}
                onClick={() => handleSend(lastFailedInput)}
                className="px-2.5 py-1 rounded-lg bg-rose-500/20 hover:bg-rose-500/30 text-white text-[11px] font-semibold shrink-0 disabled:opacity-50"
              >
                Retry
              </button>
            )}
          </div>
        )}

        {/* Voice Status & Error Notices (Transcribing spinner only — never fake live words) */}
        {stt.isTranscribing && !stt.isListening && (
          <div
            data-testid="voice-transcribing-indicator"
            className="mx-4 mb-2 px-3 py-2 rounded-xl bg-[#00F2FE]/10 border border-[#00F2FE]/35 text-xs text-[#7DD3FC] flex items-center gap-2"
          >
            <RefreshCw className="w-3.5 h-3.5 animate-spin shrink-0 text-[#00F2FE]" />
            <span>Transcribing your voice message...</span>
          </div>
        )}
        {(stt.error || tts.ttsError) && (
          <div role="alert" className="mx-4 mb-2 p-2.5 rounded-xl bg-amber-500/10 border border-amber-500/35 text-xs text-amber-200 flex items-center justify-between gap-2">
            <span className="flex items-center gap-1.5">
              <AlertTriangle className="w-3.5 h-3.5 shrink-0" />
              {stt.error || tts.ttsError}
            </span>
            <button
              type="button"
              onClick={() => {
                stt.setError('');
                tts.setTtsError('');
              }}
              aria-label="Dismiss voice notice"
              className="text-amber-300 hover:text-white"
            >
              <X className="w-3.5 h-3.5" />
            </button>
          </div>
        )}

        {/* Composer — Transforms into ChatGPT-style Voice Recorder while recording */}
        <form
          onSubmit={(e) => {
            e.preventDefault();
            if (stt.isListening) {
              stt.stopAndSend();
              return;
            }
            handleSend();
          }}
          className={`p-3.5 sm:p-4 border-t ${
            isLight
              ? 'border-slate-200 bg-slate-50'
              : 'border-white/[0.08] bg-white/[0.02]'
          }`}
        >
          {stt.isListening ? (
            <div
              data-testid="voice-recording-indicator"
              className={`flex items-center gap-2.5 px-3 py-2 rounded-2xl border ${
                isLight
                  ? 'bg-white border-rose-300 shadow-sm'
                  : 'bg-[#0D1326] border-rose-400/45 shadow-inner'
              }`}
            >
              <button
                type="button"
                onClick={stt.cancelListening}
                aria-label="Cancel voice recording"
                title="Discard recording"
                className={`w-9 h-9 rounded-full border flex items-center justify-center shrink-0 transition-colors ${
                  isLight
                    ? 'bg-slate-100 hover:bg-rose-50 border-slate-300 text-slate-600 hover:text-rose-600'
                    : 'bg-white/[0.06] hover:bg-rose-500/20 border-white/[0.12] text-[#CBD5E1] hover:text-rose-300'
                }`}
              >
                <X className="w-4 h-4" />
              </button>

              {/* Animated Waveform Bars + Duration */}
              <div className="flex-1 flex items-center gap-3 min-w-0">
                <span className="inline-flex items-center gap-1.5 shrink-0">
                  <span className="w-2 h-2 rounded-full bg-rose-500 animate-pulse" />
                  <span className={`text-xs font-mono-tabular font-semibold ${isLight ? 'text-slate-800' : 'text-white'}`}>
                    {formatRecordingTimer(stt.recordingDurationMs)}
                  </span>
                </span>

                <div
                  className="flex-1 flex items-center justify-center gap-[3px] h-7 overflow-hidden"
                  aria-label="Audio level indicator"
                >
                  {(stt.audioLevels || []).map((lvl, idx) => (
                    <span
                      key={idx}
                      className="w-[3px] rounded-full bg-gradient-to-t from-[#00F2FE] to-indigo-400 transition-all duration-75"
                      style={{ height: `${Math.round(Math.max(0.14, Math.min(1, lvl)) * 24)}px` }}
                    />
                  ))}
                </div>
              </div>

              <button
                type="button"
                onClick={() => stt.stopListening({ autoSend: false })}
                aria-label="Stop and review transcription"
                title="Stop recording and edit text before sending"
                className={`px-3 h-9 rounded-full border text-xs font-semibold flex items-center gap-1.5 shrink-0 transition-colors ${
                  isLight
                    ? 'bg-slate-100 hover:bg-slate-200 border-slate-300 text-slate-800'
                    : 'bg-white/[0.08] hover:bg-white/[0.16] border-white/[0.15] text-white'
                }`}
              >
                <Square className="w-3 h-3 fill-current" />
                <span className="hidden sm:inline">Stop</span>
              </button>

              <button
                type="button"
                onClick={stt.stopAndSend}
                aria-label="Stop and send voice message"
                title="Finish recording and send message"
                className="w-9 h-9 rounded-full bg-[#00F2FE] hover:bg-[#38BDF8] text-[#06070B] flex items-center justify-center shrink-0 transition-colors"
              >
                <ArrowUp className="w-4 h-4" strokeWidth={2.5} />
              </button>
            </div>
          ) : (
            <div className="flex gap-2 items-center">
              <button
                type="button"
                disabled
                aria-disabled="true"
                title="AI attachment analysis is planned for a future update. Use Mentor Connect to share files with your faculty advisor."
                className={`p-2.5 rounded-xl border shrink-0 opacity-45 cursor-not-allowed ${
                  isLight
                    ? 'bg-slate-100 border-slate-200 text-slate-400'
                    : 'bg-white/[0.02] border-white/[0.08] text-slate-500'
                }`}
              >
                <Paperclip className="w-4 h-4" />
              </button>
              <button
                type="button"
                onClick={handleToggleMic}
                disabled={sending || stt.isTranscribing}
                aria-label={stt.isTranscribing ? 'Transcribing voice input' : 'Start voice input'}
                title={
                  !stt.isSupported
                    ? 'Audio recording (MediaRecorder) unavailable in this browser'
                    : stt.isTranscribing
                    ? 'Transcribing your voice message...'
                    : `Record voice message (${tts.prefs.recognitionLang})`
                }
                className={`p-2.5 rounded-xl border transition-all shrink-0 disabled:opacity-50 ${
                  !stt.isSupported
                    ? isLight
                      ? 'bg-slate-100 border-slate-200 text-slate-400'
                      : 'bg-white/[0.02] border-white/[0.08] text-[#64748B]'
                    : isLight
                    ? 'bg-white hover:bg-sky-50 border-slate-300 text-slate-700'
                    : 'bg-white/[0.04] hover:bg-[#00F2FE]/15 border-white/[0.1] text-[#CBD5E1] hover:text-[#00F2FE]'
                }`}
              >
                <Mic className="w-4 h-4" />
              </button>
              <input
                type="text"
                value={input}
                disabled={sending}
                onChange={(e) => {
                  const val = e.target.value;
                  setInput(val);
                  if (!val.trim()) setPendingInputMode('text');
                }}
                placeholder={
                  sending
                    ? 'Waiting for mentor response...'
                    : stt.isTranscribing
                    ? 'Transcribing your voice message...'
                    : 'Ask your mentor, report completed tasks, or use the mic...'
                }
                className={`flex-1 text-xs px-3.5 py-2.5 rounded-xl border transition-colors disabled:opacity-60 ${
                  isLight
                    ? 'bg-white border-slate-300 text-slate-900 placeholder:text-slate-400 focus:outline-none focus:border-sky-500'
                    : 'glass-input text-white'
                }`}
              />
              <button
                type="submit"
                disabled={sending || stt.isTranscribing || !input.trim()}
                className="px-4 py-2.5 rounded-xl bg-[#00F2FE] hover:bg-[#38BDF8] text-[#06070B] text-xs font-bold flex items-center gap-1.5 disabled:opacity-50 shrink-0"
              >
                <Send className="w-3.5 h-3.5" />
                <span>{sending ? 'Sending...' : 'Send'}</span>
              </button>
            </div>
          )}
        </form>
      </section>

      {/* COLLAPSIBLE PROJECT INTELLIGENCE PANEL (Live MongoDB Data Only) */}
      {showIntelPanel && (
        <aside className="lg:col-span-3 space-y-4">
          <div className={`rounded-2xl p-4 border space-y-3.5 ${isLight ? 'bg-white border-slate-200 text-slate-900 shadow-sm' : 'glass-panel border-indigo-400/20 bg-gradient-to-b from-slate-950/70 to-violet-950/20'}`}>
            <div className="flex items-center justify-between gap-2">
              <span className={`text-xs font-bold ${isLight ? 'text-slate-900' : 'text-white'}`}>Project Intelligence</span>
              <Badge
                variant={
                  healthStatus === 'Delayed'
                    ? 'coral'
                    : healthStatus === 'At Risk'
                    ? 'amber'
                    : 'emerald'
                }
                size="xs"
              >
                {healthStatus}
              </Badge>
            </div>

            <div>
              <p className={`text-xs font-semibold truncate ${isLight ? 'text-slate-800' : 'text-slate-100'}`}>{project.title}</p>
              <p className="text-[10px] text-[#94A3B8] truncate">{project.domain}</p>
            </div>

            {/* Live Progress Bar */}
            <div className="space-y-1">
              <div className="flex items-center justify-between text-[11px]">
                <span className="text-[#94A3B8]">Completion</span>
                <span className="font-mono-tabular font-bold text-indigo-400">{Math.round(Number(completionPct || 0))}%</span>
              </div>
              <div className="h-2 rounded-full bg-white/[0.08] overflow-hidden">
                <div
                  className="h-full rounded-full bg-gradient-to-r from-indigo-500 via-violet-500 to-sky-400 transition-all"
                  style={{ width: `${Math.max(0, Math.min(100, Number(completionPct || 0)))}%` }}
                />
              </div>
            </div>

            <div className="grid grid-cols-2 gap-2 text-center">
              <div className={`p-2.5 rounded-xl border ${isLight ? 'bg-slate-50 border-slate-200' : 'bg-white/[0.03] border-white/[0.07]'}`}>
                <span className="text-sm font-bold font-mono-tabular text-emerald-400 block">
                  {completedMilestonesCount}{totalMilestonesCount > 0 ? `/${totalMilestonesCount}` : ''}
                </span>
                <span className="text-[10px] text-[#94A3B8]">Milestones Done</span>
              </div>
              <div className={`p-2.5 rounded-xl border ${isLight ? 'bg-slate-50 border-slate-200' : 'bg-white/[0.03] border-white/[0.07]'}`}>
                <span className="text-sm font-bold font-mono-tabular text-sky-400 block">{pendingTasksCount}</span>
                <span className="text-[10px] text-[#94A3B8]">Pending Tasks</span>
              </div>
              <div className={`p-2.5 rounded-xl border ${isLight ? 'bg-slate-50 border-slate-200' : 'bg-white/[0.03] border-white/[0.07]'}`}>
                <span className="text-sm font-bold font-mono-tabular text-rose-400 block">{delayedTasksCount}</span>
                <span className="text-[10px] text-[#94A3B8]">Delayed</span>
              </div>
              <div className={`p-2.5 rounded-xl border ${isLight ? 'bg-slate-50 border-slate-200' : 'bg-white/[0.03] border-white/[0.07]'}`}>
                <span className="text-sm font-bold font-mono-tabular text-amber-400 block">{activeBlockersCount}</span>
                <span className="text-[10px] text-[#94A3B8]">Active Blockers</span>
              </div>
            </div>

            {(progressOverview?.upcoming_deadlines || []).length > 0 && (
              <div className="space-y-1.5 pt-2 border-t border-white/[0.06]">
                <span className="text-[10px] font-semibold uppercase tracking-wider text-[#94A3B8]">Upcoming Deadlines</span>
                {(progressOverview.upcoming_deadlines || []).slice(0, 3).map((dl, idx) => (
                  <div key={idx} className="text-[11px] flex items-center justify-between gap-2">
                    <span className="truncate text-slate-300">{dl.title || dl.name}</span>
                    <span className="text-[10px] font-mono-tabular text-amber-300 shrink-0">{dl.deadline || dl.due_date}</span>
                  </div>
                ))}
              </div>
            )}

            <div className="pt-2 border-t border-white/[0.06] space-y-1.5 text-[11px]">
              <div className="flex items-center justify-between">
                <span className="text-[#94A3B8]">Faculty Advisor</span>
                <span className={project.facultyId || project.mentorId ? 'text-emerald-400 font-medium' : 'text-[#94A3B8]'}>
                  {project.facultyId || project.mentorId ? 'Assigned' : 'Not assigned'}
                </span>
              </div>
              <button
                type="button"
                onClick={() => setActiveStudentView('mentor_connect')}
                className="w-full py-1.5 rounded-lg bg-indigo-500/15 hover:bg-indigo-500/25 border border-indigo-400/30 text-indigo-200 text-[11px] font-semibold flex items-center justify-center gap-1.5"
              >
                <MessageCircle className="w-3.5 h-3.5" />
                <span>Open Mentor Connect</span>
              </button>
            </div>
          </div>
        </aside>
      )}

      {/* MODAL: SUMMARIES */}
      {activeModal === 'summaries' && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-[#0B0D12]/80 backdrop-blur-md">
          <div className="relative w-full max-w-2xl rounded-2xl glass-modal border border-white/[0.14] shadow-2xl overflow-hidden max-h-[90vh] flex flex-col">
            <div className="flex items-center justify-between px-6 py-4 border-b border-white/[0.08]">
              <h3 className="text-sm font-bold text-white">
                Conversation &amp; Progress Summaries
              </h3>
              <button
                type="button"
                onClick={() => setActiveModal(null)}
                className="p-1.5 text-[#94A3B8] hover:text-white"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            <div className="p-6 overflow-y-auto space-y-4">
              <div className="flex flex-wrap gap-2">
                    {[
                      { id: 'daily', label: 'Daily Summary' },
                      { id: 'weekly', label: 'Weekly Summary' },
                      { id: 'progress', label: 'Progress Summary' },
                      { id: 'technical_issue', label: 'Technical Issues' },
                      { id: 'next_steps', label: 'Next Steps' },
                    ].map((s) => (
                      <button
                        key={s.id}
                        type="button"
                        disabled={Boolean(generatingSummaryType)}
                        onClick={() => handleGenerateSummary(s.id)}
                        className="px-3 py-1.5 rounded-xl bg-[#00F2FE]/15 hover:bg-[#00F2FE]/25 border border-[#00F2FE]/35 text-[#00F2FE] text-xs font-semibold"
                      >
                        {generatingSummaryType === s.id ? 'Generating...' : `Generate ${s.label}`}
                      </button>
                    ))}
                  </div>

                  {summaries.length === 0 ? (
                    <p className="text-xs text-[#94A3B8] py-4 text-center">No summaries generated yet.</p>
                  ) : (
                    <div className="space-y-2.5">
                      {summaries.map((sum) => (
                        <div key={sum.summary_id} className="p-3.5 rounded-xl bg-white/[0.03] border border-white/[0.08] space-y-1.5 text-xs">
                          <div className="flex items-center justify-between">
                            <span className="font-semibold text-white">{sum.title}</span>
                            <Badge variant="glacier" size="xs">{sum.summary_type}</Badge>
                          </div>
                          <MarkdownRenderer content={sum.summary_text} />
                          {sum.action_items?.length > 0 && (
                            <ul className="text-[11px] text-[#38BDF8] space-y-0.5 pt-1">
                              {sum.action_items.map((a, i) => <li key={i}>• {a}</li>)}
                            </ul>
                          )}
                        </div>
                      ))}
                    </div>
                  )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
