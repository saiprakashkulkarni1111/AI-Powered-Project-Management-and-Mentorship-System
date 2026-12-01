import React from 'react';
import { BarChart3, CheckCircle2, Clock, AlertTriangle, CircleDashed, Target } from 'lucide-react';
import { Badge } from '../../common/Badge';
import { getStatusBadgeVariant } from './statusTokens';

export const ProgressAnalyticsPanel = ({ progress }) => {
  const taskStats = progress?.task_stats || {
    total: 0,
    completed: 0,
    pending: 0,
    in_progress: 0,
    delayed: 0,
    completion_pct: 0,
  };
  const milestoneStats = progress?.milestone_stats || {
    total: 0,
    completed: 0,
    in_progress: 0,
    not_started: 0,
    delayed: 0,
    completion_pct: 0,
  };
  const overallPct = progress?.overall_completion_pct ?? 0;
  const weeklyChart = progress?.weekly_chart || [];
  const milestoneChart = progress?.milestone_chart || [];

  const circumference = 251.2;
  const strokeOffset = circumference - (circumference * overallPct) / 100;

  return (
    <div className="space-y-5">
      {/* Top KPI Grid */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
        <div className="lg:col-span-4 glass-panel rounded-2xl p-6 border-white/[0.08] flex flex-col items-center justify-center text-center space-y-3">
          <div className="relative w-32 h-32 flex items-center justify-center">
            <svg className="w-full h-full -rotate-90" viewBox="0 0 100 100">
              <circle
                cx="50"
                cy="50"
                r="40"
                className="stroke-white/[0.08]"
                strokeWidth="8"
                fill="transparent"
              />
              <circle
                cx="50"
                cy="50"
                r="40"
                className="stroke-[#14B8A6] transition-all duration-700"
                strokeWidth="8"
                strokeDasharray={circumference}
                strokeDashoffset={strokeOffset}
                strokeLinecap="round"
                fill="transparent"
              />
            </svg>
            <div className="absolute flex flex-col items-center">
              <span className="text-2xl font-bold font-mono-tabular text-[#10B981]">
                {overallPct}%
              </span>
              <span className="text-[10px] uppercase tracking-wider text-[#CBD5E1]">
                Overall
              </span>
            </div>
          </div>
          <div>
            <h4 className="text-sm font-semibold text-white">Overall Project Progress</h4>
            <p className="text-[11px] text-[#94A3B8]">
              Auto-updated on every task &amp; milestone change
            </p>
          </div>
        </div>

        <div className="lg:col-span-8 grid grid-cols-2 sm:grid-cols-3 gap-3">
          {[
            {
              label: 'Completed Tasks',
              value: taskStats.completed,
              sub: `of ${taskStats.total} total tasks`,
              color: 'text-[#10B981]',
              icon: CheckCircle2,
            },
            {
              label: 'In Progress Tasks',
              value: taskStats.in_progress,
              sub: 'Active execution',
              color: 'text-[#00F2FE]',
              icon: Clock,
            },
            {
              label: 'Pending Tasks',
              value: taskStats.pending,
              sub: 'Scheduled / Not started',
              color: 'text-[#F59E0B]',
              icon: CircleDashed,
            },
            {
              label: 'Delayed Tasks',
              value: taskStats.delayed,
              sub: 'Overdue incomplete tasks',
              color: 'text-[#F43F5E]',
              icon: AlertTriangle,
            },
            {
              label: 'Milestones Achieved',
              value: `${milestoneStats.completed}/${milestoneStats.total}`,
              sub: `${milestoneStats.completion_pct}% phases completed`,
              color: 'text-[#14B8A6]',
              icon: Target,
            },
            {
              label: 'Delayed Milestones',
              value: milestoneStats.delayed,
              sub: 'Requires rescheduling',
              color: 'text-[#F43F5E]',
              icon: AlertTriangle,
            },
          ].map((card) => {
            const Icon = card.icon;
            return (
              <div
                key={card.label}
                className="glass-panel rounded-2xl p-4 border-white/[0.08] flex flex-col justify-between"
              >
                <div className="flex items-center justify-between text-xs text-[#94A3B8]">
                  <span>{card.label}</span>
                  <Icon className={`w-4 h-4 ${card.color}`} strokeWidth={1.5} />
                </div>
                <div className={`text-2xl font-bold font-mono-tabular mt-2 ${card.color}`}>
                  {card.value}
                </div>
                <span className="text-[10px] font-mono-tabular text-[#94A3B8] mt-1">
                  {card.sub}
                </span>
              </div>
            );
          })}
        </div>
      </div>

      {/* Charts Row */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        {/* Weekly Execution Bar Chart */}
        <div className="glass-panel rounded-2xl p-5 border-white/[0.08] space-y-4">
          <div className="flex items-center justify-between pb-3 border-b border-white/[0.06]">
            <h4 className="text-sm font-semibold text-white flex items-center gap-2">
              <BarChart3 className="w-4 h-4 text-[#00F2FE]" />
              Week-wise Task Completion Chart
            </h4>
            <span className="text-[11px] font-mono-tabular text-[#94A3B8]">
              {weeklyChart.length} weeks
            </span>
          </div>

          {weeklyChart.length === 0 ? (
            <p className="text-xs text-[#94A3B8] py-8 text-center">
              Generate a weekly plan to visualize week-by-week progress.
            </p>
          ) : (
            <div className="space-y-3">
              {weeklyChart.map((wk) => {
                const total = wk.total || 0;
                const doneW = total ? (wk.completed / total) * 100 : 0;
                const progW = total ? (wk.in_progress / total) * 100 : 0;
                const pendW = total ? (wk.pending / total) * 100 : 0;
                const delayW = total ? (wk.delayed / total) * 100 : 0;

                return (
                  <div key={wk.week_number} className="space-y-1">
                    <div className="flex items-center justify-between text-xs font-mono-tabular">
                      <span className="text-white">{wk.label}</span>
                      <span className="text-[#94A3B8]">
                        {wk.completed}/{wk.total} done ({wk.completion_pct}%)
                      </span>
                    </div>
                    <div className="w-full h-2.5 rounded-full bg-white/[0.06] overflow-hidden flex">
                      {doneW > 0 && <div className="bg-[#10B981]" style={{ width: `${doneW}%` }} />}
                      {progW > 0 && <div className="bg-[#00F2FE]" style={{ width: `${progW}%` }} />}
                      {pendW > 0 && <div className="bg-[#F59E0B]" style={{ width: `${pendW}%` }} />}
                      {delayW > 0 && <div className="bg-[#F43F5E]" style={{ width: `${delayW}%` }} />}
                    </div>
                  </div>
                );
              })}

              <div className="flex flex-wrap gap-4 pt-2 border-t border-white/[0.06] text-[10px] font-mono-tabular text-[#CBD5E1]">
                <span className="flex items-center gap-1.5">
                  <span className="w-2.5 h-2.5 rounded-sm bg-[#10B981]" /> Completed
                </span>
                <span className="flex items-center gap-1.5">
                  <span className="w-2.5 h-2.5 rounded-sm bg-[#00F2FE]" /> In Progress
                </span>
                <span className="flex items-center gap-1.5">
                  <span className="w-2.5 h-2.5 rounded-sm bg-[#F59E0B]" /> Pending
                </span>
                <span className="flex items-center gap-1.5">
                  <span className="w-2.5 h-2.5 rounded-sm bg-[#F43F5E]" /> Delayed
                </span>
              </div>
            </div>
          )}
        </div>

        {/* Milestone Progress Breakdown */}
        <div className="glass-panel rounded-2xl p-5 border-white/[0.08] space-y-4">
          <div className="flex items-center justify-between pb-3 border-b border-white/[0.06]">
            <h4 className="text-sm font-semibold text-white">Milestone Completion Breakdown</h4>
            <span className="text-[11px] font-mono-tabular text-[#94A3B8]">
              {milestoneChart.length} phases
            </span>
          </div>

          {milestoneChart.length === 0 ? (
            <p className="text-xs text-[#94A3B8] py-8 text-center">
              Create milestones to track phase-by-phase progress.
            </p>
          ) : (
            <div className="space-y-3">
              {milestoneChart.map((m) => (
                <div key={m.id} className="space-y-1.5">
                  <div className="flex items-center justify-between gap-2 text-xs">
                    <div className="flex items-center gap-2 min-w-0">
                      <span className="text-white font-medium truncate">{m.title}</span>
                      <Badge variant={getStatusBadgeVariant(m.status)} size="xs">
                        {m.status}
                      </Badge>
                    </div>
                    <span className="font-mono-tabular text-[#00F2FE] shrink-0">
                      {m.progress_pct}%
                    </span>
                  </div>
                  <div className="w-full h-2 bg-white/[0.06] rounded-full overflow-hidden">
                    <div
                      className={`h-full transition-all duration-500 ${
                        m.status === 'Delayed'
                          ? 'bg-[#F43F5E]'
                          : m.status === 'Completed'
                          ? 'bg-[#10B981]'
                          : 'bg-[#00F2FE]'
                      }`}
                      style={{ width: `${m.progress_pct}%` }}
                    />
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
