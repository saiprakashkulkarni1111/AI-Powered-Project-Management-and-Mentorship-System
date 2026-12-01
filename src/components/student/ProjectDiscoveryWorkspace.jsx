import React, { useState } from 'react';
import { useApp } from '../../context/AppContext';
import { Badge } from '../common/Badge';
import { DOMAINS, ACADEMIC_LEVELS } from '../../data/projectOptions';
import {
  FolderPlus,
  FolderGit2,
  CheckCircle2,
  ArrowRight,
  Compass,
  Cpu,
  CalendarDays,
  ShieldCheck,
  Sparkles,
  Trash2
} from 'lucide-react';

export const ProjectDiscoveryWorkspace = () => {
  const {
    project,
    studentProjects = [],
    createProject,
    switchProject,
    deleteStudentProject,
    studentProfile,
    projectBlueprint,
    activeWorkflow,
    milestones = [],
    tasks = [],
    setActiveStudentView
  } = useApp();

  const [title, setTitle] = useState('');
  const [description, setDescription] = useState('');
  const [domain, setDomain] = useState(DOMAINS[0] || 'Cybersecurity & Information Assurance');
  const [academicLevel, setAcademicLevel] = useState(studentProfile?.academicLevel || ACADEMIC_LEVELS[0] || 'Undergraduate');
  const [durationWeeks, setDurationWeeks] = useState(12);
  const [teamSize, setTeamSize] = useState(1);
  const [techList, setTechList] = useState('');
  const [creating, setCreating] = useState(false);
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');

  const handleCreate = async (e) => {
    e.preventDefault();
    if (!title.trim() || !description.trim()) {
      setError('Project title and initial problem statement are required.');
      return;
    }
    setCreating(true);
    setError('');
    setSuccess('');
    try {
      const techs = techList
        .split(',')
        .map((s) => s.trim())
        .filter(Boolean);
      const created = await createProject({
        project_title: title.trim(),
        problem_statement: description.trim(),
        domain,
        academic_level: academicLevel,
        duration_weeks: Number(durationWeeks) || 12,
        team_size: Number(teamSize) || 1,
        student_skills: studentProfile?.skills || [],
        preferred_technologies: techs,
        selected_technologies: techs,
        technology_stack: techs
      });
      setTitle('');
      setDescription('');
      setTechList('');
      setSuccess(`Project "${created.title}" created and selected. Continue to Feasibility Agent to analyze it.`);
    } catch (err) {
      setError(err.message || 'Could not create project.');
    } finally {
      setCreating(false);
    }
  };

  return (
    <div className="space-y-6">
      {/* Header & Multi-Agent Readiness Overview */}
      <div className="glass-panel rounded-2xl p-5 border-white/[0.08] space-y-4">
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-3">
          <div>
            <h2 className="text-lg font-bold text-white flex items-center gap-2">
              <FolderGit2 className="w-5 h-5 text-[#00F2FE]" /> Project Discovery &amp; Multi-Agent Workspace Hub
            </h2>
            <p className="text-xs text-[#94A3B8] mt-0.5">
              Select an existing capstone project or initialize a new project record in MongoDB Atlas, then launch each agent workspace cleanly.
            </p>
          </div>
          {project?.id && (
            <button
              onClick={() => setActiveStudentView('feasibility')}
              className="px-3.5 py-2 rounded-xl bg-[#00F2FE] text-[#0B0D12] text-xs font-bold flex items-center gap-1.5"
            >
              Open Active Feasibility Agent <ArrowRight className="w-3.5 h-3.5" />
            </button>
          )}
        </div>

        {/* Agent Progression Matrix for Selected Project */}
        {project?.id && (
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3 pt-1">
            <button
              type="button"
              onClick={() => setActiveStudentView('feasibility')}
              className="text-left p-3.5 rounded-xl bg-white/[0.03] hover:bg-white/[0.06] border border-white/[0.08] space-y-1.5"
            >
              <div className="flex items-center justify-between">
                <ShieldCheck className="w-4 h-4 text-[#00F2FE]" />
                <Badge variant={projectBlueprint?.feasibility ? 'emerald' : 'slate'} size="xs">
                  {projectBlueprint?.feasibility ? projectBlueprint.feasibility.verdict : 'Pending'}
                </Badge>
              </div>
              <p className="text-xs font-bold text-white">1. Feasibility Agent</p>
              <p className="text-[11px] text-[#94A3B8]">Academic level, constraints, score &amp; risks</p>
            </button>

            <button
              type="button"
              onClick={() => setActiveStudentView('scope')}
              className="text-left p-3.5 rounded-xl bg-white/[0.03] hover:bg-white/[0.06] border border-white/[0.08] space-y-1.5"
            >
              <div className="flex items-center justify-between">
                <Compass className="w-4 h-4 text-[#14B8A6]" />
                <Badge variant={projectBlueprint?.scope ? 'emerald' : 'slate'} size="xs">
                  {projectBlueprint?.scope ? `v${projectBlueprint.scope.scopeVersion}` : 'Pending'}
                </Badge>
              </div>
              <p className="text-xs font-bold text-white">2. Scope Definition Agent</p>
              <p className="text-[11px] text-[#94A3B8]">7-section workspace &amp; classifier</p>
            </button>

            <button
              type="button"
              onClick={() => setActiveStudentView('tech_stack')}
              className="text-left p-3.5 rounded-xl bg-white/[0.03] hover:bg-white/[0.06] border border-white/[0.08] space-y-1.5"
            >
              <div className="flex items-center justify-between">
                <Cpu className="w-4 h-4 text-[#F59E0B]" />
                <Badge variant="amber" size="xs">
                  {project.selectedTechnologies?.length ? `${project.selectedTechnologies.length} selected` : 'Frontend Preview'}
                </Badge>
              </div>
              <p className="text-xs font-bold text-white">3. Technology Stack Agent</p>
              <p className="text-[11px] text-[#94A3B8]">Student stack &amp; preview boundary</p>
            </button>

            <button
              type="button"
              onClick={() => setActiveStudentView('milestones')}
              className="text-left p-3.5 rounded-xl bg-white/[0.03] hover:bg-white/[0.06] border border-white/[0.08] space-y-1.5"
            >
              <div className="flex items-center justify-between">
                <CalendarDays className="w-4 h-4 text-[#10B981]" />
                <Badge variant={milestones.length > 0 || activeWorkflow?.milestone_proposal_id ? 'emerald' : 'cyan'} size="xs">
                  {milestones.length > 0 ? `${milestones.length} Milestones • ${tasks.length} Tasks` : 'Ready'}
                </Badge>
              </div>
              <p className="text-xs font-bold text-white">4. Milestone &amp; Timeline Agent</p>
              <p className="text-[11px] text-[#94A3B8]">AI planning, weeks, alerts &amp; PDF</p>
            </button>
          </div>
        )}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
        {/* Create New Project Form (5 cols) */}
        <form onSubmit={handleCreate} className="lg:col-span-5 glass-panel rounded-2xl p-5 border-white/[0.08] space-y-3.5">
          <h3 className="text-sm font-bold text-white flex items-center gap-2">
            <FolderPlus className="w-4 h-4 text-[#00F2FE]" /> Create New Capstone Project
          </h3>

          <div className="space-y-1">
            <label className="text-[11px] text-[#94A3B8]">Project Title *</label>
            <input
              type="text"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="e.g., AI-Based Phishing Website Detection"
              className="w-full text-xs px-3 py-2 rounded-xl glass-input text-white"
            />
          </div>

          <div className="space-y-1">
            <label className="text-[11px] text-[#94A3B8]">Problem Statement / Idea *</label>
            <textarea
              rows={3}
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              placeholder="Describe the academic problem, objectives, and expected solution..."
              className="w-full text-xs px-3 py-2 rounded-xl glass-input text-white"
            />
          </div>

          <div className="grid grid-cols-2 gap-2.5">
            <div className="space-y-1">
              <label className="text-[11px] text-[#94A3B8]">Domain</label>
              <select
                value={domain}
                onChange={(e) => setDomain(e.target.value)}
                className="w-full text-xs px-2.5 py-2 rounded-xl bg-[#111722] border border-white/[0.1] text-white"
              >
                {DOMAINS.map((d) => <option key={d} value={d}>{d}</option>)}
              </select>
            </div>
            <div className="space-y-1">
              <label className="text-[11px] text-[#94A3B8]">Academic Level</label>
              <select
                value={academicLevel}
                onChange={(e) => setAcademicLevel(e.target.value)}
                className="w-full text-xs px-2.5 py-2 rounded-xl bg-[#111722] border border-white/[0.1] text-white"
              >
                {ACADEMIC_LEVELS.map((lvl) => <option key={lvl} value={lvl}>{lvl}</option>)}
              </select>
            </div>
          </div>

          <div className="grid grid-cols-2 gap-2.5">
            <div className="space-y-1">
              <label className="text-[11px] text-[#94A3B8]">Duration (Weeks)</label>
              <input
                type="number"
                min={1}
                max={52}
                value={durationWeeks}
                onChange={(e) => setDurationWeeks(e.target.value)}
                className="w-full text-xs px-3 py-2 rounded-xl glass-input text-white"
              />
            </div>
            <div className="space-y-1">
              <label className="text-[11px] text-[#94A3B8]">Team Size</label>
              <input
                type="number"
                min={1}
                max={10}
                value={teamSize}
                onChange={(e) => setTeamSize(e.target.value)}
                className="w-full text-xs px-3 py-2 rounded-xl glass-input text-white"
              />
            </div>
          </div>

          <div className="space-y-1">
            <label className="text-[11px] text-[#94A3B8]">Preferred Technologies (comma-separated, optional)</label>
            <input
              type="text"
              value={techList}
              onChange={(e) => setTechList(e.target.value)}
              placeholder="Python, Scikit-learn, Flask, React, MongoDB"
              className="w-full text-xs px-3 py-2 rounded-xl glass-input text-white"
            />
          </div>

          {error && <p className="text-xs text-[#FDA4AF]">{error}</p>}
          {success && <p className="text-xs text-[#6EE7B7]">{success}</p>}

          <button
            type="submit"
            disabled={creating}
            className="w-full py-2.5 rounded-xl bg-[#00F2FE] text-[#0B0D12] text-xs font-bold flex items-center justify-center gap-1.5 disabled:opacity-50"
          >
            <Sparkles className="w-3.5 h-3.5" />
            {creating ? 'Creating Project...' : 'Create Project & Select'}
          </button>
        </form>

        {/* Saved Student Projects List (7 cols) */}
        <div className="lg:col-span-7 glass-panel rounded-2xl p-5 border-white/[0.08] space-y-3">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-bold text-white">Your Projects in MongoDB Atlas</h3>
            <Badge variant="cyan" size="xs">{studentProjects.length} Project(s)</Badge>
          </div>

          {studentProjects.length === 0 ? (
            <p className="text-xs text-[#94A3B8] py-8 text-center">
              No projects saved yet. Use the form on the left to create your first academic project.
            </p>
          ) : (
            <div className="space-y-2.5 max-h-[460px] overflow-y-auto pr-1">
              {studentProjects.map((p) => {
                const pid = p.project_id || p.id;
                const isSelected = project?.id === pid;
                return (
                  <div
                    key={pid}
                    className={`p-4 rounded-xl border transition-all flex flex-col sm:flex-row sm:items-center justify-between gap-3 ${
                      isSelected
                        ? 'bg-[#00F2FE]/[0.08] border-[#00F2FE]/45'
                        : 'bg-white/[0.03] border-white/[0.06] hover:border-white/[0.15]'
                    }`}
                  >
                    <div className="space-y-1 min-w-0">
                      <div className="flex items-center gap-2 flex-wrap">
                        <span className="text-sm font-bold text-white truncate">{p.project_title || p.title}</span>
                        {isSelected && <Badge variant="emerald" size="xs">Selected</Badge>}
                        <Badge variant="slate" size="xs">{p.domain || 'General'}</Badge>
                      </div>
                      <p className="text-xs text-[#94A3B8] line-clamp-2">{p.problem_statement || p.description || 'No description provided.'}</p>
                      <p className="text-[10px] font-mono-tabular text-[#64748B]">
                        {p.academic_level || 'Undergraduate'} • {p.duration_weeks || 12} wks • ID: {pid}
                      </p>
                    </div>
                    <div className="flex items-center gap-2 shrink-0">
                      {!isSelected ? (
                        <button
                          type="button"
                          onClick={() => switchProject(pid)}
                          className="px-3 py-1.5 rounded-lg bg-[#00F2FE]/15 border border-[#00F2FE]/35 text-xs text-[#00F2FE] font-semibold hover:bg-[#00F2FE]/25"
                        >
                          Select
                        </button>
                      ) : (
                        <button
                          type="button"
                          onClick={() => setActiveStudentView('feasibility')}
                          className="px-3 py-1.5 rounded-lg bg-emerald-500/20 border border-emerald-500/35 text-xs text-emerald-300 font-semibold"
                        >
                          Open Feasibility
                        </button>
                      )}
                      <button
                        type="button"
                        onClick={() => {
                          if (window.confirm(`Delete project "${p.project_title || p.title}"?`)) {
                            deleteStudentProject(pid);
                          }
                        }}
                        className="p-1.5 rounded-lg bg-white/[0.04] hover:bg-rose-500/20 text-[#94A3B8] hover:text-[#F43F5E]"
                        title="Delete Project"
                      >
                        <Trash2 className="w-3.5 h-3.5" />
                      </button>
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
