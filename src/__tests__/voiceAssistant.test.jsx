import React from 'react';
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { render, screen, fireEvent, waitFor, act, renderHook } from '@testing-library/react';
import { markdownToSpeechText, chunkSpeechText } from '../utils/speechTextFormatter';
import { useSpeechRecognition, extensionForMimeType } from '../hooks/useSpeechRecognition';
import { useSpeechSynthesis } from '../hooks/useSpeechSynthesis';
import { getDynamicQuestionCount } from '../data/technologyCatalog';

class MockMediaRecorder {
  constructor(stream, options = {}) {
    this.stream = stream;
    this.mimeType = options.mimeType || 'audio/webm';
    this.state = 'inactive';
    this.ondataavailable = null;
    this.onerror = null;
    this.onstop = null;
    this.nextChunkSize = 128;
    MockMediaRecorder.instances.push(this);
  }
  start() {
    this.state = 'recording';
  }
  stop() {
    if (this.state === 'inactive') return;
    this.state = 'inactive';
    if (this.ondataavailable && this.nextChunkSize > 0) {
      const bytes = new Uint8Array(this.nextChunkSize);
      this.ondataavailable({ data: new Blob([bytes], { type: this.mimeType }) });
    }
    if (this.onstop) this.onstop();
  }
}
MockMediaRecorder.instances = [];
MockMediaRecorder.isTypeSupported = vi.fn((mime) => mime === 'audio/webm;codecs=opus' || mime === 'audio/webm');

function createMockStream() {
  const track = { stop: vi.fn() };
  return {
    track,
    getTracks: vi.fn(() => [track]),
  };
}

class MockSpeechSynthesisUtterance {
  constructor(text) {
    this.text = text;
    this.rate = 1;
    this.lang = '';
    this.voice = null;
    this.onend = null;
    this.onerror = null;
  }
}

function createMockSpeechSynthesis() {
  return {
    spoken: [],
    cancelled: 0,
    getVoices: vi.fn(() => [{ voiceURI: 'v1', name: 'Test Voice', lang: 'en-IN' }]),
    addEventListener: vi.fn(),
    removeEventListener: vi.fn(),
    speak: vi.fn(function (utt) {
      this.spoken.push(utt);
    }),
    cancel: vi.fn(function () {
      this.cancelled += 1;
    }),
  };
}

describe('Dynamic Question Count Schedule', () => {
  it('scales question count dynamically from 1 to 5 technologies and foundational mode', () => {
    expect(getDynamicQuestionCount(1)).toBe(10);
    expect(getDynamicQuestionCount(2)).toBe(12);
    expect(getDynamicQuestionCount(3)).toBe(15);
    expect(getDynamicQuestionCount(4)).toBe(20);
    expect(getDynamicQuestionCount(5)).toBe(25);
    expect(getDynamicQuestionCount(0, true)).toBe(10);
  });
});

describe('speechTextFormatter', () => {
  it('strips markdown formatting, code blocks, URLs, and token metadata', () => {
    const md = [
      '## Next Steps',
      'Check **this** guide at https://example.com/docs and run `npm test`.',
      '```python',
      'print("secret code")',
      '```',
      'Tokens used this turn: 230',
    ].join('\n');

    const clean = markdownToSpeechText(md);
    expect(clean).not.toContain('##');
    expect(clean).not.toContain('**');
    expect(clean).not.toContain('```');
    expect(clean).not.toContain('print("secret code")');
    expect(clean).not.toContain('https://example.com/docs');
    expect(clean).not.toContain('Tokens used this turn');
    expect(clean).toContain('Next Steps');
    expect(clean).toContain('code snippet in the chat');
    expect(clean).toContain('npm test');
  });

  it('splits long text into bounded sentence chunks', () => {
    const longText = Array(12).fill('This is a concise academic sentence about milestone progress.').join(' ');
    const chunks = chunkSpeechText(longText, 180);
    expect(chunks.length).toBeGreaterThan(2);
    for (const c of chunks) {
      expect(c.length).toBeLessThanOrEqual(180);
    }
  });
});

describe('useSpeechRecognition (MediaRecorder + Groq Whisper)', () => {
  let mockStream;
  let originalMediaDevices;

  beforeEach(() => {
    MockMediaRecorder.instances = [];
    MockMediaRecorder.isTypeSupported.mockImplementation((mime) => mime === 'audio/webm;codecs=opus' || mime === 'audio/webm');
    window.MediaRecorder = MockMediaRecorder;
    mockStream = createMockStream();
    originalMediaDevices = navigator.mediaDevices;
    Object.defineProperty(navigator, 'mediaDevices', {
      value: { getUserMedia: vi.fn().mockResolvedValue(mockStream) },
      configurable: true,
    });
    Object.defineProperty(window, 'isSecureContext', { value: true, configurable: true });
  });

  afterEach(() => {
    delete window.MediaRecorder;
    Object.defineProperty(navigator, 'mediaDevices', {
      value: originalMediaDevices,
      configurable: true,
    });
  });

  it('detects browsers without MediaRecorder cleanly', async () => {
    delete window.MediaRecorder;
    const { result } = renderHook(() => useSpeechRecognition());
    expect(result.current.isSupported).toBe(false);
    await act(async () => {
      const ok = await result.current.startListening();
      expect(ok).toBe(false);
    });
    expect(result.current.error).toMatch(/MediaRecorder|not supported/i);
  });

  it('records audio, transcribes via backend Whisper function, prevents overlaps, and maps MIME extensions', async () => {
    const onFinal = vi.fn();
    const transcribeFn = vi.fn().mockResolvedValue({
      success: true,
      data: { text: 'what is my progress', model: 'whisper-large-v3-turbo' },
    });

    expect(extensionForMimeType('audio/ogg;codecs=opus')).toBe('ogg');
    expect(extensionForMimeType('audio/mp4')).toBe('m4a');
    expect(extensionForMimeType('audio/webm;codecs=opus')).toBe('webm');

    const { result } = renderHook(() =>
      useSpeechRecognition({ lang: 'en-IN', onFinalTranscript: onFinal, transcribeFn })
    );
    expect(result.current.isSupported).toBe(true);
    expect(result.current.provider).toBe('groq_whisper');
    expect(result.current.audioLevels.length).toBeGreaterThanOrEqual(8);

    await act(async () => {
      expect(await result.current.startListening()).toBe(true);
    });
    expect(result.current.isListening).toBe(true);

    // Overlapping start must return false
    await act(async () => {
      expect(await result.current.startListening()).toBe(false);
    });
    expect(MockMediaRecorder.instances).toHaveLength(1);

    await act(async () => {
      result.current.stopListening();
    });

    await waitFor(() => expect(transcribeFn).toHaveBeenCalledTimes(1));
    expect(transcribeFn.mock.calls[0][0].language).toBe('en-IN');
    expect(transcribeFn.mock.calls[0][0].filename).toBe('recording.webm');
    await waitFor(() => expect(onFinal).toHaveBeenCalledWith('what is my progress', { autoSend: false }));
    expect(result.current.isListening).toBe(false);
    expect(result.current.isTranscribing).toBe(false);
    expect(mockStream.track.stop).toHaveBeenCalledTimes(1);
  });

  it('supports explicit stopAndSend passing autoSend=true', async () => {
    const onFinal = vi.fn();
    const transcribeFn = vi.fn().mockResolvedValue({
      success: true,
      data: { text: 'direct voice message' },
    });
    const { result } = renderHook(() =>
      useSpeechRecognition({ onFinalTranscript: onFinal, transcribeFn })
    );
    await act(async () => {
      await result.current.startListening();
    });
    await act(async () => {
      result.current.stopAndSend();
    });
    await waitFor(() => expect(onFinal).toHaveBeenCalledWith('direct voice message', { autoSend: true }));
  });

  it('cancels recording without uploading audio and releases microphone tracks', async () => {
    const transcribeFn = vi.fn();
    const { result } = renderHook(() => useSpeechRecognition({ transcribeFn }));

    await act(async () => {
      await result.current.startListening();
    });
    act(() => {
      result.current.cancelListening();
    });

    expect(transcribeFn).not.toHaveBeenCalled();
    expect(result.current.isListening).toBe(false);
    expect(mockStream.track.stop).toHaveBeenCalled();
  });

  it('handles empty recordings and microphone permission denial gracefully', async () => {
    const transcribeFn = vi.fn();
    const { result } = renderHook(() => useSpeechRecognition({ transcribeFn }));

    await act(async () => {
      await result.current.startListening();
    });
    MockMediaRecorder.instances[0].nextChunkSize = 0;
    await act(async () => {
      result.current.stopListening();
    });
    expect(transcribeFn).not.toHaveBeenCalled();
    expect(result.current.error).toMatch(/No audio was captured/i);

    navigator.mediaDevices.getUserMedia.mockRejectedValueOnce(
      Object.assign(new Error('Permission denied'), { name: 'NotAllowedError' })
    );
    await act(async () => {
      const ok = await result.current.startListening();
      expect(ok).toBe(false);
    });
    expect(result.current.error).toMatch(/denied/i);
    expect(result.current.isListening).toBe(false);
  });

  it('surfaces backend transcription errors cleanly', async () => {
    const transcribeFn = vi.fn().mockRejectedValueOnce(Object.assign(new Error('Rate limit'), { status: 429 }));
    const { result } = renderHook(() => useSpeechRecognition({ transcribeFn }));

    await act(async () => {
      await result.current.startListening();
    });
    await act(async () => {
      result.current.stopListening();
    });
    await waitFor(() => expect(result.current.error).toMatch(/rate limit/i));
    expect(result.current.isTranscribing).toBe(false);
  });
});

describe('useSpeechSynthesis', () => {
  let mockSynth;

  beforeEach(() => {
    window.localStorage.clear();
    mockSynth = createMockSpeechSynthesis();
    window.speechSynthesis = mockSynth;
    window.SpeechSynthesisUtterance = MockSpeechSynthesisUtterance;
  });

  afterEach(() => {
    delete window.speechSynthesis;
    delete window.SpeechSynthesisUtterance;
  });

  it('persists preferences, suspends mic before speaking, and supports stop/replay', () => {
    const onBeforeSpeak = vi.fn();
    const { result } = renderHook(() => useSpeechSynthesis({ onBeforeSpeak }));
    expect(result.current.prefs.responseMode).toBe('text');

    act(() => {
      result.current.updatePreferences({ rate: 1.2 });
    });
    expect(JSON.parse(window.localStorage.getItem('aetheris_mentor_voice_prefs')).rate).toBe(1.2);

    act(() => {
      result.current.speak('msg_1', '**Hello** student, check your milestone.');
    });
    expect(onBeforeSpeak).toHaveBeenCalledTimes(1);
    expect(result.current.isSpeaking).toBe(true);
    expect(mockSynth.spoken).toHaveLength(1);
    expect(mockSynth.spoken[0].text).toBe('Hello student, check your milestone.');

    act(() => {
      result.current.replay();
    });
    expect(mockSynth.cancelled).toBeGreaterThanOrEqual(2);
    expect(mockSynth.spoken).toHaveLength(2);

    act(() => {
      result.current.stop();
    });
    expect(result.current.isSpeaking).toBe(false);
  });

  it('falls back cleanly when speechSynthesis is unsupported', () => {
    delete window.speechSynthesis;
    const { result } = renderHook(() => useSpeechSynthesis());
    expect(result.current.isSupported).toBe(false);
    act(() => {
      expect(result.current.speak('msg_1', 'Hello')).toBe(false);
    });
    expect(result.current.ttsError).toMatch(/not supported/i);
  });
});

// Mock AppContext & API for MentorWorkspace integration test
const mockSendMentorChat = vi.fn();
const mockTranscribeMentorAudio = vi.fn();
const mockInitiateMentorSession = vi.fn();
const mockGetMentorConversations = vi.fn();
const mockGetDailyCheckins = vi.fn();
const mockGetWeeklyCheckins = vi.fn();
const mockGetMentorSummaries = vi.fn();

vi.mock('../context/AppContext', () => ({
  useApp: () => ({
    project: { id: 'proj_voice_1', title: 'Voice Test Project', domain: 'AI/ML', progress: 40 },
    studentProfile: { academicLevel: 'Undergraduate', skills: ['Python'] },
    progressOverview: { overall_completion_pct: 40, health: { status: 'On Track' } },
    refreshDashboardSummary: vi.fn(),
    refreshNotifications: vi.fn(),
    mentorPendingPrompt: null,
    setMentorPendingPrompt: vi.fn(),
    setActiveStudentView: vi.fn(),
  }),
}));

vi.mock('../services/api', () => ({
  api: {
    getMentorConversations: (...args) => mockGetMentorConversations(...args),
    getDailyCheckins: (...args) => mockGetDailyCheckins(...args),
    getWeeklyCheckins: (...args) => mockGetWeeklyCheckins(...args),
    getMentorSummaries: (...args) => mockGetMentorSummaries(...args),
    initiateMentorSession: (...args) => mockInitiateMentorSession(...args),
    sendMentorChat: (...args) => mockSendMentorChat(...args),
    transcribeMentorAudio: (...args) => mockTranscribeMentorAudio(...args),
    confirmMentorAction: vi.fn(),
    cancelMentorAction: vi.fn(),
  },
  progressAgentApi: {
    approveTimelineAdjustment: vi.fn(),
    rejectTimelineAdjustment: vi.fn(),
  },
}));

import { MentorWorkspace } from '../components/student/MentorWorkspace';

describe('MentorWorkspace Unified Voice + Text & ChatGPT Recorder', () => {
  let mockSynth;
  let mockStream;
  let originalMediaDevices;

  beforeEach(() => {
    window.localStorage.clear();
    MockMediaRecorder.instances = [];
    window.MediaRecorder = MockMediaRecorder;
    mockStream = createMockStream();
    originalMediaDevices = navigator.mediaDevices;
    Object.defineProperty(navigator, 'mediaDevices', {
      value: { getUserMedia: vi.fn().mockResolvedValue(mockStream) },
      configurable: true,
    });
    mockSynth = createMockSpeechSynthesis();
    window.speechSynthesis = mockSynth;
    window.SpeechSynthesisUtterance = MockSpeechSynthesisUtterance;
    Object.defineProperty(window, 'isSecureContext', { value: true, configurable: true });
    Element.prototype.scrollIntoView = vi.fn();

    mockGetMentorConversations.mockResolvedValue({ success: true, conversations: [{ conversation_id: 'conv_1', title: 'Main Session', message_count: 1 }] });
    mockGetDailyCheckins.mockResolvedValue({ success: true, checkins: [] });
    mockGetWeeklyCheckins.mockResolvedValue({ success: true, checkins: [] });
    mockGetMentorSummaries.mockResolvedValue({ success: true, summaries: [] });
    mockTranscribeMentorAudio.mockResolvedValue({
      success: true,
      data: {
        text: 'Mark API task done',
        model: 'whisper-large-v3-turbo',
        provider: 'groq_whisper',
        counted_as_llm_tokens: false,
      },
    });
    mockInitiateMentorSession.mockResolvedValue({
      success: true,
      data: {
        conversation: { conversation_id: 'conv_1' },
        messages: [
          {
            message_id: 'm_hist_1',
            role: 'mentor',
            content: 'Welcome back to your project.',
            scope_status: 'in_scope',
            token_usage: { total_tokens: 0, calls: 0, is_deterministic: true },
            pending_confirmations: [],
          },
        ],
      },
    });
    mockSendMentorChat.mockResolvedValue({
      success: true,
      data: {
        conversation_id: 'conv_1',
        assistant_message_id: 'm_live_2',
        reply: 'Please confirm updating your task status.',
        tools_invoked: [],
        pending_confirmations: [
          {
            confirmation_id: 'conf_123',
            title: 'Complete API Task',
            summary: 'Update status to Completed',
            status: 'pending',
          },
        ],
        messages: [
          { message_id: 'm_stu_2', role: 'student', content: 'Mark API task done edited', input_mode: 'voice' },
          {
            message_id: 'm_live_2',
            role: 'mentor',
            content: 'Please confirm updating your task status.',
            scope_status: 'in_scope',
            token_usage: { total_tokens: 180, prompt_tokens: 120, completion_tokens: 60, calls: 2 },
            pending_confirmations: [
              {
                confirmation_id: 'conf_123',
                title: 'Complete API Task',
                summary: 'Update status to Completed',
                status: 'pending',
              },
            ],
          },
        ],
      },
    });
  });

  afterEach(() => {
    vi.clearAllMocks();
    delete window.MediaRecorder;
    Object.defineProperty(navigator, 'mediaDevices', {
      value: originalMediaDevices,
      configurable: true,
    });
    delete window.speechSynthesis;
    delete window.SpeechSynthesisUtterance;
  });

  it('uses unified text+voice UI with no response mode selector, ChatGPT waveform composer, editable Stop review, confirmation card, and Replay without LLM call', async () => {
    render(<MentorWorkspace />);
    await waitFor(() => expect(screen.getByText('Welcome back to your project.')).toBeInTheDocument());

    // No 3-mode dropdown required
    expect(screen.queryByLabelText('Mentor response mode')).not.toBeInTheDocument();
    expect(mockSynth.spoken).toHaveLength(0);

    // Start recording — ChatGPT-style waveform bar with Cancel, Stop, and Stop & Send
    fireEvent.click(screen.getByLabelText('Start voice input'));
    await waitFor(() => expect(screen.getByTestId('voice-recording-indicator')).toBeInTheDocument());
    expect(screen.getByLabelText('Audio level indicator')).toBeInTheDocument();
    expect(screen.getByLabelText('Cancel voice recording')).toBeInTheDocument();
    expect(screen.getByLabelText('Stop and review transcription')).toBeInTheDocument();
    expect(screen.getByLabelText('Stop and send voice message')).toBeInTheDocument();

    // Stop & Review — places transcript in editable composer, NEVER auto-sends
    fireEvent.click(screen.getByLabelText('Stop and review transcription'));
    await waitFor(() => expect(mockTranscribeMentorAudio).toHaveBeenCalledTimes(1));
    expect(mockSendMentorChat).not.toHaveBeenCalled();

    const input = screen.getByRole('textbox');
    await waitFor(() => expect(input.value).toBe('Mark API task done'));

    // Edit transcribed text before sending
    fireEvent.change(input, { target: { value: 'Mark API task done edited' } });
    fireEvent.click(screen.getByRole('button', { name: /^send$/i }));

    await waitFor(() => expect(mockSendMentorChat).toHaveBeenCalledTimes(1));
    expect(mockSendMentorChat.mock.calls[0][0].inputMode).toBe('voice');
    expect(mockSendMentorChat.mock.calls[0][0].message).toBe('Mark API task done edited');

    // Text response is ALWAYS visible alongside confirmation card
    expect(await screen.findByText('Please confirm updating your task status.')).toBeInTheDocument();
    expect(await screen.findByText('Complete API Task')).toBeInTheDocument();

    // Replay speaks locally without triggering another LLM request
    const replayBtns = screen.getAllByLabelText('Replay response');
    fireEvent.click(replayBtns[replayBtns.length - 1]);
    expect(mockSendMentorChat).toHaveBeenCalledTimes(1);
    expect(mockSynth.spoken.length).toBeGreaterThanOrEqual(1);
  });

  it('supports explicit Stop & Send direct voice submission without manual retyping', async () => {
    render(<MentorWorkspace />);
    await waitFor(() => expect(screen.getByText('Welcome back to your project.')).toBeInTheDocument());

    fireEvent.click(screen.getByLabelText('Start voice input'));
    await waitFor(() => expect(screen.getByTestId('voice-recording-indicator')).toBeInTheDocument());

    fireEvent.click(screen.getByLabelText('Stop and send voice message'));
    await waitFor(() => expect(mockTranscribeMentorAudio).toHaveBeenCalledTimes(1));
    await waitFor(() => expect(mockSendMentorChat).toHaveBeenCalledTimes(1));
    expect(mockSendMentorChat.mock.calls[0][0].inputMode).toBe('voice');
    expect(mockSendMentorChat.mock.calls[0][0].message).toBe('Mark API task done');
  });
});
