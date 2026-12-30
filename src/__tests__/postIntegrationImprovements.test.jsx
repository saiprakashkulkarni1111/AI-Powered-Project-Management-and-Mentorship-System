import React from 'react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, fireEvent } from '@testing-library/react';
import { FacultyKanbanBoard, normalizeTaskStatus } from '../components/mentor/FacultyKanbanBoard';
import { FloatingMentorLauncher } from '../components/student/FloatingMentorLauncher';
import { NotificationPopover } from '../components/common/NotificationPopover';
import { parseUtcDate, formatLocalDateTime, formatLocalShortDate } from '../utils/dateFormat';

const { mockUseApp } = vi.hoisted(() => ({
  mockUseApp: vi.fn(),
}));

vi.mock('../context/AppContext', () => ({
  useApp: () => mockUseApp(),
}));

vi.mock('../components/student/MentorWorkspace', () => ({
  MentorWorkspace: ({ compact, workspaceContext }) => (
    <div data-testid="mock-mentor-workspace">
      {compact ? 'compact' : 'full'}:{workspaceContext || 'none'}
    </div>
  ),
}));

describe('dateFormat UTC-to-local helpers', () => {
  it('parses UTC ISO strings with and without trailing Z safely', () => {
    const d1 = parseUtcDate('2026-12-24T10:30:00Z');
    const d2 = parseUtcDate('2026-12-24T10:30:00');
    expect(d1).not.toBeNull();
    expect(d2).not.toBeNull();
    expect(d1.getTime()).toBe(d2.getTime());
    expect(formatLocalDateTime('invalid-date', 'Fallback')).toBe('Fallback');
    expect(formatLocalShortDate('2026-12-24')).toContain('2026');
  });
});

describe('FacultyKanbanBoard', () => {
  it('normalizes legacy statuses and renders separate Pending, In Progress, Completed columns with overdue badge', () => {
    expect(normalizeTaskStatus('todo')).toBe('Pending');
    expect(normalizeTaskStatus('ongoing')).toBe('In Progress');
    expect(normalizeTaskStatus('done')).toBe('Completed');

    const tasks = [
      { id: 't1', title: 'Draft Spec', status: 'Pending', due_date: '2020-01-01', is_overdue: true, days_overdue: 5 },
      { id: 't2', title: 'Setup Env', status: 'todo', due_date: '2099-01-01', is_overdue: false },
      { id: 't3', title: 'API Routes', status: 'in_progress', due_date: '2099-01-01', is_overdue: false },
      { id: 't4', title: 'Lit Review', status: 'done', completed_at: '2026-12-01T08:00:00Z', is_overdue: false },
    ];
    render(<FacultyKanbanBoard tasks={tasks} milestones={[]} />);
    expect(screen.getByTestId('faculty-kanban-col-pending')).toHaveTextContent('Draft Spec');
    expect(screen.getByTestId('faculty-kanban-col-pending')).toHaveTextContent('Setup Env');
    expect(screen.getByTestId('faculty-kanban-col-in-progress')).toHaveTextContent('API Routes');
    expect(screen.getByTestId('faculty-kanban-col-completed')).toHaveTextContent('Lit Review');
    expect(screen.getByText('Overdue')).toBeInTheDocument();
    expect(screen.getByText('Read-Only View')).toBeInTheDocument();
  });
});

describe('FloatingMentorLauncher', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it('hides during mandatory onboarding and on full Mentor Studio view', () => {
    mockUseApp.mockReturnValue({
      role: 'student',
      authUser: { id: 's1', role: 'student', onboardingRequired: true, onboardingCompleted: false },
      activeStudentView: 'dashboard',
      setActiveStudentView: vi.fn(),
      mentorStudioOpen: false,
      setMentorStudioOpen: vi.fn(),
      mentorStudioMinimized: false,
      setMentorStudioMinimized: vi.fn(),
    });
    const { rerender } = render(<FloatingMentorLauncher />);
    expect(screen.queryByTestId('floating-mentor-launcher')).not.toBeInTheDocument();

    mockUseApp.mockReturnValue({
      role: 'student',
      authUser: { id: 's1', role: 'student', onboardingRequired: false, onboardingCompleted: true },
      activeStudentView: 'mentor',
      setActiveStudentView: vi.fn(),
      mentorStudioOpen: false,
      setMentorStudioOpen: vi.fn(),
      mentorStudioMinimized: false,
      setMentorStudioMinimized: vi.fn(),
    });
    rerender(<FloatingMentorLauncher />);
    expect(screen.queryByTestId('floating-mentor-launcher')).not.toBeInTheDocument();
  });

  it('opens, minimizes, and expands into full Mentor Studio view preserving workspace context', () => {
    const setOpen = vi.fn();
    const setMin = vi.fn();
    const setView = vi.fn();
    mockUseApp.mockReturnValue({
      role: 'student',
      authUser: { id: 's1', role: 'student', onboardingRequired: false, onboardingCompleted: true },
      activeStudentView: 'kanban',
      setActiveStudentView: setView,
      mentorStudioOpen: false,
      setMentorStudioOpen: setOpen,
      mentorStudioMinimized: false,
      setMentorStudioMinimized: setMin,
    });
    const { rerender } = render(<FloatingMentorLauncher />);
    fireEvent.click(screen.getByTestId('floating-mentor-launcher'));
    expect(setOpen).toHaveBeenCalledWith(true);

    mockUseApp.mockReturnValue({
      role: 'student',
      authUser: { id: 's1', role: 'student', onboardingRequired: false, onboardingCompleted: true },
      activeStudentView: 'kanban',
      setActiveStudentView: setView,
      mentorStudioOpen: true,
      setMentorStudioOpen: setOpen,
      mentorStudioMinimized: false,
      setMentorStudioMinimized: setMin,
    });
    rerender(<FloatingMentorLauncher />);
    expect(screen.getByTestId('floating-mentor-drawer')).toBeInTheDocument();
    expect(screen.getByTestId('mock-mentor-workspace')).toHaveTextContent('compact:kanban');
    fireEvent.click(screen.getByLabelText('Minimize AETHERIS assistant'));
    expect(setMin).toHaveBeenCalledWith(true);
    fireEvent.click(screen.getByLabelText('Expand to full Mentor Studio'));
    expect(setView).toHaveBeenCalledWith('mentor');
  });
});

describe('NotificationPopover Mentor Connect navigation', () => {
  it('calls openNotificationTarget when a Mentor Connect notification is clicked', () => {
    const openTarget = vi.fn();
    const onClose = vi.fn();
    mockUseApp.mockReturnValue({
      notifications: [
        {
          id: 'n1',
          type: 'mentor_connect_message',
          title: 'New message from Alice regarding Smart Grid.',
          message: 'Please review my PDF.',
          unread: true,
          createdAt: '2026-12-24T10:00:00Z',
          metadata: { conversation_id: 'conv_1' },
        },
      ],
      markNotificationRead: vi.fn(),
      markAllNotificationsRead: vi.fn(),
      openNotificationTarget: openTarget,
    });
    render(<NotificationPopover isOpen onClose={onClose} />);
    fireEvent.click(screen.getByText('New message from Alice regarding Smart Grid.'));
    expect(openTarget).toHaveBeenCalledTimes(1);
    expect(onClose).toHaveBeenCalledTimes(1);
  });
});
