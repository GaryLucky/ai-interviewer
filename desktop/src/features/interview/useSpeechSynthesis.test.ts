import { act, renderHook } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

vi.mock('../../lib/api/client', async (importOriginal) => {
  const actual = await importOriginal<typeof import('../../lib/api/client')>();
  return {
    ...actual,
    api: {
      ...actual.api,
      synthesizeSpeech: vi.fn(),
    },
  };
});

import { api } from '../../lib/api/client';
import { useSpeechSynthesis } from './useSpeechSynthesis';

const synthesize = vi.mocked(api.synthesizeSpeech);

beforeEach(() => {
  synthesize.mockReset();
  window.localStorage.clear();
});

afterEach(() => {
  // jsdom has no SpeechSynthesis; the hook already treats it as unsupported.
  vi.useRealTimers();
});

describe('useSpeechSynthesis', () => {
  it('cancel settles a pending speak() promise', async () => {
    // Regression: the skip button calls cancel(). If cancel did not settle the
    // in-flight speak(), the interview stayed on "正在语音提问" forever and the
    // countdown never started.
    synthesize.mockReturnValue(new Promise<Blob>(() => {}));
    const onStart = vi.fn();

    const { result } = renderHook(() => useSpeechSynthesis('melo'));

    let settled = false;
    let pending!: Promise<void>;
    act(() => {
      pending = result.current.speak('请介绍一下你自己。', { onStart }).then(() => {
        settled = true;
      });
    });

    expect(result.current.speaking).toBe(true);
    expect(settled).toBe(false);

    act(() => {
      result.current.cancel();
    });
    await act(async () => {
      await pending;
    });

    expect(settled).toBe(true);
    // The countdown is released by onStart; skipping must still fire it.
    expect(onStart).toHaveBeenCalledOnce();
    expect(result.current.speaking).toBe(false);
  });

  it('resolves immediately when no voice is available but still starts the clock', async () => {
    const onStart = vi.fn();
    const { result } = renderHook(() => useSpeechSynthesis('browser'));

    await act(async () => {
      await result.current.speak('请介绍一下你自己。', { onStart });
    });

    expect(onStart).toHaveBeenCalledOnce();
    expect(result.current.speaking).toBe(false);
  });

  it('resolves immediately when muted', async () => {
    const { result } = renderHook(() => useSpeechSynthesis('melo'));
    act(() => {
      result.current.toggleMute();
    });

    const onStart = vi.fn();
    await act(async () => {
      await result.current.speak('请介绍一下你自己。', { onStart });
    });

    expect(result.current.muted).toBe(true);
    expect(onStart).toHaveBeenCalledOnce();
    expect(synthesize).not.toHaveBeenCalled();
  });

  it('cancel is safe when nothing is playing', () => {
    const { result } = renderHook(() => useSpeechSynthesis('melo'));

    act(() => {
      result.current.cancel();
    });

    expect(result.current.speaking).toBe(false);
  });
});
