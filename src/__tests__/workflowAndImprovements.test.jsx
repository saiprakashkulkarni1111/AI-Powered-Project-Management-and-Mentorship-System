import React from 'react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { ScopeAgentWorkspace } from '../components/student/ScopeAgentWorkspace';
import { TechStackWorkspace } from '../components/student/TechStackWorkspace';
import { ProjectDetailsPanel } from '../components/student/milestoneAgent/ProjectDetailsPanel';
import { MilestoneApprovalCenter } from '../components/mentor/MilestoneApprovalCenter';

const { mockSetActiveStudentView, mockTechStackApi } = vi.hoisted(() => ({
  mockSetActiveStudentView: vi.fn(),
  mockTechStackApi: {
    getState: vi.fn(),
    recommend: vi.fn(),
    saveSelection: vi.fn(),
  },
}));

const mockAppState = {
  project: {
    id: 'proj_wf_1',
    code: 'PRJ-WF-1',
    title: 'Smart Academic Portal',
    domain: 'Web Security',
    academicLevel: 'Undergraduate',
    durationWeeks: 12,
    teamSize: 2,
    studentSkills: ['Python', 'React'],
    constraints: ['Free tier only'],
  },
  projectBlueprint: {
    feasibility: { verdict: 'feasible' },
    scope: {
      scopeReportId: 'scope_v2',
      scopeVersion: 2,
      scopeStatus: 'completed',
      scopeClassificationStatus: 'WITHIN_SCOPE',
      safetyCheckPassed: true,
      overview: 'Build a secure academic mentoring portal with role-verified sessions.',
      objectives: ['Session auth', 'Faculty oversight'],
      coreModules: ['Auth', 'Mentorship'],
      inScope: ['Login', 'Project Tracking'],
      outOfScope: ['Mobile native app'],
      requiredConcepts: ['RBAC'],
      allowedTopics: ['Security'],
      unrelatedTopicsExcluded: ['Gaming'],
      restrictedTopics: [],
    },
  },
  scopeHistory: [],
  scopeInteractions: { chat_messages: [], audit_logs: [], agent_scope: null },
  loadScopeHistory: vi.fn(),
  loadScopeInteractions: vi.fn(),
  generateScopeForProject: vi.fn(),
  checkScopeQuery: vi.fn(),
  saveProjectTechnologies: vi.fn(),
  refreshDashboardSummary: vi.fn(),
  studentProfile: { skills: ['Python', 'React'] },
  setActiveStudentView: mockSetActiveStudentView,
  milestones: [],
  documents: [],
  approveMilestone: vi.fn(),
  requestRevision: vi.fn(),
  setSelectedDocument: vi.fn(),
};

vi.mock('../context/AppContext', () => ({
  useApp: () => mockAppState,
}));

vi.mock('../services/api', () => ({
  api: { downloadReportPdf: vi.fn() },
  techStackApi: mockTechStackApi,
  mapScopeDocument: (d) => d,
}));

describe('Workflow, Provider Labels & Faculty Milestone Approval Center', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mockTechStackApi.getState.mockResolvedValue({
      success: true,
      data: {
        project_id: 'proj_wf_1',
        selected_technologies: ['Python', 'React'],
        latest_report: null,
        saved_scope: {
          scope_report_id: 'scope_v2',
          scope_version: 2,
          overview: 'Build a secure academic mentoring portal with role-verified sessions.',
          core_modules: ['Auth', 'Mentorship'],
          in_scope_count: 2,
        },
        context_readiness: {
          has_feasibility: true,
          has_scope: true,
          scope_report_id: 'scope_v2',
          scope_version: 2,
        },
      },
    });
  });

  it('provides Continue to Technology Stack CTA after scope generation and navigates to tech_stack', () => {
    render(<ScopeAgentWorkspace />);
    const continueBtn = screen.getByTestId('continue-to-tech-stack-btn');
    expect(continueBtn).toHaveTextContent(/Continue to Technology Stack/i);
    fireEvent.click(continueBtn);
    expect(mockSetActiveStudentView).toHaveBeenCalledWith('tech_stack');
  });

  it('loads saved project scope automatically in TechStackWorkspace without frontend-only or hardcoded Groq labels', async () => {
    render(<TechStackWorkspace />);

    await waitFor(() => {
      expect(mockTechStackApi.getState).toHaveBeenCalledWith('proj_wf_1');
      expect(screen.getByTestId('tech-stack-saved-scope')).toBeInTheDocument();
    });

    expect(screen.getByText(/Loaded from Saved Project Scope \(v2\)/i)).toBeInTheDocument();
    expect(screen.getByText(/Build a secure academic mentoring portal/i)).toBeInTheDocument();
    expect(screen.queryByText(/Groq AI Active/i)).not.toBeInTheDocument();
    expect(screen.queryByPlaceholderText(/lightweight frontend/i)).not.toBeInTheDocument();
    expect(screen.getByText(/AI Advisor Active/i)).toBeInTheDocument();
  });

  it('removes hardcoded provider label from Milestone Planning Agent Generate Execution Plan button', () => {
    render(
      <ProjectDetailsPanel
        project={mockAppState.project}
        onSaveProjectDetails={vi.fn()}
        onGenerateAiPlan={vi.fn()}
      />
    );
    expect(screen.getByRole('button', { name: /^Generate Execution Plan$/i })).toBeInTheDocument();
    expect(screen.queryByText(/\(Groq AI\)/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/GROQ MILESTONE AGENT/i)).not.toBeInTheDocument();
  });

  it('distinguishes Milestone Approvals from Pending Tasks and removes hardcoded specs/grades', () => {
    render(<MilestoneApprovalCenter />);
    expect(screen.getByTestId('approval-vs-tasks-notice')).toHaveTextContent(/Pending Student Tasks/i);
    expect(screen.getByTestId('approval-vs-tasks-notice')).toHaveTextContent(/Pending Milestone Approvals/i);
    expect(screen.queryByText(/System_Architecture_Spec_v2\.4\.pdf/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/96 \/ 100 A/i)).not.toBeInTheDocument();
    expect(screen.getByText(/No pending milestone submissions/i)).toBeInTheDocument();
  });
});
