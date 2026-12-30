import React from 'react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, fireEvent, act, waitFor } from '@testing-library/react';
import { ThemeProvider } from '../context/ThemeContext';
import { ThemeToggle } from '../components/common/ThemeToggle';
import { AuthUniverseStage } from '../components/auth/AuthUniverseStage';
import { LoginPage } from '../components/auth/LoginPage';
import { AppSidebar } from '../components/common/AppSidebar';
import { TopNavigation } from '../components/common/TopNavigation';
import { CommandPalette } from '../components/common/CommandPalette';
import { FloatingMentorLauncher } from '../components/student/FloatingMentorLauncher';
import { StudentDashboard } from '../components/student/StudentDashboard';
import { AdminDashboard } from '../components/admin/AdminDashboard';
import { MentorDashboard } from '../components/mentor/MentorDashboard';

const { mockUseApp, mockFacultyApi } = vi.hoisted(() => ({
  mockUseApp: vi.fn(),
  mockFacultyApi: {
    getAdminStudents: vi.fn(),
    getAdminFacultyMembers: vi.fn(),
    getAdminTeamsProjects: vi.fn(),
    getMyAssignments: vi.fn(),
    getSummaries: vi.fn(),
  },
}));

vi.mock('../context/AppContext', () => ({
  useApp: () => mockUseApp(),
}));

vi.mock('../services/api', () => ({
  facultyMentorApi: mockFacultyApi,
  mentorConnectApi: {
    listConversations: vi.fn().mockResolvedValue({ success: true, data: { conversations: [], available_targets: [] } }),
    getMessages: vi.fn(),
  },
}));

vi.mock('../components/student/MentorWorkspace', () => ({
  MentorWorkspace: () => <div data-testid="mock-mentor-ws">Mentor Workspace</div>,
}));

vi.mock('../components/student/AiTokenUsagePanel', () => ({
  AiTokenUsagePanel: () => <div data-testid="mock-token-panel">Token Panel</div>,
}));

vi.mock('../components/admin/FacultyAssignmentsPanel', () => ({
  FacultyAssignmentsPanel: () => <div data-testid="mock-assignments-panel">Assignments Panel</div>,
}));

vi.mock('../components/mentor/mentorSummaries/MentorSummariesWorkspace', () => ({
  MentorSummariesWorkspace: () => <div data-testid="mock-summaries-ws">Summaries Workspace</div>,
}));

vi.mock('../components/mentor/MilestoneApprovalCenter', () => ({
  MilestoneApprovalCenter: () => <div data-testid="mock-approvals-ws">Approvals Workspace</div>,
}));

vi.mock('../components/common/MentorConnectWorkspace', () => ({
  MentorConnectWorkspace: () => <div data-testid="mock-mc-ws">Mentor Connect Workspace</div>,
}));

const renderWithTheme = (ui) => render(<ThemeProvider>{ui}</ThemeProvider>);

describe('Global Theme System', () => {
  beforeEach(() => {
    window.localStorage.clear();
    document.documentElement.removeAttribute('data-theme');
    document.documentElement.classList.remove('dark', 'light');
  });

  it('toggles between dark and light themes and persists choice', () => {
    renderWithTheme(<ThemeToggle />);
    const btn = screen.getByTestId('theme-toggle');
    expect(document.documentElement.getAttribute('data-theme')).toBe('dark');

    fireEvent.click(btn);
    expect(document.documentElement.getAttribute('data-theme')).toBe('light');
    expect(window.localStorage.getItem('aetheris_theme')).toBe('light');

    fireEvent.click(btn);
    expect(document.documentElement.getAttribute('data-theme')).toBe('dark');
    expect(window.localStorage.getItem('aetheris_theme')).toBe('dark');
  });
});

describe('Enhanced Authentication Experience (AI Universe + 5-Stage Journey + Role Intros)', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mockUseApp.mockReturnValue({ login: vi.fn(), register: vi.fn() });
  });

  it('renders approved branding, 6 platform-wide feature nodes, and 5-stage academic journey', async () => {
    renderWithTheme(<AuthUniverseStage activeRole="student" />);
    expect(screen.getByText(/Imagine\. Plan\./i)).toBeInTheDocument();
    expect(screen.getByText(/Build\. Achieve\./i)).toBeInTheDocument();
    expect(screen.getByText(/From your first idea to your final achievement\./i)).toBeInTheDocument();

    const expectedNodes = [
      'Skill Assessment',
      'Intelligent Project Planning',
      'AETHERIS Mentor Studio',
      'Progress Tracking',
      'Mentor Connect',
      'Documentation Agent',
    ];
    expectedNodes.forEach((lbl) => {
      expect(screen.getByRole('button', { name: `Inspect ${lbl}` })).toBeInTheDocument();
    });

    // Click-to-focus updates single description card
    fireEvent.click(screen.getByRole('button', { name: 'Inspect Intelligent Project Planning' }));
    await waitFor(() => {
      expect(screen.getByText(/Turn Ideas Into Reality/i)).toBeInTheDocument();
      expect(screen.getByText(/Evaluate feasibility, define your scope and choose the right technologies\./i)).toBeInTheDocument();
    });

    // Click-to-focus 5-stage journey: Discover -> Evaluate -> Plan -> Build -> Achieve
    for (const stage of ['Discover', 'Evaluate', 'Plan', 'Build', 'Achieve']) {
      expect(screen.getByRole('button', { name: new RegExp(`^${stage}`, 'i') })).toBeInTheDocument();
    }
    fireEvent.click(screen.getByRole('button', { name: /^Achieve/i }));
    await waitFor(() => {
      expect(screen.getByTestId('journey-stage-detail')).toHaveTextContent(
        /Generate academic reports, collaborate with faculty and complete your project\./i
      );
    });
  });

  it('updates compact role-based intro smoothly across Student, Faculty, and Administrator', async () => {
    const { rerender } = renderWithTheme(<AuthUniverseStage activeRole="student" />);
    expect(screen.getByTestId('role-intro-banner')).toHaveTextContent(/Learn, Build and Achieve\./i);

    rerender(
      <ThemeProvider>
        <AuthUniverseStage activeRole="faculty" />
      </ThemeProvider>
    );
    await waitFor(() => {
      expect(screen.getByTestId('role-intro-banner')).toHaveTextContent(/Guide, Monitor and Inspire\./i);
    });

    rerender(
      <ThemeProvider>
        <AuthUniverseStage activeRole="admin" />
      </ThemeProvider>
    );
    await waitFor(() => {
      expect(screen.getByTestId('role-intro-banner')).toHaveTextContent(/Manage, Coordinate and Empower\./i);
    });
  });

  it('switches between Sign In and Create Account with role cards and invite requirement', async () => {
    renderWithTheme(<LoginPage />);
    expect(screen.getByRole('button', { name: /Sign In to AETHERIS/i })).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: 'Create Account' }));
    await waitFor(() => {
      expect(screen.getByText('Select Your Role *')).toBeInTheDocument();
    });
    expect(screen.getByText('Open Signup')).toBeInTheDocument();
    expect(screen.getAllByText('Invite Required').length).toBe(2);

    fireEvent.click(screen.getByText('Faculty / Mentor'));
    expect(screen.getByLabelText(/Administrator Invitation/i)).toBeInTheDocument();
    await waitFor(() => {
      expect(screen.getByTestId('role-intro-banner')).toHaveTextContent(/Guide, Monitor and Inspire\./i);
    });
  });
});

describe('Traditional Hamburger Navigation Drawer & TopNavigation', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it('keeps drawer hidden by default and closes on workspace select, backdrop click, close button, and Escape', async () => {
    const setStudentView = vi.fn();
    const onClose = vi.fn();
    mockUseApp.mockReturnValue({
      role: 'student',
      activeStudentView: 'dashboard',
      setActiveStudentView: setStudentView,
      activeMentorView: 'summaries',
      setActiveMentorView: vi.fn(),
      activeAdminView: 'matrix',
      setActiveAdminView: vi.fn(),
      tasks: [{ id: 't1' }],
      milestones: [{ id: 'm1' }],
      documents: [{ id: 'd1' }],
      dashboardSummary: null,
    });

    const { rerender } = renderWithTheme(<AppSidebar isOpen={false} onClose={onClose} />);
    expect(screen.queryByTestId('navigation-drawer')).not.toBeInTheDocument();

    rerender(
      <ThemeProvider>
        <AppSidebar isOpen={true} onClose={onClose} />
      </ThemeProvider>
    );
    expect(screen.getByTestId('navigation-drawer')).toBeInTheDocument();
    expect(screen.getByText('AI Planning Agents')).toBeInTheDocument();

    // Selecting a workspace navigates and closes drawer
    fireEvent.click(screen.getByRole('button', { name: /Mentor Connect/i }));
    expect(setStudentView).toHaveBeenCalledWith('mentor_connect');
    expect(onClose).toHaveBeenCalledTimes(1);

    // Backdrop click closes drawer
    fireEvent.click(screen.getByTestId('navigation-drawer-backdrop'));
    expect(onClose).toHaveBeenCalledTimes(2);

    // Accessible close button closes drawer
    fireEvent.click(screen.getByTestId('navigation-drawer-close'));
    expect(onClose).toHaveBeenCalledTimes(3);

    // Escape key closes drawer
    fireEvent.keyDown(window, { key: 'Escape' });
    expect(onClose).toHaveBeenCalledTimes(4);
  });

  it('renders role-specific navigation for Faculty and Administrator inside drawer', () => {
    mockUseApp.mockReturnValue({
      role: 'faculty',
      activeStudentView: 'dashboard',
      setActiveStudentView: vi.fn(),
      activeMentorView: 'summaries',
      setActiveMentorView: vi.fn(),
      activeAdminView: 'matrix',
      setActiveAdminView: vi.fn(),
      tasks: [],
      milestones: [],
      documents: [],
      dashboardSummary: null,
    });
    const { rerender } = renderWithTheme(<AppSidebar isOpen={true} onClose={vi.fn()} />);
    expect(screen.getByText('Automated Mentor Summaries')).toBeInTheDocument();
    expect(screen.getByText('Multi-Team Health Grid')).toBeInTheDocument();
    expect(screen.getByText('Milestone Approval Center')).toBeInTheDocument();
    expect(screen.getByText('Mentor Connect')).toBeInTheDocument();

    mockUseApp.mockReturnValue({
      role: 'admin',
      activeStudentView: 'dashboard',
      setActiveStudentView: vi.fn(),
      activeMentorView: 'summaries',
      setActiveMentorView: vi.fn(),
      activeAdminView: 'matrix',
      setActiveAdminView: vi.fn(),
      tasks: [],
      milestones: [],
      documents: [],
      dashboardSummary: null,
    });
    rerender(
      <ThemeProvider>
        <AppSidebar isOpen={true} onClose={vi.fn()} />
      </ThemeProvider>
    );
    expect(screen.getByText('RBAC Matrix')).toBeInTheDocument();
    expect(screen.getByText('Faculty Assignments')).toBeInTheDocument();
    expect(screen.getByText('Platform Analytics')).toBeInTheDocument();
  });

  it('renders hamburger trigger, AETHERIS branding, active title, theme toggle, and no AI Copilot button', () => {
    const onToggleNav = vi.fn();
    mockUseApp.mockReturnValue({
      role: 'student',
      currentUser: { name: 'Alice', badge: 'Student' },
      notifications: [],
      setCommandPaletteOpen: vi.fn(),
      activeStudentView: 'progress_tracker',
      activeMentorView: 'summaries',
      activeAdminView: 'matrix',
    });

    renderWithTheme(<TopNavigation isNavOpen={false} onToggleNav={onToggleNav} />);
    const menuBtn = screen.getByTestId('hamburger-menu-button');
    expect(menuBtn).toHaveAttribute('aria-expanded', 'false');
    fireEvent.click(menuBtn);
    expect(onToggleNav).toHaveBeenCalledTimes(1);

    expect(screen.getByText('AETHERIS')).toBeInTheDocument();
    expect(screen.getByTestId('topbar-page-title')).toHaveTextContent('Progress Tracker');
    expect(screen.queryByText(/AI Copilot/i)).not.toBeInTheDocument();
    expect(screen.getByTestId('theme-toggle')).toBeInTheDocument();
  });
});

describe('Duplicate Navigation Removal & Admin Data Integrity', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it('removes duplicate primary tabs from AdminDashboard and shows live MongoDB counts (no hardcoded 142/38)', async () => {
    mockFacultyApi.getAdminStudents.mockResolvedValue({ success: true, data: { students: [{ id: 's1' }, { id: 's2' }] } });
    mockFacultyApi.getAdminFacultyMembers.mockResolvedValue({ success: true, data: { faculty_members: [{ id: 'f1' }] } });
    mockFacultyApi.getAdminTeamsProjects.mockResolvedValue({ success: true, data: { projects: [{ id: 'p1' }, { id: 'p2' }, { id: 'p3' }] } });
    mockUseApp.mockReturnValue({ activeAdminView: 'matrix' });

    renderWithTheme(<AdminDashboard />);
    // No duplicate horizontal tab buttons
    expect(screen.queryByRole('button', { name: /RBAC Permission Matrix/i })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /^Faculty Assignments$/i })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /^Platform Analytics$/i })).not.toBeInTheDocument();

    await waitFor(() => {
      expect(screen.getAllByText('Connected').length).toBeGreaterThanOrEqual(1);
      expect(screen.getByText('2 live')).toBeInTheDocument();
      expect(screen.getByText('1 live')).toBeInTheDocument();
      expect(screen.getByText('Count restricted')).toBeInTheDocument();
    });
    expect(screen.queryByText('142')).not.toBeInTheDocument();
    expect(screen.queryByText('38')).not.toBeInTheDocument();
  });

  it('removes duplicate primary tabs from MentorDashboard while keeping internal Priority Filter on teams view', async () => {
    mockFacultyApi.getMyAssignments.mockResolvedValue({ success: true, data: { counts: { students: 1, teams: 0, projects: 1 } } });
    mockFacultyApi.getSummaries.mockResolvedValue({ success: true, data: { teams: [], students: [], overview_cards: {}, teams_requiring_attention: [] } });
    mockUseApp.mockReturnValue({
      activeMentorView: 'teams',
      setActiveMentorView: vi.fn(),
      milestones: [],
    });

    renderWithTheme(<MentorDashboard />);
    // Wait for initial async cohort probe to settle so no act() warnings occur
    await waitFor(() => {
      expect(screen.getByText(/No matching assigned teams or projects/i)).toBeInTheDocument();
    });
    // Horizontal primary tab bar removed (primary navigation lives in Hamburger Drawer)
    expect(screen.queryByRole('button', { name: /^Automated Mentor Summaries$/i })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /^Mentor Connect$/i })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /^Multi-Team Health/i })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /^Milestone Approvals$/i })).not.toBeInTheDocument();
    // Internal priority filter controls remain intact
    expect(screen.getByRole('button', { name: 'All Assigned' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'High Priority' })).toBeInTheDocument();
  });

  it('removes fake AiDrawer and client-side RBAC switch entries from CommandPalette', () => {
    mockUseApp.mockReturnValue({
      role: 'student',
      commandPaletteOpen: true,
      setCommandPaletteOpen: vi.fn(),
      tasks: [],
      documents: [],
      setActiveStudentView: vi.fn(),
      setActiveMentorView: vi.fn(),
      setActiveAdminView: vi.fn(),
      setSelectedDocument: vi.fn(),
      setCreateTaskModalOpen: vi.fn(),
    });

    renderWithTheme(<CommandPalette />);
    expect(screen.queryByText(/Hardware Risk & Thermal Scan/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/Switch to Department Admin View/i)).not.toBeInTheDocument();
    expect(screen.getByText(/Mentor Connect/i)).toBeInTheDocument();
  });

  it('updates FloatingMentorLauncher reactively and preserves Bento StudentDashboard metrics', () => {
    mockUseApp.mockReturnValue({
      role: 'student',
      authUser: { id: 's1', role: 'student', onboardingRequired: false, onboardingCompleted: true },
      activeStudentView: 'dashboard',
      setActiveStudentView: vi.fn(),
      mentorStudioOpen: false,
      setMentorStudioOpen: vi.fn(),
      mentorStudioMinimized: false,
      setMentorStudioMinimized: vi.fn(),
    });
    const { unmount } = renderWithTheme(<FloatingMentorLauncher />);
    act(() => {
      window.dispatchEvent(new CustomEvent('aetheris:assistant-state', { detail: { state: 'processing' } }));
    });
    expect(screen.getByTestId('floating-mentor-launcher').getAttribute('data-assistant-state')).toBe('processing');
    unmount();

    mockUseApp.mockReturnValue({
      currentUser: { name: 'Alice', email: 'alice@edu.test' },
      studentProfile: { name: 'Alice', email: 'alice@edu.test', skills: ['Python'] },
      project: { id: 'p1', code: 'PRJ-1', title: 'Smart Grid AI', domain: 'Energy AI', durationWeeks: 12 },
      studentProjects: [{ project_id: 'p1', project_title: 'Smart Grid AI' }],
      switchProject: vi.fn(),
      projectBlueprint: { feasibility: { score: 3.6, verdict: 'not_feasible' }, scope: null },
      activeWorkflow: { workflow_status: 'paused_not_feasible' },
      tasks: [],
      milestones: [],
      documents: [],
      dashboardSummary: {
        overall_completion_pct: 71.4,
        task_counts: { total: 7, pending: 2, in_progress: 0, completed: 5, completion_pct: 71.4 },
        milestone_stats: { total: 5, completed: 3, completion_pct: 60, avg_progress: 67, progress: 67 },
      },
      progressOverview: {
        project_id: 'p1',
        overall_completion_pct: 71.4,
        task_stats: { total: 7, pending: 2, in_progress: 0, completed: 5, overdue: 0, completion_pct: 71.4 },
        milestone_stats: { total: 5, completed: 3, completion_pct: 60 },
        health: { score: 98, band: 'Healthy', status: 'On Track' },
      },
      taskActivityLogs: [],
      activeStudentView: 'dashboard',
      setActiveStudentView: vi.fn(),
      setCreateTaskModalOpen: vi.fn(),
      setSelectedDocument: vi.fn(),
    });
    renderWithTheme(<StudentDashboard />);
    expect(screen.getByText('71.4%')).toBeInTheDocument();
    expect(screen.getByText('67%')).toBeInTheDocument();
    expect(screen.getByText(/98\/100/)).toBeInTheDocument();
  });
});
