import { useCallback, useEffect, useRef, useState } from 'react';
import { chunkSpeechText, markdownToSpeechText } from '../utils/speechTextFormatter';

const PREFS_STORAGE_KEY = 'aetheris_mentor_voice_prefs';

const DEFAULT_PREFS = {
  responseMode: 'text', // 'text' | 'voice' | 'both'
  rate: 1.0,
  selectedVoiceURI: '',
  recognitionLang: 'en-IN',
};

export function loadVoicePreferences() {
  if (typeof window === 'undefined' || !window.localStorage) return { ...DEFAULT_PREFS };
  try {
    const raw = window.localStorage.getItem(PREFS_STORAGE_KEY);
    if (!raw) return { ...DEFAULT_PREFS };
    const parsed = JSON.parse(raw);
    const mode = ['text', 'voice', 'both'].includes(parsed?.responseMode) ? parsed.responseMode : 'text';
    const rate = Math.max(0.75, Math.min(1.5, Number(parsed?.rate) || 1.0));
    return {
      responseMode: mode,
      rate,
      selectedVoiceURI: typeof parsed?.selectedVoiceURI === 'string' ? parsed.selectedVoiceURI : '',
      recognitionLang: typeof parsed?.recognitionLang === 'string' && parsed.recognitionLang ? parsed.recognitionLang : 'en-IN',
    };
  } catch {
    return { ...DEFAULT_PREFS };
  }
}

export function saveVoicePreferences(nextPrefs) {
  if (typeof window === 'undefined' || !window.localStorage) return;
  try {
    window.localStorage.setItem(PREFS_STORAGE_KEY, JSON.stringify(nextPrefs));
  } catch {
    // Storage quota or privacy mode — non-fatal
  }
}

function getSpeechSynthesisApi() {
  if (typeof window === 'undefined') return null;
  if (!window.speechSynthesis || typeof window.SpeechSynthesisUtterance !== 'function') return null;
  return window.speechSynthesis;
}

/**
 * Reusable browser SpeechSynthesis hook with long-response chunking, overlap prevention,
 * replay support, localStorage preference persistence, and graceful fallback.
 */
export function useSpeechSynthesis({ onBeforeSpeak = null } = {}) {
  const synth = getSpeechSynthesisApi();
  const isSupported = Boolean(synth);

  const [prefs, setPrefs] = useState(() => loadVoicePreferences());
  const [voices, setVoices] = useState([]);
  const [isSpeaking, setIsSpeaking] = useState(false);
  const [speakingMessageId, setSpeakingMessageId] = useState('');
  const [lastSpoken, setLastSpoken] = useState({ messageId: '', text: '' });
  const [ttsError, setTtsError] = useState('');

  const sessionTokenRef = useRef(0);
  const onBeforeSpeakRef = useRef(onBeforeSpeak);
  onBeforeSpeakRef.current = onBeforeSpeak;

  useEffect(() => {
    const api = getSpeechSynthesisApi();
    if (!api) return;
    const loadVoices = () => {
      try {
        const list = api.getVoices() || [];
        setVoices(list);
      } catch {
        setVoices([]);
      }
    };
    loadVoices();
    if (typeof api.addEventListener === 'function') {
      api.addEventListener('voiceschanged', loadVoices);
      return () => api.removeEventListener('voiceschanged', loadVoices);
    }
    api.onvoiceschanged = loadVoices;
    return () => {
      if (api.onvoiceschanged === loadVoices) api.onvoiceschanged = null;
    };
  }, []);

  const updatePreferences = useCallback((partial) => {
    setPrefs((prev) => {
      const next = { ...prev, ...partial };
      saveVoicePreferences(next);
      return next;
    });
  }, []);

  const stop = useCallback(() => {
    sessionTokenRef.current += 1;
    const api = getSpeechSynthesisApi();
    if (api) {
      try {
        api.cancel();
      } catch {
        // Ignore
      }
    }
    setIsSpeaking(false);
    setSpeakingMessageId('');
  }, []);

  const speak = useCallback(
    (messageId, rawMarkdownText) => {
      setTtsError('');
      const api = getSpeechSynthesisApi();
      if (!api) {
        setTtsError('Spoken responses are not supported in this browser. Displaying text instead.');
        return false;
      }

      const plain = markdownToSpeechText(rawMarkdownText);
      if (!plain) return false;

      // Always cancel previous speech and suspend mic to avoid feedback loops
      if (typeof onBeforeSpeakRef.current === 'function') {
        onBeforeSpeakRef.current();
      }
      stop();

      const chunks = chunkSpeechText(plain, 220);
      if (!chunks.length) return false;

      const myToken = sessionTokenRef.current;
      setLastSpoken({ messageId, text: rawMarkdownText });
      setSpeakingMessageId(messageId);
      setIsSpeaking(true);

      const chosenVoice = voices.find((v) => v.voiceURI === prefs.selectedVoiceURI) || null;

      const playChunk = (idx) => {
        if (sessionTokenRef.current !== myToken) return;
        if (idx >= chunks.length) {
          setIsSpeaking(false);
          setSpeakingMessageId('');
          return;
        }
        try {
          const utterance = new window.SpeechSynthesisUtterance(chunks[idx]);
          utterance.rate = prefs.rate || 1.0;
          utterance.lang = chosenVoice?.lang || prefs.recognitionLang || 'en-IN';
          if (chosenVoice) utterance.voice = chosenVoice;

          utterance.onend = () => {
            if (sessionTokenRef.current !== myToken) return;
            playChunk(idx + 1);
          };
          utterance.onerror = () => {
            if (sessionTokenRef.current !== myToken) return;
            setIsSpeaking(false);
            setSpeakingMessageId('');
            setTtsError('Unable to play spoken audio. Displaying text response instead.');
          };

          api.speak(utterance);
        } catch {
          setIsSpeaking(false);
          setSpeakingMessageId('');
          setTtsError('Speech playback failed. Displaying text response instead.');
        }
      };

      playChunk(0);
      return true;
    },
    [prefs.rate, prefs.recognitionLang, prefs.selectedVoiceURI, stop, voices]
  );

  const replay = useCallback(
    (messageId = null, rawMarkdownText = null) => {
      const targetId = messageId || lastSpoken.messageId;
      const targetText = rawMarkdownText || lastSpoken.text;
      if (!targetText) return false;
      return speak(targetId, targetText);
    },
    [lastSpoken, speak]
  );

  useEffect(() => {
    return () => {
      stop();
    };
  }, [stop]);

  return {
    isSupported,
    voices,
    prefs,
    updatePreferences,
    isSpeaking,
    speakingMessageId,
    ttsError,
    setTtsError,
    speak,
    stop,
    replay,
  };
}
