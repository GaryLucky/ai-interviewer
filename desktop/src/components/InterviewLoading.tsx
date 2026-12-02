import { useEffect, useRef, useState, type ReactElement } from 'react';
import { createPortal } from 'react-dom';

interface Props {
  summary: string;
  phase: 'question' | 'voice';
}

/** Shown only while the real session request is pending; no simulated progress. */
export function InterviewLoading({ summary, phase }: Props): ReactElement {
  const [elapsed, setElapsed] = useState(0);
  const panelRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const previousFocus = document.activeElement;
    const root = document.getElementById('root');
    const wasInert = root?.inert ?? false;
    if (root) root.inert = true;
    panelRef.current?.focus();
    const startedAt = Date.now();
    const timer = window.setInterval(() => {
      setElapsed(Math.floor((Date.now() - startedAt) / 1000));
    }, 1000);
    return () => {
      window.clearInterval(timer);
      if (root) root.inert = wasInert;
      if (previousFocus instanceof HTMLElement && previousFocus.isConnected) {
        previousFocus.focus();
      }
    };
  }, []);

  return createPortal(
    <div
      className="interview-loading"
      ref={panelRef}
      role="dialog"
      aria-modal="true"
      aria-labelledby="interview-loading-title"
      aria-describedby="interview-loading-description"
      aria-busy="true"
      tabIndex={-1}
      onKeyDown={(event) => {
        if (event.key === 'Tab') event.preventDefault();
      }}
    >
      <div className="interview-loading__grid" aria-hidden="true" />
      <div className="interview-loading__content">
        <p className="interview-loading__brand">MIRROR / INTERVIEW SYSTEM</p>
        <div className="interview-loading__reactor" aria-hidden="true">
          <div className="interview-loading__halo" />
          <div className="interview-loading__orbit interview-loading__orbit--outer" />
          <div className="interview-loading__orbit interview-loading__orbit--inner" />
          <div className="interview-loading__core">
            <svg viewBox="0 0 60 60" fill="none">
              <path d="M14 41V19l16 15 16-15v22" stroke="currentColor" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round" />
            </svg>
          </div>
          <span className="interview-loading__coordinate">PERSONAL SESSION</span>
        </div>
        <p className="interview-loading__eyebrow">YOUR NEXT CHAPTER</p>
        <h1 id="interview-loading-title">你的专属面试，即将开始</h1>
        <p id="interview-loading-description" className="interview-loading__description">
          {phase === 'question'
            ? '正在结合岗位与简历，生成首道面试问题。'
            : '题目已生成，正在加载语音模型并合成首题音频。'}
        </p>
        <div className="interview-loading__signal" aria-hidden="true">
          {Array.from({ length: 24 }, (_, index) => (
            <i key={index} style={{ animationDelay: `${index * -0.13}s` }} />
          ))}
        </div>
        <div className="interview-loading__meta">
          <span>{summary}</span>
          <span>已等待 {elapsed} 秒</span>
        </div>
        <p className="interview-loading__hint" role="status">
          {elapsed >= 15
            ? phase === 'question'
              ? '问题还在准备中，大语言模型响应可能需要一些时间，请稍候。'
              : '首次加载本地语音模型可能需要一些时间，完成后会自动进入面试。'
            : phase === 'question'
              ? '深呼吸，放松肩膀。把这里当作一次自在的对话。'
              : '正在等待首题语音完全就绪，面试计时尚未开始。'}
        </p>
      </div>
    </div>,
    document.body,
  );
}
