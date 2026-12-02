/**
 * Live input level display.
 *
 * Purely decorative feedback that the mic is picking something up — the
 * spec's "简洁波形". It must never be the only sign that recording works,
 * since a silent room produces a flat line, so the caller always pairs it
 * with a timer and a textual state.
 */

import type { ReactElement } from 'react';

interface Props {
  levels: number[];
  active: boolean;
  bars?: number;
}

export function Waveform({ levels, active, bars = 32 }: Props): ReactElement {
  const recent = levels.slice(-bars);
  // Pad on the left so the wave grows in from the right instead of jumping.
  const padded: number[] = [
    ...(Array(Math.max(0, bars - recent.length)).fill(0) as number[]),
    ...recent,
  ];

  return (
    <div className={`waveform${active ? ' waveform--active' : ''}`} aria-hidden="true">
      {padded.map((level, index) => (
        <span
          key={index}
          className="waveform__bar"
          style={{ height: `${Math.max(6, Math.round(level * 100))}%` }}
        />
      ))}
    </div>
  );
}
