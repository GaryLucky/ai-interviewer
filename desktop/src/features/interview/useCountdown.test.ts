import { act, renderHook } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { formatClock, useCountdown } from './useCountdown';

const SYNCED_AT = new Date('2026-01-01T12:00:00.000Z').getTime();

beforeEach(() => {
  vi.useFakeTimers();
  vi.setSystemTime(SYNCED_AT);
});

afterEach(() => {
  vi.useRealTimers();
});

describe('useCountdown', () => {
  it('counts down from the server deadline', () => {
    const { result } = renderHook(() =>
      useCountdown(
        '2026-01-01T12:01:40.000Z',
        '2026-01-01T12:00:00.000Z',
        SYNCED_AT,
      ),
    );

    expect(result.current).toBe(100);

    act(() => {
      vi.advanceTimersByTime(1_000);
    });
    expect(result.current).toBe(99);
  });

  it('uses the server clock, not the local clock', () => {
    // The server thinks it is one hour ahead of this machine. The deadline is
    // stated in server time, so the offset has to be subtracted or the user
    // would appear to have an hour more than they do.
    const { result } = renderHook(() =>
      useCountdown(
        '2026-01-01T13:01:40.000Z',
        '2026-01-01T13:00:00.000Z',
        SYNCED_AT,
      ),
    );

    expect(result.current).toBe(100);
  });

  it('clamps at zero instead of going negative', () => {
    const { result } = renderHook(() =>
      useCountdown(
        '2026-01-01T12:00:10.000Z',
        '2026-01-01T12:00:00.000Z',
        SYNCED_AT,
      ),
    );

    act(() => {
      vi.advanceTimersByTime(30_000);
    });

    expect(result.current).toBe(0);
  });

  it('reports null when the session has no deadline', () => {
    const { result } = renderHook(() =>
      useCountdown(null, '2026-01-01T12:00:00.000Z', SYNCED_AT),
    );

    expect(result.current).toBeNull();
  });
});

describe('formatClock', () => {
  it.each([
    [0, '00:00'],
    [5, '00:05'],
    [65, '01:05'],
    [600, '10:00'],
  ])('formats %i seconds as %s', (seconds, expected) => {
    expect(formatClock(seconds)).toBe(expected);
  });

  it('never renders negative time', () => {
    expect(formatClock(-3)).toBe('00:00');
  });
});
