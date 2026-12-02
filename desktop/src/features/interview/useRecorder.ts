/**
 * Microphone recording with a hard duration cap.
 *
 * Spec §4.2: a single recording stops automatically at 2 minutes and the user
 * still gets to review and submit the transcript. So the cap stops the
 * recorder but never discards the audio.
 *
 * Every failure path (permission denied, no device, unsupported codec) sets
 * `error` and leaves the app usable — the spec requires typing to remain
 * available whenever the mic is not, so this hook must never be load-bearing.
 */

import { useCallback, useEffect, useRef, useState } from 'react';

/** Most-preferred first; Chromium in Electron supports the webm/opus pair. */
const PREFERRED_MIME_TYPES = [
  'audio/webm;codecs=opus',
  'audio/webm',
  'audio/ogg;codecs=opus',
];

const LEVEL_SAMPLE_COUNT = 48;

export interface RecorderApi {
  supported: boolean;
  recording: boolean;
  /** Elapsed seconds of the current recording. */
  seconds: number;
  /** Rolling normalised levels for the waveform, oldest first. */
  levels: number[];
  error: string | null;
  /** True when the last recording ended because it hit the cap. */
  hitLimit: boolean;
  start: () => Promise<void>;
  /** Resolves with the recorded audio, or null if nothing was captured. */
  stop: () => Promise<Blob | null>;
  discard: () => void;
  clearError: () => void;
}

interface Options {
  maxSeconds: number;
  /** Called when the cap is reached, after recording has stopped. */
  onMaxReached?: (blob: Blob | null) => void;
}

function pickMimeType(): string | undefined {
  if (typeof MediaRecorder === 'undefined') return undefined;
  return PREFERRED_MIME_TYPES.find((type) => MediaRecorder.isTypeSupported(type));
}

export function useRecorder({ maxSeconds, onMaxReached }: Options): RecorderApi {
  const supported =
    typeof navigator !== 'undefined' &&
    navigator.mediaDevices !== undefined &&
    typeof MediaRecorder !== 'undefined';

  const [recording, setRecording] = useState(false);
  const [seconds, setSeconds] = useState(0);
  const [levels, setLevels] = useState<number[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [hitLimit, setHitLimit] = useState(false);

  const recorderRef = useRef<MediaRecorder | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const chunksRef = useRef<Blob[]>([]);
  const audioContextRef = useRef<AudioContext | null>(null);
  const frameRef = useRef<number | null>(null);
  const timerRef = useRef<number | null>(null);
  // Resolved by stop(); lets auto-stop and a manual press share one path.
  const stopResolverRef = useRef<((blob: Blob | null) => void) | null>(null);
  const onMaxReachedRef = useRef(onMaxReached);
  onMaxReachedRef.current = onMaxReached;

  const teardown = useCallback((): void => {
    if (frameRef.current !== null) {
      cancelAnimationFrame(frameRef.current);
      frameRef.current = null;
    }
    if (timerRef.current !== null) {
      window.clearInterval(timerRef.current);
      timerRef.current = null;
    }
    streamRef.current?.getTracks().forEach((track) => track.stop());
    streamRef.current = null;
    if (audioContextRef.current) {
      void audioContextRef.current.close().catch(() => undefined);
      audioContextRef.current = null;
    }
    recorderRef.current = null;
  }, []);

  const stop = useCallback((): Promise<Blob | null> => {
    const recorder = recorderRef.current;
    if (!recorder || recorder.state === 'inactive') {
      return Promise.resolve(null);
    }

    const pending = new Promise<Blob | null>((resolve) => {
      stopResolverRef.current = resolve;
    });

    recorder.onstop = () => {
      const blob =
        chunksRef.current.length > 0
          ? new Blob(chunksRef.current, { type: recorder.mimeType || 'audio/webm' })
          : null;
      chunksRef.current = [];
      setRecording(false);
      teardown();
      const resolve = stopResolverRef.current;
      stopResolverRef.current = null;
      resolve?.(blob);
    };

    recorder.stop();
    return pending;
  }, [teardown]);

  const start = useCallback(async (): Promise<void> => {
    if (!supported || recording) return;
    setError(null);
    setHitLimit(false);
    setSeconds(0);
    setLevels([]);
    chunksRef.current = [];

    let stream: MediaStream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    } catch (cause) {
      // Distinguish "user said no" from "no device" — the remedies differ.
      const name = cause instanceof DOMException ? cause.name : '';
      setError(
        name === 'NotAllowedError'
          ? '麦克风权限被拒绝。你可以直接输入文字作答，流程不受影响。'
          : '无法访问麦克风，请检查设备。你也可以直接输入文字作答。',
      );
      return;
    }

    streamRef.current = stream;

    try {
      const mimeType = pickMimeType();
      const recorder = new MediaRecorder(stream, mimeType ? { mimeType } : undefined);
      recorderRef.current = recorder;
      recorder.ondataavailable = (event) => {
        if (event.data.size > 0) chunksRef.current.push(event.data);
      };
      recorder.start();
      setRecording(true);
    } catch {
      setError('浏览器无法开始录音，请改用文字作答。');
      teardown();
      return;
    }

    // Waveform: an analyser on the same stream, sampled per frame.
    try {
      const AudioContextCtor =
        window.AudioContext ??
        (window as unknown as { webkitAudioContext?: typeof AudioContext }).webkitAudioContext;
      if (AudioContextCtor) {
        const context = new AudioContextCtor();
        audioContextRef.current = context;
        const analyser = context.createAnalyser();
        analyser.fftSize = 512;
        context.createMediaStreamSource(stream).connect(analyser);
        const buffer = new Uint8Array(analyser.fftSize);

        const sample = (): void => {
          analyser.getByteTimeDomainData(buffer);
          let sum = 0;
          for (const value of buffer) {
            const centred = (value - 128) / 128;
            sum += centred * centred;
          }
          const rms = Math.sqrt(sum / buffer.length);
          setLevels((previous) => [...previous, Math.min(1, rms * 3)].slice(-LEVEL_SAMPLE_COUNT));
          frameRef.current = requestAnimationFrame(sample);
        };
        frameRef.current = requestAnimationFrame(sample);
      }
    } catch {
      // Visualisation is optional; recording continues without it.
      audioContextRef.current = null;
    }

    timerRef.current = window.setInterval(() => {
      setSeconds((previous) => {
        const next = previous + 1;
        if (next >= maxSeconds) {
          setHitLimit(true);
          // Stop the recorder but keep the audio for the user to review.
          void stop().then((blob) => onMaxReachedRef.current?.(blob));
          return maxSeconds;
        }
        return next;
      });
    }, 1000);
  }, [supported, recording, maxSeconds, stop, teardown]);

  const discard = useCallback((): void => {
    chunksRef.current = [];
    const recorder = recorderRef.current;
    if (recorder && recorder.state !== 'inactive') {
      recorder.onstop = null;
      recorder.stop();
    }
    const resolve = stopResolverRef.current;
    stopResolverRef.current = null;
    resolve?.(null);
    setRecording(false);
    teardown();
  }, [teardown]);

  useEffect(() => () => teardown(), [teardown]);

  return {
    supported,
    recording,
    seconds,
    levels,
    error,
    hitLimit,
    start,
    stop,
    discard,
    clearError: () => setError(null),
  };
}
