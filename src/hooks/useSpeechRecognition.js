import { useCallback, useEffect, useRef, useState } from 'react';

const MAX_AUDIO_BYTES = 10 * 1024 * 1024; // 10 MB (aligned with backend GROQ_WHISPER_MAX_AUDIO_BYTES)
const MAX_RECORDING_DURATION_MS = 120 * 1000; // 2 minutes safety ceiling
const WAVEFORM_BARS = 16;
const IDLE_LEVELS = Array.from({ length: WAVEFORM_BARS }, () => 0.14);

const PREFERRED_AUDIO_MIME_TYPES = [
  'audio/webm;codecs=opus',
  'audio/webm',
  'audio/ogg;codecs=opus',
  'audio/ogg',
  'audio/mp4;codecs=mp4a.40.2',
  'audio/mp4',
  'audio/wav',
];

export function selectSupportedAudioMimeType() {
  if (typeof window === 'undefined' || typeof window.MediaRecorder !== 'function') {
    return '';
  }
  const isTypeSupported =
    typeof window.MediaRecorder.isTypeSupported === 'function'
      ? (mime) => window.MediaRecorder.isTypeSupported(mime)
      : null;

  if (!isTypeSupported) {
    return '';
  }

  for (const candidate of PREFERRED_AUDIO_MIME_TYPES) {
    try {
      if (isTypeSupported(candidate)) {
        return candidate;
      }
    } catch {
      // Continue checking fallback MIME types
    }
  }
  return '';
}

export function extensionForMimeType(mimeType = '') {
  const base = String(mimeType || '').split(';')[0].trim().toLowerCase();
  if (base.includes('ogg')) return 'ogg';
  if (base.includes('mp4') || base.includes('m4a')) return 'm4a';
  if (base.includes('wav')) return 'wav';
  if (base.includes('mpeg') || base.includes('mp3')) return 'mp3';
  if (base.includes('flac')) return 'flac';
  return 'webm';
}

function isMediaRecorderSupported() {
  if (typeof window === 'undefined' || typeof navigator === 'undefined') return false;
  return (
    typeof window.MediaRecorder === 'function' &&
    typeof navigator.mediaDevices?.getUserMedia === 'function'
  );
}

function isSecureVoiceContext() {
  if (typeof window === 'undefined') return true;
  if (window.isSecureContext === true) return true;
  const host = window.location?.hostname || '';
  return host === 'localhost' || host === '127.0.0.1' || host === '[::1]';
}

function mapMediaError(err) {
  const name = err?.name || '';
  switch (name) {
    case 'NotAllowedError':
    case 'PermissionDeniedError':
    case 'SecurityError':
      return 'Microphone access was denied. Allow microphone permission in your browser settings to use voice input, or continue typing.';
    case 'NotFoundError':
    case 'DevicesNotFoundError':
      return 'No microphone was found on this device. Connect a microphone or continue typing.';
    case 'NotReadableError':
    case 'TrackStartError':
      return 'Your microphone is currently unavailable or in use by another application.';
    case 'NotSupportedError':
    case 'TypeError':
      return 'Audio recording is not supported in this browser configuration. You can continue typing your message.';
    default:
      return 'Unable to start audio recording. Please check microphone permissions or continue typing.';
  }
}

function mapTranscriptionError(err) {
  const status = err?.status;
  const msg = err?.message || '';
  if (status === 401) {
    return 'Your session has expired. Please sign in again to use voice transcription.';
  }
  if (status === 403) {
    return msg || 'Voice transcription is not available for your account role.';
  }
  if (status === 413) {
    return 'Your recording exceeded the maximum allowed audio size (10 MB). Please record a shorter clip.';
  }
  if (status === 415) {
    return 'This browser recorded an unsupported audio format. Please try Chrome, Edge, or Firefox, or continue typing.';
  }
  if (status === 429) {
    return 'Voice transcription rate limit reached. Please wait a few seconds before trying again, or type your message.';
  }
  if (status === 503) {
    return msg || 'Voice transcription service is currently unavailable. Please retry later or continue typing.';
  }
  if (status === 504) {
    return 'Voice transcription timed out. Please try a shorter recording or type your message.';
  }
  return msg || 'Failed to transcribe your recording. Please retry or continue typing.';
}

/**
 * MediaRecorder + Groq Whisper Speech-to-Text hook with real-time AudioContext waveform levels.
 * - Sends recorded audio to the authenticated Flask endpoint after recording stops.
 * - Never exposes API keys or displays fake live words before Whisper responds.
 * - Supports Cancel (discards audio), Stop (editable composer), and explicit Stop & Send.
 * - Cleans up microphone tracks, timers, AudioContext, and animation frames on stop/cancel/unmount.
 */
export function useSpeechRecognition({
  lang = 'en-IN',
  onFinalTranscript = null,
  transcribeFn = null,
  maxBytes = MAX_AUDIO_BYTES,
  maxDurationMs = MAX_RECORDING_DURATION_MS,
} = {}) {
  const isSupported = isMediaRecorderSupported();

  const [isListening, setIsListening] = useState(false);
  const [isTranscribing, setIsTranscribing] = useState(false);
  const [recordingDurationMs, setRecordingDurationMs] = useState(0);
  const [audioLevels, setAudioLevels] = useState(IDLE_LEVELS);
  const [recordingMimeType, setRecordingMimeType] = useState('');
  const [interimTranscript, setInterimTranscript] = useState('');
  const [finalTranscript, setFinalTranscript] = useState('');
  const [error, setError] = useState('');

  const recorderRef = useRef(null);
  const streamRef = useRef(null);
  const audioCtxRef = useRef(null);
  const analyserRef = useRef(null);
  const rafRef = useRef(null);
  const chunksRef = useRef([]);
  const activeRef = useRef(false);
  const cancelledRef = useRef(false);
  const pendingAutoSendRef = useRef(false);
  const startTimeRef = useRef(0);
  const timerRef = useRef(null);
  const maxTimerRef = useRef(null);
  const mountedRef = useRef(true);

  const onFinalRef = useRef(onFinalTranscript);
  onFinalRef.current = onFinalTranscript;
  const transcribeFnRef = useRef(transcribeFn);
  transcribeFnRef.current = transcribeFn;
  const langRef = useRef(lang);
  langRef.current = lang;

  const stopAudioMeter = useCallback(() => {
    if (rafRef.current !== null && typeof cancelAnimationFrame === 'function') {
      cancelAnimationFrame(rafRef.current);
      rafRef.current = null;
    }
    analyserRef.current = null;
    const ctx = audioCtxRef.current;
    if (ctx) {
      audioCtxRef.current = null;
      try {
        if (ctx.state !== 'closed' && typeof ctx.close === 'function') {
          ctx.close().catch(() => {});
        }
      } catch {
        // Ignore close errors
      }
    }
    if (mountedRef.current) {
      setAudioLevels(IDLE_LEVELS);
    }
  }, []);

  const clearTimers = useCallback(() => {
    if (timerRef.current) {
      clearInterval(timerRef.current);
      timerRef.current = null;
    }
    if (maxTimerRef.current) {
      clearTimeout(maxTimerRef.current);
      maxTimerRef.current = null;
    }
  }, []);

  const releaseStream = useCallback(() => {
    stopAudioMeter();
    const stream = streamRef.current;
    if (stream) {
      try {
        const tracks = typeof stream.getTracks === 'function' ? stream.getTracks() : [];
        tracks.forEach((track) => {
          try {
            track.stop();
          } catch {
            // Ignore already stopped track
          }
        });
      } catch {
        // Ignore
      }
      streamRef.current = null;
    }
  }, [stopAudioMeter]);

  const startAudioMeter = useCallback((stream) => {
    try {
      const AudioCtx =
        typeof window !== 'undefined' ? window.AudioContext || window.webkitAudioContext : null;
      if (!AudioCtx || !stream) return;
      const ctx = new AudioCtx();
      const source = ctx.createMediaStreamSource(stream);
      const analyser = ctx.createAnalyser();
      analyser.fftSize = 64;
      analyser.smoothingTimeConstant = 0.72;
      source.connect(analyser);
      audioCtxRef.current = ctx;
      analyserRef.current = analyser;

      const data = new Uint8Array(analyser.frequencyBinCount);
      let lastUpdate = 0;

      const tick = (ts) => {
        if (!activeRef.current || !analyserRef.current) return;
        if (ts - lastUpdate >= 65) {
          lastUpdate = ts;
          analyserRef.current.getByteFrequencyData(data);
          const next = Array.from({ length: WAVEFORM_BARS }, (_, idx) => {
            const bin = Math.min(data.length - 1, Math.floor((idx / WAVEFORM_BARS) * data.length));
            const normalized = data[bin] / 255;
            return Math.max(0.14, Math.min(1, 0.14 + normalized * 0.92));
          });
          if (mountedRef.current) {
            setAudioLevels(next);
          }
        }
        if (typeof requestAnimationFrame === 'function') {
          rafRef.current = requestAnimationFrame(tick);
        }
      };

      if (typeof requestAnimationFrame === 'function') {
        rafRef.current = requestAnimationFrame(tick);
      }
    } catch {
      // Non-fatal fallback: animated CSS bars remain active while recording
    }
  }, []);

  const stopListening = useCallback(
    ({ autoSend = false } = {}) => {
      clearTimers();
      pendingAutoSendRef.current = Boolean(autoSend);
      const rec = recorderRef.current;
      if (rec && activeRef.current && rec.state !== 'inactive') {
        cancelledRef.current = false;
        try {
          rec.stop();
        } catch {
          activeRef.current = false;
          pendingAutoSendRef.current = false;
          releaseStream();
          if (mountedRef.current) {
            setIsListening(false);
          }
        }
        return;
      }
      activeRef.current = false;
      pendingAutoSendRef.current = false;
      releaseStream();
      if (mountedRef.current) {
        setIsListening(false);
      }
    },
    [clearTimers, releaseStream]
  );

  const stopAndSend = useCallback(() => {
    stopListening({ autoSend: true });
  }, [stopListening]);

  const cancelListening = useCallback(() => {
    cancelledRef.current = true;
    pendingAutoSendRef.current = false;
    clearTimers();
    const rec = recorderRef.current;
    if (rec && rec.state !== 'inactive') {
      try {
        rec.stop();
      } catch {
        // Ignore
      }
    }
    recorderRef.current = null;
    chunksRef.current = [];
    activeRef.current = false;
    releaseStream();
    if (mountedRef.current) {
      setIsListening(false);
      setRecordingDurationMs(0);
      setInterimTranscript('');
    }
  }, [clearTimers, releaseStream]);

  const abortListening = cancelListening;

  const uploadAndTranscribe = useCallback(
    async (chunks, chosenMimeType, shouldAutoSend = false) => {
      const mimeType =
        (chosenMimeType || chunks?.[0]?.type || 'audio/webm').split(';')[0].trim() || 'audio/webm';
      const blob = new Blob(chunks, { type: mimeType });

      if (!blob || blob.size === 0) {
        if (mountedRef.current) {
          setError('No audio was captured. Please try speaking again or type your message.');
        }
        return;
      }

      if (blob.size > maxBytes) {
        const limitMb = (maxBytes / (1024 * 1024)).toFixed(0);
        if (mountedRef.current) {
          setError(`Recording exceeds the ${limitMb} MB upload limit. Please record a shorter clip.`);
        }
        return;
      }

      if (typeof transcribeFnRef.current !== 'function') {
        if (mountedRef.current) {
          setError('Transcription service is not configured. Please continue typing.');
        }
        return;
      }

      const ext = extensionForMimeType(mimeType);
      const filename = `recording.${ext}`;

      if (mountedRef.current) {
        setIsTranscribing(true);
        setError('');
      }

      try {
        const res = await transcribeFnRef.current({
          audioBlob: blob,
          filename,
          language: langRef.current || 'en-IN',
        });

        const text = String(res?.data?.text ?? res?.data?.transcription ?? res?.text ?? '').trim();
        if (!text) {
          if (mountedRef.current) {
            setError(
              'No clear speech was detected. Please try speaking closer to your microphone or type your message.'
            );
          }
          return;
        }

        if (mountedRef.current) {
          setFinalTranscript(text);
          if (typeof onFinalRef.current === 'function') {
            onFinalRef.current(text, { autoSend: shouldAutoSend });
          }
        }
      } catch (err) {
        if (mountedRef.current) {
          setError(mapTranscriptionError(err));
        }
      } finally {
        if (mountedRef.current) {
          setIsTranscribing(false);
        }
      }
    },
    [maxBytes]
  );

  const startListening = useCallback(async () => {
    setError('');
    setInterimTranscript('');

    if (!isMediaRecorderSupported()) {
      setError(
        'Audio recording (MediaRecorder) is not supported in this browser. Try a recent version of Chrome, Edge, Firefox, or Safari, or continue typing.'
      );
      return false;
    }

    if (!isSecureVoiceContext()) {
      setError('Voice input requires HTTPS or localhost. Please use a secure origin or continue typing.');
      return false;
    }

    if (activeRef.current || isTranscribing) {
      return false;
    }

    let stream = null;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    } catch (err) {
      if (mountedRef.current) {
        setError(mapMediaError(err));
      }
      return false;
    }

    try {
      const preferredMime = selectSupportedAudioMimeType();
      const options = preferredMime ? { mimeType: preferredMime } : undefined;
      const recorder = options
        ? new window.MediaRecorder(stream, options)
        : new window.MediaRecorder(stream);

      const resolvedMime = recorder.mimeType || preferredMime || 'audio/webm';
      streamRef.current = stream;
      recorderRef.current = recorder;
      chunksRef.current = [];
      cancelledRef.current = false;
      pendingAutoSendRef.current = false;
      activeRef.current = true;
      startTimeRef.current = Date.now();

      if (mountedRef.current) {
        setRecordingMimeType(resolvedMime);
        setRecordingDurationMs(0);
        setIsListening(true);
      }

      startAudioMeter(stream);

      recorder.ondataavailable = (event) => {
        if (event?.data && event.data.size > 0) {
          chunksRef.current.push(event.data);
        }
      };

      recorder.onerror = () => {
        clearTimers();
        const shouldIgnore = cancelledRef.current;
        activeRef.current = false;
        pendingAutoSendRef.current = false;
        recorderRef.current = null;
        chunksRef.current = [];
        releaseStream();
        if (mountedRef.current) {
          setIsListening(false);
          setRecordingDurationMs(0);
          if (!shouldIgnore) {
            setError('Audio recording encountered an error. You can retry or continue typing.');
          }
        }
      };

      recorder.onstop = () => {
        clearTimers();
        const wasCancelled = cancelledRef.current;
        const shouldAutoSend = pendingAutoSendRef.current;
        const collectedChunks = chunksRef.current.slice();
        const mimeUsed = recorder.mimeType || resolvedMime;

        chunksRef.current = [];
        recorderRef.current = null;
        activeRef.current = false;
        pendingAutoSendRef.current = false;
        releaseStream();

        if (mountedRef.current) {
          setIsListening(false);
          setRecordingDurationMs(0);
        }

        if (wasCancelled) {
          return;
        }

        void uploadAndTranscribe(collectedChunks, mimeUsed, shouldAutoSend);
      };

      recorder.start();

      timerRef.current = setInterval(() => {
        if (mountedRef.current && activeRef.current) {
          setRecordingDurationMs(Date.now() - startTimeRef.current);
        }
      }, 250);

      maxTimerRef.current = setTimeout(() => {
        if (activeRef.current) {
          stopListening({ autoSend: false });
        }
      }, maxDurationMs);

      return true;
    } catch (err) {
      clearTimers();
      activeRef.current = false;
      pendingAutoSendRef.current = false;
      recorderRef.current = null;
      chunksRef.current = [];
      if (stream) {
        try {
          stream.getTracks?.().forEach((t) => t.stop());
        } catch {
          // Ignore
        }
      }
      releaseStream();
      if (mountedRef.current) {
        setIsListening(false);
        setError(mapMediaError(err));
      }
      return false;
    }
  }, [clearTimers, isTranscribing, maxDurationMs, releaseStream, startAudioMeter, stopListening, uploadAndTranscribe]);

  const resetTranscript = useCallback(() => {
    setInterimTranscript('');
    setFinalTranscript('');
    setError('');
  }, []);

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
      cancelledRef.current = true;
      pendingAutoSendRef.current = false;
      clearTimers();
      const rec = recorderRef.current;
      if (rec && rec.state !== 'inactive') {
        try {
          rec.stop();
        } catch {
          // Ignore
        }
      }
      recorderRef.current = null;
      chunksRef.current = [];
      activeRef.current = false;
      releaseStream();
    };
  }, [clearTimers, releaseStream]);

  return {
    isSupported,
    isListening,
    isTranscribing,
    recordingDurationMs,
    audioLevels,
    recordingMimeType,
    interimTranscript,
    finalTranscript,
    error,
    setError,
    startListening,
    stopListening,
    stopAndSend,
    cancelListening,
    abortListening,
    resetTranscript,
    provider: 'groq_whisper',
  };
}
