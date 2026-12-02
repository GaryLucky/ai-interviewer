/**
 * Top status strip.
 *
 * Spec §3.1: show the role, the question count or remaining time, and keep an
 * "end interview" action. Deliberately lightweight — the spec is explicit that
 * the visual focus should stay on the character and the dialogue rather than
 * on a data panel, so this is one line of text, not a dashboard.
 */

import type { ReactElement } from 'react';

import { formatClock } from '../features/interview/useCountdown';
import type { EndMode } from '../lib/api/types';

interface Props {
  roleLabel: string;
  mode: EndMode;
  questionCount: number;
  questionLimit: number | null;
  secondsRemaining: number | null;
  shouldWarnTime: boolean;
  muted: boolean;
  onToggleMute: () => void;
  onEnd: () => void;
  ending: boolean;
}

export function StatusBar({
  roleLabel,
  mode,
  questionCount,
  questionLimit,
  secondsRemaining,
  shouldWarnTime,
  muted,
  onToggleMute,
  onEnd,
  ending,
}: Props): ReactElement {
  const progress =
    mode === 'by_time'
      ? null
      : `第 ${questionCount} / ${questionLimit ?? '—'} 题`;

  return (
    <header className="statusbar">
      <div className="statusbar__left">
        <span className="statusbar__role">{roleLabel}</span>
      </div>

      <div className="statusbar__center">
        {progress && <span className="statusbar__progress">{progress}</span>}
        {secondsRemaining !== null && (
          <span
            className={`statusbar__timer${
              shouldWarnTime ? ' statusbar__timer--warning' : ''
            }`}
          >
            剩余 {formatClock(secondsRemaining)}
          </span>
        )}
      </div>

      <div className="statusbar__right">
        <button
          type="button"
          className="button button--ghost button--small"
          onClick={onToggleMute}
          aria-pressed={muted}
          title={muted ? '取消静音' : '静音'}
        >
          {muted ? '🔇 已静音' : '🔊 声音开'}
        </button>
        <button
          type="button"
          className="button button--ghost button--small"
          onClick={onEnd}
          disabled={ending}
        >
          结束面试
        </button>
      </div>
    </header>
  );
}
