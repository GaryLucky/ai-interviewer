/**
 * Interview session state.
 *
 * The backend owns every rule; this hook owns *transitions* — calling the
 * right endpoint and keeping the view in sync. Two behaviours are worth
 * noting:
 *
 * * **A failed generation is not a lost answer.** When submitting an answer
 *   succeeds but the follow-up question fails to generate, the backend has
 *   already stored the answer and returns 502. This hook refreshes the
 *   session and raises `needsRetry` instead of dropping the user's work.
 * * **`syncedAt` is captured alongside the payload.** The countdown is
 *   derived from the server's `server_now` offset, so a wrong local clock
 *   cannot change how much time the user gets.
 */

import { useCallback, useState } from 'react';

import { ApiError, api } from '../../lib/api/client';
import type { SessionView } from '../../lib/api/types';

export interface InterviewSessionApi {
  session: SessionView;
  /** Local timestamp when `session` arrived; used to mirror the server clock. */
  syncedAt: number;
  busy: boolean;
  /** User-facing error message, already localised by the backend. */
  error: string | null;
  /** The answer was saved, but the next question could not be generated. */
  needsRetry: boolean;
  submitAnswer: (answerText: string) => Promise<void>;
  retryNextQuestion: () => Promise<void>;
  endEarly: () => Promise<void>;
  /** Starts the countdown. Call when question 1 actually begins playing. */
  startSession: (clientStartedAt: string) => Promise<void>;
  clearError: () => void;
}

function messageOf(cause: unknown): string {
  if (cause instanceof ApiError) return cause.message;
  if (cause instanceof Error) return cause.message;
  return '发生了未知错误。';
}

export function useInterviewSession(initial: SessionView): InterviewSessionApi {
  const [session, setSession] = useState<SessionView>(initial);
  const [syncedAt, setSyncedAt] = useState<number>(() => Date.now());
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [needsRetry, setNeedsRetry] = useState(false);

  const apply = useCallback((next: SessionView) => {
    setSession(next);
    setSyncedAt(Date.now());
  }, []);

  const refresh = useCallback(async (): Promise<SessionView | null> => {
    try {
      const next = await api.getSession(session.id);
      apply(next);
      return next;
    } catch {
      return null;
    }
  }, [session.id, apply]);

  const submitAnswer = useCallback(
    async (answerText: string): Promise<void> => {
      const pending = session.current_question;
      if (!pending) {
        setError('当前没有待回答的问题。');
        return;
      }

      setBusy(true);
      setError(null);
      try {
        const outcome = await api.submitAnswer(session.id, pending.id, answerText);
        apply(outcome.session);
        setNeedsRetry(false);
      } catch (cause) {
        setError(messageOf(cause));
        // The backend persists the answer before generating, so after a
        // failure the work may well be saved. Re-read to find out.
        const refreshed = await refresh();
        if (
          refreshed &&
          !refreshed.has_report &&
          refreshed.status !== 'finished' &&
          refreshed.can_ask_next
        ) {
          setNeedsRetry(true);
        }
      } finally {
        setBusy(false);
      }
    },
    [session.id, session.current_question, apply, refresh],
  );

  const retryNextQuestion = useCallback(async (): Promise<void> => {
    setBusy(true);
    setError(null);
    try {
      const next = await api.nextQuestion(session.id);
      apply(next);
      setNeedsRetry(false);
    } catch (cause) {
      setError(messageOf(cause));
    } finally {
      setBusy(false);
    }
  }, [session.id, apply]);

  const endEarly = useCallback(async (): Promise<void> => {
    setBusy(true);
    setError(null);
    try {
      apply(await api.endSession(session.id));
      setNeedsRetry(false);
    } catch (cause) {
      setError(messageOf(cause));
    } finally {
      setBusy(false);
    }
  }, [session.id, apply]);

  const startSession = useCallback(
    async (clientStartedAt: string): Promise<void> => {
      try {
        // The server clamps this against its own clock, so reporting the real
        // playback instant cannot be used to gain extra time.
        apply(await api.startSession(session.id, clientStartedAt));
      } catch (cause) {
        setError(messageOf(cause));
      }
    },
    [session.id, apply],
  );

  return {
    session,
    syncedAt,
    busy,
    error,
    needsRetry,
    submitAnswer,
    retryNextQuestion,
    endEarly,
    startSession,
    clearError: () => setError(null),
  };
}
