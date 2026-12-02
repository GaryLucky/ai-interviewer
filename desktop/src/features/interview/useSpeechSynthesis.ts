/**
 * Question read-out.
 *
 * Local backend TTS is the preferred path when the backend exposes it. The renderer asks
 * the backend for a WAV file and plays it with HTMLAudioElement. Chromium's
 * built-in speech synthesis remains a no-network fallback, so a temporary TTS
 * failure never prevents an interview from continuing.
 */

import { useCallback, useEffect, useMemo, useRef, useState } from 'react';

import { api } from '../../lib/api/client';

const MUTE_STORAGE_KEY = 'ai-interviewer:muted';
const BLOCK_DETECTION_MS = 1500;

export interface SpeechSynthesisApi {
  supported: boolean;
  hasChineseVoice: boolean;
  speaking: boolean;
  blocked: boolean;
  muted: boolean;
  toggleMute: () => void;
  unlock: () => void;
  /** Generate server audio ahead of navigation so playback can start immediately. */
  prepare: (text: string) => Promise<void>;
  speak: (text: string, options?: { onStart?: () => void }) => Promise<void>;
  cancel: () => void;
}

interface PendingSpeech {
  start: () => void;
  finish: () => void;
}

export function useSpeechSynthesis(ttsProvider?: string): SpeechSynthesisApi {
  const browserSupported = useMemo(
    () => typeof window !== 'undefined' && 'speechSynthesis' in window,
    [],
  );
  const serverTts = ttsProvider === 'melo' || ttsProvider === 'piper';
  const supported = serverTts || browserSupported;

  const [voices, setVoices] = useState<SpeechSynthesisVoice[]>([]);
  const [speaking, setSpeaking] = useState(false);
  const [blocked, setBlocked] = useState(false);
  const [muted, setMuted] = useState(() => {
    try {
      return window.localStorage.getItem(MUTE_STORAGE_KEY) === '1';
    } catch {
      return false;
    }
  });

  const utteranceIdRef = useRef(0);
  const pendingRef = useRef<PendingSpeech | null>(null);
  const requestAbortRef = useRef<AbortController | null>(null);
  const prepareAbortRef = useRef<AbortController | null>(null);
  const preparedRef = useRef<{ text: string; blob: Blob } | null>(null);
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const audioUrlRef = useRef<string | null>(null);

  useEffect(() => {
    if (!browserSupported) return;
    const load = (): void => setVoices(window.speechSynthesis.getVoices());
    load();
    window.speechSynthesis.addEventListener('voiceschanged', load);
    return () => window.speechSynthesis.removeEventListener('voiceschanged', load);
  }, [browserSupported]);

  const chineseVoice = useMemo(
    () => voices.find((voice) => voice.lang?.toLowerCase().startsWith('zh')) ?? null,
    [voices],
  );

  const releaseAudio = useCallback(() => {
    const audio = audioRef.current;
    audioRef.current = null;
    if (audio) {
      audio.onplay = null;
      audio.onended = null;
      audio.onerror = null;
      audio.pause();
      audio.removeAttribute('src');
      audio.load();
    }
    if (audioUrlRef.current) {
      URL.revokeObjectURL(audioUrlRef.current);
      audioUrlRef.current = null;
    }
  }, []);

  const cancel = useCallback(() => {
    utteranceIdRef.current += 1;
    requestAbortRef.current?.abort();
    requestAbortRef.current = null;
    releaseAudio();
    if (browserSupported) window.speechSynthesis.cancel();
    setSpeaking(false);

    // Cancelling an utterance does not reliably dispatch `onend`. Explicitly
    // settle it so callers awaiting speak() cannot become stuck.
    const pending = pendingRef.current;
    pendingRef.current = null;
    pending?.start();
    pending?.finish();
  }, [browserSupported, releaseAudio]);

  const unlock = useCallback(() => {
    if (browserSupported) {
      const primer = new SpeechSynthesisUtterance(' ');
      primer.volume = 0;
      window.speechSynthesis.speak(primer);
      window.speechSynthesis.resume();
    }
    setBlocked(false);
  }, [browserSupported]);

  const prepare = useCallback(
    async (text: string): Promise<void> => {
      prepareAbortRef.current?.abort();
      prepareAbortRef.current = null;
      preparedRef.current = null;
      if (!serverTts || muted || !text.trim()) return;

      const controller = new AbortController();
      prepareAbortRef.current = controller;
      try {
        const blob = await api.synthesizeSpeech(text, controller.signal);
        if (prepareAbortRef.current === controller) {
          preparedRef.current = { text, blob };
        }
      } finally {
        if (prepareAbortRef.current === controller) prepareAbortRef.current = null;
      }
    },
    [muted, serverTts],
  );

  const speak = useCallback(
    (text: string, options?: { onStart?: () => void }): Promise<void> =>
      new Promise<void>((resolve) => {
        // Supersede and settle any earlier call before registering this one.
        cancel();

        let startNotified = false;
        const notifyStart = (): void => {
          if (startNotified) return;
          startNotified = true;
          options?.onStart?.();
        };

        if (!supported || muted || !text.trim()) {
          notifyStart();
          resolve();
          return;
        }

        const id = (utteranceIdRef.current += 1);
        const prepared = preparedRef.current?.text === text ? preparedRef.current.blob : null;
        preparedRef.current = null;
        let settled = false;
        let browserFallbackStarted = false;

        const finish = (): void => {
          if (settled) return;
          settled = true;
          if (pendingRef.current?.finish === finish) pendingRef.current = null;
          requestAbortRef.current = null;
          releaseAudio();
          setSpeaking(false);
          resolve();
        };
        const settle = (): void => {
          if (id === utteranceIdRef.current) finish();
        };
        pendingRef.current = { start: notifyStart, finish };
        setSpeaking(true);

        const startBrowserFallback = (): void => {
          if (browserFallbackStarted || id !== utteranceIdRef.current) return;
          browserFallbackStarted = true;
          releaseAudio();

          if (!browserSupported) {
            notifyStart();
            finish();
            return;
          }

          const utterance = new SpeechSynthesisUtterance(text);
          if (chineseVoice) {
            utterance.voice = chineseVoice;
            utterance.lang = chineseVoice.lang;
          } else {
            utterance.lang = 'zh-CN';
          }
          utterance.rate = 1;
          utterance.pitch = 1;

          let started = false;
          utterance.onstart = () => {
            if (id !== utteranceIdRef.current) return;
            started = true;
            setBlocked(false);
            notifyStart();
          };
          // Some Chromium/OS voice combinations can finish or fail without
          // ever dispatching `start`.  The interview countdown must still be
          // released in those cases; `notifyStart` is idempotent, so the
          // normal onstart -> onend path remains unchanged.
          utterance.onend = () => {
            notifyStart();
            settle();
          };
          utterance.onerror = () => {
            notifyStart();
            settle();
          };
          window.speechSynthesis.speak(utterance);

          window.setTimeout(() => {
            if (started || id !== utteranceIdRef.current) return;
            setBlocked(true);
            notifyStart();
            finish();
          }, BLOCK_DETECTION_MS);
        };

        if (!serverTts) {
          startBrowserFallback();
          return;
        }

        const playServerAudio = async (audioBlob: Blob): Promise<void> => {
          if (id !== utteranceIdRef.current) return;
          requestAbortRef.current = null;
          const objectUrl = URL.createObjectURL(audioBlob);
          const audio = new Audio(objectUrl);
          audioUrlRef.current = objectUrl;
          audioRef.current = audio;
          audio.onplay = () => {
            if (id !== utteranceIdRef.current) return;
            setBlocked(false);
            notifyStart();
          };
          audio.onended = settle;
          audio.onerror = startBrowserFallback;
          try {
            await audio.play();
          } catch {
            startBrowserFallback();
          }
        };

        if (prepared) {
          void playServerAudio(prepared);
          return;
        }

        const controller = new AbortController();
        requestAbortRef.current = controller;
        void api.synthesizeSpeech(text, controller.signal)
          .then(playServerAudio)
          .catch((error: unknown) => {
            if (id !== utteranceIdRef.current) return;
            requestAbortRef.current = null;
            if (error instanceof DOMException && error.name === 'AbortError') return;
            startBrowserFallback();
          });
      }),
    [browserSupported, cancel, chineseVoice, muted, releaseAudio, serverTts, supported],
  );

  const toggleMute = useCallback(() => {
    const next = !muted;
    setMuted(next);
    try {
      window.localStorage.setItem(MUTE_STORAGE_KEY, next ? '1' : '0');
    } catch {
      // Storage may be unavailable; the in-memory preference still applies.
    }
    if (next) cancel();
    if (next) {
      prepareAbortRef.current?.abort();
      prepareAbortRef.current = null;
      preparedRef.current = null;
    }
  }, [cancel, muted]);

  useEffect(
    () => () => {
      utteranceIdRef.current += 1;
      requestAbortRef.current?.abort();
      prepareAbortRef.current?.abort();
      preparedRef.current = null;
      releaseAudio();
      if (browserSupported) window.speechSynthesis.cancel();
    },
    [browserSupported, releaseAudio],
  );

  return {
    supported,
    hasChineseVoice: serverTts || chineseVoice !== null,
    speaking,
    blocked,
    muted,
    toggleMute,
    unlock,
    prepare,
    speak,
    cancel,
  };
}
