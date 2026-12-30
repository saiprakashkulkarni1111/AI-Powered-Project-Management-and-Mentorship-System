import React, { useState } from 'react';
import { useApp } from '../../context/AppContext';
import {
  CheckCircle2,
  FileText,
  Award,
  ExternalLink,
  Check,
  Info,
} from 'lucide-react';
import { Badge } from '../common/Badge';

export const MilestoneApprovalCenter = () => {
  const {
    milestones = [],
    approveMilestone,
    requestRevision,
    setSelectedDocument,
    documents = [],
  } = useApp();
  const [feedbackById, setFeedbackById] = useState({});
  const [gradeById, setGradeById] = useState({});
  const [approvingId, setApprovingId] = useState(null);
  const [actionError, setActionError] = useState('');

  const pendingMilestones = milestones.filter((m) => m.status === 'pending_approval');
  const approvedMilestones = milestones.filter((m) => m.status === 'approved');

  const handleApprove = async (mId) => {
    setActionError('');
    if (typeof approveMilestone !== 'function') {
      setActionError('Milestone approval persistence is not available for this session.');
      return;
    }
    setApprovingId(mId);
    try {
      const notes = (feedbackById[mId] || '').trim();
      const grade = (gradeById[mId] || '').trim();
      await approveMilestone(
        mId,
        notes || 'Milestone deliverables reviewed and approved.',
        grade || undefined
      );
      setFeedbackById((prev) => ({ ...prev, [mId]: '' }));
      setGradeById((prev) => ({ ...prev, [mId]: '' }));
    } catch (err) {
      setActionError(err?.message || 'Failed to approve milestone.');
    } finally {
      setApprovingId(null);
    }
  };

  const handleRevision = async (mId) => {
    setActionError('');
    const notes = (feedbackById[mId] || '').trim();
    if (!notes) {
      setActionError('Please provide specific feedback notes before requesting revisions.');
      return;
    }
    if (typeof requestRevision !== 'function') {
      setActionError('Revision requests are not available for this session.');
      return;
    }
    try {
      await requestRevision(mId, notes);
      setFeedbackById((prev) => ({ ...prev, [mId]: '' }));
    } catch (err) {
      setActionError(err?.message || 'Failed to submit revision request.');
    }
  };

  return (
    <div className="space-y-6">
      {/* Distinction Banner: Tasks vs. Milestone Approvals */}
      <div
        data-testid="approval-vs-tasks-notice"
        className="p-3.5 rounded-xl bg-[#38BDF8]/[0.06] border border-[#38BDF8]/25 text-xs text-[#CBD5E1] flex items-start gap-2.5"
      >
        <Info className="w-4 h-4 text-[#38BDF8] shrink-0 mt-0.5" />
        <p className="leading-relaxed">
          <strong className="text-white">Pending Milestone Approvals</strong> count only formal
          deliverable submissions explicitly awaiting faculty sign-off. Individual{' '}
          <strong className="text-white">Pending Student Tasks</strong> shown in the cohort summary
          above are separate work items and do not appear here until submitted for milestone review.
        </p>
      </div>

      {actionError && (
        <div className="p-3 rounded-xl bg-[#F43F5E]/10 border border-[#F43F5E]/30 text-xs text-[#FDA4AF]">
          {actionError}
        </div>
      )}

      {/* Pending Approvals Section */}
      <div className="glass-panel rounded-2xl p-6 border-white/[0.08] space-y-4">
        <div className="flex items-center justify-between pb-3 border-b border-white/[0.06]">
          <div>
            <h3 className="text-sm font-semibold text-[#F1F5F9] flex items-center gap-2 flex-wrap">
              Pending Faculty Milestone Approvals
              <span className="text-[10px] font-mono-tabular px-2 py-0.5 rounded-full bg-[#F59E0B]/15 text-[#F59E0B] border border-[#F59E0B]/30">
                {pendingMilestones.length} SUBMISSION{pendingMilestones.length === 1 ? '' : 'S'} AWAITING REVIEW
              </span>
            </h3>
            <p className="text-xs text-[#94A3B8]">
              Review actual submitted milestone deliverables from assigned projects and record feedback or approval.
            </p>
          </div>
        </div>

        {pendingMilestones.length === 0 ? (
          <div className="p-8 text-center rounded-xl bg-white/[0.02] border border-white/[0.04]">
            <CheckCircle2 className="w-8 h-8 text-emerald-400 mx-auto mb-2" strokeWidth={1.5} />
            <h4 className="text-xs font-semibold text-[#F1F5F9]">No pending milestone submissions</h4>
            <p className="text-xs text-[#94A3B8] mt-1 max-w-md mx-auto">
              There are currently zero milestones in <code className="text-[#38BDF8]">pending_approval</code> status.
              Use <strong>Automated Mentor Summaries</strong> or <strong>Mentor Connect</strong> to review active student tasks and deliverables.
            </p>
          </div>
        ) : (
          pendingMilestones.map((milestone) => {
            const linkedDoc =
              (milestone.documentId &&
                documents.find((d) => (d.id || d.document_id) === milestone.documentId)) ||
              milestone.linkedDocument ||
              null;

            return (
              <div
                key={milestone.id}
                className="p-5 rounded-xl bg-white/[0.03] border border-[#F59E0B]/30 space-y-4"
              >
                <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
                  <div className="space-y-1">
                    <div className="flex items-center gap-2 flex-wrap">
                      <Badge variant="amber" size="xs">
                        Awaiting Sign-off
                      </Badge>
                      <span className="text-xs font-mono-tabular font-bold text-[#F1F5F9]">
                        {milestone.title}
                      </span>
                    </div>
                    {milestone.deliverables && (
                      <p className="text-xs text-[#94A3B8]">
                        Submitted Deliverables:{' '}
                        <span className="text-[#F1F5F9]">{milestone.deliverables}</span>
                      </p>
                    )}
                  </div>
                  <div className="text-right font-mono-tabular text-xs text-[#94A3B8]">
                    <span>Target Due: {milestone.dueDate || 'Not set'}</span>
                    <span className="block text-[#38BDF8] font-semibold">
                      {typeof milestone.progress === 'number' ? `${milestone.progress}% complete` : 'Progress unavailable'}
                    </span>
                  </div>
                </div>

                {/* Linked Submitted Artifact (only when an actual document exists) */}
                {linkedDoc && (
                  <div className="p-3.5 rounded-lg bg-black/30 border border-white/[0.06] flex items-center justify-between gap-3 text-xs">
                    <div className="flex items-center gap-2.5 min-w-0">
                      <FileText className="w-4 h-4 text-[#38BDF8] shrink-0" strokeWidth={1.5} />
                      <div className="min-w-0">
                        <span className="font-semibold text-[#F1F5F9] truncate block">
                          {linkedDoc.title || linkedDoc.filename || 'Submitted Document'}
                        </span>
                        {linkedDoc.summary && (
                          <span className="block text-[10px] text-[#94A3B8] font-mono-tabular truncate">
                            {linkedDoc.summary}
                          </span>
                        )}
                      </div>
                    </div>

                    <button
                      type="button"
                      onClick={() => setSelectedDocument(linkedDoc)}
                      className="px-3 py-1.5 rounded-lg bg-white/[0.06] hover:bg-white/[0.1] text-xs font-medium text-[#F1F5F9] border border-white/[0.08] inline-flex items-center gap-1.5 transition-colors shrink-0"
                    >
                      <ExternalLink className="w-3.5 h-3.5" strokeWidth={1.5} />
                      <span>Inspect Document</span>
                    </button>
                  </div>
                )}

                {/* Feedback and Approval Actions */}
                <div className="space-y-3 pt-2 border-t border-white/[0.06]">
                  <textarea
                    rows={2}
                    placeholder="Enter faculty feedback, approval notes, or revision instructions..."
                    value={feedbackById[milestone.id] || ''}
                    onChange={(e) =>
                      setFeedbackById((prev) => ({ ...prev, [milestone.id]: e.target.value }))
                    }
                    className="w-full text-xs px-3 py-2 rounded-lg glass-input text-[#F1F5F9] resize-none"
                  />

                  <div className="flex flex-wrap items-center justify-between gap-3">
                    <input
                      type="text"
                      placeholder="Optional grade / evaluation"
                      value={gradeById[milestone.id] || ''}
                      onChange={(e) =>
                        setGradeById((prev) => ({ ...prev, [milestone.id]: e.target.value }))
                      }
                      className="text-xs px-3 py-2 rounded-lg glass-input text-[#F1F5F9] w-52"
                    />

                    <div className="flex items-center gap-2.5">
                      <button
                        type="button"
                        onClick={() => handleRevision(milestone.id)}
                        className="px-4 py-2 rounded-lg bg-white/[0.04] hover:bg-[#F43F5E]/10 text-xs font-medium text-[#F43F5E] border border-white/[0.08] hover:border-[#F43F5E]/30 transition-all"
                      >
                        Request Revisions
                      </button>

                      <button
                        type="button"
                        onClick={() => handleApprove(milestone.id)}
                        disabled={approvingId === milestone.id}
                        className="px-4 py-2 rounded-lg bg-emerald-500 hover:bg-emerald-400 text-[#0B0D12] text-xs font-bold transition-all shadow-sm flex items-center gap-1.5 disabled:opacity-60"
                      >
                        {approvingId === milestone.id ? (
                          <span>Approving...</span>
                        ) : (
                          <>
                            <Check className="w-3.5 h-3.5" strokeWidth={2} />
                            <span>Approve Milestone</span>
                          </>
                        )}
                      </button>
                    </div>
                  </div>
                </div>
              </div>
            );
          })
        )}
      </div>

      {/* Historical Approved Milestones */}
      <div className="glass-panel rounded-2xl p-6 border-white/[0.08] space-y-4">
        <h4 className="text-xs font-semibold text-[#F1F5F9] flex items-center gap-2">
          <Award className="w-4 h-4 text-emerald-400" strokeWidth={1.5} />
          Approved &amp; Signed-Off Milestones Archive
        </h4>

        {approvedMilestones.length === 0 ? (
          <p className="text-xs text-[#94A3B8] py-4">
            No approved milestone sign-offs are recorded yet.
          </p>
        ) : (
          <div className="divide-y divide-white/[0.04]">
            {approvedMilestones.map((m) => (
              <div
                key={m.id}
                className="py-3.5 flex flex-col sm:flex-row sm:items-center justify-between gap-2"
              >
                <div>
                  <div className="flex items-center gap-2 flex-wrap">
                    <span className="text-xs font-semibold text-[#F1F5F9]">{m.title}</span>
                    {m.grade && <Badge variant="emerald" size="xs">Grade: {m.grade}</Badge>}
                  </div>
                  <p className="text-xs text-[#94A3B8] mt-0.5">
                    {m.reviewedBy ? `Signed off by ${m.reviewedBy}` : 'Approved'}
                    {m.approvedAt ? ` on ${new Date(m.approvedAt).toLocaleDateString()}` : ''}
                  </p>
                  {m.feedback && (
                    <p className="text-[11px] text-[#94A3B8] italic mt-1 bg-white/[0.02] p-2 rounded">
                      &ldquo;{m.feedback}&rdquo;
                    </p>
                  )}
                </div>
                <span className="text-xs font-mono-tabular text-emerald-400 font-semibold shrink-0">
                  Verified
                </span>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
};
