/**
 * The "02 设置面试范围" column: end mode, its preset, and the start button.
 *
 * Spec §4.1 allows exactly one end mode at a time, so this is a segmented
 * control rather than two independent groups — the inactive side's options are
 * visibly present but inert, which makes the either/or obvious without hiding
 * what the other choice would offer.
 */

import type { ReactElement } from 'react';

import type { EndMode } from '../../lib/api/types';

interface Props {
  mode: EndMode;
  durationMinutes: number;
  questionLimit: number;
  disabled: boolean;
  starting: boolean;
  /** Items still missing before a session can start, if any. */
  missing: string[];
  onModeChange: (mode: EndMode) => void;
  onDurationChange: (minutes: number) => void;
  onQuestionLimitChange: (count: number) => void;
  onStart: () => void;
  /** The workbench can place the final action in its own summary panel. */
  showStartAction?: boolean;
}

const DURATIONS = [5, 10, 15];
const QUESTION_COUNTS = [3, 5, 8];

export function ScopeCard({
  mode,
  durationMinutes,
  questionLimit,
  disabled,
  starting,
  missing,
  onModeChange,
  onDurationChange,
  onQuestionLimitChange,
  onStart,
  showStartAction = true,
}: Props): ReactElement {
  const ready = missing.length === 0;

  // Rough guidance only, per spec §4.1 — the count is not an end condition in
  // time mode, and the estimate is not a promise.
  const estimate =
    mode === 'by_time'
      ? `预计 ${durationMinutes} 分钟的语音面试，结束后查看问答反馈。`
      : `共 ${questionLimit} 道题，约需 ${questionLimit * 2} 分钟，结束后查看问答反馈。`;

  return (
    <div className="scope">
      <div className="segmented" role="tablist" aria-label="结束方式">
        <button
          type="button"
          role="tab"
          aria-selected={mode === 'by_time'}
          className={`segmented__option${mode === 'by_time' ? ' segmented__option--active' : ''}`}
          onClick={() => onModeChange('by_time')}
          disabled={disabled}
        >
          按时间
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={mode === 'by_question_count'}
          className={`segmented__option${mode === 'by_question_count' ? ' segmented__option--active' : ''}`}
          onClick={() => onModeChange('by_question_count')}
          disabled={disabled}
        >
          按题数
        </button>
      </div>

      <span className="field__label">
        {mode === 'by_time' ? '预计面试时长' : '计划回答题数'}
      </span>

      <div className="pills">
        {(mode === 'by_time' ? DURATIONS : QUESTION_COUNTS).map((value) => {
          const active = mode === 'by_time' ? value === durationMinutes : value === questionLimit;
          return (
            <button
              key={value}
              type="button"
              className={`pill${active ? ' pill--active' : ''}`}
              aria-pressed={active}
              disabled={disabled}
              onClick={() =>
                mode === 'by_time' ? onDurationChange(value) : onQuestionLimitChange(value)
              }
            >
              {mode === 'by_time' ? `${value} 分钟` : `${value} 题`}
            </button>
          );
        })}
      </div>

      <p className="scope__estimate">
        <span aria-hidden="true">✦</span> {estimate}
      </p>

      {showStartAction && (
        <>
          <button
            type="button"
            className="button button--primary scope__start"
            onClick={onStart}
            disabled={starting || !ready}
          >
            {starting ? '准备中…' : '开始模拟面试'}
            {!starting && <span aria-hidden="true"> →</span>}
          </button>

          <p className="scope__note">
            {ready ? '简历与回答仅用于本次练习' : `还需填写：${missing.join('、')}`}
          </p>
        </>
      )}
    </div>
  );
}
