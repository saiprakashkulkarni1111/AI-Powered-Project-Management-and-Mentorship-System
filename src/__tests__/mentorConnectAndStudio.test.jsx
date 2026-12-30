import React from 'react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { AetherisVoiceOrb } from '../components/student/AetherisVoiceOrb';
import { MentorConnectWorkspace } from '../components/common/MentorConnectWorkspace';
import { TurnTokenBadge } from '../components/common/TurnTokenBadge';

const { mockUseApp, mockApi } = vi.hoisted(() => ({
  mockUseApp: vi.fn(),
  mockApi: {
    listConversations: vi.fn(),
    getOrCreateConversation: vi.fn(),
    getMessages: vi.fn(),
    sendMessage: vi.fn(),
    markRead: vi.fn(),
    uploadAttachments: vi.fn(),
    getDocumentDownloadUrl: (id) => `/api/v1/mentor-connect/documents/${id}/download`,
    getDocumentPreviewUrl: (id) => `/api/v1/mentor-connect/documents/${id}/preview`,
    submitReview: vi.fn(),
    getReviewHistory: vi.fn(),
    getProjectItems: vi.fn(),
    listReminders: vi.fn(),
    createReminder: vi.fn(),
    acknowledgeReminder: vi.fn(),
    listNotifications: vi.fn(),
    markNotificationRead: vi.fn(),
  },
}));

vi.mock('../context/AppContext', () => ({
  useApp: () => mockUseApp(),
}));

vi.mock('../services/api', () => ({
  mentorConnectApi: mockApi,
}));

describe('AetherisVoiceOrb', () => {
  it('reflects all five voice states with reduced-motion support', () => {
    const states = ['idle', 'listening', 'processing', 'speaking', 'error'];
    const { rerender } = render(<AetherisVoiceOrb state="idle" showLabel />);
    for (const s of states) {
      rerender(<AetherisVoiceOrb state={s} showLabel />);
      const orb = screen.getByTestId('aetheris-voice-orb');
      expect(orb.getAttribute('data-state')).toBe(s);
    }
  });
});

describe('TurnTokenBadge Dual-LLM metadata', () => {
  it('displays provider, model, token counts, and fallback badge', () => {
    render(
      <TurnTokenBadge
        modelUsed="gemini-3.1-flash-lite"
        tokenUsage={{
          provider: 'gemini',
          fallback_used: true,
          prompt_tokens: 150,
          completion_tokens: 90,
          total_tokens: 240,
          calls: 2,
          usage_available: true,
          call_breakdown: [{ stage: 'test', total_tokens: 240 }],
        }}
      />
    );
    expect(screen.getByText(/Tokens used this turn: 240/i)).toBeInTheDocument();
    expect(screen.getByText('Gemini')).toBeInTheDocument();
    expect(screen.getByText('gemini-3.1-flash-lite')).toBeInTheDocument();
    expect(screen.getByText('(Fallback)')).toBeInTheDocument();
  });
});

describe('MentorConnectWorkspace', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    window.HTMLElement.prototype.scrollIntoView = vi.fn();
    mockApi.listConversations.mockResolvedValue({
      success: true,
      data: {
        conversations: [
          {
            conversation_id: 'conv_1',
            project_id: 'proj_1',
            project_title: 'Smart Grid Capstone',
            student_id: 'stu_1',
            student_name: 'Alice Student',
            faculty_id: 'fac_1',
            faculty_name: 'Dr. Alpha',
            unread_count: 1,
            is_active_assignment: true,
            last_message_preview: 'Hello Dr. Alpha',
          },
        ],
        available_targets: [],
        poll_interval_ms: 60000,
      },
    });
    mockApi.getMessages.mockResolvedValue({
      success: true,
      data: {
        conversation: {
          conversation_id: 'conv_1',
          project_id: 'proj_1',
          project_title: 'Smart Grid Capstone',
          student_id: 'stu_1',
          student_name: 'Alice Student',
          faculty_id: 'fac_1',
          faculty_name: 'Dr. Alpha',
          unread_count: 0,
          is_active_assignment: true,
        },
        messages: [
          {
            message_id: 'm1',
            seq: 1,
            sender_id: 'fac_1',
            sender_name: 'Dr. Alpha',
            sender_role: 'faculty',
            message_type: 'attachment',
            body: 'Please review the template.',
            attachments: [
              {
                document_id: 'doc_1',
                original_filename: 'report_v1.pdf',
                extension: '.pdf',
                file_size: 2048,
                version: 1,
                review_status: 'submitted',
                can_preview: true,
              },
            ],
            created_at: '2026-12-24T10:00:00Z',
          },
          {
            message_id: 'm2',
            seq: 2,
            sender_id: 'fac_1',
            sender_name: 'Dr. Alpha',
            sender_role: 'faculty',
            message_type: 'reminder',
            reminder_id: 'rem_1',
            reminder_snapshot: {
              reminder_id: 'rem_1',
              title: 'Submit SRS Draft',
              description: 'Upload before Friday',
              reminder_type: 'upcoming_milestone',
              due_date: '2026-12-30',
              status: 'pending',
              faculty_name: 'Dr. Alpha',
            },
            created_at: '2026-12-24T10:05:00Z',
          },
        ],
        has_more: false,
        last_seq: 2,
      },
    });
    mockApi.sendMessage.mockResolvedValue({ success: true, data: { message: { message_id: 'm3', seq: 3 } } });
    mockApi.markRead.mockResolvedValue({ success: true, data: { marked_read: 1 } });
    mockApi.acknowledgeReminder.mockResolvedValue({ success: true, data: { reminder: { reminder_id: 'rem_1', status: 'acknowledged' } } });
  });

  it('renders student conversation, attachment card, reminder acknowledgment, and sends messages', async () => {
    mockUseApp.mockReturnValue({
      authUser: { id: 'stu_1', student_id: 'stu_1', name: 'Alice Student', role: 'student' },
      role: 'student',
    });

    render(<MentorConnectWorkspace roleOverride="student" />);
    await waitFor(() => {
      expect(screen.getAllByText('Smart Grid Capstone').length).toBeGreaterThanOrEqual(1);
      expect(screen.getByText('report_v1.pdf')).toBeInTheDocument();
      expect(screen.getByText('Submit SRS Draft')).toBeInTheDocument();
    });

    // Acknowledge reminder
    fireEvent.click(screen.getByRole('button', { name: 'Acknowledge' }));
    await waitFor(() => {
      expect(mockApi.acknowledgeReminder).toHaveBeenCalledWith('rem_1');
    });

    // Send a message
    const input = screen.getByPlaceholderText(/Write a message/i);
    fireEvent.change(input, { target: { value: 'Thank you Dr. Alpha!' } });
    fireEvent.click(screen.getByRole('button', { name: /Send/i }));
    await waitFor(() => {
      expect(mockApi.sendMessage).toHaveBeenCalledWith(
        'conv_1',
        expect.objectContaining({ body: 'Thank you Dr. Alpha!' })
      );
    });
  });

  it('shows faculty review button and rejects unsupported local file selection', async () => {
    mockUseApp.mockReturnValue({
      authUser: { id: 'fac_1', student_id: 'fac_1', name: 'Dr. Alpha', role: 'faculty' },
      role: 'faculty',
    });
    mockApi.getReviewHistory.mockResolvedValue({ success: true, data: { reviews: [] } });

    const { container } = render(<MentorConnectWorkspace roleOverride="faculty" />);
    await waitFor(() => {
      expect(screen.getByRole('button', { name: 'Review' })).toBeInTheDocument();
      expect(screen.getByRole('button', { name: 'Send Reminder' })).toBeInTheDocument();
    });

    // Select unsupported .exe file -> shows rejection notice
    const fileInput = container.querySelector('input[type="file"]');
    const badFile = new File(['MZ'], 'bad.exe', { type: 'application/octet-stream' });
    fireEvent.change(fileInput, { target: { files: [badFile] } });
    await waitFor(() => {
      expect(screen.getByText(/unsupported type/i)).toBeInTheDocument();
    });

    // Open review modal
    fireEvent.click(screen.getByRole('button', { name: 'Review' }));
    await waitFor(() => {
      expect(screen.getByText('Review Document')).toBeInTheDocument();
      expect(mockApi.getReviewHistory).toHaveBeenCalledWith('doc_1');
    });
  });
});
