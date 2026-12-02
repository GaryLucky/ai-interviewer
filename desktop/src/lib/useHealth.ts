/**
 * Backend reachability, polled.
 *
 * A single check on mount is not enough: if the renderer starts before the
 * backend (very common when running the two from an IDE), that one check
 * fails and the app shows "cannot reach the backend" forever — even after the
 * backend comes up and every other request starts succeeding. Polling until
 * the first success, then at a slow heartbeat, makes the banner reflect
 * current reality instead of a startup race.
 */

import { useCallback, useEffect, useRef, useState } from 'react';

import { api } from './api/client';
import type { HealthResponse } from './api/types';

/** While offline, retry this often — the backend may still be starting. */
const OFFLINE_POLL_MS = 2000;
/** Once online, a slow heartbeat so a crash/restart is still noticed. */
const ONLINE_POLL_MS = 30000;

export interface HealthApi {
  health: HealthResponse | null;
  /** True when the most recent attempt failed. */
  offline: boolean;
  /** True while an attempt is in flight and the backend is not yet confirmed. */
  connecting: boolean;
  /** Retry immediately, e.g. from a "retry" button. */
  recheck: () => void;
}

export function useHealth(): HealthApi {
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [offline, setOffline] = useState(false);
  const [connecting, setConnecting] = useState(true);
  const [nonce, setNonce] = useState(0);
  const onlineRef = useRef(false);

  const check = useCallback(async (): Promise<boolean> => {
    try {
      const next = await api.health();
      setHealth(next);
      setOffline(false);
      onlineRef.current = true;
      return true;
    } catch {
      setOffline(true);
      onlineRef.current = false;
      return false;
    } finally {
      setConnecting(false);
    }
  }, []);

  useEffect(() => {
    let cancelled = false;
    let timer: number | undefined;

    const tick = async (): Promise<void> => {
      const ok = await check();
      if (cancelled) return;
      timer = window.setTimeout(
        () => void tick(),
        ok ? ONLINE_POLL_MS : OFFLINE_POLL_MS,
      );
    };

    setConnecting(true);
    void tick();
    return () => {
      cancelled = true;
      if (timer !== undefined) window.clearTimeout(timer);
    };
  }, [check, nonce]);

  return {
    health,
    offline,
    connecting,
    recheck: () => setNonce((previous) => previous + 1),
  };
}
