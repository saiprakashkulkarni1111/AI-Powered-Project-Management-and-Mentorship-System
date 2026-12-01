import React, { useState, useEffect } from 'react';
import { useApp } from '../../context/AppContext';
import { Badge } from '../common/Badge';
import {
  Sparkles,
  Plus,
  X,
  CheckCircle2,
  AlertTriangle,
  Info,
  Cpu,
  Layers,
  Save,
  ArrowRight
} from 'lucide-react';

/**
 * Frontend presentation template preserved from teammate's Tech_Stack_Agent_Testing
 * frontend (ProjectBlueprint.jsx lines 202-213 & Context stack card categories).
 * Explicitly marked as FRONTEND PREVIEW ONLY — not an AI-generated Gemini response.
 */
const TEAMMATE_FRONTEND_PREVIEW_CARDS = [
  {
    category: 'Frontend',
    recommendation: 'React + Tailwind UI Shell',
    reasoning: 'Maintains responsive AETHERIS theme fidelity and interactive student dashboard components.'
  },
  {
    category: 'Backend',
    recommendation: 'Python Flask REST API Blueprint',
    reasoning: 'Supports modular multi-agent endpoints, session authentication, and JSON validation.'
  },
  {
    category: 'AI / Machine Learning',
    recommendation: 'Scikit-learn / PyTorch + Structured LLM Pipeline',
    reasoning: 'Enables reproducible model training/inference alongside Pydantic-validated agent outputs.'
  },
  {
    category: 'Data & Persistence',
    recommendation: 'MongoDB Atlas + GridFS',
    reasoning: 'Unified document storage for project records, agent reports, tasks, milestones, and deliverables.'
  }
];

export const TechStackWorkspace = () => {
  const {
    project,
    projectBlueprint,
    studentProfile,
    saveProjectTechnologies,
    setActiveStudentView
  } = useApp();

  const [techInput, setTechInput] = useState('');
  const [selectedTechs, setSelectedTechs] = useState([]);
  const [saving, setSaving] = useState(false);
  const [saveMessage, setSaveMessage] = useState('');
  const [saveError, setSaveError] = useState('');

  useEffect(() => {
    const existing =
      project?.selectedTechnologies?.length
        ? project.selectedTechnologies
        : project?.preferredTechnologies || [];
    setSelectedTechs(existing);
    setSaveMessage('');
    setSaveError('');
  }, [project?.id]); // eslint-disable-line react-hooks/exhaustive-deps

  const handleAddTech = (value) => {
    const entries = String(value || '')
      .split(',')
      .map((s) => s.trim())
      .filter(Boolean);
    if (!entries.length) return;
    setSelectedTechs((prev) => {
      const seen = new Set(prev.map((x) => x.toLowerCase()));
      const merged = [...prev];
      entries.forEach((item) => {
        if (!seen.has(item.toLowerCase())) {
          seen.add(item.toLowerCase());
          merged.push(item);
        }
      });
      return merged;
    });
    setTechInput('');
  };

  const handleRemoveTech = (item) => {
    setSelectedTechs((prev) => prev.filter((t) => t !== item));
  };

  const handlePersistTechnologies = async () => {
    if (!project?.id) return;
    setSaving(true);
    setSaveMessage('');
    setSaveError('');
    try {
      await saveProjectTechnologies(selectedTechs);
      setSaveMessage('Student-selected technologies saved to MongoDB Atlas and shared with Milestone Planning.');
    } catch (err) {
      setSaveError(err.message || 'Could not save selected technologies.');
    } finally {
      setSaving(false);
    }
  };

  if (!project?.id) {
    return (
      <div className="glass-panel rounded-2xl p-8 text-center space-y-4">
        <Cpu className="w-10 h-10 text-[#F59E0B] mx-auto" />
        <h3 className="text-lg font-bold text-white">No Project Selected</h3>
        <p className="text-sm text-[#94A3B8] max-w-md mx-auto">
          Select or create a project first to manage student-selected technologies and preview the Technology Stack frontend.
        </p>
        <button
          onClick={() => setActiveStudentView('discovery')}
          className="px-4 py-2 rounded-xl bg-[#00F2FE] text-[#0B0D12] text-xs font-bold"
        >
          Go to Project Discovery
        </button>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      {/* Honest Integration Boundary Banner */}
      <div className="glass-panel rounded-2xl p-5 border-[#F59E0B]/30 bg-[#F59E0B]/[0.04] space-y-3">
        <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-3">
          <div className="flex items-center gap-2.5 flex-wrap">
            <Sparkles className="w-5 h-5 text-[#F59E0B]" />
            <h2 className="text-lg font-bold text-white">Technology Stack Agent Workspace</h2>
            <Badge variant="amber" size="xs">Frontend Preview Only</Badge>
            <Badge variant="cyan" size="xs">AI Backend Awaiting Integration</Badge>
          </div>
          <button
            onClick={() => setActiveStudentView('milestones')}
            className="flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-[#00F2FE]/15 border border-[#00F2FE]/35 text-[#00F2FE] text-xs font-semibold hover:bg-[#00F2FE]/25"
          >
            Continue to Milestone & Timeline Agent <ArrowRight className="w-3.5 h-3.5" />
          </button>
        </div>
        <p className="text-xs text-[#CBD5E1] leading-relaxed">
          Teammate's Technology Stack frontend layout is integrated here. Because no dedicated AI Tech Stack backend exists in the source branch yet, automated AI generation is marked{' '}
          <strong className="text-[#FBBF24]">Pending Backend Integration</strong> (never faked as completed AI output). Your verified/selected project technologies below are persisted in MongoDB Atlas and passed directly to the Milestone & Timeline Planning Agent so your workflow is never blocked.
        </p>
      </div>

      {/* Selected Project Context Automatically Loaded */}
      <div className="glass-panel rounded-2xl p-5 space-y-3">
        <div className="flex items-center justify-between flex-wrap gap-2">
          <h3 className="text-sm font-semibold text-[#F1F5F9] flex items-center gap-2">
            <Layers className="w-4 h-4 text-[#38BDF8]" /> Selected Project Context
          </h3>
          <span className="text-[11px] font-mono-tabular text-[#94A3B8]">{project.code}</span>
        </div>
        <div className="grid grid-cols-1 md:grid-cols-3 gap-3 text-xs">
          <div className="p-3 rounded-xl bg-white/[0.03] border border-white/[0.06]">
            <span className="text-[10px] uppercase font-mono-tabular text-[#94A3B8]">Project Title</span>
            <p className="text-white font-semibold mt-1">{project.title}</p>
            <p className="text-[#38BDF8] mt-0.5">{project.domain}</p>
          </div>
          <div className="p-3 rounded-xl bg-white/[0.03] border border-white/[0.06]">
            <span className="text-[10px] uppercase font-mono-tabular text-[#94A3B8]">Student Skills & Constraints</span>
            <div className="flex flex-wrap gap-1 mt-1.5">
              {(project.studentSkills?.length ? project.studentSkills : studentProfile?.skills || []).slice(0, 6).map((s) => (
                <Badge key={s} variant="teal" size="xs">{s}</Badge>
              ))}
            </div>
          </div>
          <div className="p-3 rounded-xl bg-white/[0.03] border border-white/[0.06]">
            <span className="text-[10px] uppercase font-mono-tabular text-[#94A3B8]">Upstream Agent Status</span>
            <div className="mt-1.5 flex flex-wrap gap-1.5">
              <Badge variant={projectBlueprint?.feasibility ? 'emerald' : 'slate'} size="xs">
                Feasibility: {projectBlueprint?.feasibility ? projectBlueprint.feasibility.verdict : 'Not Run'}
              </Badge>
              <Badge variant={projectBlueprint?.scope ? 'emerald' : 'slate'} size="xs">
                Scope: {projectBlueprint?.scope ? 'Defined' : 'Pending'}
              </Badge>
            </div>
          </div>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        {/* Verified / Student-Selected Technologies (Saved in MongoDB) */}
        <section className="glass-panel rounded-2xl p-5 space-y-4">
          <div className="flex items-center justify-between flex-wrap gap-2">
            <div>
              <h3 className="text-sm font-semibold text-[#F1F5F9] flex items-center gap-2">
                <CheckCircle2 className="w-4 h-4 text-[#10B981]" /> Student-Selected Technologies (Verified Record)
              </h3>
              <p className="text-[11px] text-[#94A3B8] mt-0.5">
                Actual technologies saved on your project in MongoDB Atlas.
              </p>
            </div>
            <Badge variant="emerald" size="xs">{selectedTechs.length} Selected</Badge>
          </div>

          <div className="flex gap-2">
            <input
              type="text"
              value={techInput}
              onChange={(e) => setTechInput(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === 'Enter') {
                  e.preventDefault();
                  handleAddTech(techInput);
                }
              }}
              placeholder="Add technology (e.g. Python, Flask, Scikit-learn, React, MongoDB)"
              className="flex-1 text-xs px-3 py-2 rounded-xl glass-input text-white"
            />
            <button
              type="button"
              onClick={() => handleAddTech(techInput)}
              className="px-3 py-2 rounded-xl bg-white/[0.06] border border-white/[0.12] text-xs text-white hover:bg-white/[0.1] flex items-center gap-1"
            >
              <Plus className="w-3.5 h-3.5" /> Add
            </button>
          </div>

          <div className="min-h-[88px] p-3 rounded-xl bg-white/[0.02] border border-white/[0.06] flex flex-wrap gap-2 items-start">
            {selectedTechs.length === 0 ? (
              <p className="text-xs text-[#94A3B8]">
                No technologies saved yet. Add your stack above or adopt choices from the frontend preview cards.
              </p>
            ) : (
              selectedTechs.map((tech) => (
                <span
                  key={tech}
                  className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-[#10B981]/15 border border-[#10B981]/30 text-xs text-[#6EE7B7]"
                >
                  {tech}
                  <button
                    type="button"
                    onClick={() => handleRemoveTech(tech)}
                    className="hover:text-white"
                    aria-label={`Remove ${tech}`}
                  >
                    <X className="w-3 h-3" />
                  </button>
                </span>
              ))
            )}
          </div>

          <div className="flex items-center justify-between gap-2 flex-wrap">
            <button
              type="button"
              onClick={handlePersistTechnologies}
              disabled={saving}
              className="flex items-center gap-1.5 px-4 py-2 rounded-xl bg-[#10B981] text-[#0B0D12] text-xs font-bold hover:opacity-90 disabled:opacity-50"
            >
              <Save className="w-3.5 h-3.5" />
              {saving ? 'Saving to MongoDB...' : 'Save Selected Technologies'}
            </button>
            {saveMessage && <span className="text-xs text-[#6EE7B7]">{saveMessage}</span>}
            {saveError && <span className="text-xs text-[#FDA4AF]">{saveError}</span>}
          </div>
        </section>

        {/* Teammate Frontend Presentation Section (Explicitly Labeled Preview Content) */}
        <section className="glass-panel rounded-2xl p-5 space-y-3">
          <div className="flex items-center justify-between flex-wrap gap-2">
            <h3 className="text-sm font-semibold text-[#F1F5F9] flex items-center gap-2">
              <Sparkles className="w-4 h-4 text-[#F59E0B]" /> Recommended Technology Stack
            </h3>
            <Badge variant="amber" size="xs">Frontend Preview Template</Badge>
          </div>
          <p className="text-[11px] text-[#94A3B8]">
            Static reference layout preserved from Teammate's Technology Stack frontend. Click "+ Use" to adopt any technology into your verified project list.
          </p>

          <div className="space-y-2.5">
            {TEAMMATE_FRONTEND_PREVIEW_CARDS.map((item) => (
              <div key={item.category} className="p-3 rounded-xl bg-white/[0.03] border border-white/[0.06] flex items-start justify-between gap-3">
                <div className="space-y-0.5">
                  <span className="text-[10px] text-[#F59E0B] font-mono-tabular uppercase">{item.category}</span>
                  <p className="text-xs text-[#F1F5F9] font-semibold">{item.recommendation}</p>
                  <p className="text-[11px] text-[#94A3B8]">{item.reasoning}</p>
                </div>
                <button
                  type="button"
                  onClick={() => handleAddTech(item.recommendation)}
                  className="shrink-0 px-2 py-1 rounded-lg bg-[#F59E0B]/15 border border-[#F59E0B]/30 text-[10px] text-[#FBBF24] hover:bg-[#F59E0B]/25"
                >
                  + Use
                </button>
              </div>
            ))}
          </div>

          <div className="p-3 rounded-xl bg-white/[0.02] border border-white/[0.06] text-[11px] text-[#94A3B8] flex items-start gap-2">
            <Info className="w-4 h-4 text-[#38BDF8] shrink-0 mt-0.5" />
            <span>
              Integration Boundary Ready: <code className="text-[#CBD5E1]">AgentRegistry["Tech Stack Recommendation Agent"]</code> expects{' '}
              <code className="text-[#CBD5E1]">TechStackRecommendationReport</code> from the future backend adapter.
            </span>
          </div>
        </section>
      </div>
    </div>
  );
};
