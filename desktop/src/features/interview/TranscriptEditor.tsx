/**
 * Editable transcript, shown after recording stops.
 *
 * Spec §F3 requires the user to be able to fix transcription mistakes before
 * submitting, and §7 requires the report to use the *edited* text. That is why
 * submission is a separate, explicit action from stopping the recorder — a
 * draft must never reach the backend, because the backend treats whatever it
 * receives as the confirmed answer.
 */

import type { ReactElement } from 'react';

interface Props {
  value: string;
  onChange: (next: string) => void;
  onSubmit: () => void;
  /** True when this text came from speech rather than typing. */
  fromSpeech: boolean;
  busy: boolean;
  disabled: boolean;
  hint?: string;
}

export function TranscriptEditor({
  value,
  onChange,
  onSubmit,
  fromSpeech,
  busy,
  disabled,
  hint,
}: Props): ReactElement {
  const canSubmit = value.trim().length > 0 && !busy && !disabled;

  return (
    <div className="transcript">
      {fromSpeech && (
        <p className="transcript__hint">
          以下是转写结果，如有错字请直接修改后再提交。
        </p>
      )}
      {hint && <p className="transcript__hint transcript__hint--warn">{hint}</p>}

      <textarea
        className="transcript__input"
        value={value}
        onChange={(event) => onChange(event.target.value)}
        placeholder="在这里输入或修改你的回答……"
        rows={5}
        disabled={busy || disabled}
      />

      <div className="transcript__actions">
        <span className="transcript__count">{value.trim().length} 字</span>
        <button
          type="button"
          className="button button--primary"
          onClick={onSubmit}
          disabled={!canSubmit}
        >
          {busy ? '提交中…' : '提交回答'}
        </button>
      </div>
    </div>
  );
}
