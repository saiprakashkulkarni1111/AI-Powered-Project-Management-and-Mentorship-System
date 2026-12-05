import React, { useState } from 'react';
import { useApp } from '../../context/AppContext';
import { RBACMatrix } from './RBACMatrix';
import { SystemAnalytics } from './SystemAnalytics';
import { AuditLogsViewer } from './AuditLogsViewer';
import { 
  ShieldCheck, 
  Terminal, 
  BarChart3, 
  Lock, 
  Layers, 
  Server, 
  Key,
  FileCheck
} from 'lucide-react';
import { Badge } from '../common/Badge';

export const AdminDashboard = () => {
  const { activeAdminView, setActiveAdminView, dashboardSummary, provisionFaculty, currentUser } = useApp();
  const [faculty, setFaculty] = useState({
    full_name: '',
    email: '',
    faculty_id: '',
    department: '',
    password: ''
  });
  const [provisioning, setProvisioning] = useState(false);
  const [formMessage, setFormMessage] = useState('');
  const [formError, setFormError] = useState('');
  const metrics = dashboardSummary?.metrics || {};

  const handleProvisionFaculty = async (event) => {
    event.preventDefault();
    setProvisioning(true);
    setFormMessage('');
    setFormError('');
    try {
      await provisionFaculty(faculty);
      setFaculty({ full_name: '', email: '', faculty_id: '', department: '', password: '' });
      setFormMessage('Faculty account provisioned.');
    } catch (error) {
      setFormError(error.message);
    } finally {
      setProvisioning(false);
    }
  };

  return (
    <div className="space-y-6">
      {/* Admin Bento Header */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
        {/* Left Bento: Admin Governance Header (8 cols) */}
        <div className="lg:col-span-8 p-6 rounded-2xl glass-panel relative overflow-hidden flex flex-col justify-between border-white/[0.08]">
          <div className="space-y-2">
            <div className="flex items-center gap-2">
              <Badge variant="coral" size="xs">
                GOVERNANCE & SYSTEM SECURITY CONSOLE
              </Badge>
              <span className="text-xs text-[#94A3B8]">
                {currentUser?.profile?.college_name || 'Institutional workspace'}
              </span>
            </div>
            <h1 className="text-xl sm:text-2xl font-bold text-[#F1F5F9] tracking-tight">
              Academic Security & RBAC Governance Operations
            </h1>
            <p className="text-xs text-[#94A3B8] max-w-2xl leading-relaxed">
              Enforce least-privilege role matrices, monitor compute cluster utilization, and inspect cryptographic audit trails across all 48 Capstone research teams.
            </p>
          </div>

          <div className="grid grid-cols-2 sm:grid-cols-5 gap-3 pt-5 mt-5 border-t border-white/[0.06] text-xs font-mono-tabular">
            <div>
              <span className="text-[10px] text-[#94A3B8] block">Institution Users</span>
              <span className="font-semibold text-[#38BDF8]">{metrics.institution_users || 0}</span>
            </div>
            <div>
              <span className="text-[10px] text-[#94A3B8] block">Total Projects</span>
              <span className="font-semibold text-[#F1F5F9]">{metrics.total_projects || 0}</span>
            </div>
            <div>
              <span className="text-[10px] text-[#94A3B8] block">Average Feasibility</span>
              <span className="font-semibold text-emerald-400">{metrics.average_feasibility || 0}%</span>
            </div>
            <div>
              <span className="text-[10px] text-[#94A3B8] block">Delayed Projects</span>
              <span className="font-semibold text-[#F43F5E]">{metrics.delayed_projects || 0}</span>
            </div>
            <div>
              <span className="text-[10px] text-[#94A3B8] block">High-risk Projects</span>
              <span className="font-semibold text-[#F43F5E]">{metrics.high_risk_projects || 0}</span>
            </div>
          </div>
        </div>

        {/* Right Bento: API Gateway Telemetry (4 cols) */}
        <div className="lg:col-span-4 p-6 rounded-2xl glass-panel flex flex-col justify-between border-white/[0.08]">
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold text-[#F1F5F9] flex items-center gap-1.5">
              <Server className="w-4 h-4 text-[#38BDF8]" strokeWidth={1.5} />
              API Gateway State
            </span>
            <Badge variant="glacier" size="xs">
              Flask 3.0 REST
            </Badge>
          </div>

          <div className="p-3.5 rounded-xl bg-black/20 border border-white/[0.04] space-y-2 text-xs font-mono-tabular my-2">
            <div className="flex justify-between">
              <span className="text-[#94A3B8]">Total projects:</span>
              <span className="text-[#F1F5F9]">{metrics.total_projects || 0}</span>
            </div>
            <div className="flex justify-between">
              <span className="text-[#94A3B8]">Delayed projects:</span>
              <span className="text-[#F1F5F9]">{metrics.delayed_projects || 0}</span>
            </div>
            <div className="flex justify-between">
              <span className="text-[#94A3B8]">High-risk projects:</span>
              <span className="text-[#F43F5E]">{metrics.high_risk_projects || 0}</span>
            </div>
          </div>

          <div className="text-[11px] font-mono-tabular text-[#94A3B8] text-center pt-1">
            Live MongoDB dashboard metrics
          </div>
        </div>
      </div>

      {/* Admin View Switcher */}
      <div className="flex items-center gap-1.5 p-1 rounded-xl bg-white/[0.03] border border-white/[0.08] w-fit">
        {[
          { id: 'matrix', label: 'RBAC Permission Matrix', icon: ShieldCheck },
          { id: 'analytics', label: 'Platform Analytics', icon: BarChart3 },
          { id: 'audit', label: 'Monospace Audit Trail', icon: Terminal },
        ].map((tab) => {
          const Icon = tab.icon;
          const isActive = activeAdminView === tab.id;
          return (
            <button
              key={tab.id}
              onClick={() => setActiveAdminView(tab.id)}
              className={`flex items-center gap-2 px-3.5 py-1.5 rounded-lg text-xs font-medium transition-all ${
                isActive
                  ? 'bg-white/[0.08] text-[#F1F5F9] border border-white/[0.12] shadow-sm'
                  : 'text-[#94A3B8] hover:text-[#F1F5F9] hover:bg-white/[0.02]'
              }`}
            >
              <Icon className={`w-3.5 h-3.5 ${isActive ? 'text-[#38BDF8]' : 'text-[#94A3B8]'}`} strokeWidth={1.5} />
              <span>{tab.label}</span>
            </button>
          );
        })}
      </div>

      {/* Render Active View */}
      {activeAdminView === 'matrix' && <RBACMatrix />}
      {activeAdminView === 'analytics' && <SystemAnalytics />}
      {activeAdminView === 'audit' && <AuditLogsViewer />}

      <section className="glass-panel rounded-2xl p-5 border-white/[0.08] space-y-4">
        <div>
          <h3 className="text-sm font-semibold text-[#F1F5F9]">Provision Faculty Account</h3>
          <p className="text-xs text-[#94A3B8] mt-1">Create a faculty login using the institution’s API.</p>
        </div>
        <form onSubmit={handleProvisionFaculty} className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3">
          {[
            ['full_name', 'Full name', 'text'],
            ['email', 'Email', 'email'],
            ['faculty_id', 'Faculty ID', 'text'],
            ['department', 'Department', 'text'],
            ['password', 'Temporary password', 'password']
          ].map(([key, label, type]) => (
            <label key={key} className="space-y-1">
              <span className="text-[11px] text-[#94A3B8]">{label}</span>
              <input
                type={type}
                value={faculty[key]}
                onChange={(event) => setFaculty((current) => ({ ...current, [key]: event.target.value }))}
                required
                minLength={key === 'password' ? 8 : undefined}
                className="w-full text-xs px-3 py-2 rounded-lg glass-input"
              />
            </label>
          ))}
          <button disabled={provisioning} className="self-end px-4 py-2 rounded-lg btn-neon-cyan text-xs font-semibold disabled:opacity-50">
            {provisioning ? 'Provisioning…' : 'Provision account'}
          </button>
        </form>
        {formMessage && <p role="status" className="text-xs text-emerald-400">{formMessage}</p>}
        {formError && <p role="alert" className="text-xs text-[#F43F5E]">{formError}</p>}
      </section>

    </div>
  );
};
