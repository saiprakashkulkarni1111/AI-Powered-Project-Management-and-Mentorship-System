import React from 'react';
import { useApp } from '../../context/AppContext';
import { 
  Calendar, 
  CheckCircle2, 
  Clock, 
  AlertCircle, 
  Award, 
  FileText, 
  UserCheck,
  Sparkles,
  Layers,
  ArrowRight
} from 'lucide-react';
import { Badge } from '../common/Badge';

export const TimelineView = () => {
  const { milestones = [], project, projectBlueprint } = useApp();

  const feas = projectBlueprint?.feasibility;
  const verdict = feas?.verdict;
  const score = feas?.score;
  const duration = projectBlueprint?.durationWeeks || 12;

  return (
    <div className="glass-panel rounded-2xl p-6 space-y-6 border-white/[0.08]">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between pb-4 border-b border-white/[0.06] gap-3">
        <div>
          <div className="flex items-center gap-2 mb-1">
            <span className="text-[10px] font-mono-tabular px-2 py-0.5 rounded bg-white/[0.04] text-[#38BDF8] border border-white/[0.08]">
              {project?.title || 'Academic Capstone'}
            </span>
            {verdict && (
              <Badge 
                variant={verdict === 'feasible' ? 'emerald' : verdict === 'feasible_with_changes' ? 'amber' : 'coral'} 
                size="xs"
              >
                {verdict.toUpperCase().replace(/_/g, ' ')}
              </Badge>
            )}
          </div>
          <h3 className="text-sm font-semibold text-[#F1F5F9]">
            Capstone Milestone Execution Roadmap
          </h3>
          <p className="text-xs text-[#94A3B8]">
            Sequential academic deliverables vetted against IEEE Capstone Standards
          </p>
        </div>

        <div className="flex items-center gap-3 text-xs font-mono-tabular">
          {score !== null && score !== undefined && (
            <div className="px-3 py-1.5 rounded-xl bg-white/[0.03] border border-white/[0.08] text-right">
              <span className="text-[10px] text-[#94A3B8] block">Feasibility Score</span>
              <span className="text-emerald-400 font-bold">{score} / 10</span>
            </div>
          )}
          <div className="px-3 py-1.5 rounded-xl bg-white/[0.03] border border-white/[0.08] text-right">
            <span className="text-[10px] text-[#94A3B8] block">Allocated Timeline</span>
            <span className="text-[#38BDF8] font-bold">{duration} Weeks</span>
          </div>
        </div>
      </div>

      {/* Milestones Display */}
      {milestones.length === 0 ? (
        <div className="p-8 sm:p-12 rounded-xl bg-white/[0.01] border border-dashed border-white/[0.08] text-center space-y-4">
          <div className="w-12 h-12 rounded-2xl bg-white/[0.03] border border-white/[0.08] flex items-center justify-center mx-auto text-[#F59E0B]">
            <Clock className="w-6 h-6 animate-pulse" />
          </div>
          <div className="max-w-md mx-auto space-y-1.5">
            <Badge variant="amber" size="xs">PENDING MILESTONE PLANNING AGENT SYNTHESIS</Badge>
            <h4 className="text-sm font-semibold text-[#F1F5F9] pt-1">
              Milestone Breakdown Awaiting Agent Generation
            </h4>
            <p className="text-xs text-[#94A3B8] leading-relaxed">
              Once the Feasibility Analysis Agent approves the project blueprint, the teammate's Milestone Planning Agent will partition this {duration}-week timeline into structured sprint deliverables and faculty sign-offs.
            </p>
          </div>

          {/* Feasibility Context Banner */}
          {feas && (
            <div className="max-w-lg mx-auto p-3.5 rounded-xl bg-[#0B0D12] border border-white/[0.06] text-left space-y-2">
              <div className="flex items-center justify-between text-xs">
                <span className="text-white font-medium flex items-center gap-1.5">
                  <Sparkles className="w-3.5 h-3.5 text-[#38BDF8]" />
                  Feasibility Agent Input Context
                </span>
                <span className="text-[#94A3B8] font-mono-tabular">v{feas.reportVersion || 1}</span>
              </div>
              {feas.suggestedChanges?.length > 0 && (
                <div className="text-[11px] text-[#CBD5E1] space-y-1">
                  <span className="text-[#94A3B8] block">Recommended Preparation Steps:</span>
                  <ul className="list-disc list-inside space-y-0.5 text-white/80">
                    {feas.suggestedChanges.slice(0, 3).map((change, i) => (
                      <li key={i} className="truncate">{change}</li>
                    ))}
                  </ul>
                </div>
              )}
            </div>
          )}
        </div>
      ) : (
        /* Milestones Sequence */
        <div className="space-y-4">
          {milestones.map((milestone) => {
            const isApproved = milestone.status === 'approved';
            const isPending = milestone.status === 'pending_approval';
            const isInProgress = milestone.status === 'in_progress';

            return (
              <div
                key={milestone.id}
                className={`p-4 rounded-xl border transition-all ${
                  isApproved
                    ? 'glass-panel border-white/[0.08]'
                    : isPending
                    ? 'bg-white/[0.04] border-[#F59E0B]/30'
                    : isInProgress
                    ? 'bg-white/[0.04] border-[#38BDF8]/30 shadow-glacier-glow'
                    : 'bg-white/[0.01] border-white/[0.04] opacity-60'
                }`}
              >
                <div className="flex flex-col md:flex-row md:items-center justify-between gap-3">
                  <div className="space-y-1">
                    <div className="flex items-center gap-2.5 flex-wrap">
                      <span className="text-xs font-mono-tabular font-bold text-[#F1F5F9]">
                        {milestone.title}
                      </span>
                      <Badge
                        variant={
                          isApproved
                            ? 'emerald'
                            : isPending
                            ? 'amber'
                            : isInProgress
                            ? 'glacier'
                            : 'slate'
                        }
                        size="xs"
                      >
                        {milestone.status.replace('_', ' ')}
                      </Badge>
                      {milestone.grade && milestone.grade.includes('(') && (
                        <span className="text-[11px] font-mono-tabular text-emerald-400 font-medium">
                          Grade: {milestone.grade}
                        </span>
                      )}
                    </div>
                    <p className="text-xs text-[#94A3B8]">
                      Deliverables: {milestone.deliverables}
                    </p>
                  </div>

                  <div className="flex items-center gap-4 shrink-0 text-xs font-mono-tabular">
                    <div className="text-right">
                      <span className="text-[10px] text-[#94A3B8] block">Due Date</span>
                      <span className="text-[#F1F5F9] font-medium">{milestone.dueDate}</span>
                    </div>
                    <div className="w-24 text-right">
                      <span className="text-[10px] text-[#94A3B8] block">Progress</span>
                      <span className="text-[#38BDF8] font-medium">{milestone.progress}%</span>
                    </div>
                  </div>
                </div>

                {/* Progress Bar */}
                <div className="w-full h-1.5 bg-white/[0.06] rounded-full overflow-hidden mt-3">
                  <div
                    className={`h-full transition-all duration-500 ${
                      isApproved
                        ? 'bg-emerald-400'
                        : isPending
                        ? 'bg-[#F59E0B]'
                        : 'bg-[#38BDF8]'
                    }`}
                    style={{ width: `${milestone.progress}%` }}
                  />
                </div>

                {/* Feedback if any */}
                {milestone.feedback && (
                  <div className="mt-3 p-2.5 rounded-lg bg-black/20 border border-white/[0.04] text-xs text-[#94A3B8] flex items-start gap-2">
                    <UserCheck className="w-4 h-4 text-[#38BDF8] shrink-0 mt-0.5" strokeWidth={1.5} />
                    <div>
                      <span className="font-semibold text-[#F1F5F9]">
                        {milestone.reviewedBy || 'Faculty Reviewer'}:{" "}
                      </span>
                      <span>{milestone.feedback}</span>
                    </div>
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
};
