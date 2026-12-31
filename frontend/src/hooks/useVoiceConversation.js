import { useCallback, useEffect, useRef, useState } from 'react';
import { api } from '../services/api';

const cleanForSpeech = (text) =>
  text
    .replace(/```[\s\S]*?```/g, ' ')
    .replace(/[`*_>#]/g, '')
    .replace(/^\s*[-+]\s+/gm, '')
    .replace(/\s+/g, ' ')
    .trim();

export const useVoiceConversation = ({
  onTranscriptChange,
  onTokenUsageChange,
  projectId
} = {}) => {
  const [transcript, setTranscript] = useState('');
  const [listening, setListening] = useState(false);
  const [speaking, setSpeaking] = useState(false);
  const [activeSpeechId, setActiveSpeechId] = useState(null);
  const [error, setError] = useState('');
  const [voices, setVoices] = useState([]);
  const [selectedVoiceName, setSelectedVoiceName] = useState('');
  const [rate, setRate] = useState(1);
  const [autoSpeak, setAutoSpeak] = useState(false);
  const [stopOnSilence, setStopOnSilence] = useState(false);
  const [requestingMicrophone, setRequestingMicrophone] = useState(false);
  const [transcribing, setTranscribing] = useState(false);
  const recognitionRef = useRef(null);
  const cloudRecordingRef = useRef(null);
  const cloudTranscribingRef = useRef(false);
  const speechSynthesisRef = useRef(null);
  const utteranceRef = useRef(null);
  const transcriptBaseRef = useRef('');
  const stopOnSilenceRef = useRef(stopOnSilence);
  const onTranscriptChangeRef = useRef(onTranscriptChange);
  const onTokenUsageChangeRef = useRef(onTokenUsageChange);
  const projectIdRef = useRef(projectId);

  onTranscriptChangeRef.current = onTranscriptChange;
  onTokenUsageChangeRef.current = onTokenUsageChange;
  projectIdRef.current = projectId;
  stopOnSilenceRef.current = stopOnSilence;

  const speechRecognitionSupported =
    typeof window !== 'undefined' &&
    Boolean(window.SpeechRecognition || window.webkitSpeechRecognition);
  const speechSynthesisSupported =
    typeof window !== 'undefined' &&
    Boolean(window.speechSynthesis && window.SpeechSynthesisUtterance);
  const mediaRecorderSupported =
    typeof window !== 'undefined' &&
    Boolean(window.MediaRecorder && navigator.mediaDevices?.getUserMedia);
  const useBackendTranscription = mediaRecorderSupported;

  useEffect(() => {
    if (!speechSynthesisSupported) return undefined;

    const synthesis = window.speechSynthesis;
    const updateVoices = () => setVoices(synthesis.getVoices());
    const previousVoicesChanged = synthesis.onvoiceschanged;
    speechSynthesisRef.current = synthesis;
    updateVoices();
    if (synthesis.addEventListener) {
      synthesis.addEventListener('voiceschanged', updateVoices);
    } else {
      synthesis.onvoiceschanged = updateVoices;
    }

    return () => {
      if (synthesis.removeEventListener) {
        synthesis.removeEventListener('voiceschanged', updateVoices);
      } else if (synthesis.onvoiceschanged === updateVoices) {
        synthesis.onvoiceschanged = previousVoicesChanged;
      }
      synthesis.cancel();
    };
  }, [speechSynthesisSupported]);

  useEffect(() => () => {
    recognitionRef.current?.stop();
    const recording = cloudRecordingRef.current;
    if (recording) {
      recording.discard = true;
      if (recording.timer) window.clearTimeout(recording.timer);
      if (recording.recorder.state === 'recording') recording.recorder.stop();
      recording.stream.getTracks().forEach((track) => track.stop());
      cloudRecordingRef.current = null;
    }
    speechSynthesisRef.current?.cancel();
  }, []);

  const stopListening = useCallback(() => {
    const recording = cloudRecordingRef.current;
    if (recording?.recorder.state === 'recording') {
      recording.recorder.stop();
      setListening(false);
      return;
    }
    recognitionRef.current?.stop();
    setListening(false);
  }, []);

  const startCloudRecording = useCallback(async (initialText = '') => {
    if (!mediaRecorderSupported) {
      setError('Audio recording is unavailable in this browser. Use browser speech input or type your message.');
      return false;
    }

    setRequestingMicrophone(true);
    setError('');
    setTranscript('');
    transcriptBaseRef.current = initialText.trim();
    let stream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const supportedMimeTypes = [
        'audio/webm;codecs=opus',
        'audio/ogg;codecs=opus',
        'audio/mp4'
      ];
      const mimeType = supportedMimeTypes.find((type) =>
        window.MediaRecorder.isTypeSupported?.(type)
      );
      const recorder = mimeType
        ? new window.MediaRecorder(stream, { mimeType })
        : new window.MediaRecorder(stream);
      const recording = {
        recorder,
        stream,
        chunks: [],
        discard: false,
        timer: null,
        projectId: projectIdRef.current
      };
      cloudRecordingRef.current = recording;
      recorder.ondataavailable = (event) => {
        if (event.data.size > 0) recording.chunks.push(event.data);
      };
      recorder.onerror = () => {
        recording.discard = true;
        setError('Audio recording failed. Check microphone access and try again.');
        if (recorder.state === 'recording') recorder.stop();
      };
      recorder.onstop = async () => {
        if (recording.timer) window.clearTimeout(recording.timer);
        recording.stream.getTracks().forEach((track) => track.stop());
        if (cloudRecordingRef.current === recording) {
          cloudRecordingRef.current = null;
          setListening(false);
        }
        if (recording.discard) return;

        const recordedMimeType =
          recorder.mimeType || recording.chunks.find((chunk) => chunk.type)?.type || 'audio/webm';
        const audioBlob = new Blob(recording.chunks, { type: recordedMimeType });
        if (!audioBlob.size) {
          setError('No audio was captured. Try recording again.');
          return;
        }
        if (audioBlob.size > 4 * 1024 * 1024) {
          setError('Recording is too large. Keep voice messages under one minute and try again.');
          return;
        }

        cloudTranscribingRef.current = true;
        setTranscribing(true);
        setError('');
        try {
          const transcription = await api.transcribeVoice(
            audioBlob,
            recording.projectId
          );
          if (recording.projectId && transcription.token_usage) {
            onTokenUsageChangeRef.current?.(
              recording.projectId,
              transcription.token_usage
            );
          }
          const recognizedText = (transcription.transcript || '').trim();
          if (!recognizedText) {
            setError('No speech was detected. Try again or type your message.');
            return;
          }
          setTranscript(recognizedText);
          const base = transcriptBaseRef.current;
          onTranscriptChangeRef.current?.(
            [base, recognizedText].filter(Boolean).join(base && recognizedText ? ' ' : '')
          );
        } catch (transcriptionError) {
          setError(transcriptionError.message);
        } finally {
          cloudTranscribingRef.current = false;
          setTranscribing(false);
        }
      };
      recorder.start(250);
      setListening(true);
      recording.timer = window.setTimeout(() => {
        if (recorder.state === 'recording') recorder.stop();
      }, 60_000);
      return true;
    } catch (recordingError) {
      const recording = cloudRecordingRef.current;
      if (recording?.stream === stream) {
        recording.discard = true;
        if (recording.timer) window.clearTimeout(recording.timer);
        if (recording.recorder.state === 'recording') recording.recorder.stop();
        cloudRecordingRef.current = null;
      }
      stream?.getTracks().forEach((track) => track.stop());
      const message = recordingError.name === 'NotAllowedError' ||
        recordingError.name === 'SecurityError'
        ? 'Microphone access was denied. Allow microphone access to use voice input.'
        : `Unable to start audio recording: ${recordingError.message}`;
      setError(message);
      return false;
    } finally {
      setRequestingMicrophone(false);
    }
  }, [mediaRecorderSupported]);

  const startListening = useCallback(async (initialText = '') => {
    if (useBackendTranscription) {
      return startCloudRecording(initialText);
    }
    if (!speechRecognitionSupported) {
      setError('Voice input is unavailable in this browser. You can still type your message.');
      return false;
    }

    const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
    let recognition;
    try {
      recognition = new Recognition();
      recognitionRef.current = recognition;
      transcriptBaseRef.current = initialText.trim();
      setTranscript('');
      setError('');
      recognition.continuous = true;
      recognition.interimResults = true;
      recognition.lang = navigator.language || 'en-US';

      recognition.onresult = (event) => {
        let finalText = '';
        let interimText = '';
        for (let index = 0; index < event.results.length; index += 1) {
          const result = event.results[index];
          const resultText = result[0]?.transcript || '';
          if (result.isFinal) finalText += resultText;
          else interimText += resultText;
        }
        const nextTranscript = `${finalText} ${interimText}`.trim();
        setTranscript(nextTranscript);
        const base = transcriptBaseRef.current;
        onTranscriptChangeRef.current?.(
          [base, nextTranscript].filter(Boolean).join(base && nextTranscript ? ' ' : '')
        );
      };

      recognition.onspeechend = () => {
        if (stopOnSilenceRef.current) recognition.stop();
      };
      recognition.onerror = (event) => {
        if (event.error === 'aborted') return;
        setError(
          event.error === 'not-allowed' || event.error === 'service-not-allowed'
            ? 'Microphone access was denied. Allow microphone access or type your message.'
            : event.error === 'network'
              ? 'Voice recognition could not connect. Please try again or type your message.'
            : `Voice input stopped (${event.error || 'recognition error'}). You can continue by typing.`
        );
      };
      recognition.onend = () => {
        if (recognitionRef.current === recognition) recognitionRef.current = null;
        setListening(false);
      };
      recognition.start();
      setListening(true);
      return true;
    } catch (startError) {
      recognitionRef.current = null;
      setListening(false);
      setError(`Unable to start voice input: ${startError.message}`);
      return false;
    }
  }, [useBackendTranscription, speechRecognitionSupported, startCloudRecording]);

  const toggleListening = useCallback((initialText = '') => {
    if (cloudTranscribingRef.current) return;
    if (recognitionRef.current || cloudRecordingRef.current) {
      stopListening();
      return;
    }
    startListening(initialText);
  }, [startListening, stopListening]);

  const stopSpeaking = useCallback(() => {
    utteranceRef.current = null;
    speechSynthesisRef.current?.cancel();
    setSpeaking(false);
    setActiveSpeechId(null);
  }, []);

  const speak = useCallback((text, speechId = null) => {
    const synthesis = speechSynthesisRef.current;
    const spokenText = cleanForSpeech(text || '');
    if (!synthesis || !spokenText) {
      if (!synthesis) setError('Speech playback is unavailable in this browser.');
      return false;
    }

    synthesis.cancel();
    const utterance = new window.SpeechSynthesisUtterance(spokenText);
    utteranceRef.current = utterance;
    utterance.rate = rate;
    utterance.voice =
      voices.find((voice) => voice.name === selectedVoiceName) || null;
    utterance.onstart = () => {
      if (utteranceRef.current !== utterance) return;
      setSpeaking(true);
      setActiveSpeechId(speechId);
      setError('');
    };
    utterance.onend = () => {
      if (utteranceRef.current !== utterance) return;
      utteranceRef.current = null;
      setSpeaking(false);
      setActiveSpeechId(null);
    };
    utterance.onerror = (event) => {
      if (utteranceRef.current !== utterance) return;
      utteranceRef.current = null;
      setSpeaking(false);
      setActiveSpeechId(null);
      if (event.error !== 'canceled' && event.error !== 'interrupted') {
        setError(`Speech playback failed: ${event.error || 'unknown error'}`);
      }
    };

    try {
      synthesis.speak(utterance);
      return true;
    } catch (speakError) {
      setSpeaking(false);
      setActiveSpeechId(null);
      setError(`Unable to play speech: ${speakError.message}`);
      return false;
    }
  }, [rate, selectedVoiceName, voices]);

  const speakIfEnabled = useCallback((text, speechId = null) => {
    if (!autoSpeak) return false;
    return speak(text, speechId);
  }, [autoSpeak, speak]);

  return {
    transcript,
    listening,
    speaking,
    activeSpeechId,
    error,
    voices,
    selectedVoiceName,
    setSelectedVoiceName,
    rate,
    setRate,
    autoSpeak,
    setAutoSpeak,
    useBackendTranscription,
    requestingMicrophone,
    transcribing,
    mediaRecorderSupported,
    stopOnSilence,
    setStopOnSilence,
    speechRecognitionSupported,
    speechSynthesisSupported,
    startListening,
    stopListening,
    toggleListening,
    speak,
    speakIfEnabled,
    stopSpeaking,
    clearError: () => setError('')
  };
};
