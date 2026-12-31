import React from 'react';
import { 
  BarChart3, 
  TrendingUp, 
  Cpu, 
  Award, 
  AlertTriangle, 
  Clock, 
  Sparkles, 
  Layers 
} from 'lucide-react';
import { Badge } from '../common/Badge';
import { useApp } from '../../context/AppContext';

export const SystemAnalytics = () => {
  const { dashboardSummary } = useApp();
  const metrics = dashboardSummary?.metrics || {};
  const projects = dashboardSummary?.projects || [];
  const domains = dashboardSummary?.domains || [];
  const totalProjects = metrics.total_projects || 0;
  const progressCounts = projects.reduce(
    (counts, project) => {
      const state = project.progress_assessment || 'On Track';
      if (state === 'Delayed' || state === 'At Risk') counts.atRisk += 1;
      else counts.onTrack += 1;
      return counts;
    },
    { onTrack: 0, atRisk: 0 }
  );
  const domainColors = ['bg-[#38BDF8]', 'bg-[#F59E0B]', 'bg-emerald-400', 'bg-[#94A3B8]'];
  const stats = [
    {
      title: 'Institution Users',
      value: metrics.institution_users || 0,
      meta: 'Registered MongoDB accounts',
      icon: Layers,
      accent: 'glacier'
    },
    {
      title: 'Total Projects',
      value: totalProjects,
      meta: 'Saved student project plans',
      icon: TrendingUp,
      accent: 'glacier'
    },
    {
      title: 'Average Feasibility',
      value: `${metrics.average_feasibility || 0}%`,
      meta: 'Across saved project assessments',
      icon: Award,
      accent: 'emerald'
    },
    {
      title: 'High-risk Projects',
      value: metrics.high_risk_projects || 0,
      meta: 'Projects with high-severity risks',
      icon: AlertTriangle,
      accent: 'coral'
    },
    {
      title: 'AI Tokens Used',
      value: Number(metrics.total_tokens_used || 0).toLocaleString(),
      meta: 'Across institution projects',
      icon: Cpu,
      accent: 'orange'
    }
  ];

  return (
    <div className="space-y-6">
      {/* Top Aggregate Metric Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-4">
        {stats.map((stat, idx) => {
          const Icon = stat.icon;
          return (
            <div key={idx} className="glass-panel rounded-2xl p-5 border-white/[0.08] space-y-3">
              <div className="flex items-center justify-between text-[#94A3B8]">
                <span className="text-xs font-medium">{stat.title}</span>
                <div className={`p-1.5 rounded-lg ${
                  stat.accent === 'orange' ? 'bg-[#FF6B00]/15 text-[#FF6B00]' :
                  stat.accent === 'amber' ? 'bg-[#F59E0B]/15 text-[#F59E0B]' :
                  stat.accent === 'coral' ? 'bg-[#F43F5E]/15 text-[#F43F5E]' :
                  stat.accent === 'emerald' ? 'bg-emerald-500/15 text-emerald-400' :
                  'bg-[#38BDF8]/15 text-[#38BDF8]'
                }`}>
                  <Icon className="w-4 h-4" strokeWidth={1.5} />
                </div>
              </div>

              <div>
                <span className={`text-2xl font-bold font-mono-tabular ${stat.accent === 'orange' ? 'text-[#FF6B00]' : 'text-[#F1F5F9]'}`}>
                  {stat.value}
                </span>
                <span className="text-[11px] text-[#94A3B8] block mt-0.5">
                  {stat.meta}
                </span>
              </div>

              <div className="pt-2 border-t border-white/[0.04] text-[11px] font-mono-tabular text-[#94A3B8]">
                Current database summary
              </div>
            </div>
          );
        })}
      </div>

      {/* Analytical Breakdown Bento */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
        {/* Research Clusters Distribution (7 cols) */}
        <div className="lg:col-span-7 glass-panel rounded-2xl p-6 border-white/[0.08] space-y-5">
          <div className="flex items-center justify-between pb-3 border-b border-white/[0.06]">
            <div>
              <h4 className="text-sm font-semibold text-[#F1F5F9]">
                Capstone Engineering Domain Allocation
              </h4>
              <p className="text-xs text-[#94A3B8]">
                Distribution across department research specializations
              </p>
            </div>
            <span className="text-xs font-mono-tabular text-[#94A3B8]">{totalProjects} projects</span>
          </div>

          <div className="space-y-3 text-xs">
            {domains.map((domain, i) => {
              const percentage = totalProjects
                ? Math.round((domain.count / totalProjects) * 1000) / 10
                : 0;
              return (
              <div key={i} className="space-y-1">
                <div className="flex items-center justify-between font-mono-tabular">
                  <span className="text-[#F1F5F9]">{domain.name}</span>
                  <span className="text-[#94A3B8]">{domain.count} projects ({percentage}%)</span>
                </div>
                <div className="w-full h-2 bg-white/[0.06] rounded-full overflow-hidden">
                  <div className={`h-full ${domainColors[i % domainColors.length]}`} style={{ width: `${percentage}%` }} />
                </div>
              </div>
              );
            })}
            {domains.length === 0 && <p className="text-xs text-[#94A3B8]">No project domains are available yet.</p>}
          </div>
        </div>

        {/* Milestone Completion Curve (5 cols) */}
        <div className="lg:col-span-5 glass-panel rounded-2xl p-6 border-white/[0.08] space-y-5">
          <div className="flex items-center justify-between pb-3 border-b border-white/[0.06]">
            <div>
              <h4 className="text-sm font-semibold text-[#F1F5F9]">
                Milestone Compliance Index
              </h4>
              <p className="text-xs text-[#94A3B8]">
                Cohort tracking against scheduled IEEE review dates
              </p>
            </div>
            <Badge variant="emerald" size="xs">{metrics.average_feasibility || 0}% feasible</Badge>
          </div>

          <div className="space-y-4">
            <div className="p-4 rounded-xl bg-black/20 border border-white/[0.04] space-y-2">
              <div className="flex justify-between text-xs font-mono-tabular">
                <span className="text-[#38BDF8]">On Track</span>
                <span className="text-[#F1F5F9] font-bold">{progressCounts.onTrack} Projects</span>
              </div>
              <div className="flex justify-between text-xs font-mono-tabular">
                <span className="text-emerald-400">Delayed Projects</span>
                <span className="text-[#F1F5F9] font-bold">{metrics.delayed_projects || 0} Projects</span>
              </div>
              <div className="flex justify-between text-xs font-mono-tabular">
                <span className="text-[#F43F5E]">At Risk</span>
                <span className="text-[#F43F5E] font-bold">{progressCounts.atRisk} Projects</span>
              </div>
            </div>

            <div className="p-3.5 rounded-xl bg-white/[0.02] border border-white/[0.06] text-xs text-[#94A3B8] leading-relaxed">
              <span className="text-[#F1F5F9] font-medium block mb-1">Live project data:</span>
              Milestone status and risk summaries are calculated from the saved project plans in MongoDB.
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};
