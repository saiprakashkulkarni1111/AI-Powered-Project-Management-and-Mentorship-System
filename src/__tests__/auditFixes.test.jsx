import React from 'react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { MentorConnectWorkspace } from '../components/common/MentorConnectWorkspace';
import { StudentDashboard } from '../components/student/StudentDashboard';
import { ProgressTrackingWorkspace } from '../components/student/ProgressTrackingWorkspace';

const { mockUseApp, mockMcApi, mockProgressApi } = vi.hoisted(() => ({
  mockUseApp: vi.fn(),
  mockMcApi: {
    listConversations: vi.fn(),
    getOrCreateConversation: vi.fn(),
    getMessages: vi.fn(),
    sendMessage: vi.fn(),
    markRead: vi.fn(),
    uploadAttachments: vi.fn(),
    getDocumentDownloadUrl: (id) => `/api/v1/mentor-connect/documents/${id}/download`,
    getDocumentPreviewUrl: (id) => `/api/v1/mentor-connect/documents/${id}/preview`,
    fetchDocumentPreviewBlob: vi.fn(),
    submitReview: vi.fn(),
    getReviewHistory: vi.fn(),
    getProjectItems: vi.fn(),
    listReminders: vi.fn(),
    createReminder: vi.fn(),
    acknowledgeReminder: vi.fn(),
    listNotifications: vi.fn(),
    markNotificationRead: vi.fn(),
  },
  mockProgressApi: {
    getOverview: vi.fn(),
    evaluate: vi.fn(),
  },
}));

vi.mock('../context/AppContext', () => ({
  useApp: () => mockUseApp(),
}));

vi.mock('../services/api', () => ({
  mentorConnectApi: mockMcApi,
  progressAgentApi: mockProgressApi,
}));

vi.mock('../components/student/AiTokenUsagePanel', () => ({
  AiTokenUsagePanel: () => <div data-testid="mock-token-usage" />,
}));

describe('Issue 1: MentorConnectWorkspace authenticated Blob PDF preview', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    window.HTMLElement.prototype.scrollIntoView = vi.fn();
    globalThis.URL.createObjectURL = vi.fn(() => 'blob:http://localhost/fake-pdf-123');
    globalThis.URL.revokeObjectURL = vi.fn();

    mockMcApi.listConversations.mockResolvedValue({
      success: true,
      data: {
        conversations: [
          {
            conversation_id: 'conv_pdf',
            project_id: 'proj_1',
            project_title: 'Smart Grid Capstone',
            student_id: 'stu_1',
            student_name: 'Alice',
            faculty_id: 'fac_1',
            faculty_name: 'Dr. Alpha',
            unread_count: 0,
            is_active_assignment: true,
          },
        ],
        available_targets: [],
        poll_interval_ms: 60000,
      },
    });
    mockMcApi.getMessages.mockResolvedValue({
      success: true,
      data: {
        conversation: {
          conversation_id: 'conv_pdf',
          project_id: 'proj_1',
          project_title: 'Smart Grid Capstone',
          student_id: 'stu_1',
          student_name: 'Alice',
          faculty_id: 'fac_1',
          faculty_name: 'Dr. Alpha',
          unread_count: 0,
          is_active_assignment: true,
        },
        messages: [
          {
            message_id: 'm_pdf',
            seq: 1,
            sender_id: 'stu_1',
            sender_name: 'Alice',
            sender_role: 'student',
            message_type: 'attachment',
            body: 'Attached PDF and TXT',
            attachments: [
              {
                document_id: 'doc_pdf',
                original_filename: 'report.pdf',
                extension: '.pdf',
                file_size: 4096,
                version: 1,
                review_status: 'submitted',
                can_preview: true,
              },
              {
                document_id: 'doc_txt',
                original_filename: 'notes.txt',
                extension: '.txt',
                file_size: 512,
                version: 1,
                review_status: 'submitted',
                can_preview: true,
              },
            ],
            created_at: '2026-12-24T10:00:00Z',
          },
        ],
        has_more: false,
        last_seq: 1,
      },
    });
    mockMcApi.fetchDocumentPreviewBlob.mockResolvedValue({
      blob: new Blob(['%PDF-1.4'], { type: 'application/pdf' }),
      mimeType: 'application/pdf',
      filename: 'report.pdf',
    });
  });

  it('loads PDF via authenticated Blob URL without iframe sandbox and revokes on close (student & faculty)', async () => {
    for (const role of ['student', 'faculty']) {
      mockUseApp.mockReturnValue({
        authUser: { id: role === 'student' ? 'stu_1' : 'fac_1', role },
        role,
      });

      const { unmount } = render(<MentorConnectWorkspace roleOverride={role} />);
      await waitFor(() => expect(screen.getByText('report.pdf')).toBeInTheDocument());

      const previewButtons = screen.getAllByRole('button', { name: /Preview/i });
      fireEvent.click(previewButtons[0]);

      await waitFor(() => {
        const iframe = screen.getByTitle('report.pdf');
        expect(iframe).toHaveAttribute('src', 'blob:http://localhost/fake-pdf-123');
        expect(iframe).not.toHaveAttribute('sandbox');
        expect(screen.getByText('Open in New Tab')).toBeInTheDocument();
      });

      expect(mockMcApi.fetchDocumentPreviewBlob).toHaveBeenCalledWith('doc_pdf');

      fireEvent.click(screen.getByLabelText('Close preview'));
      await waitFor(() => {
        expect(globalThis.URL.revokeObjectURL).toHaveBeenCalledWith('blob:http://localhost/fake-pdf-123');
      });
      unmount();
    }
  });

  it('keeps sandbox="" on non-PDF text previews and surfaces authorization errors', async () => {
    mockUseApp.mockReturnValue({
      authUser: { id: 'stu_1', role: 'student' },
      role: 'student',
    });
    mockMcApi.fetchDocumentPreviewBlob
      .mockResolvedValueOnce({
        blob: new Blob(['hello notes'], { type: 'text/plain' }),
        mimeType: 'text/plain',
        filename: 'notes.txt',
      })
      .mockRejectedValueOnce(new Error('Access denied: project reassigned.'));

    render(<MentorConnectWorkspace roleOverride="student" />);
    await waitFor(() => expect(screen.getByText('notes.txt')).toBeInTheDocument());

    const previewButtons = screen.getAllByRole('button', { name: /Preview/i });
    fireEvent.click(previewButtons[1]);

    await waitFor(() => {
      const iframe = screen.getByTitle('notes.txt');
      expect(iframe).toHaveAttribute('sandbox', '');
    });
    fireEvent.click(screen.getByLabelText('Close preview'));

    fireEvent.click(previewButtons[0]);
    await waitFor(() => {
      expect(screen.getByText(/Access denied: project reassigned/i)).toBeInTheDocument();
    });
  });
});

describe('Issues 2 & 3: StudentDashboard progress consistency and feasibility/pipeline colors', () => {
  it('shows canonical 71.4% task progress, distinct 60% milestones, and rose/coral colors for Not Feasible', () => {
    mockUseApp.mockReturnValue({
      currentUser: { name: 'Alice', email: 'alice@edu.test' },
      studentProfile: { name: 'Alice', email: 'alice@edu.test', skills: ['Python'] },
      project: { id: 'proj_1', code: 'PRJ-1', title: 'Test Project', domain: 'AI', durationWeeks: 12 },
      studentProjects: [{ project_id: 'proj_1', project_title: 'Test Project' }],
      switchProject: vi.fn(),
      projectBlueprint: {
        feasibility: { score: 3.6, verdict: 'not_feasible' },
        scope: null,
      },
      activeWorkflow: { workflow_status: 'paused_not_feasible' },
      tasks: [],
      milestones: [],
      documents: [],
      generatedReports: [],
      dashboardSummary: {
        overall_completion_pct: 71.4,
        task_counts: { total: 7, pending: 2, in_progress: 0, completed: 5, completion_pct: 71.4 },
        milestone_stats: { total: 5, completed: 3, completion_pct: 60.0, avg_progress: 67, progress: 67 },
      },
      progressOverview: {
        project_id: 'proj_1',
        overall_completion_pct: 71.4,
        task_stats: { total: 7, pending: 2, in_progress: 0, completed: 5, completion_pct: 71.4 },
        milestone_stats: { total: 5, completed: 3, completion_pct: 60.0 },
        health: { score: 98, band: 'Healthy', status: 'On Track' },
      },
      taskActivityLogs: [],
      activeStudentView: 'dashboard',
      setActiveStudentView: vi.fn(),
      setCreateTaskModalOpen: vi.fn(),
      setSelectedDocument: vi.fn(),
    });

    render(<StudentDashboard />);

    // Issue 2: Canonical 71.4% matches Progress Tracker; 60% milestone completion and 67% phase avg clearly separated
    expect(screen.getByText('71.4%')).toBeInTheDocument();
    expect(screen.getAllByText(/3\/5 \(60%\)|3 \/ 5 \(60%\)/).length).toBeGreaterThanOrEqual(1);
    expect(screen.getByText('67%')).toBeInTheDocument();
    expect(screen.getByText(/98\/100/)).toBeInTheDocument();

    // Issue 3: Not Feasible score MUST be rose/red (never green emerald) and pipeline badge coral
    const feasText = screen.getByText(/3\.6\/10/i);
    expect(feasText.className).toContain('text-[#F43F5E]');
    expect(feasText.className).not.toContain('text-emerald-400');

    const pipeBadge = screen.getByText(/Pipeline: PAUSED NOT FEASIBLE/i);
    expect(pipeBadge.className).toContain('text-[#FF2E93]');
  });
});

describe('Issue 4: ProgressTrackingWorkspace insufficient-data forecast state', () => {
  it('displays Insufficient Data badge, target deadline, and observation window instead of 1-day forecast', async () => {
    const overview = {
      project_id: 'proj_1',
      overall_completion_pct: 71.4,
      task_stats: { total: 7, completed: 5, pending: 2, in_progress: 0, blocked: 0, overdue: 0 },
      milestone_stats: { total: 5, completed: 3, delayed: 0, completion_pct: 60.0 },
      health: { score: 98, band: 'Healthy', status: 'On Track', score_breakdown: [] },
      planned_vs_actual: { planned_completion_pct: 1.2, variance_pct: 70.2 },
      forecast: {
        available: false,
        insufficient_data: true,
        is_preliminary: true,
        confidence: 'insufficient',
        confirmed_deadline: '2027-03-16',
        observed_elapsed_days: 1,
        min_observation_days: 7,
        remaining_tasks: 2,
        remaining_milestones: 2,
        reason: 'Insufficient observation window: only 1 elapsed day(s) recorded for an 84-day (12-week) project.',
      },
      visualizations: {},
      team_workload: { has_team_profiles: false, members: [] },
      dependency_intelligence: {},
      recommendations: [],
      blockers: [],
      timeline_adjustments: [],
      activity_feed: [],
      progress_reports: [],
      tasks: [],
      milestones: [],
    };
    mockProgressApi.getOverview.mockResolvedValue({ success: true, data: overview });
    mockUseApp.mockReturnValue({
      project: { id: 'proj_1', title: 'Test Project' },
      progressOverview: overview,
      refreshDashboardSummary: vi.fn(),
      setActiveStudentView: vi.fn(),
    });

    render(<ProgressTrackingWorkspace />);
    await waitFor(() => {
      expect(screen.getByText('Insufficient Data')).toBeInTheDocument();
      expect(screen.getByText('2027-03-16')).toBeInTheDocument();
      expect(screen.getByText('1d / 7d min')).toBeInTheDocument();
      expect(screen.getByText(/Insufficient History for Reliable Forecast/i)).toBeInTheDocument();
      expect(screen.getByText(/5 of 7 Tasks Done \(71\.4%\)/i)).toBeInTheDocument();
    });
  });
});
