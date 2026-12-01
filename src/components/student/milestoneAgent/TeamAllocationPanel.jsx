import React from 'react';
import { CheckCircle2, Clock, AlertTriangle, CircleDashed, Users } from 'lucide-react';
import { Badge } from '../../common/Badge';
import { TASK_STATUSES, getStatusBadgeVariant } from './statusTokens';

export const TeamAllocationPanel = ({
  allocation,
  members = [],
  onUpdateTaskStatus,
  onReassignTask,
}) => {
  const allocations = allocation?.allocations || [];

  return (
    <div className="space-y-5">
      <div className="glass-panel rounded-2xl p-5 border-white/[0.08] flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h3 className="text-sm font-semibold text-white flex items-center gap-2">
            <Users className="w-4 h-4 text-[#00F2FE]" strokeWidth={1.5} />
            Team Task Allocation & Individual Tracking
          </h3>
          <p className="text-xs text-[#94A3B8] mt-0.5">
            Live workload distribution across verified team members from the shared MongoDB users &amp; teams collections
          </p>
        </div>
        <Badge variant="glacier" size="sm">
          {allocations.length} Active Member{allocations.length === 1 ? '' : 's'}
        </Badge>
      </div>

      {allocations.length === 0 ? (
        <div className="glass-panel rounded-2xl p-10 text-center border-white/[0.08] space-y-2">
          <Users className="w-8 h-8 text-[#00F2FE]/60 mx-auto" />
          <p className="text-xs font-semibold text-white">No team members linked to this project</p>
          <p className="text-[11px] text-[#94A3B8]">
            Team members are retrieved directly from the shared MongoDB projects and teams collections.
          </p>
        </div>
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          {allocations.map(({ member, counts, completion_pct, tasks }) => (
            <div
              key={member.id}
              className="glass-panel rounded-2xl p-5 border-white/[0.08] space-y-4"
            >
              <div className="flex items-start justify-between gap-3">
                <div>
                  <h4 className="text-sm font-semibold text-white">{member.name}</h4>
                  <p className="text-[11px] font-mono-tabular text-[#94A3B8]">
                    {member.email ? `${member.email} • ` : ''}{member.role}
                    {member.responsibility ? ` • ${member.responsibility}` : ''}
                  </p>
                  {member.skills?.length > 0 && (
                    <div className="flex flex-wrap gap-1 mt-1.5">
                      {member.skills.map((sk) => (
                        <span
                          key={sk}
                          className="text-[10px] px-1.5 py-0.5 rounded bg-[#00F2FE]/10 text-[#00F2FE] border border-[#00F2FE]/25"
                        >
                          {sk}
                        </span>
                      ))}
                    </div>
                  )}
                </div>
                <div className="text-right">
                  <span className="text-lg font-bold font-mono-tabular text-[#10B981]">
                    {completion_pct}%
                  </span>
                  <span className="block text-[10px] text-[#94A3B8]">Completion</span>
                </div>
              </div>

              {/* Status Breakdown Counters */}
              <div className="grid grid-cols-4 gap-2 text-center font-mono-tabular text-xs">
                <div className="p-2 rounded-xl bg-white/[0.03] border border-white/[0.06]">
                  <span className="text-[10px] text-[#94A3B8] flex items-center justify-center gap-1">
                    <CircleDashed className="w-3 h-3 text-[#F59E0B]" /> Pending
                  </span>
                  <span className="text-sm font-bold text-[#F59E0B]">{counts.pending}</span>
                </div>
                <div className="p-2 rounded-xl bg-white/[0.03] border border-white/[0.06]">
                  <span className="text-[10px] text-[#94A3B8] flex items-center justify-center gap-1">
                    <Clock className="w-3 h-3 text-[#00F2FE]" /> Ongoing
                  </span>
                  <span className="text-sm font-bold text-[#00F2FE]">{counts.in_progress}</span>
                </div>
                <div className="p-2 rounded-xl bg-white/[0.03] border border-white/[0.06]">
                  <span className="text-[10px] text-[#94A3B8] flex items-center justify-center gap-1">
                    <CheckCircle2 className="w-3 h-3 text-[#10B981]" /> Done
                  </span>
                  <span className="text-sm font-bold text-[#10B981]">{counts.completed}</span>
                </div>
                <div className="p-2 rounded-xl bg-white/[0.03] border border-white/[0.06]">
                  <span className="text-[10px] text-[#94A3B8] flex items-center justify-center gap-1">
                    <AlertTriangle className="w-3 h-3 text-[#F43F5E]" /> Delayed
                  </span>
                  <span className="text-sm font-bold text-[#F43F5E]">{counts.delayed}</span>
                </div>
              </div>

              {/* Progress Bar */}
              <div className="w-full h-1.5 bg-white/[0.06] rounded-full overflow-hidden">
                <div
                  className="h-full bg-[#10B981] transition-all duration-500"
                  style={{ width: `${completion_pct}%` }}
                />
              </div>

              {/* Assigned Tasks List */}
              {tasks.length === 0 ? (
                <p className="text-[11px] text-[#64748B] italic">No tasks assigned yet.</p>
              ) : (
                <div className="space-y-2 max-h-56 overflow-y-auto pr-1">
                  {tasks.map((task) => (
                    <div
                      key={task.id}
                      className="flex items-center justify-between gap-2 p-2.5 rounded-xl bg-white/[0.02] border border-white/[0.06] text-xs"
                    >
                      <div className="min-w-0">
                        <p className="font-medium text-white truncate">{task.title}</p>
                        <p className="text-[10px] font-mono-tabular text-[#94A3B8]">
                          Week {task.week_number} • Due {task.due_date}
                        </p>
                      </div>
                      <div className="flex items-center gap-1.5 shrink-0 flex-wrap">
                        <Badge variant={getStatusBadgeVariant(task.status)} size="xs">
                          {task.status}
                        </Badge>
                        {onReassignTask && members.length > 1 && (
                          <select
                            aria-label={`Reassign task ${task.title}`}
                            value={task.assigned_to || ''}
                            onChange={(e) => onReassignTask(task.id, e.target.value)}
                            className="text-[10px] px-2 py-1 rounded glass-input"
                          >
                            {members.map((m) => (
                              <option key={m.id} value={m.id} className="bg-[#11141C]">
                                {m.name}
                              </option>
                            ))}
                          </select>
                        )}
                        <select
                          aria-label={`Update task ${task.title}`}
                          value={task.status}
                          onChange={(e) => onUpdateTaskStatus(task.id, e.target.value)}
                          className="text-[10px] px-2 py-1 rounded glass-input"
                        >
                          {TASK_STATUSES.map((s) => (
                            <option key={s} value={s} className="bg-[#11141C]">
                              {s}
                            </option>
                          ))}
                        </select>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
};
