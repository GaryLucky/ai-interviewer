/**
 * Mirrors the server's countdown locally.
 *
 * The server decides when time is up; this only renders it, so that a wrong
 * or changed local clock cannot alter how long the user actually has.
 * `serverNow` and `syncedAt` together give an offset between the two clocks,
 * and the deadline is translated into local time with it.
 *
 * Ticking at 500ms rather than 1000ms keeps the displayed second from
 * visibly stuttering when intervals drift.
 */

import { useEffect, useState } from 'react';

const TICK_MS = 500;

export function useCountdown(
  expiresAt: string | null,
  serverNow: string,
  syncedAt: number,
): number | null {
  const [remaining, setRemaining] = useState<number | null>(null);

  useEffect(() => {
    if (!expiresAt) {
      setRemaining(null);
      return;
    }

    const offsetMs = new Date(serverNow).getTime() - syncedAt;
    const deadlineLocalMs = new Date(expiresAt).getTime() - offsetMs;

    const tick = (): void => {
      setRemaining(Math.max(0, Math.round((deadlineLocalMs - Date.now()) / 1000)));
    };

    tick();
    const id = window.setInterval(tick, TICK_MS);
    return () => window.clearInterval(id);
  }, [expiresAt, serverNow, syncedAt]);

  return remaining;
}

export function formatClock(totalSeconds: number): string {
  const safe = Math.max(0, totalSeconds);
  const minutes = Math.floor(safe / 60);
  const seconds = safe % 60;
  return `${String(minutes).padStart(2, '0')}:${String(seconds).padStart(2, '0')}`;
}
