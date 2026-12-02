import { act, renderHook } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';

import type { Question, SessionView } from '../../lib/api/types';

vi.mock('../../lib/api/client', async (importOriginal) => {
  const actual = await importOriginal<typeof import('../../lib/api/client')>();
  return {
    ...actual,
    api: {
      ...actual.api,
      getSession: vi.fn(),
      submitAnswer: vi.fn(),
      nextQuestion: vi.fn(),
      endSession: vi.fn(),
      startSession: vi.fn(),
    },
  };
});

import { ApiError, api } from '../../lib/api/client';
import { useInterviewSession } from './useInterviewSession';

const mocked = vi.mocked(api);

function question(overrides: Partial<Question> = {}): Question {
  return {
    id: 'q1',
    index: 1,
    text: '介绍一下最近的一个项目。',
    is_followup: false,
    parent_question_id: null,
    focus_jd_point: '后端经验',
    focus_resume_point: '订单系统',
    rationale: '开场',
    asked_at: '2026-01-01T12:00:00Z',
    answer_text: null,
    answered_at: null,
    ...overrides,
  };
}

function sessionView(overrides: Partial<SessionView> = {}): SessionView {
  return {
    id: 's1',
    status: 'in_progress',
    mode: 'by_question_count',
    jd_text: '岗位',
    resume_text: '简历',
    question_count: 1,
    answered_count: 0,
    duration_minutes: null,
    question_limit: 3,
    started_at: '2026-01-01T12:00:00Z',
    expires_at: null,
    overrun_deadline: null,
    server_now: '2026-01-01T12:00:00Z',
    seconds_remaining: null,
    should_warn_time: false,
    current_question: question(),
    questions: [question()],
    end_reason: null,
    has_report: false,
    can_answer: true,
    can_ask_next: false,
    limits: {
      max_answer_seconds: 120,
      overrun_grace_seconds: 60,
      time_warning_seconds: 60,
      max_followups_per_question: 1,
    },
    ...overrides,
  };
}

beforeEach(() => {
  vi.mocked(mocked.getSession).mockReset();
  vi.mocked(mocked.submitAnswer).mockReset();
  vi.mocked(mocked.nextQuestion).mockReset();
  vi.mocked(mocked.endSession).mockReset();
  vi.mocked(mocked.startSession).mockReset();
});

describe('useInterviewSession', () => {
  it('applies the session returned with a submitted answer', async () => {
    const next = sessionView({ answered_count: 1, question_count: 2 });
    mocked.submitAnswer.mockResolvedValue({
      session: next,
      finished: false,
      next_question: question({ id: 'q2', index: 2 }),
    });

    const { result } = renderHook(() => useInterviewSession(sessionView()));

    await act(async () => {
      await result.current.submitAnswer('我负责了订单拆分。');
    });

    expect(mocked.submitAnswer).toHaveBeenCalledWith('s1', 'q1', '我负责了订单拆分。');
    expect(result.current.session.answered_count).toBe(1);
    expect(result.current.busy).toBe(false);
    expect(result.current.needsRetry).toBe(false);
  });

  it('keeps the saved answer and offers a retry when question generation fails', async () => {
    // The backend persists the answer *before* generating, so a 502 means
    // "your answer is safe, the next question is not". Dropping the UI back to
    // the previous state would look like the answer was lost.
    mocked.submitAnswer.mockRejectedValue(
      new ApiError('模型服务暂时不可用。', 502, 'upstream_error'),
    );
    mocked.getSession.mockResolvedValue(
      sessionView({
        answered_count: 1,
        current_question: null,
        can_answer: false,
        can_ask_next: true,
      }),
    );

    const { result } = renderHook(() => useInterviewSession(sessionView()));

    await act(async () => {
      await result.current.submitAnswer('我负责了订单拆分。');
    });

    expect(mocked.getSession).toHaveBeenCalledWith('s1');
    expect(result.current.session.answered_count).toBe(1);
    expect(result.current.needsRetry).toBe(true);
    expect(result.current.error).toBe('模型服务暂时不可用。');
  });

  it('does not offer a retry when the re-read session has already finished', async () => {
    mocked.submitAnswer.mockRejectedValue(new ApiError('生成失败。', 502, 'upstream_error'));
    mocked.getSession.mockResolvedValue(
      sessionView({
        status: 'finished',
        answered_count: 3,
        current_question: null,
        can_answer: false,
        can_ask_next: false,
        end_reason: 'question_limit',
      }),
    );

    const { result } = renderHook(() => useInterviewSession(sessionView()));

    await act(async () => {
      await result.current.submitAnswer('答完了。');
    });

    expect(result.current.needsRetry).toBe(false);
  });

  it('refuses to submit when there is no pending question', async () => {
    const { result } = renderHook(() =>
      useInterviewSession(
        sessionView({ current_question: null, can_answer: false, can_ask_next: true }),
      ),
    );

    await act(async () => {
      await result.current.submitAnswer('不该提交');
    });

    expect(mocked.submitAnswer).not.toHaveBeenCalled();
    expect(result.current.error).toBe('当前没有待回答的问题。');
  });

  it('retries the next question and clears the retry flag', async () => {
    mocked.submitAnswer.mockRejectedValue(new ApiError('生成失败。', 502, 'upstream_error'));
    mocked.getSession.mockResolvedValue(
      sessionView({ answered_count: 1, current_question: null, can_ask_next: true }),
    );
    mocked.nextQuestion.mockResolvedValue(
      sessionView({ answered_count: 1, question_count: 2, can_ask_next: false }),
    );

    const { result } = renderHook(() => useInterviewSession(sessionView()));
    await act(async () => {
      await result.current.submitAnswer('答');
    });
    expect(result.current.needsRetry).toBe(true);

    await act(async () => {
      await result.current.retryNextQuestion();
    });

    expect(result.current.needsRetry).toBe(false);
    expect(result.current.session.question_count).toBe(2);
  });

  it('passes the playback instant to the server when starting', async () => {
    mocked.startSession.mockResolvedValue(sessionView());

    const { result } = renderHook(() => useInterviewSession(sessionView({ status: 'created' })));

    await act(async () => {
      await result.current.startSession('2026-01-01T12:00:05.000Z');
    });

    expect(mocked.startSession).toHaveBeenCalledWith('s1', '2026-01-01T12:00:05.000Z');
  });
});
