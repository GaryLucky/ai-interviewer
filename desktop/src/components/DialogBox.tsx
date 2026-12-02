/**
 * Bottom dialogue panel.
 *
 * Spec §3.1: a large translucent panel showing the interviewer's name, the
 * current question and the voice status, with the text always readable — the
 * full question is present even while it is being read aloud, so a user who
 * misses something spoken is never stranded.
 *
 * The voice controls (replay / skip / mute) live here rather than in the
 * status bar because they act on the current utterance.
 */

import type { ReactElement, ReactNode } from 'react';

interface Props {
  speakerName: string;
  text: string;
  /** True while the question is being read aloud. */
  speaking: boolean;
  isFollowup: boolean;
  questionKind?: string;
  muted: boolean;
  onReplay: () => void;
  onSkip: () => void;
  canReplay: boolean;
  /** Answer controls, rendered inside the same panel. */
  children?: ReactNode;
}

export function DialogBox({
  speakerName,
  text,
  speaking,
  isFollowup,
  questionKind,
  muted,
  onReplay,
  onSkip,
  canReplay,
  children,
}: Props): ReactElement {
  return (
    <section className="dialog" aria-live="polite">
      <div className="dialog__header">
        <span className="dialog__name">{speakerName}</span>
        {questionKind && <span className="dialog__tag">{questionKind}</span>}
        {isFollowup && <span className="dialog__tag">追问</span>}
        <span className={`dialog__voice${speaking ? ' dialog__voice--on' : ''}`}>
          {speaking ? '正在语音提问' : muted ? '已静音' : '语音待命'}
        </span>
        <div className="dialog__voice-actions">
          <button
            type="button"
            className="button button--ghost button--small"
            onClick={onReplay}
            disabled={!canReplay || speaking}
          >
            重播
          </button>
          <button
            type="button"
            className="button button--ghost button--small"
            onClick={onSkip}
            disabled={!speaking}
            title="按空格也可以跳过"
          >
            跳过语音
          </button>
        </div>
      </div>

      <p className="dialog__text">{text}</p>

      {children && <div className="dialog__body">{children}</div>}
    </section>
  );
}
