import React, { useState, useEffect, useRef, useCallback } from 'react';
import {
  MessageCircle,
  Search,
  Send,
  Paperclip,
  X,
  Download,
  Eye,
  FileText,
  Image as ImageIcon,
  FileSpreadsheet,
  Check,
  CheckCheck,
  BellRing,
  Clock,
  ShieldCheck,
  AlertCircle,
  RefreshCw,
  Archive,
  Plus,
  History,
  Upload,
} from 'lucide-react';
import { mentorConnectApi } from '../../services/api';
import { useApp } from '../../context/AppContext';
import { formatLocalCompactDateTime } from '../../utils/dateFormat';

const ALLOWED_EXTENSIONS = ['.pdf', '.docx', '.pptx', '.xlsx', '.txt', '.png', '.jpg', '.jpeg'];
const MAX_FILE_BYTES = 10 * 1024 * 1024;
const MAX_FILES_PER_MESSAGE = 5;

const REVIEW_STATUS_META = {
  submitted: { label: 'Submitted', cls: 'bg-sky-500/15 text-sky-300 border-sky-400/30' },
  under_review: { label: 'Under Review', cls: 'bg-amber-500/15 text-amber-300 border-amber-400/30' },
  approved: { label: 'Approved', cls: 'bg-emerald-500/15 text-emerald-300 border-emerald-400/30' },
  changes_requested: { label: 'Changes Requested', cls: 'bg-orange-500/15 text-orange-300 border-orange-400/30' },
  rejected: { label: 'Rejected', cls: 'bg-rose-500/15 text-rose-300 border-rose-400/30' },
};

const REMINDER_TYPE_LABELS = {
  upcoming_milestone: 'Upcoming Milestone',
  overdue_task: 'Overdue Task',
  pending_submission: 'Pending Submission',
  review_meeting: 'Review Meeting',
  document_correction: 'Document Correction',
  general: 'General Reminder',
};

function formatFileSize(bytes) {
  const n = Number(bytes || 0);
  if (n < 1024) return `${n} B`;
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(1)} KB`;
  return `${(n / (1024 * 1024)).toFixed(2)} MB`;
}

function formatTime(iso) {
  return formatLocalCompactDateTime(iso, '');
}

function makeClientMsgId() {
  return `mc_${Date.now()}_${Math.random().toString(36).slice(2, 10)}`;
}

function fileIcon(ext) {
  if (['.png', '.jpg', '.jpeg'].includes(ext)) return ImageIcon;
  if (ext === '.xlsx') return FileSpreadsheet;
  return FileText;
}

export const MentorConnectWorkspace = ({ roleOverride = null }) => {
  const { authUser, role, pendingMentorConnectTarget, setPendingMentorConnectTarget } = useApp();
  const effectiveRole = String(roleOverride || role || authUser?.role || 'student').toLowerCase();
  const isFaculty = effectiveRole === 'faculty' || effectiveRole === 'mentor';
  const myUserId = String(authUser?.student_id || authUser?.id || '');

  const [conversations, setConversations] = useState([]);
  const [availableTargets, setAvailableTargets] = useState([]);
  const [pollIntervalMs, setPollIntervalMs] = useState(5000);
  const [searchTerm, setSearchTerm] = useState('');
  const [loadingConvs, setLoadingConvs] = useState(true);
  const [selectedConvId, setSelectedConvId] = useState(null);
  const [selectedConvMeta, setSelectedConvMeta] = useState(null);

  const [messages, setMessages] = useState([]);
  const [loadingMsgs, setLoadingMsgs] = useState(false);
  const [hasMore, setHasMore] = useState(false);
  const [lastSeq, setLastSeq] = useState(0);

  const [draftText, setDraftText] = useState('');
  const [selectedFiles, setSelectedFiles] = useState([]);
  const [revisingDoc, setRevisingDoc] = useState(null);
  const [sending, setSending] = useState(false);
  const [uploadProgress, setUploadProgress] = useState(null);
  const [dragActive, setDragActive] = useState(false);

  const [errorBanner, setErrorBanner] = useState('');
  const [statusBanner, setStatusBanner] = useState('');

  // Modals
  const [showNewConvModal, setShowNewConvModal] = useState(false);
  const [previewDoc, setPreviewDoc] = useState(null);
  const [previewBlobUrl, setPreviewBlobUrl] = useState('');
  const [previewLoading, setPreviewLoading] = useState(false);
  const [previewError, setPreviewError] = useState('');
  const [reviewModalDoc, setReviewModalDoc] = useState(null);
  const [reviewStatus, setReviewStatus] = useState('under_review');
  const [reviewComments, setReviewComments] = useState('');
  const [reviewHistory, setReviewHistory] = useState([]);
  const [loadingReviews, setLoadingReviews] = useState(false);
  const [submittingReview, setSubmittingReview] = useState(false);

  const [showReminderModal, setShowReminderModal] = useState(false);
  const [projectItems, setProjectItems] = useState({ milestones: [], tasks: [] });
  const [reminderForm, setReminderForm] = useState({
    title: '',
    description: '',
    reminder_type: 'upcoming_milestone',
    due_date: '',
    milestone_id: '',
    task_id: '',
  });
  const [creatingReminder, setCreatingReminder] = useState(false);

  const fileInputRef = useRef(null);
  const messagesEndRef = useRef(null);
  const lastSeqRef = useRef(0);
  const pollErrorCountRef = useRef(0);
  lastSeqRef.current = lastSeq;

  const showNotice = useCallback((msg) => {
    setStatusBanner(msg);
    setTimeout(() => setStatusBanner((prev) => (prev === msg ? '' : prev)), 4000);
  }, []);

  const fetchConversations = useCallback(
    async (quiet = false) => {
      if (!quiet) setLoadingConvs(true);
      try {
        const res = await mentorConnectApi.listConversations(searchTerm.trim());
        const data = res?.data || {};
        const convList = data.conversations || [];
        setConversations(convList);
        setAvailableTargets(data.available_targets || []);
        if (data.poll_interval_ms) setPollIntervalMs(Number(data.poll_interval_ms) || 5000);
        if (!selectedConvId && convList.length > 0) {
          setSelectedConvId(convList[0].conversation_id);
          setSelectedConvMeta(convList[0]);
        } else if (selectedConvId) {
          const updated = convList.find((c) => c.conversation_id === selectedConvId);
          if (updated) {
            setSelectedConvMeta(updated);
          } else if (isFaculty) {
            // Reassigned away
            setSelectedConvId(null);
            setSelectedConvMeta(null);
            setMessages([]);
          }
        }
      } catch (err) {
        if (!quiet) setErrorBanner(err.message || 'Unable to load Mentor Connect conversations.');
      } finally {
        if (!quiet) setLoadingConvs(false);
      }
    },
    [searchTerm, selectedConvId, isFaculty]
  );

  useEffect(() => {
    fetchConversations(false);
  }, [searchTerm]); // eslint-disable-line react-hooks/exhaustive-deps

  // Deep-link from Notification Bell into the exact conversation/document/reminder
  useEffect(() => {
    if (!pendingMentorConnectTarget?.conversationId) return;
    const targetConvId = pendingMentorConnectTarget.conversationId;
    setSelectedConvId(targetConvId);
    if (typeof setPendingMentorConnectTarget === 'function') {
      setPendingMentorConnectTarget(null);
    }
  }, [pendingMentorConnectTarget, setPendingMentorConnectTarget]);

  const loadConversationMessages = useCallback(
    async (convId, { reset = true, beforeSeq = null, afterSeq = null } = {}) => {
      if (!convId) return;
      if (reset) setLoadingMsgs(true);
      try {
        const res = await mentorConnectApi.getMessages(convId, {
          beforeSeq,
          afterSeq,
          limit: 40,
        });
        const data = res?.data || {};
        if (data.conversation) setSelectedConvMeta(data.conversation);
        const incoming = data.messages || [];

        if (reset) {
          setMessages(incoming);
          setHasMore(Boolean(data.has_more));
          setLastSeq(Number(data.last_seq || 0));
          setTimeout(() => messagesEndRef.current?.scrollIntoView({ behavior: 'auto' }), 40);
          if ((data.conversation?.unread_count || 0) > 0) {
            await mentorConnectApi.markRead(convId, data.last_seq || null).catch(() => {});
            setConversations((prev) =>
              prev.map((c) => (c.conversation_id === convId ? { ...c, unread_count: 0 } : c))
            );
          }
        } else if (beforeSeq !== null) {
          setMessages((prev) => {
            const seen = new Set(prev.map((m) => m.message_id));
            return [...incoming.filter((m) => !seen.has(m.message_id)), ...prev];
          });
          setHasMore(Boolean(data.has_more));
        } else if (afterSeq !== null && incoming.length > 0) {
          setMessages((prev) => {
            const seen = new Set(prev.map((m) => m.message_id));
            const merged = [...prev, ...incoming.filter((m) => !seen.has(m.message_id))];
            return merged.sort((a, b) => (a.seq || 0) - (b.seq || 0));
          });
          const maxSeq = Math.max(Number(data.last_seq || 0), ...incoming.map((m) => Number(m.seq || 0)));
          setLastSeq(maxSeq);
          setTimeout(() => messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' }), 40);
          await mentorConnectApi.markRead(convId, maxSeq).catch(() => {});
        }
        pollErrorCountRef.current = 0;
      } catch (err) {
        pollErrorCountRef.current += 1;
        if (err.status === 403) {
          setErrorBanner(err.message || 'Access revoked for this conversation.');
          setMessages([]);
          setSelectedConvId(null);
          setSelectedConvMeta(null);
          fetchConversations(true);
        } else if (reset) {
          setErrorBanner(err.message || 'Failed to load messages.');
        }
      } finally {
        if (reset) setLoadingMsgs(false);
      }
    },
    [fetchConversations]
  );

  useEffect(() => {
    if (!selectedConvId) return;
    setErrorBanner('');
    setRevisingDoc(null);
    setSelectedFiles([]);
    loadConversationMessages(selectedConvId, { reset: true });
  }, [selectedConvId]); // eslint-disable-line react-hooks/exhaustive-deps

  // Visibility-aware incremental polling with backoff & clean teardown
  useEffect(() => {
    let timer = null;
    let cancelled = false;

    const schedule = () => {
      if (cancelled) return;
      const backoff = Math.min(30000, pollIntervalMs * Math.pow(1.5, Math.min(pollErrorCountRef.current, 4)));
      timer = setTimeout(async () => {
        if (cancelled) return;
        if (typeof document !== 'undefined' && document.hidden) {
          schedule();
          return;
        }
        await fetchConversations(true);
        if (selectedConvId && lastSeqRef.current >= 0) {
          await loadConversationMessages(selectedConvId, {
            reset: false,
            afterSeq: lastSeqRef.current,
          });
        }
        schedule();
      }, backoff);
    };

    schedule();
    const onVis = () => {
      if (!document.hidden && !cancelled) {
        fetchConversations(true);
        if (selectedConvId) {
          loadConversationMessages(selectedConvId, { reset: false, afterSeq: lastSeqRef.current });
        }
      }
    };
    document.addEventListener('visibilitychange', onVis);

    return () => {
      cancelled = true;
      if (timer) clearTimeout(timer);
      document.removeEventListener('visibilitychange', onVis);
    };
  }, [selectedConvId, pollIntervalMs, fetchConversations, loadConversationMessages]);

  const validateAndAddFiles = (fileList) => {
    const incoming = Array.from(fileList || []);
    if (!incoming.length) return;
    const errs = [];
    const next = [...selectedFiles];
    for (const f of incoming) {
      if (next.length >= MAX_FILES_PER_MESSAGE) {
        errs.push(`Max ${MAX_FILES_PER_MESSAGE} files per message.`);
        break;
      }
      const dot = f.name.lastIndexOf('.');
      const ext = dot >= 0 ? f.name.slice(dot).toLowerCase() : '';
      if (!ALLOWED_EXTENSIONS.includes(ext)) {
        errs.push(`${f.name}: unsupported type (${ext || 'unknown'}).`);
        continue;
      }
      if (f.size > MAX_FILE_BYTES) {
        errs.push(`${f.name}: exceeds 10 MB limit.`);
        continue;
      }
      next.push(f);
    }
    setSelectedFiles(next);
    if (errs.length) setErrorBanner(errs.join(' '));
  };

  const handleSend = async (e) => {
    if (e) e.preventDefault();
    if (!selectedConvId || sending) return;
    if (selectedConvMeta && selectedConvMeta.is_active_assignment === false) return;

    const cleanText = draftText.trim();
    if (!cleanText && selectedFiles.length === 0) return;

    setSending(true);
    setErrorBanner('');
    const clientMsgId = makeClientMsgId();

    try {
      if (selectedFiles.length > 0) {
        setUploadProgress(5);
        await mentorConnectApi.uploadAttachments(selectedConvId, {
          files: selectedFiles,
          body: cleanText,
          clientMessageId: clientMsgId,
          revisesDocumentId: revisingDoc?.document_id || null,
          onProgress: (pct) => setUploadProgress(pct),
        });
        setUploadProgress(100);
        showNotice(`Uploaded ${selectedFiles.length} attachment(s) securely.`);
      } else {
        await mentorConnectApi.sendMessage(selectedConvId, {
          body: cleanText,
          clientMessageId: clientMsgId,
        });
      }
      setDraftText('');
      setSelectedFiles([]);
      setRevisingDoc(null);
      await loadConversationMessages(selectedConvId, { reset: false, afterSeq: lastSeqRef.current });
      await fetchConversations(true);
    } catch (err) {
      setErrorBanner(err.message || 'Failed to send message.');
    } finally {
      setSending(false);
      setTimeout(() => setUploadProgress(null), 500);
    }
  };

  const handleStartConversation = async (target) => {
    setErrorBanner('');
    try {
      const res = await mentorConnectApi.getOrCreateConversation({
        projectId: target.project_id,
        studentId: isFaculty ? target.student_id : null,
        facultyId: !isFaculty ? target.faculty_id : null,
      });
      const conv = res?.data;
      setShowNewConvModal(false);
      if (conv?.conversation_id) {
        await fetchConversations(true);
        setSelectedConvId(conv.conversation_id);
        setSelectedConvMeta(conv);
      }
    } catch (err) {
      setErrorBanner(err.message || 'Could not start conversation.');
    }
  };

  const openReviewModal = async (att) => {
    setReviewModalDoc(att);
    setReviewStatus(att.review_status || 'under_review');
    setReviewComments('');
    setLoadingReviews(true);
    try {
      const res = await mentorConnectApi.getReviewHistory(att.document_id);
      setReviewHistory(res?.data?.reviews || []);
    } catch (err) {
      setReviewHistory([]);
      setErrorBanner(err.message || 'Could not load review history.');
    } finally {
      setLoadingReviews(false);
    }
  };

  const handleSubmitReview = async (e) => {
    e.preventDefault();
    if (!reviewModalDoc || submittingReview) return;
    setSubmittingReview(true);
    setErrorBanner('');
    try {
      await mentorConnectApi.submitReview(reviewModalDoc.document_id, {
        status: reviewStatus,
        comments: reviewComments.trim(),
      });
      showNotice(`Document marked as ${reviewStatus.replace('_', ' ')}.`);
      setReviewModalDoc(null);
      await loadConversationMessages(selectedConvId, { reset: true });
    } catch (err) {
      setErrorBanner(err.message || 'Failed to submit document review.');
    } finally {
      setSubmittingReview(false);
    }
  };

  const openReminderModal = async () => {
    if (!selectedConvId) return;
    setShowReminderModal(true);
    setReminderForm({
      title: '',
      description: '',
      reminder_type: 'upcoming_milestone',
      due_date: '',
      milestone_id: '',
      task_id: '',
    });
    try {
      const res = await mentorConnectApi.getProjectItems(selectedConvId);
      setProjectItems(res?.data || { milestones: [], tasks: [] });
    } catch {
      setProjectItems({ milestones: [], tasks: [] });
    }
  };

  const handleCreateReminder = async (e) => {
    e.preventDefault();
    if (!selectedConvId || creatingReminder) return;
    setCreatingReminder(true);
    setErrorBanner('');
    try {
      await mentorConnectApi.createReminder(selectedConvId, {
        ...reminderForm,
        milestone_id: reminderForm.milestone_id || null,
        task_id: reminderForm.task_id || null,
        due_date: reminderForm.due_date || null,
      });
      showNotice('Reminder sent to student.');
      setShowReminderModal(false);
      await loadConversationMessages(selectedConvId, { reset: false, afterSeq: lastSeqRef.current });
    } catch (err) {
      setErrorBanner(err.message || 'Failed to create reminder.');
    } finally {
      setCreatingReminder(false);
    }
  };

  const handleAckReminder = async (reminderId) => {
    try {
      await mentorConnectApi.acknowledgeReminder(reminderId);
      showNotice('Reminder acknowledged.');
      setMessages((prev) =>
        prev.map((m) =>
          m.reminder_id === reminderId && m.reminder_snapshot
            ? { ...m, reminder_snapshot: { ...m.reminder_snapshot, status: 'acknowledged' } }
            : m
        )
      );
    } catch (err) {
      setErrorBanner(err.message || 'Failed to acknowledge reminder.');
    }
  };

  const handleClosePreview = useCallback(() => {
    setPreviewDoc(null);
    setPreviewError('');
    setPreviewLoading(false);
    setPreviewBlobUrl((prev) => {
      if (prev && typeof URL !== 'undefined' && typeof URL.revokeObjectURL === 'function') {
        URL.revokeObjectURL(prev);
      }
      return '';
    });
  }, []);

  useEffect(() => {
    if (!previewDoc?.document_id) {
      setPreviewBlobUrl((prev) => {
        if (prev && typeof URL !== 'undefined' && typeof URL.revokeObjectURL === 'function') {
          URL.revokeObjectURL(prev);
        }
        return '';
      });
      setPreviewError('');
      setPreviewLoading(false);
      return undefined;
    }

    let cancelled = false;
    let createdUrl = '';
    setPreviewLoading(true);
    setPreviewError('');
    setPreviewBlobUrl((prev) => {
      if (prev && typeof URL !== 'undefined' && typeof URL.revokeObjectURL === 'function') {
        URL.revokeObjectURL(prev);
      }
      return '';
    });

    const loadPreview = async () => {
      try {
        if (typeof mentorConnectApi.fetchDocumentPreviewBlob !== 'function') {
          throw new Error('Preview loader is unavailable.');
        }
        const res = await mentorConnectApi.fetchDocumentPreviewBlob(previewDoc.document_id);
        if (cancelled) return;
        const isPdf = String(previewDoc.extension || '').toLowerCase() === '.pdf';
        const safeBlob =
          isPdf && res.blob && res.blob.type !== 'application/pdf'
            ? new Blob([res.blob], { type: 'application/pdf' })
            : res.blob;
        createdUrl = URL.createObjectURL(safeBlob);
        setPreviewBlobUrl(createdUrl);
      } catch (err) {
        if (cancelled) return;
        setPreviewError(err?.message || 'Unable to load document preview.');
      } finally {
        if (!cancelled) setPreviewLoading(false);
      }
    };

    loadPreview();

    return () => {
      cancelled = true;
      if (createdUrl && typeof URL !== 'undefined' && typeof URL.revokeObjectURL === 'function') {
        URL.revokeObjectURL(createdUrl);
      }
    };
  }, [previewDoc]);

  const isActiveConv = selectedConvMeta ? selectedConvMeta.is_active_assignment !== false : false;

  return (
    <div className="glass-card rounded-2xl border border-white/[0.1] overflow-hidden flex flex-col lg:flex-row min-h-[640px] max-h-[82vh]">
      {/* Left Sidebar: Conversations */}
      <aside className="w-full lg:w-80 border-b lg:border-b-0 lg:border-r border-white/[0.08] flex flex-col bg-slate-950/30 shrink-0">
        <div className="p-4 border-b border-white/[0.08] space-y-3">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2">
              <div className="w-8 h-8 rounded-lg bg-indigo-500/20 border border-indigo-400/30 flex items-center justify-center">
                <MessageCircle className="w-4 h-4 text-indigo-300" />
              </div>
              <div>
                <h2 className="text-sm font-bold text-[#F1F5F9]">Mentor Connect</h2>
                <p className="text-[10px] text-[#94A3B8]">Human-to-Human • Private</p>
              </div>
            </div>
            <button
              type="button"
              onClick={() => setShowNewConvModal(true)}
              className="p-1.5 rounded-lg bg-indigo-500/20 hover:bg-indigo-500/30 text-indigo-200 border border-indigo-400/30 transition-colors"
              title="Start new conversation"
              aria-label="Start new conversation"
            >
              <Plus className="w-4 h-4" />
            </button>
          </div>
          <div className="relative">
            <Search className="w-3.5 h-3.5 text-[#94A3B8] absolute left-3 top-2.5" />
            <input
              type="text"
              value={searchTerm}
              onChange={(e) => setSearchTerm(e.target.value)}
              placeholder="Search conversations..."
              className="w-full pl-8 pr-3 py-1.5 text-xs rounded-lg glass-input text-white"
            />
          </div>
        </div>

        <div className="flex-1 overflow-y-auto divide-y divide-white/[0.05]">
          {loadingConvs ? (
            <div className="p-6 text-center text-xs text-[#94A3B8]">Loading conversations...</div>
          ) : conversations.length === 0 ? (
            <div className="p-6 text-center space-y-2">
              <p className="text-xs text-[#94A3B8]">No conversations yet.</p>
              {availableTargets.length > 0 && (
                <button
                  type="button"
                  onClick={() => setShowNewConvModal(true)}
                  className="text-xs font-semibold text-indigo-300 hover:underline"
                >
                  Start a conversation →
                </button>
              )}
            </div>
          ) : (
            conversations.map((conv) => {
              const active = conv.conversation_id === selectedConvId;
              const partnerName = isFaculty ? conv.student_name : conv.faculty_name;
              const archived = conv.is_active_assignment === false;
              return (
                <button
                  key={conv.conversation_id}
                  type="button"
                  onClick={() => {
                    setSelectedConvId(conv.conversation_id);
                    setSelectedConvMeta(conv);
                  }}
                  className={`w-full text-left p-3.5 transition-colors flex items-start gap-2.5 ${
                    active ? 'bg-indigo-500/15 border-l-2 border-indigo-400' : 'hover:bg-white/[0.04]'
                  }`}
                >
                  <div className="flex-1 min-w-0">
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-xs font-semibold text-[#F1F5F9] truncate">{partnerName}</span>
                      {conv.unread_count > 0 && (
                        <span className="px-1.5 py-0.5 text-[10px] font-bold rounded-full bg-indigo-500 text-white">
                          {conv.unread_count}
                        </span>
                      )}
                    </div>
                    <div className="flex items-center gap-1.5 mt-0.5">
                      <span className="text-[11px] text-sky-300/90 truncate">{conv.project_title}</span>
                      {archived && (
                        <span className="text-[9px] px-1.5 py-0.5 rounded bg-slate-700/70 text-slate-300 inline-flex items-center gap-0.5 shrink-0">
                          <Archive className="w-2.5 h-2.5" /> Archived
                        </span>
                      )}
                    </div>
                    {conv.last_message_preview && (
                      <p className="text-[11px] text-[#94A3B8] truncate mt-1">{conv.last_message_preview}</p>
                    )}
                  </div>
                </button>
              );
            })
          )}
        </div>
      </aside>

      {/* Main Conversation Pane */}
      <section
        className="flex-1 flex flex-col min-w-0 relative"
        onDragOver={(e) => {
          e.preventDefault();
          if (isActiveConv) setDragActive(true);
        }}
        onDragLeave={() => setDragActive(false)}
        onDrop={(e) => {
          e.preventDefault();
          setDragActive(false);
          if (isActiveConv) validateAndAddFiles(e.dataTransfer.files);
        }}
      >
        {dragActive && (
          <div className="absolute inset-0 z-30 bg-indigo-950/80 border-2 border-dashed border-indigo-400 flex flex-col items-center justify-center gap-2 pointer-events-none">
            <Upload className="w-8 h-8 text-indigo-300" />
            <p className="text-sm font-semibold text-white">Drop files to attach (PDF, DOCX, PPTX, XLSX, TXT, PNG, JPG)</p>
          </div>
        )}

        {/* Header */}
        <div className="px-4 py-3 border-b border-white/[0.08] flex items-center justify-between gap-3 bg-white/[0.02]">
          {selectedConvMeta ? (
            <>
              <div className="min-w-0">
                <div className="flex items-center gap-2">
                  <h3 className="text-sm font-bold text-[#F1F5F9] truncate">
                    {isFaculty ? selectedConvMeta.student_name : selectedConvMeta.faculty_name}
                  </h3>
                  {!isActiveConv && (
                    <span className="text-[10px] px-2 py-0.5 rounded-full bg-amber-500/15 text-amber-300 border border-amber-400/30">
                      Previous Advisor (Read-Only)
                    </span>
                  )}
                </div>
                <p className="text-[11px] text-[#94A3B8] truncate">{selectedConvMeta.project_title}</p>
              </div>
              <div className="flex items-center gap-2 shrink-0">
                {isFaculty && isActiveConv && (
                  <button
                    type="button"
                    onClick={openReminderModal}
                    className="px-2.5 py-1.5 rounded-lg bg-amber-500/15 hover:bg-amber-500/25 text-amber-200 border border-amber-400/30 text-xs font-semibold flex items-center gap-1.5"
                  >
                    <BellRing className="w-3.5 h-3.5" />
                    <span className="hidden sm:inline">Send Reminder</span>
                  </button>
                )}
                <button
                  type="button"
                  onClick={() => loadConversationMessages(selectedConvId, { reset: true })}
                  className="p-1.5 rounded-lg hover:bg-white/[0.08] text-[#94A3B8] hover:text-white"
                  title="Refresh messages"
                  aria-label="Refresh messages"
                >
                  <RefreshCw className="w-4 h-4" />
                </button>
              </div>
            </>
          ) : (
            <div className="text-xs text-[#94A3B8]">Select or start a conversation with your assigned advisor/student.</div>
          )}
        </div>

        {/* Banners */}
        {errorBanner && (
          <div className="mx-4 mt-2 px-3 py-2 rounded-lg bg-rose-500/15 border border-rose-400/30 text-rose-200 text-xs flex items-center justify-between gap-2">
            <span className="flex items-center gap-1.5">
              <AlertCircle className="w-3.5 h-3.5 shrink-0" /> {errorBanner}
            </span>
            <button type="button" onClick={() => setErrorBanner('')}><X className="w-3.5 h-3.5" /></button>
          </div>
        )}
        {statusBanner && (
          <div className="mx-4 mt-2 px-3 py-2 rounded-lg bg-emerald-500/15 border border-emerald-400/30 text-emerald-200 text-xs flex items-center gap-1.5">
            <ShieldCheck className="w-3.5 h-3.5 shrink-0" /> {statusBanner}
          </div>
        )}

        {/* Messages Stream */}
        <div className="flex-1 overflow-y-auto p-4 space-y-3">
          {!selectedConvId ? (
            <div className="h-full flex flex-col items-center justify-center text-center py-16 space-y-2">
              <MessageCircle className="w-10 h-10 text-indigo-400/50" />
              <h4 className="text-sm font-semibold text-[#F1F5F9]">Welcome to Mentor Connect</h4>
              <p className="text-xs text-[#94A3B8] max-w-sm">
                Private human-to-human messaging, local document sharing, faculty reviews, and deadline reminders — separate from the AI Mentor.
              </p>
            </div>
          ) : loadingMsgs ? (
            <div className="text-center py-12 text-xs text-[#94A3B8]">Loading messages...</div>
          ) : (
            <>
              {hasMore && (
                <div className="text-center">
                  <button
                    type="button"
                    onClick={() => {
                      const oldest = messages[0]?.seq;
                      if (oldest) loadConversationMessages(selectedConvId, { reset: false, beforeSeq: oldest });
                    }}
                    className="text-xs px-3 py-1 rounded-full bg-white/[0.06] hover:bg-white/[0.1] text-[#CBD5E1]"
                  >
                    Load earlier messages
                  </button>
                </div>
              )}

              {messages.length === 0 ? (
                <div className="text-center py-12 text-xs text-[#94A3B8]">
                  No messages yet. Say hello or share a project document below.
                </div>
              ) : (
                messages.map((m) => {
                  const mine = String(m.sender_id) === myUserId;
                  const rem = m.reminder_snapshot;
                  const rev = m.review_snapshot;

                  if (m.message_type === 'reminder' && rem) {
                    const acked = rem.status === 'acknowledged';
                    return (
                      <div key={m.message_id} className="rounded-xl border border-amber-400/30 bg-amber-500/10 p-3.5 max-w-lg mx-auto space-y-2">
                        <div className="flex items-center justify-between gap-2">
                          <span className="text-[10px] font-bold uppercase tracking-wider text-amber-300 flex items-center gap-1">
                            <BellRing className="w-3 h-3" /> {REMINDER_TYPE_LABELS[rem.reminder_type] || 'Reminder'}
                          </span>
                          <span className={`text-[10px] px-2 py-0.5 rounded-full border ${acked ? 'bg-emerald-500/15 text-emerald-300 border-emerald-400/30' : 'bg-amber-500/20 text-amber-200 border-amber-400/40'}`}>
                            {acked ? 'Acknowledged' : 'Pending'}
                          </span>
                        </div>
                        <h4 className="text-xs font-bold text-white">{rem.title}</h4>
                        {rem.description && <p className="text-xs text-slate-200">{rem.description}</p>}
                        <div className="flex flex-wrap items-center gap-3 text-[11px] text-amber-200/90">
                          {rem.due_date && (
                            <span className="flex items-center gap-1"><Clock className="w-3 h-3" /> Due: {rem.due_date}</span>
                          )}
                          {rem.milestone_title && <span>Milestone: {rem.milestone_title}</span>}
                          {rem.task_title && <span>Task: {rem.task_title}</span>}
                        </div>
                        <div className="flex items-center justify-between pt-1">
                          <span className="text-[10px] text-[#94A3B8]">From {rem.faculty_name} • {formatTime(m.created_at)}</span>
                          {!isFaculty && !acked && (
                            <button
                              type="button"
                              onClick={() => handleAckReminder(rem.reminder_id)}
                              className="px-2.5 py-1 rounded-lg bg-emerald-500/20 hover:bg-emerald-500/30 text-emerald-200 border border-emerald-400/30 text-[11px] font-semibold"
                            >
                              Acknowledge
                            </button>
                          )}
                        </div>
                      </div>
                    );
                  }

                  if (m.message_type === 'review_update' && rev) {
                    const meta = REVIEW_STATUS_META[rev.new_status] || REVIEW_STATUS_META.submitted;
                    return (
                      <div key={m.message_id} className="rounded-xl border border-indigo-400/30 bg-indigo-500/10 p-3 max-w-lg mx-auto space-y-1.5">
                        <div className="flex items-center justify-between gap-2">
                          <span className="text-[11px] font-semibold text-indigo-200 truncate">
                            Review: {rev.original_filename}
                          </span>
                          <span className={`text-[10px] px-2 py-0.5 rounded-full border shrink-0 ${meta.cls}`}>
                            {meta.label}
                          </span>
                        </div>
                        {rev.comments && <p className="text-xs text-slate-200">{rev.comments}</p>}
                        <p className="text-[10px] text-[#94A3B8]">{rev.reviewer_name} • {formatTime(m.created_at)}</p>
                      </div>
                    );
                  }

                  return (
                    <div key={m.message_id} className={`flex flex-col ${mine ? 'items-end' : 'items-start'}`}>
                      <div
                        className={`max-w-[82%] rounded-2xl px-3.5 py-2.5 space-y-2 border ${
                          mine
                            ? 'bg-indigo-600/30 border-indigo-400/40 text-white'
                            : 'bg-white/[0.06] border-white/[0.1] text-[#F1F5F9]'
                        }`}
                      >
                        <div className="flex items-center justify-between gap-3 text-[10px] text-[#94A3B8]">
                          <span className="font-semibold text-slate-200">
                            {m.sender_name} ({m.sender_role === 'faculty' ? 'Faculty' : 'Student'})
                          </span>
                          <span>{formatTime(m.created_at)}</span>
                        </div>
                        {m.body && <p className="text-xs whitespace-pre-wrap break-words leading-relaxed">{m.body}</p>}

                        {(m.attachments || []).length > 0 && (
                          <div className="space-y-2 pt-1">
                            {m.attachments.map((att) => {
                              const FIcon = fileIcon(att.extension);
                              const st = REVIEW_STATUS_META[att.review_status] || REVIEW_STATUS_META.submitted;
                              return (
                                <div key={att.document_id} className="rounded-xl bg-slate-950/50 border border-white/[0.1] p-2.5 space-y-2">
                                  <div className="flex items-start gap-2">
                                    <FIcon className="w-4 h-4 text-sky-300 shrink-0 mt-0.5" />
                                    <div className="flex-1 min-w-0">
                                      <p className="text-xs font-medium text-white truncate">{att.original_filename}</p>
                                      <div className="flex flex-wrap items-center gap-1.5 mt-0.5">
                                        <span className="text-[10px] text-[#94A3B8]">{formatFileSize(att.file_size)}</span>
                                        <span className="text-[10px] text-[#94A3B8]">• v{att.version || 1}</span>
                                        <span className={`text-[10px] px-1.5 py-0.5 rounded border ${st.cls}`}>{st.label}</span>
                                      </div>
                                    </div>
                                  </div>
                                  {att.latest_review_comment && (
                                    <p className="text-[11px] text-amber-200/90 bg-amber-500/10 rounded p-1.5">
                                      Feedback: {att.latest_review_comment}
                                    </p>
                                  )}
                                  <div className="flex flex-wrap items-center gap-1.5">
                                    {att.can_preview && (
                                      <button
                                        type="button"
                                        onClick={() => setPreviewDoc(att)}
                                        className="px-2 py-1 rounded bg-white/[0.08] hover:bg-white/[0.15] text-[10px] text-white inline-flex items-center gap-1"
                                      >
                                        <Eye className="w-3 h-3" /> Preview
                                      </button>
                                    )}
                                    <a
                                      href={mentorConnectApi.getDocumentDownloadUrl(att.document_id)}
                                      className="px-2 py-1 rounded bg-white/[0.08] hover:bg-white/[0.15] text-[10px] text-white inline-flex items-center gap-1"
                                    >
                                      <Download className="w-3 h-3" /> Download
                                    </a>
                                    {isFaculty && isActiveConv && (
                                      <button
                                        type="button"
                                        onClick={() => openReviewModal(att)}
                                        className="px-2 py-1 rounded bg-indigo-500/25 hover:bg-indigo-500/35 text-[10px] text-indigo-100 border border-indigo-400/30 inline-flex items-center gap-1"
                                      >
                                        <History className="w-3 h-3" /> Review
                                      </button>
                                    )}
                                    {!isFaculty && isActiveConv && att.review_status === 'changes_requested' && (
                                      <button
                                        type="button"
                                        onClick={() => {
                                          setRevisingDoc(att);
                                          fileInputRef.current?.click();
                                        }}
                                        className="px-2 py-1 rounded bg-orange-500/25 hover:bg-orange-500/35 text-[10px] text-orange-100 border border-orange-400/30"
                                      >
                                        Upload Revision
                                      </button>
                                    )}
                                  </div>
                                </div>
                              );
                            })}
                          </div>
                        )}
                      </div>
                      {mine && (
                        <span className="text-[10px] text-[#94A3B8] mt-0.5 flex items-center gap-1">
                          {m.read_at ? (
                            <><CheckCheck className="w-3 h-3 text-sky-400" /> Read</>
                          ) : (
                            <><Check className="w-3 h-3" /> Sent</>
                          )}
                        </span>
                      )}
                    </div>
                  );
                })
              )}
              <div ref={messagesEndRef} />
            </>
          )}
        </div>

        {/* Composer */}
        {selectedConvId && (
          <form onSubmit={handleSend} className="p-3 border-t border-white/[0.08] bg-slate-950/40 space-y-2">
            {!isActiveConv && (
              <div className="text-[11px] text-amber-200 bg-amber-500/10 border border-amber-400/25 rounded-lg px-3 py-1.5">
                This conversation is archived after advisor reassignment. You can read history here; start a thread with your current advisor to send new messages.
              </div>
            )}
            {revisingDoc && (
              <div className="flex items-center justify-between text-[11px] text-orange-200 bg-orange-500/10 border border-orange-400/30 rounded-lg px-2.5 py-1">
                <span>Uploading revision for <strong>{revisingDoc.original_filename}</strong> (v{(revisingDoc.version || 1) + 1})</span>
                <button type="button" onClick={() => setRevisingDoc(null)}><X className="w-3 h-3" /></button>
              </div>
            )}
            {selectedFiles.length > 0 && (
              <div className="flex flex-wrap gap-2">
                {selectedFiles.map((f, idx) => (
                  <div key={`${f.name}-${idx}`} className="flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-white/[0.08] border border-white/[0.12] text-[11px] text-white">
                    <FileText className="w-3 h-3 text-sky-300" />
                    <span className="max-w-[160px] truncate">{f.name}</span>
                    <span className="text-[#94A3B8]">({formatFileSize(f.size)})</span>
                    <button
                      type="button"
                      aria-label={`Remove ${f.name}`}
                      onClick={() => setSelectedFiles((prev) => prev.filter((_, i) => i !== idx))}
                      className="text-[#94A3B8] hover:text-rose-300"
                    >
                      <X className="w-3 h-3" />
                    </button>
                  </div>
                ))}
              </div>
            )}
            {uploadProgress !== null && (
              <div className="h-1.5 w-full rounded-full bg-white/[0.08] overflow-hidden">
                <div className="h-full bg-indigo-400 transition-all" style={{ width: `${uploadProgress}%` }} />
              </div>
            )}
            <div className="flex items-end gap-2">
              <input
                ref={fileInputRef}
                type="file"
                multiple
                accept={ALLOWED_EXTENSIONS.join(',')}
                onChange={(e) => {
                  validateAndAddFiles(e.target.files);
                  e.target.value = '';
                }}
                className="hidden"
              />
              <button
                type="button"
                disabled={!isActiveConv || sending}
                onClick={() => fileInputRef.current?.click()}
                className="p-2.5 rounded-xl bg-white/[0.06] hover:bg-white/[0.12] text-[#CBD5E1] disabled:opacity-40 border border-white/[0.08]"
                title="Attach local files (max 10 MB each)"
                aria-label="Attach local files"
              >
                <Paperclip className="w-4 h-4" />
              </button>
              <textarea
                rows={1}
                disabled={!isActiveConv || sending}
                value={draftText}
                onChange={(e) => setDraftText(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === 'Enter' && !e.shiftKey) {
                    e.preventDefault();
                    handleSend();
                  }
                }}
                placeholder={isActiveConv ? 'Write a message...' : 'Archived read-only conversation'}
                className="flex-1 resize-none rounded-xl glass-input px-3 py-2.5 text-xs text-white disabled:opacity-50"
              />
              <button
                type="submit"
                disabled={!isActiveConv || sending || (!draftText.trim() && selectedFiles.length === 0)}
                className="px-4 py-2.5 rounded-xl bg-indigo-600 hover:bg-indigo-500 disabled:opacity-40 text-white text-xs font-semibold flex items-center gap-1.5"
              >
                <Send className="w-3.5 h-3.5" />
                <span>Send</span>
              </button>
            </div>
          </form>
        )}
      </section>

      {/* Start Conversation Modal */}
      {showNewConvModal && (
        <div className="fixed inset-0 z-50 bg-black/60 flex items-center justify-center p-4">
          <div className="glass-modal rounded-2xl border border-white/[0.12] max-w-md w-full p-5 space-y-4">
            <div className="flex items-center justify-between">
              <h4 className="text-sm font-bold text-white">Start Conversation</h4>
              <button type="button" onClick={() => setShowNewConvModal(false)}><X className="w-4 h-4 text-[#94A3B8]" /></button>
            </div>
            {availableTargets.length === 0 ? (
              <p className="text-xs text-[#94A3B8]">
                No assigned {isFaculty ? 'students/projects' : 'faculty advisor'} found yet. Ask your administrator to assign a faculty advisor to your project.
              </p>
            ) : (
              <div className="space-y-2 max-h-72 overflow-y-auto">
                {availableTargets.map((t, idx) => (
                  <button
                    key={`${t.project_id}-${t.student_id}-${t.faculty_id}-${idx}`}
                    type="button"
                    onClick={() => handleStartConversation(t)}
                    className="w-full text-left p-3 rounded-xl bg-white/[0.04] hover:bg-indigo-500/20 border border-white/[0.08] space-y-0.5"
                  >
                    <div className="text-xs font-semibold text-white">
                      {isFaculty ? t.student_name : t.faculty_name}
                    </div>
                    <div className="text-[11px] text-sky-300">{t.project_title}</div>
                  </button>
                ))}
              </div>
            )}
          </div>
        </div>
      )}

      {/* Safe Preview Modal */}
      {previewDoc && (
        <div className="fixed inset-0 z-50 bg-black/75 flex items-center justify-center p-4">
          <div className="glass-modal rounded-2xl border border-white/[0.12] max-w-4xl w-full max-h-[88vh] flex flex-col overflow-hidden">
            <div className="px-4 py-3 border-b border-white/[0.08] flex items-center justify-between gap-3">
              <span className="text-xs font-bold text-white truncate">{previewDoc.original_filename}</span>
              <div className="flex items-center gap-2 shrink-0">
                {previewBlobUrl && String(previewDoc.extension || '').toLowerCase() === '.pdf' && (
                  <a
                    href={previewBlobUrl}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="text-xs px-2.5 py-1 rounded bg-white/[0.08] hover:bg-white/[0.15] text-white"
                  >
                    Open in New Tab
                  </a>
                )}
                <a
                  href={mentorConnectApi.getDocumentDownloadUrl(previewDoc.document_id)}
                  className="text-xs px-2.5 py-1 rounded bg-indigo-600 hover:bg-indigo-500 text-white"
                >
                  Download
                </a>
                <button
                  type="button"
                  onClick={handleClosePreview}
                  aria-label="Close preview"
                  className="p-1 text-[#94A3B8] hover:text-white"
                >
                  <X className="w-4 h-4" />
                </button>
              </div>
            </div>
            <div className="flex-1 bg-slate-950 flex items-center justify-center p-2 min-h-[460px]">
              {previewLoading ? (
                <div className="flex flex-col items-center gap-2 text-xs text-[#94A3B8]">
                  <RefreshCw className="w-5 h-5 animate-spin text-sky-400" />
                  <span>Loading authorized preview...</span>
                </div>
              ) : previewError ? (
                <div className="p-6 text-center space-y-2 max-w-sm">
                  <AlertCircle className="w-6 h-6 text-rose-400 mx-auto" />
                  <p className="text-xs text-rose-200">{previewError}</p>
                  <a
                    href={mentorConnectApi.getDocumentDownloadUrl(previewDoc.document_id)}
                    className="inline-flex items-center gap-1.5 text-xs px-3 py-1.5 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-white"
                  >
                    <Download className="w-3.5 h-3.5" /> Download Original File
                  </a>
                </div>
              ) : !previewBlobUrl ? (
                <div className="text-xs text-[#94A3B8]">No preview available.</div>
              ) : ['.png', '.jpg', '.jpeg'].includes(String(previewDoc.extension || '').toLowerCase()) ? (
                <img
                  src={previewBlobUrl}
                  alt={previewDoc.original_filename}
                  className="max-h-[72vh] object-contain rounded"
                />
              ) : String(previewDoc.extension || '').toLowerCase() === '.pdf' ? (
                <iframe
                  title={previewDoc.original_filename}
                  src={previewBlobUrl}
                  className="w-full h-[70vh] bg-white rounded border-0"
                />
              ) : (
                <iframe
                  title={previewDoc.original_filename}
                  src={previewBlobUrl}
                  sandbox=""
                  className="w-full h-[65vh] bg-white rounded"
                />
              )}
            </div>
          </div>
        </div>
      )}

      {/* Faculty Review Modal */}
      {reviewModalDoc && (
        <div className="fixed inset-0 z-50 bg-black/70 flex items-center justify-center p-4">
          <form onSubmit={handleSubmitReview} className="glass-modal rounded-2xl border border-white/[0.12] max-w-lg w-full p-5 space-y-4 max-h-[85vh] overflow-y-auto">
            <div className="flex items-center justify-between">
              <h4 className="text-sm font-bold text-white">Review Document</h4>
              <button type="button" onClick={() => setReviewModalDoc(null)}><X className="w-4 h-4 text-[#94A3B8]" /></button>
            </div>
            <p className="text-xs text-sky-300">{reviewModalDoc.original_filename} (v{reviewModalDoc.version || 1})</p>
            <div className="space-y-1">
              <label className="text-xs text-[#94A3B8]">Review Status</label>
              <select
                value={reviewStatus}
                onChange={(e) => setReviewStatus(e.target.value)}
                className="w-full rounded-xl glass-input px-3 py-2 text-xs text-white"
              >
                <option value="under_review">Under Review</option>
                <option value="approved">Approved</option>
                <option value="changes_requested">Changes Requested</option>
                <option value="rejected">Rejected</option>
              </select>
            </div>
            <div className="space-y-1">
              <label className="text-xs text-[#94A3B8]">
                Comments {['changes_requested', 'rejected'].includes(reviewStatus) ? '(Required)' : '(Optional)'}
              </label>
              <textarea
                rows={3}
                required={['changes_requested', 'rejected'].includes(reviewStatus)}
                value={reviewComments}
                onChange={(e) => setReviewComments(e.target.value)}
                placeholder="Provide clear academic feedback..."
                className="w-full rounded-xl glass-input px-3 py-2 text-xs text-white"
              />
            </div>
            <div className="flex justify-end gap-2">
              <button type="button" onClick={() => setReviewModalDoc(null)} className="px-3 py-1.5 rounded-lg text-xs text-[#94A3B8] hover:text-white">Cancel</button>
              <button type="submit" disabled={submittingReview} className="px-4 py-1.5 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-xs font-semibold text-white">
                {submittingReview ? 'Saving...' : 'Submit Review'}
              </button>
            </div>
            <div className="pt-3 border-t border-white/[0.08] space-y-2">
              <h5 className="text-xs font-semibold text-[#CBD5E1]">Review History</h5>
              {loadingReviews ? (
                <p className="text-[11px] text-[#94A3B8]">Loading history...</p>
              ) : reviewHistory.length === 0 ? (
                <p className="text-[11px] text-[#94A3B8]">No prior reviews recorded.</p>
              ) : (
                reviewHistory.map((r) => (
                  <div key={r.review_id} className="p-2.5 rounded-lg bg-white/[0.04] text-[11px] space-y-0.5">
                    <div className="flex items-center justify-between text-slate-200">
                      <span className="font-semibold">{r.new_status.replace('_', ' ')}</span>
                      <span className="text-[#94A3B8]">{formatTime(r.created_at)}</span>
                    </div>
                    {r.comments && <p className="text-[#CBD5E1]">{r.comments}</p>}
                  </div>
                ))
              )}
            </div>
          </form>
        </div>
      )}

      {/* Faculty Reminder Modal */}
      {showReminderModal && (
        <div className="fixed inset-0 z-50 bg-black/70 flex items-center justify-center p-4">
          <form onSubmit={handleCreateReminder} className="glass-modal rounded-2xl border border-white/[0.12] max-w-md w-full p-5 space-y-3">
            <div className="flex items-center justify-between">
              <h4 className="text-sm font-bold text-white">Send Deadline Reminder</h4>
              <button type="button" onClick={() => setShowReminderModal(false)}><X className="w-4 h-4 text-[#94A3B8]" /></button>
            </div>
            <select
              value={reminderForm.reminder_type}
              onChange={(e) => setReminderForm((p) => ({ ...p, reminder_type: e.target.value }))}
              className="w-full rounded-xl glass-input px-3 py-2 text-xs text-white"
            >
              {Object.entries(REMINDER_TYPE_LABELS).map(([k, lbl]) => (
                <option key={k} value={k}>{lbl}</option>
              ))}
            </select>
            <input
              type="text"
              required
              placeholder="Reminder title *"
              value={reminderForm.title}
              onChange={(e) => setReminderForm((p) => ({ ...p, title: e.target.value }))}
              className="w-full rounded-xl glass-input px-3 py-2 text-xs text-white"
            />
            <textarea
              rows={2}
              placeholder="Description / instructions"
              value={reminderForm.description}
              onChange={(e) => setReminderForm((p) => ({ ...p, description: e.target.value }))}
              className="w-full rounded-xl glass-input px-3 py-2 text-xs text-white"
            />
            <input
              type="date"
              value={reminderForm.due_date}
              onChange={(e) => setReminderForm((p) => ({ ...p, due_date: e.target.value }))}
              className="w-full rounded-xl glass-input px-3 py-2 text-xs text-white"
            />
            {projectItems.milestones.length > 0 && (
              <select
                value={reminderForm.milestone_id}
                onChange={(e) => setReminderForm((p) => ({ ...p, milestone_id: e.target.value }))}
                className="w-full rounded-xl glass-input px-3 py-2 text-xs text-white"
              >
                <option value="">Link to milestone (optional)</option>
                {projectItems.milestones.map((ms) => (
                  <option key={ms.milestone_id || ms.id} value={ms.milestone_id || ms.id}>
                    {ms.title} {ms.deadline ? `(Due ${ms.deadline})` : ''}
                  </option>
                ))}
              </select>
            )}
            {projectItems.tasks.length > 0 && (
              <select
                value={reminderForm.task_id}
                onChange={(e) => setReminderForm((p) => ({ ...p, task_id: e.target.value }))}
                className="w-full rounded-xl glass-input px-3 py-2 text-xs text-white"
              >
                <option value="">Link to task (optional)</option>
                {projectItems.tasks.map((t) => (
                  <option key={t.task_id || t.id} value={t.task_id || t.id}>{t.title}</option>
                ))}
              </select>
            )}
            <div className="flex justify-end gap-2 pt-2">
              <button type="button" onClick={() => setShowReminderModal(false)} className="px-3 py-1.5 rounded-lg text-xs text-[#94A3B8]">Cancel</button>
              <button type="submit" disabled={creatingReminder} className="px-4 py-1.5 rounded-lg bg-amber-500 hover:bg-amber-400 text-slate-950 text-xs font-bold">
                {creatingReminder ? 'Sending...' : 'Send Reminder'}
              </button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
};
