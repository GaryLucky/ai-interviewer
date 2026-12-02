import { act, renderHook } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';

import { useSpaceToSkip } from './useSpaceToSkip';

function pressSpace(
  init: KeyboardEventInit = {},
  target: EventTarget = window,
): KeyboardEvent {
  const event = new KeyboardEvent('keydown', {
    code: 'Space',
    key: ' ',
    bubbles: true,
    cancelable: true,
    ...init,
  });
  act(() => {
    target.dispatchEvent(event);
  });
  return event;
}

describe('useSpaceToSkip', () => {
  it('skips while the read-out is active', () => {
    const onSkip = vi.fn();
    renderHook(() => useSpaceToSkip(true, onSkip));

    pressSpace();

    expect(onSkip).toHaveBeenCalledOnce();
  });

  it('does nothing when there is nothing to skip', () => {
    const onSkip = vi.fn();
    renderHook(() => useSpaceToSkip(false, onSkip));

    const event = pressSpace();

    expect(onSkip).not.toHaveBeenCalled();
    expect(event.defaultPrevented).toBe(false);
  });

  it('suppresses the page scroll while skipping', () => {
    const onSkip = vi.fn();
    renderHook(() => useSpaceToSkip(true, onSkip));

    expect(pressSpace().defaultPrevented).toBe(true);
  });

  it('leaves the space bar alone inside a form field', () => {
    const onSkip = vi.fn();
    renderHook(() => useSpaceToSkip(true, onSkip));
    const textarea = document.createElement('textarea');
    document.body.append(textarea);

    pressSpace({}, textarea);

    expect(onSkip).not.toHaveBeenCalled();
  });

  it('does not steal the space used to pick an IME candidate', () => {
    const onSkip = vi.fn();
    renderHook(() => useSpaceToSkip(true, onSkip));

    pressSpace({ isComposing: true });

    expect(onSkip).not.toHaveBeenCalled();
  });

  it('ignores key repeat and modifier chords', () => {
    const onSkip = vi.fn();
    renderHook(() => useSpaceToSkip(true, onSkip));

    pressSpace({ repeat: true });
    pressSpace({ ctrlKey: true });
    pressSpace({ metaKey: true });
    pressSpace({ altKey: true });

    expect(onSkip).not.toHaveBeenCalled();
  });

  it('reacts to the latest active flag without re-subscribing', () => {
    const onSkip = vi.fn();
    const { rerender } = renderHook(
      ({ active }: { active: boolean }) => useSpaceToSkip(active, onSkip),
      { initialProps: { active: false } },
    );

    rerender({ active: true });
    pressSpace();

    expect(onSkip).toHaveBeenCalledOnce();
  });

  it('detaches the listener on unmount', () => {
    const onSkip = vi.fn();
    const { unmount } = renderHook(() => useSpaceToSkip(true, onSkip));

    unmount();
    pressSpace();

    expect(onSkip).not.toHaveBeenCalled();
  });
});
