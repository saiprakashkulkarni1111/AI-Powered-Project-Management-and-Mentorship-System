import React from 'react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { ThemeProvider } from '../context/ThemeContext';
import App from '../App';

const { mockApi } = vi.hoisted(() => ({
  mockApi: {
    getCurrentUser: vi.fn(),
    login: vi.fn(),
    register: vi.fn(),
    logout: vi.fn(),
    getStudentProjects: vi.fn(),
    getStudentLatestFeasibility: vi.fn(),
    getNotifications: vi.fn(),
  },
}));

vi.mock('../services/api', () => ({
  api: mockApi,
  documentationApi: {
    listByProject: vi.fn().mockResolvedValue({ success: true, data: [] }),
    getTokenUsage: vi.fn().mockResolvedValue({ success: true, data: null }),
  },
  progressAgentApi: {
    getOverview: vi.fn().mockResolvedValue({ success: true, data: null }),
  },
  facultyMentorApi: {
    getMyAssignments: vi.fn().mockResolvedValue({ success: true, data: { counts: { students: 0, teams: 0, projects: 0 } } }),
    getSummaries: vi.fn().mockResolvedValue({ success: true, data: { teams: [], students: [], overview_cards: {}, teams_requiring_attention: [] } }),
    getAdminStudents: vi.fn().mockResolvedValue({ success: true, data: { students: [] } }),
    getAdminFacultyMembers: vi.fn().mockResolvedValue({ success: true, data: { faculty_members: [] } }),
    getAdminTeamsProjects: vi.fn().mockResolvedValue({ success: true, data: { projects: [] } }),
  },
  mentorConnectApi: {
    listConversations: vi.fn().mockResolvedValue({ success: true, data: { conversations: [], available_targets: [] } }),
    getMessages: vi.fn(),
  },
  mapScopeDocument: (d) => d,
}));

vi.mock('../components/student/MentorWorkspace', () => ({
  MentorWorkspace: () => <div data-testid="mock-mentor-ws">Mentor Studio</div>,
}));

vi.mock('../components/student/StudentDashboard', () => ({
  StudentDashboard: () => <div data-testid="mock-student-dashboard">Student Workspace Dashboard</div>,
}));

vi.mock('../components/mentor/MentorDashboard', () => ({
  MentorDashboard: () => <div data-testid="mock-mentor-dashboard">Faculty Dashboard</div>,
}));

vi.mock('../components/admin/AdminDashboard', () => ({
  AdminDashboard: () => <div data-testid="mock-admin-dashboard">Admin Dashboard</div>,
}));

function renderAppAt(path = '/') {
  window.history.replaceState({}, '', path);
  return render(
    <ThemeProvider>
      <App />
    </ThemeProvider>
  );
}

describe('Public Website Restructuring & Protected Routing', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    window.localStorage.clear();
    Element.prototype.scrollIntoView = vi.fn();
    window.scrollTo = vi.fn();
    mockApi.getCurrentUser.mockResolvedValue({ authenticated: false, user: null });
    mockApi.getStudentProjects.mockResolvedValue({ success: true, data: [] });
    mockApi.getStudentLatestFeasibility.mockResolvedValue({ success: false, data: null });
    mockApi.getNotifications.mockResolvedValue({ success: true, notifications: [] });
  });

  it('loads Home page by default at / with branding, 6 capabilities, interactive journey, and public navbar', async () => {
    renderAppAt('/');

    await waitFor(() => {
      expect(screen.getByTestId('public-navbar')).toBeInTheDocument();
    });

    expect(screen.getAllByText('AETHERIS').length).toBeGreaterThanOrEqual(1);
    expect(screen.getByText(/From your first idea to your final achievement\./i)).toBeInTheDocument();
    expect(screen.getByRole('heading', { level: 3, name: /Skill Assessment/i })).toBeInTheDocument();
    expect(screen.getByRole('heading', { level: 3, name: /Intelligent Project Planning/i })).toBeInTheDocument();
    expect(screen.getByRole('heading', { level: 3, name: /AI Mentor Studio/i })).toBeInTheDocument();
    expect(screen.getByRole('heading', { level: 3, name: /Progress Tracking and Risk Assessment/i })).toBeInTheDocument();
    expect(screen.getByRole('heading', { level: 3, name: /Mentor Connect/i })).toBeInTheDocument();
    expect(screen.getByRole('heading', { level: 3, name: /Documentation Agent/i })).toBeInTheDocument();

    // Interactive academic journey updates detail text on click
    fireEvent.click(screen.getByRole('button', { name: /05\s*Achieve/i }));
    await waitFor(() => {
      expect(screen.getByTestId('home-journey-detail')).toHaveTextContent(/Generate academic reports/i);
    });

    // No Forgot Password link on Home
    expect(screen.queryByText(/Forgot Password/i)).not.toBeInTheDocument();
  });

  it('navigates cleanly between Home, Login (/login), and Get Started (/get-started)', async () => {
    renderAppAt('/');
    await waitFor(() => expect(screen.getByTestId('public-navbar')).toBeInTheDocument());

    const nav = screen.getByRole('navigation', { name: 'Public navigation' });
    const loginLink = nav.querySelector('a[href="/login"]');
    const getStartedLink = nav.querySelector('a[href="/get-started"]');
    const homeLink = nav.querySelector('a[href="/"]');

    expect(loginLink).toBeTruthy();
    expect(getStartedLink).toBeTruthy();
    expect(homeLink).toBeTruthy();

    fireEvent.click(loginLink);
    await waitFor(() => {
      expect(window.location.pathname).toBe('/login');
      expect(screen.getByRole('button', { name: /Sign In to AETHERIS/i })).toBeInTheDocument();
    });
    expect(screen.queryByText(/Forgot Password/i)).not.toBeInTheDocument();

    const loginNav = screen.getByRole('navigation', { name: 'Public navigation' });
    fireEvent.click(loginNav.querySelector('a[href="/get-started"]'));
    await waitFor(() => {
      expect(window.location.pathname).toBe('/get-started');
      expect(screen.getByText('Select Your Role *')).toBeInTheDocument();
    });

    // Privileged role invite restriction preserved
    fireEvent.click(screen.getByText('Administrator'));
    expect(screen.getByLabelText(/Administrator Invitation/i)).toBeInTheDocument();

    const registerNav = screen.getByRole('navigation', { name: 'Public navigation' });
    fireEvent.click(registerNav.querySelector('a[href="/"]'));
    await waitFor(() => {
      expect(window.location.pathname).toBe('/');
      expect(screen.getByTestId('home-journey-detail')).toBeInTheDocument();
    });
  });

  it('redirects unauthenticated users from protected /workspace route to /login', async () => {
    renderAppAt('/workspace');

    await waitFor(() => {
      expect(window.location.pathname).toBe('/login');
      expect(screen.getByRole('button', { name: /Sign In to AETHERIS/i })).toBeInTheDocument();
    });
  });

  it('redirects authenticated users away from /login and /get-started while preserving session on /', async () => {
    mockApi.getCurrentUser.mockResolvedValue({
      authenticated: true,
      user: {
        id: 'stu_1',
        student_id: 'stu_1',
        name: 'Alice Student',
        email: 'alice@uni.edu',
        role: 'student',
        onboarding_required: false,
        onboarding_completed: true,
      },
    });

    renderAppAt('/login');

    await waitFor(() => {
      expect(window.location.pathname).toBe('/workspace');
      expect(screen.getByTestId('mock-student-dashboard')).toBeInTheDocument();
    });

    // Hamburger navigation remains present in authenticated workspace
    expect(screen.getByTestId('hamburger-menu-button')).toBeInTheDocument();
  });

  it('preserves authenticated session when visiting Home (/) and shows Workspace CTA', async () => {
    mockApi.getCurrentUser.mockResolvedValue({
      authenticated: true,
      user: {
        id: 'stu_2',
        student_id: 'stu_2',
        name: 'Bob Student',
        email: 'bob@uni.edu',
        role: 'student',
        onboarding_required: false,
        onboarding_completed: true,
      },
    });

    renderAppAt('/');

    await waitFor(() => {
      expect(screen.getByTestId('public-navbar')).toBeInTheDocument();
      expect(screen.getByRole('link', { name: /Open Workspace/i })).toBeInTheDocument();
    });

    // Clicking Open Workspace enters dashboard without re-authenticating
    fireEvent.click(screen.getByRole('link', { name: /Open Workspace/i }));
    await waitFor(() => {
      expect(window.location.pathname).toBe('/workspace');
      expect(screen.getByTestId('mock-student-dashboard')).toBeInTheDocument();
    });
  });

  it('routes newly registered students straight into mandatory onboarding wizard', async () => {
    mockApi.getCurrentUser.mockResolvedValue({
      authenticated: true,
      user: {
        id: 'stu_new',
        student_id: 'stu_new',
        name: 'New Student',
        email: 'new@uni.edu',
        role: 'student',
        onboarding_required: true,
        onboarding_completed: false,
        onboarding_status: 'pending_tech_selection',
      },
    });

    renderAppAt('/get-started');

    await waitFor(() => {
      expect(window.location.pathname).toBe('/onboarding');
    });
  });
});
