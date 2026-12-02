/**
 * Custom title bar for the frameless window.
 *
 * The whole bar is a drag region — `-webkit-app-region: drag` — except the
 * buttons, which are explicitly `no-drag`. That exception is not optional:
 * inside a drag region the OS swallows mouse events, so a button without it
 * renders normally and simply never fires.
 *
 * Outside Electron the window controls are hidden rather than shown dead,
 * since a browser tab has its own chrome.
 */

import { useEffect, useState, type ReactElement } from 'react';

interface Props {
  /** Shown centred, matching the design's "首页" indicator. */
  label: string;
}

export function TitleBar({ label }: Props): ReactElement | null {
  const controls = window.desktop?.windowControls;
  const [maximised, setMaximised] = useState(false);

  useEffect(() => {
    if (!controls) return;
    void controls.isMaximized().then(setMaximised);
    // Keeps the icon right when the window is maximised by double-clicking the
    // drag region or by an OS snap, not just by the button.
    return controls.onMaximisedChange(setMaximised);
  }, [controls]);

  if (!controls) return null;

  return (
    <header className="titlebar">
      <div className="titlebar__brand">
        <span className="titlebar__mark" aria-hidden="true" />
        <span className="titlebar__name">MIRROR · AI 模拟面试</span>
      </div>

      <span className="titlebar__label">{label}</span>

      <div className="titlebar__controls">
        <button
          type="button"
          className="titlebar__button"
          onClick={controls.minimize}
          aria-label="最小化"
          title="最小化"
        >
          <svg viewBox="0 0 12 12" aria-hidden="true">
            <path d="M2 6h8" stroke="currentColor" strokeWidth="1.2" fill="none" />
          </svg>
        </button>
        <button
          type="button"
          className="titlebar__button"
          onClick={controls.toggleMaximize}
          aria-label={maximised ? '还原' : '最大化'}
          title={maximised ? '还原' : '最大化'}
        >
          {maximised ? (
            <svg viewBox="0 0 12 12" aria-hidden="true">
              <rect x="2" y="4" width="6" height="6" stroke="currentColor" strokeWidth="1.2" fill="none" />
              <path d="M4.5 4V2h5.5v5.5H8" stroke="currentColor" strokeWidth="1.2" fill="none" />
            </svg>
          ) : (
            <svg viewBox="0 0 12 12" aria-hidden="true">
              <rect x="2.5" y="2.5" width="7" height="7" stroke="currentColor" strokeWidth="1.2" fill="none" />
            </svg>
          )}
        </button>
        <button
          type="button"
          className="titlebar__button titlebar__button--close"
          onClick={controls.close}
          aria-label="关闭"
          title="关闭"
        >
          <svg viewBox="0 0 12 12" aria-hidden="true">
            <path d="M3 3l6 6M9 3l-6 6" stroke="currentColor" strokeWidth="1.2" fill="none" />
          </svg>
        </button>
      </div>
    </header>
  );
}
