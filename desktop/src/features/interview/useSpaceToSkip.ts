/**
 * Binds the space bar to "skip the read-out".
 *
 * The interview reads each question aloud before handing over to the answer
 * controls. Waiting for the read-out is the right default, but anyone who reads
 * faster than the voice talks is stuck watching it finish. Space drops straight
 * to answering — the question text is already on screen in full, so nothing is
 * lost by cutting the audio.
 *
 * Two rules keep it from becoming a nuisance:
 *
 * 1. **Only while there is something to skip.** `active` gates the handler, so
 *    space is an ordinary key everywhere else in the app.
 * 2. **Never while a field has focus.** The answer editor is a textarea and
 *    space is a space there; stealing it would make typing impossible.
 */

import { useEffect, useRef } from 'react';

export function useSpaceToSkip(active: boolean, onSkip: () => void): void {
  // Held in refs so the listener is attached once. Depending on `active` would
  // re-subscribe on every speech state change, and `onSkip` is usually an
  // inline arrow that changes identity every render.
  const activeRef = useRef(active);
  activeRef.current = active;
  const skipRef = useRef(onSkip);
  skipRef.current = onSkip;

  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent): void => {
      // `code` rather than `key`: it is the physical key, so the binding does
      // not move when a different keyboard layout is active.
      if (event.code !== 'Space' || event.repeat) return;
      // A composing IME owns the space bar — it is how you pick a candidate.
      if (event.isComposing) return;
      if (event.metaKey || event.ctrlKey || event.altKey) return;
      if (!activeRef.current) return;

      const target = event.target as HTMLElement | null;
      if (target?.isContentEditable) return;
      if (target && /^(INPUT|TEXTAREA|SELECT)$/.test(target.tagName)) return;

      // Space scrolls the page by default, which on the full-bleed stage would
      // shove the dialogue box off screen.
      event.preventDefault();
      skipRef.current();
    };

    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, []);
}
